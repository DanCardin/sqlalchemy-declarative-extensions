from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import Trigger
from sqlalchemy_declarative_extensions.trigger.compare import CreateTriggerOp
from tests.utilities import autogen_context, run_rendered_migration

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_arguments_with_backslash_in_migration(pg):
    trigger = (
        Trigger.after("insert", on="foo", execute="record_arguments")
        .named("on_insert")
        .for_each_row()
        .with_arguments("back\\slash", "new\\nline", 'tri"""ple')
    )

    from sqlalchemy_declarative_extensions.alembic.trigger import render_trigger

    with pg.begin() as conn:
        conn.execute(text("CREATE TABLE foo (id integer)"))
        conn.execute(text("CREATE TABLE arguments (args text)"))
        conn.execute(
            text(
                """
                CREATE FUNCTION record_arguments() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                INSERT INTO arguments (args) VALUES (array_to_string(TG_ARGV, '|'));
                RETURN NEW;
                END
                $$
                """
            )
        )

        rendered = render_trigger(autogen_context(conn), CreateTriggerOp(trigger))
        run_rendered_migration(conn, rendered)

    with pg.begin() as conn:
        conn.execute(text("INSERT INTO foo (id) VALUES (1)"))

    with pg.connect() as conn:
        args = conn.execute(text("SELECT args FROM arguments")).scalar()
    assert args == 'back\\slash|new\\nline|tri"""ple'
