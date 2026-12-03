from pytest_mock_resources import create_postgres_fixture
from pytest_mock_resources.credentials import Credentials
from sqlalchemy import create_engine, text

from sqlalchemy_declarative_extensions import (
    Roles,
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.dialects.postgresql import Role
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()

# `text()` would read ":word" as a bind parameter, even inside the literal.
PASSWORD = "100% :ab: sure :x"


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    roles = Roles(ignore_roles=["user"]).are(
        Role("pw_colon", login=True, password=PASSWORD)
    )


register_sqlalchemy_events(Base.metadata, roles=True)

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def login(pg, username, password):
    credentials = Credentials(
        drivername=pg.url.drivername,
        host=pg.pmr_credentials.host,
        port=pg.pmr_credentials.port,
        database=pg.pmr_credentials.database,
        username=username,
        password=password,
    )
    engine = create_engine(credentials.as_sqlalchemy_url())
    try:
        with engine.connect() as conn:
            return conn.execute(text("SELECT current_user")).scalar()
    finally:
        engine.dispose()


def test_create_role_with_colon_in_password(pg):
    Base.metadata.create_all(bind=pg)

    assert login(pg, "pw_colon", PASSWORD) == "pw_colon"
