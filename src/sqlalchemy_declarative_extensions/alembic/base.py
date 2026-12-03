from __future__ import annotations

import re
from typing import Sequence

from sqlalchemy import text


def register_alembic_events(
    *,
    databases: bool = True,
    schemas: bool = True,
    views: bool = True,
    roles: bool = True,
    grants: bool = True,
    functions: bool = True,
    procedures: bool = True,
    triggers: bool = True,
    rows: bool = True,
):
    """Register handlers into alembic's event system for the supported object types.

    By default all object types are enabled, but each can be individually disabled.

    Note this is the opposite of the defaults when registering against SQLAlchemy's
    event system.
    """
    if databases:
        import sqlalchemy_declarative_extensions.alembic.database

    if schemas:
        import sqlalchemy_declarative_extensions.alembic.schema

    if views:
        import sqlalchemy_declarative_extensions.alembic.view

    if roles:
        import sqlalchemy_declarative_extensions.alembic.role

    if grants:
        import sqlalchemy_declarative_extensions.alembic.grant

    if functions:
        import sqlalchemy_declarative_extensions.alembic.function

    if procedures:
        import sqlalchemy_declarative_extensions.alembic.procedure

    if triggers:
        import sqlalchemy_declarative_extensions.alembic.trigger

    if rows:
        import sqlalchemy_declarative_extensions.alembic.row  # noqa


def _traverse_any_directive(self, context, revision, directive) -> None:
    pass


def register_comparator_dispatcher(fn, target: str):
    from alembic.autogenerate.compare import comparators

    dispatcher = comparators.dispatch_for(target)
    dispatcher(fn)


def register_renderer_dispatcher(*ops, fn):
    from alembic.autogenerate.render import renderers

    for op in ops:
        dispatcher = renderers.dispatch_for(op)
        dispatcher(fn)


def register_rewriter_dispatcher(*ops):
    from alembic.autogenerate.rewriter import Rewriter

    for op in ops:
        dispatcher = Rewriter._traverse.dispatch_for(op)
        dispatcher(_traverse_any_directive)


def register_operation_dispatcher(*, fn, **ops):
    from alembic.operations import Operations

    for operation_name, op in ops.items():
        operation_dispatcher = Operations.register_operation(operation_name)
        operation_dispatcher(op)

        implementation_dispatcher = Operations.implementation_for(op)
        implementation_dispatcher(fn)


def render_str(value: str, *, placeholders: Sequence[str] = ()) -> str:
    """Render `value` as a Python string literal, for use in a migration file.

    The literal is triple-quoted to keep multi-line SQL readable, and escaped such
    that it evaluates back to exactly `value`.

    Any `placeholders` found in `value` are kept verbatim as replacement fields of
    an f-string, and everything else is escaped accordingly.
    """
    escape_quotes = '"""' in value or value.endswith('"')

    def escape(part: str) -> str:
        part = part.replace("\\", "\\\\").replace("\r", "\\r")
        if escape_quotes:
            part = part.replace('"', '\\"')
        if placeholders:
            part = part.replace("{", "{{").replace("}", "}}")
        return part

    if not placeholders:
        return f'"""{escape(value)}"""'

    pattern = "|".join(re.escape(p) for p in placeholders)
    parts = re.split(f"({pattern})", value)
    rendered = "".join(
        part if index % 2 else escape(part) for index, part in enumerate(parts)
    )
    return f'f"""{rendered}"""'


def render_execute(sql: str, *, placeholders: Sequence[str] = ()) -> str:
    """Render an `op.execute(...)` call, for a migration file, which runs exactly `sql`.

    `op.execute` wraps a plain string in `text()`, which treats `:name` as a bind
    parameter (even inside string literals). SQL which `text()` would change, and SQL
    with `placeholders` (whose values are only known when the migration runs), is
    executed through `sa.DDL` instead, which needs `%` escaped.
    """
    literal = render_str(sql, placeholders=placeholders)
    if not placeholders and _survives_text(sql):
        return f"op.execute({literal})"
    return f'op.execute(sa.DDL({literal}.replace("%", "%%")))'


def _survives_text(sql: str) -> bool:
    compiled = text(sql).compile()
    return not compiled.params and str(compiled) == sql
