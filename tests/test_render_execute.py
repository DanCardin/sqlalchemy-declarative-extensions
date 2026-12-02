import pytest

from sqlalchemy_declarative_extensions.alembic.base import render_execute


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1;",
        "SELECT '12:30'::time, '100%';",
        "CREATE FUNCTION f() RETURNS int AS $$ BEGIN x := 1; RETURN x; END $$;",
    ],
)
def test_plain_sql_renders_as_before(sql):
    assert render_execute(sql) == f'op.execute("""{sql}""")'


@pytest.mark.parametrize(
    "sql",
    ["SELECT ' :x ';", "SELECT ' :ab 100%';", "SELECT '\\:x';"],
)
def test_sql_with_bind_syntax_runs_as_ddl(sql):
    rendered = render_execute(sql)
    assert rendered.startswith("op.execute(sa.DDL(")

    executed = []

    class FakeOp:
        execute = executed.append

    import sqlalchemy as sa

    eval(rendered, {"op": FakeOp, "sa": sa})
    assert executed[0].statement % {} == sql
