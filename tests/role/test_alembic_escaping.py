import pytest
from pytest_mock_resources import create_postgres_fixture
from pytest_mock_resources.credentials import Credentials
from sqlalchemy import create_engine, text

from sqlalchemy_declarative_extensions.dialects.postgresql import Role
from sqlalchemy_declarative_extensions.role import Env
from sqlalchemy_declarative_extensions.role.compare import CreateRoleOp
from tests.utilities import autogen_context, run_rendered_migration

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


def test_env_password_with_quote_in_migration(pg, monkeypatch):
    password = "it's a {secret}\\"
    monkeypatch.setenv("SQLADE_TEST_PASSWORD", password)
    role = Role("pw_env", login=True, password=Env("SQLADE_TEST_PASSWORD"))

    from sqlalchemy_declarative_extensions.alembic.role import render_role

    with pg.begin() as conn:
        rendered = render_role(autogen_context(conn), CreateRoleOp(role))
        run_rendered_migration(conn, rendered)

    assert login(pg, "pw_env", password) == "pw_env"


@pytest.mark.parametrize(
    "default",
    ["it's a default", 'a "double" quote', "C:\\tmp\\new", "{braces}", '"""'],
)
def test_env_password_default_in_migration(pg, monkeypatch, default):
    monkeypatch.delenv("SQLADE_TEST_UNSET_PASSWORD", raising=False)
    env = Env("SQLADE_TEST_UNSET_PASSWORD", default=default)
    role = Role("pw_default", login=True, password=env)

    from sqlalchemy_declarative_extensions.alembic.role import render_role

    with pg.begin() as conn:
        rendered = render_role(autogen_context(conn), CreateRoleOp(role))
        run_rendered_migration(conn, rendered)

    assert login(pg, "pw_default", default) == "pw_default"


@pytest.mark.parametrize("password", ["pass :word", "100% sure :ab"])
def test_password_with_colon_in_migration(pg, monkeypatch, password):
    from sqlalchemy_declarative_extensions.alembic.role import render_role

    monkeypatch.setenv("SQLADE_TEST_PASSWORD", password)
    roles = [
        Role("pw_literal", login=True, password=password),
        Role("pw_env", login=True, password=Env("SQLADE_TEST_PASSWORD")),
    ]

    with pg.begin() as conn:
        for role in roles:
            rendered = render_role(autogen_context(conn), CreateRoleOp(role))
            run_rendered_migration(conn, rendered)

    assert login(pg, "pw_literal", password) == "pw_literal"
    assert login(pg, "pw_env", password) == "pw_env"
