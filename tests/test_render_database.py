from sqlalchemy_declarative_extensions.alembic.database import render_database
from sqlalchemy_declarative_extensions.database.base import Database
from sqlalchemy_declarative_extensions.database.compare import (
    CreateDatabaseOp,
    DropDatabaseOp,
)


def test_render_database_round_trip():
    # CREATE DATABASE cannot run inside the test transaction, so this only checks
    # that the rendered migration evaluates back to the SQL it was rendered from.
    database = Database("new\\tdb")
    for op in (CreateDatabaseOp(database), DropDatabaseOp(database)):
        executed = []

        class FakeOp:
            execute = executed.append

        for line in render_database(None, op):
            eval(line, {"op": FakeOp})

        assert executed == op.to_sql()
