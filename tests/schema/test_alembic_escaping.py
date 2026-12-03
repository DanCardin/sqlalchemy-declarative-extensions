from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions import Schema
from sqlalchemy_declarative_extensions.schema.compare import CreateSchemaOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_render_schema_name_with_quotes(pg):
    from sqlalchemy_declarative_extensions.alembic.schema import render_schema

    with pg.begin() as conn:
        op = CreateSchemaOp(Schema('we"ird\\name'))
        rendered = render_schema(autogen_context(conn), op)
        run_rendered_migration(conn, rendered)

    with pg.connect() as conn:
        result = conn.execute(
            text("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'we%'")
        ).fetchall()
    assert result == [('we"ird\\name',)]
