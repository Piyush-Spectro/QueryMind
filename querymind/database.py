"""Read-only SQLite access with an authorizer and a disposable query process.

Schema PRAGMAs are internal, fixed operations on a separate trusted connection.
Model SQL always goes through validate_sql and the restricted worker.
"""
import multiprocessing as mp
import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from querymind.validation import validate_sql

SAFE_FUNCTIONS = frozenset("""
abs avg ceil ceiling char coalesce concat concat_ws count date datetime floor format
glob group_concat hex ifnull iif instr julianday lag last_value lead length like ln log
lower ltrim max min mod nth_value ntile nullif percent_rank pow power printf rank replace
round row_number rtrim sign sqrt strftime substr substring sum time total trim typeof
unicode unixepoch upper first_value dense_rank cume_dist
""".split())


class QueryError(RuntimeError):
    pass


def connect_readonly(path: str | Path):
    path = Path(path).resolve()
    if not path.is_file():
        raise QueryError(f"Database not found: {path.name}. See README setup instructions.")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA trusted_schema=OFF")
    return connection


def discover_schema(path: str | Path) -> dict:
    with closing(connect_readonly(path)) as connection:
        tables = {}
        names = connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name").fetchall()
        for (name,) in names:
            quoted = '"' + name.replace('"', '""') + '"'
            columns = [{"name": c[1], "type": c[2], "primary_key": c[5]}
                       for c in connection.execute(f"PRAGMA table_info({quoted})")]
            foreign_keys = [{"column": f[3], "table": f[2], "target": f[4]}
                            for f in connection.execute(f"PRAGMA foreign_key_list({quoted})")]
            tables[name] = {"columns": columns, "foreign_keys": foreign_keys}
        return tables


def compact_schema(schema: dict) -> str:
    lines = []
    for table, info in schema.items():
        columns = ", ".join(f"{c['name']} {c['type']}{' PK' if c['primary_key'] else ''}"
                            for c in info["columns"])
        links = "; ".join(f"{f['column']} -> {f['table']}.{f['target']}"
                          for f in info["foreign_keys"])
        lines.append(f"{table}({columns})" + (f" FK: {links}" if links else ""))
    return "\n".join(lines)


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    execution_seconds: float

    def dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=self.columns)


def _worker(sender, path, sql, max_rows, timeout):
    """No model code or unrestricted SQL executes in this process."""
    try:
        if sys.platform == "linux":
            import resource
            # Linux can cap address space. macOS does not enforce this reliably.
            resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
        with closing(connect_readonly(path)) as connection:
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
            connection.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 20_000)
            connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
            connection.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
            connection.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 20)
            connection.setlimit(sqlite3.SQLITE_LIMIT_VDBE_OP, 100_000)
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.execute("PRAGMA cache_size=-2048")
            tables = {r[0].lower() for r in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}

            def authorize(action, arg1, arg2, db, source):
                if action == sqlite3.SQLITE_SELECT or action == sqlite3.SQLITE_RECURSIVE:
                    return sqlite3.SQLITE_OK
                # SQLite emits database=None, column='' for COUNT(*) table reads.
                main_read = db == "main" or (db is None and arg2 == "")
                if action == sqlite3.SQLITE_READ and main_read and (arg1 or "").lower() in tables:
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in SAFE_FUNCTIONS:
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY

            connection.set_authorizer(authorize)
            started = time.perf_counter()
            steps = 0

            def stop_expensive_query():
                nonlocal steps
                steps += 1000
                return steps > 5_000_000 or time.perf_counter() - started > timeout

            connection.set_progress_handler(stop_expensive_query, 1000)
            cursor = connection.execute(sql)
            columns = [c[0] for c in cursor.description]
            if len(set(columns)) != len(columns):
                raise QueryError("Duplicate result column names; use unique AS aliases.")
            rows, size = [], 0
            for row in cursor:
                if len(rows) == max_rows:
                    break
                size += sum(len(str(value).encode("utf-8")) for value in row)
                if size > 5_000_000:
                    raise QueryError("Result exceeds the 5 MB response budget.")
                rows.append(row)
            else:
                sender.send(("ok", QueryResult(columns, rows, False, time.perf_counter()-started)))
                return
            sender.send(("ok", QueryResult(columns, rows, True, time.perf_counter()-started)))
    except Exception as exc:
        sender.send(("error", f"{type(exc).__name__}: {str(exc)[:500]}"))
    finally:
        sender.close()


def execute_query(path: str | Path, sql: str, max_rows=500, timeout=5.0) -> QueryResult:
    sql = validate_sql(sql)
    if not 1 <= max_rows <= 10000 or not 0 < timeout <= 30:
        raise ValueError("Invalid execution limits.")
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(sender, str(path), sql, max_rows, timeout),
                              daemon=True)
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise QueryError("Query exceeded its wall-clock time budget (including worker startup).")
        try:
            status, payload = receiver.recv()
        except EOFError as exc:
            raise QueryError("Query worker stopped, possibly due to a resource limit.") from exc
        if status != "ok":
            raise QueryError(payload)
        return payload
    finally:
        receiver.close()
        process.join(timeout=0.2)
        if process.is_alive():
            process.terminate()
            process.join()
