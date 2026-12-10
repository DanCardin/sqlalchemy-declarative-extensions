from pytest_mock_resources import create_mysql_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions import (
    Schemas,
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.dialects.mysql.schema import system_schemas
from sqlalchemy_declarative_extensions.schema.compare import (
    CreateSchemaOp,
    DropSchemaOp,
    compare_schemas,
)
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    schemas = Schemas().are("foo")


register_sqlalchemy_events(Base.metadata, schemas=True)

mysql = create_mysql_fixture(engine_kwargs={"echo": True})


def database_names(connection):
    rows = connection.execute(text("SHOW DATABASES")).fetchall()
    return {name.lower() for name, *_ in rows}


def test_create_all_creates_schema(mysql):
    Base.metadata.create_all(bind=mysql)

    with mysql.connect() as conn:
        assert "foo" in database_names(conn)


def test_compare_creates_missing(mysql):
    with mysql.connect() as conn:
        result = compare_schemas(conn, Schemas(ignore_unspecified=True).are("foo"))

    assert [(type(op), op.schema.name) for op in result] == [(CreateSchemaOp, "foo")]


def test_compare_drops_unspecified_but_not_system_or_connected(mysql):
    with mysql.begin() as conn:
        conn.execute(text("CREATE SCHEMA extra"))

    with mysql.connect() as conn:
        connected = conn.engine.url.database
        result = compare_schemas(conn, Schemas())

    assert all(isinstance(op, DropSchemaOp) for op in result)
    dropped = {op.schema.name for op in result}
    assert "extra" in dropped
    assert connected not in dropped
    assert not dropped & set(system_schemas)


def test_compare_ignore_unspecified(mysql):
    with mysql.begin() as conn:
        conn.execute(text("CREATE SCHEMA extra"))

    with mysql.connect() as conn:
        result = compare_schemas(conn, Schemas(ignore_unspecified=True))

    assert result == []
