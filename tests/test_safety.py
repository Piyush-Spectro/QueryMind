import hashlib
import sqlite3

import pytest

from querymind.database import QueryError, connect_readonly, discover_schema, execute_query
from querymind.validation import ValidationError, validate_sql


@pytest.mark.parametrize('sql', [
    'INSERT INTO Artist VALUES (1, "x")', 'UPDATE Artist SET Name="x"',
    'DELETE FROM Artist', 'DROP TABLE Artist', 'ALTER TABLE Artist ADD test TEXT',
    'CREATE TABLE x(a)', "ATTACH DATABASE '/tmp/x' AS other", 'DETACH other',
    'PRAGMA table_info(Artist)', 'SELECT 1; SELECT 2', 'SELECT 1; DROP TABLE Artist',
    'VACUUM', 'BEGIN', 'SELECT * FROM sqlite_master', 'SELECT * FROM main.Artist',
    "SELECT * FROM pragma_table_info('Artist')", 'SELECT 1 INTO other',
    'WITH bad AS (DELETE FROM Artist RETURNING *) SELECT * FROM bad',
    '', ';', 'SELECT 1;;',
])
def test_reject_unsafe(sql):
    with pytest.raises(ValidationError):
        validate_sql(sql)


@pytest.mark.parametrize('sql', [
    'SELECT 1', 'SELECT Name FROM Artist;',
    'WITH a AS (SELECT 1 AS x) SELECT x FROM a',
    'SELECT 1 UNION ALL SELECT 2', "SELECT 'DROP TABLE Artist' AS literal",
    'SELECT 1 /* DELETE FROM Artist */',
])
def test_readonly_queries_allowed(sql):
    assert validate_sql(sql)


@pytest.mark.parametrize('sql', ["SELECT load_extension('x')", "SELECT readfile('/etc/passwd')",
                                'SELECT randomblob(1000000000)', 'SELECT zeroblob(1000000000)'])
def test_authorizer_blocks_functions(settings, sql):
    with pytest.raises(QueryError):
        execute_query(settings.db_path, sql, timeout=10)


def test_db_readonly_and_schema(settings):
    connection = connect_readonly(settings.db_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute('DELETE FROM Artist')
    finally:
        connection.close()
    schema = discover_schema(settings.db_path)
    assert len(schema) == 11
    assert schema['Album']['foreign_keys'][0]['table'] == 'Artist'
    assert schema['Artist']['columns'][0]['primary_key']


def test_limits_empty_and_no_mutation(settings):
    before = hashlib.sha256(settings.db_path.read_bytes()).digest()
    result = execute_query(settings.db_path, 'SELECT Name FROM Artist ORDER BY ArtistId', 3, 10)
    assert result.truncated and len(result.rows) == 3
    exact = execute_query(settings.db_path, 'SELECT Name FROM Artist LIMIT 3', 3, 10)
    assert not exact.truncated
    empty = execute_query(settings.db_path, 'SELECT Name FROM Artist WHERE 0', 3, 10)
    assert empty.rows == [] and empty.columns == ['Name']
    assert hashlib.sha256(settings.db_path.read_bytes()).digest() == before


def test_expensive_query_interrupted(settings):
    sql = 'WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM x) SELECT SUM(n) FROM x'
    with pytest.raises(QueryError, match='interrupted|time budget'):
        execute_query(settings.db_path, sql, timeout=10)


def test_wall_clock_budget(settings):
    with pytest.raises(QueryError, match='time budget'):
        execute_query(settings.db_path, 'SELECT 1', timeout=0.0001)


def test_duplicate_columns_rejected(settings):
    with pytest.raises(QueryError, match='Duplicate'):
        execute_query(settings.db_path, 'SELECT 1 AS x, 2 AS x', timeout=10)
