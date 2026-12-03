from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import (
    MaterializedOptions,
    View,
    ViewIndex,
)

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_index_name_with_quote(pg):
    view = View(
        "foo",
        "SELECT 1 AS value",
        materialized=MaterializedOptions(),
        constraints=[ViewIndex(["value"], name='ix_we"ird')],
    )

    with pg.begin() as conn:
        for command in view.to_sql_create():
            conn.execute(text(command))

    with pg.connect() as conn:
        index = conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'foo'")
        ).scalar()
    assert index == 'ix_we"ird'
