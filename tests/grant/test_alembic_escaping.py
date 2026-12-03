from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import Grant
from sqlalchemy_declarative_extensions.grant.compare import (
    GrantPrivilegesOp,
    RevokePrivilegesOp,
)
from tests.utilities import run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def has_privilege(conn):
    return conn.execute(
        text(
            "SELECT has_table_privilege("
            "'gr\\antee', '\"sch\\ema\".\"ta\\ble\"', 'SELECT')"
        )
    ).scalar()


def test_render_grant_names_with_backslashes(pg):
    from sqlalchemy_declarative_extensions.alembic.grant import render_grant

    with pg.begin() as conn:
        conn.execute(text('CREATE ROLE "gr\\antee"'))
        conn.execute(text('CREATE SCHEMA "sch\\ema"'))
        conn.execute(text('CREATE TABLE "sch\\ema"."ta\\ble" (id integer)'))

    grant = Grant.new("select", to="gr\\antee").on_tables("sch\\ema.ta\\ble")

    with pg.begin() as conn:
        run_rendered_migration(conn, render_grant(None, GrantPrivilegesOp(grant)))
        assert has_privilege(conn) is True

    with pg.begin() as conn:
        run_rendered_migration(conn, render_grant(None, RevokePrivilegesOp(grant)))
        assert has_privilege(conn) is False
