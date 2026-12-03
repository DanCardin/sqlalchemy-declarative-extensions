from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import Procedure
from sqlalchemy_declarative_extensions.procedure.compare import CreateProcedureOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_render_backslashes_and_quotes(pg):
    procedure = Procedure(
        "insert_slashes",
        """INSERT INTO foo (value) VALUES (E'a\\\\b' || '\"\"\"');""",
    )

    from sqlalchemy_declarative_extensions.alembic.procedure import (
        render_precedure,
    )

    with pg.begin() as conn:
        conn.execute(text("CREATE TABLE foo (value text)"))

        op = CreateProcedureOp(procedure)
        rendered = render_precedure(autogen_context(conn), op)
        assert run_rendered_migration(conn, rendered) == op.to_sql()

    with pg.begin() as conn:
        conn.execute(text("CALL insert_slashes()"))

    with pg.connect() as conn:
        result = conn.execute(text("SELECT value FROM foo")).scalar()
    assert result == 'a\\b"""'
