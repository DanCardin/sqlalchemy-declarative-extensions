import pytest
from pytest_mock_resources import create_postgres_fixture
from pytest_mock_resources.credentials import Credentials
from sqlalchemy import create_engine, text

from sqlalchemy_declarative_extensions.dialects.postgresql import Role
from sqlalchemy_declarative_extensions.role.generic import Env

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def execute(conn, commands):
    for command in commands:
        conn.execute(text(command))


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


def test_password_with_quote(pg):
    password = 'it\'s a "secret"'
    role = Role("pw_quote", login=True, password=password)

    with pg.begin() as conn:
        execute(conn, role.to_sql_create())

    assert login(pg, "pw_quote", password) == "pw_quote"

    # Make sure the login above actually checked the password.
    # Matched by message: after an in-process (pytester) example has run, the
    # exception class can differ from the one imported by this module.
    with pytest.raises(Exception, match="password authentication failed"):
        login(pg, "pw_quote", "wrong")


def test_env_password_with_quote(pg, monkeypatch):
    password = "it's from the env"
    monkeypatch.setenv("PW_QUOTE_PASSWORD", password)
    role = Role("pw_env_quote", login=True, password=Env("PW_QUOTE_PASSWORD"))

    with pg.begin() as conn:
        execute(conn, role.to_sql_create(raw=True))

    assert login(pg, "pw_env_quote", password) == "pw_env_quote"


def test_render_password_for_migration():
    # Migrations render with raw=False: a literal password is escaped, an Env
    # password is left as a placeholder that's filled in when the migration runs.
    literal = Role("pw", login=True, password="it's").to_sql_create(raw=False)
    assert "PASSWORD 'it''s'" in literal[0]

    password = Env("PW")
    env = Role("pw", login=True, password=password).to_sql_create(raw=False)
    assert f"PASSWORD '{password.resolve(raw=False)}'" in env[0]


def test_use_role_with_quote(pg):
    role = Role("o'brien")

    with pg.begin() as conn:
        execute(conn, role.to_sql_create())

    with pg.connect() as conn:
        execute(conn, role.to_sql_use(undo=False))
        assert conn.execute(text("SELECT current_user")).scalar() == "o'brien"

        execute(conn, role.to_sql_use(undo=True))
        current_user = conn.execute(text("SELECT current_user")).scalar()
        assert current_user == pg.pmr_credentials.username
