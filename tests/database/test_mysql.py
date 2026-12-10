from pytest_mock_resources import create_mysql_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions import Databases
from sqlalchemy_declarative_extensions.database.compare import (
    CreateDatabaseOp,
    DropDatabaseOp,
    compare_databases,
)
from sqlalchemy_declarative_extensions.dialects.mysql.schema import system_schemas

mysql = create_mysql_fixture(engine_kwargs={"echo": True})


def test_compare_creates_missing(mysql):
    with mysql.connect() as conn:
        result = compare_databases(conn, Databases(ignore_unspecified=True).are("foo"))

    assert [(type(op), op.database.name) for op in result] == [
        (CreateDatabaseOp, "foo")
    ]
    assert result[0].to_sql() == ["CREATE DATABASE foo"]


def test_create_then_no_diff_then_drop(mysql):
    declared = Databases(ignore_unspecified=True).are("foo")
    with mysql.begin() as conn:
        for op in compare_databases(conn, declared):
            for statement in op.to_sql():
                conn.execute(text(statement))

    with mysql.connect() as conn:
        assert compare_databases(conn, declared) == []

        result = compare_databases(conn, Databases())
        assert (DropDatabaseOp, "foo") in [
            (type(op), op.database.name) for op in result
        ]


def test_system_and_connected_databases_never_dropped(mysql):
    with mysql.connect() as conn:
        connected = conn.engine.url.database
        result = compare_databases(conn, Databases())

    dropped = {op.database.name for op in result}
    assert connected not in dropped
    assert not dropped & set(system_schemas)
