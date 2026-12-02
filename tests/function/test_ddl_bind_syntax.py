from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions import (
    Functions,
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.dialects.postgresql import Function
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()

# `text()` would read ":word" as a bind parameter, even inside the literal.
RESULT = "100% :ab: sure :x"


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    functions = Functions().are(
        Function("colons", f"SELECT '{RESULT}'", returns="text", language="sql")
    )


register_sqlalchemy_events(Base.metadata, functions=True)

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_create_function_with_colon_in_body(pg):
    Base.metadata.create_all(bind=pg)

    with pg.connect() as conn:
        assert conn.execute(text("SELECT colons()")).scalar() == RESULT
