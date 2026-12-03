from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import View
from sqlalchemy_declarative_extensions.view.compare import CreateViewOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_render_backslashes_and_quotes(pg):
    view = View(
        "slashes",
        """SELECT regexp_replace('a\\b', '\\\\', '/', 'g') || '\"\"\"' AS value""",
    )

    from sqlalchemy_declarative_extensions.alembic.view import render_view

    with pg.begin() as conn:
        op = CreateViewOp(view)
        rendered = render_view(autogen_context(conn), op)
        assert run_rendered_migration(conn, rendered) == op.to_sql(conn.dialect)

    with pg.connect() as conn:
        result = conn.execute(text("SELECT value FROM slashes")).scalar()
    assert result == 'a/b"""'
