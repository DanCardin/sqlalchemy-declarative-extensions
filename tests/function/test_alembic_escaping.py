import pytest
from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import Function
from sqlalchemy_declarative_extensions.function.compare import CreateFunctionOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


@pytest.mark.parametrize(
    "definition, expected",
    [
        ("SELECT regexp_replace(value, '\\\\', '/', 'g');", "a/b"),
        ('SELECT value || \'"""\';', 'a\\b"""'),
        ("SELECT value || ' :x :ab: 100%';", "a\\b :x :ab: 100%"),
    ],
)
def test_render_backslashes_and_quotes(pg, definition, expected):
    function = Function(
        "convert",
        definition,
        parameters=["value text"],
        returns="text",
        language="sql",
    ).normalize()

    from sqlalchemy_declarative_extensions.alembic.function import (
        render_create_function,
    )

    with pg.begin() as conn:
        op = CreateFunctionOp(function)
        rendered = render_create_function(autogen_context(conn), op)
        assert run_rendered_migration(conn, rendered) == op.to_sql()

    with pg.connect() as conn:
        result = conn.execute(text("SELECT convert('a\\b')")).scalar()
    assert result == expected
