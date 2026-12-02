import pytest
from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import Column, MetaData, Table, text, types

from sqlalchemy_declarative_extensions.row.compare import InsertRowOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


@pytest.mark.parametrize(
    "value", ['a\\b\\n """ it\'s', "100% sure", "a :x :ab: b", "%(x)s :x 100%"]
)
def test_render_special_characters(pg, value):
    metadata = MetaData()
    Table(
        "foo",
        metadata,
        Column("id", types.Integer(), primary_key=True),
        Column("value", types.Unicode()),
    )

    from sqlalchemy_declarative_extensions.alembic.row import render_row

    with pg.begin() as conn:
        metadata.create_all(bind=conn)

        op = InsertRowOp("foo", {"id": 1, "value": value})
        rendered = render_row(autogen_context(conn, metadata), op)
        run_rendered_migration(conn, rendered)

    with pg.connect() as conn:
        result = conn.execute(text("SELECT value FROM foo")).scalar()
    assert result == value
