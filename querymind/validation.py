"""AST validation is necessary but is not the database security boundary."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


class ValidationError(ValueError):
    pass


def validate_sql(sql: str) -> str:
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 20000:
        raise ValidationError("SQL must be nonempty and at most 20,000 characters.")
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except (SqlglotError, RecursionError) as exc:
        raise ValidationError(f"Invalid SQLite syntax: {str(exc)[:400]}") from exc
    if len(statements) != 1 or statements[0] is None:
        raise ValidationError("Exactly one SELECT statement is permitted.")
    root = statements[0]
    if not isinstance(root, (exp.Select, exp.SetOperation)):
        raise ValidationError("Only SELECT queries and read-only CTEs are permitted.")
    forbidden = tuple(getattr(exp, name) for name in (
        "DDL", "DML", "Command", "Into", "Pragma", "Attach", "Detach", "Transaction",
        "Commit", "Rollback", "Lock", "Copy", "Use", "Set", "Grant", "Revoke")
        if hasattr(exp, name))
    nodes = list(root.walk())
    if len(nodes) > 2000:
        raise ValidationError("Query exceeds the AST complexity limit.")
    for node in nodes:
        if isinstance(node, forbidden):
            raise ValidationError(f"Operation {type(node).__name__} is not permitted.")
        if isinstance(node, exp.Table):
            if node.db or node.catalog or not isinstance(node.this, exp.Identifier):
                raise ValidationError("Qualified databases and table-valued functions are disabled.")
            if node.name.lower().startswith(("sqlite_", "pragma_")):
                raise ValidationError("SQLite internals are not queryable.")
    # Execute the original string: do not silently change its semantics by transpiling.
    return sql.strip().rstrip(";")
