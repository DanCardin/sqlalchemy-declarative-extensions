from sqlalchemy import text
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import TextClause


def clear_roles(engine):
    roles = engine.execute(
        text(
            "SELECT rolname from pg_roles "
            "WHERE rolname != 'user' "
            "AND rolname not like 'pg_%'"
            "ORDER BY rolname"
        )
    )

    connected_name = engine.pmr_credentials.username
    for role, *_ in roles:
        engine.execute(text(f'REASSIGN OWNED BY {role} TO "{connected_name}"'))
        engine.execute(text(f"DROP ROLE {role}"))


def render_sql(text: TextClause) -> str:
    statement = text.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    )
    return str(statement)


def successful_test_run(pytester, *, count=None, skipped_count=0):
    pytester.copy_example()
    result = pytester.runpytest_inprocess(
        "-vv",
        "--log-cli-level=WARNING",
        "--log-level=WARNING",
    )
    result.assert_outcomes(passed=count, skipped=skipped_count, failed=0)


def run_rendered_migration(connection, rendered):
    """Evaluate alembic-rendered `op.execute(...)` lines against `connection`.

    This mirrors what a generated migration file does, so it catches rendered
    commands which do not survive the trip through Python source.
    """
    import os

    import sqlalchemy as sa
    from sqlalchemy.sql.ddl import CreateSchema, DropSchema

    executed = []

    class FakeOp:
        @staticmethod
        def execute(sql):
            if isinstance(sql, sa.DDL):
                # DDL statements have `%` escaped for %-formatting.
                executed.append(sql.statement % {})
            else:
                executed.append(sql)
            connection.execute(text(sql) if isinstance(sql, str) else sql)

    if isinstance(rendered, str):
        rendered = [rendered]

    namespace = {
        "op": FakeOp,
        "os": os,
        "sa": sa,
        "CreateSchema": CreateSchema,
        "DropSchema": DropSchema,
    }
    for line in rendered:
        exec(compile(line, "<migration>", "exec"), dict(namespace))
    return executed


def autogen_context(connection, metadata=None):
    from alembic.autogenerate.api import AutogenContext
    from alembic.runtime.migration import MigrationContext

    migration_context = MigrationContext.configure(
        connection=connection, opts={"target_metadata": metadata}
    )
    return AutogenContext(migration_context, metadata=metadata)
