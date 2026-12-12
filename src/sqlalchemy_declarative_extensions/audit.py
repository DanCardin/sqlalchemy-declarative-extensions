from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
from typing import Callable, TypeVar, cast

from sqlalchemy import Column, MetaData, Table, text, types
from sqlalchemy.orm import Session

from sqlalchemy_declarative_extensions import (
    Function,
    register_function,
    register_trigger,
)
from sqlalchemy_declarative_extensions.dialects import mysql, postgresql, sqlite
from sqlalchemy_declarative_extensions.sql import (
    qualify_name,
    quote_identifier,
    quote_name,
)
from sqlalchemy_declarative_extensions.sqlalchemy import get_dialect_name
from sqlalchemy_declarative_extensions.trigger.base import Trigger as BaseTrigger

default_primary_key = Column(
    "audit_pk", types.Integer(), primary_key=True, autoincrement=True
)


T = TypeVar("T")
AUDIT_PK = "audit_pk"
AUDIT_OPERATION = "audit_operation"
AUDIT_TIMESTAMP = "audit_timestamp"
AUDIT_CURRENT_USER = "audit_current_user"


def audit(
    *,
    primary_key: Column = default_primary_key,
    schema: str | None = None,
    ignore_columns: set = set(),
    context_columns: list[Column] | None = None,
    insert: bool = True,
    update: bool = True,
    delete: bool = True,
) -> Callable[[T], T]:
    def decorator(model: T) -> T:
        return audit_model(
            model,
            primary_key=primary_key,
            schema=schema,
            ignore_columns=ignore_columns,
            context_columns=context_columns,
            insert=insert,
            update=update,
            delete=delete,
        )

    return decorator


def audit_model(
    model: T,
    primary_key: Column = default_primary_key,
    schema: str | None = None,
    ignore_columns: set = set(),
    context_columns: list[Column] | None = None,
    insert: bool = True,
    update: bool = True,
    delete: bool = True,
) -> T:
    table = getattr(model, "__table__", None)
    if table is None:  # pragma: no cover
        raise ValueError(f"{model} is not a valid model, lacks __table__ attribute.")

    table = audit_table(
        table,
        primary_key=primary_key,
        schema=schema,
        ignore_columns=ignore_columns,
        context_columns=context_columns,
        insert=insert,
        update=update,
        delete=delete,
    )
    model.__audit_table__ = table  # type: ignore
    return model


def audit_table(
    table: Table,
    primary_key: Column = default_primary_key,
    schema: str | None = None,
    ignore_columns: set = set(),
    context_columns: list[Column] | None = None,
    insert: bool = True,
    update: bool = True,
    delete: bool = True,
):
    metadata = getattr(table, "metadata", None)
    assert metadata

    audit_table = create_audit_table(
        metadata,
        table,
        primary_key=primary_key,
        schema=schema,
        ignore_columns=ignore_columns,
        context_columns=context_columns,
    )
    operations = _enabled_operations(insert, update, delete)
    functions = _build_audit_functions(metadata, table, audit_table, operations)
    for trigger in _build_audit_triggers(
        metadata, table, audit_table, operations, functions
    ):
        register_trigger(metadata, trigger)
    return audit_table


def create_audit_table(
    metadata: MetaData,
    table: Table,
    primary_key: Column = default_primary_key,
    schema: str | None = None,
    ignore_columns: set = set(),
    context_columns: list[Column] | None = None,
) -> Table:
    naming_convention = cast(
        str, metadata.naming_convention.get("audit_function", "%(table_name)s_audit")
    )
    table_name = naming_convention % {
        "table_fullname": table.fullname,
        "schema": schema or table.schema,
        "table_name": table.name,
    }

    primary_key_column = Column(
        "audit_pk", primary_key.type, nullable=primary_key.nullable, primary_key=True
    )

    concrete_context_columns = []
    for column in context_columns or []:
        concrete_context_columns.append(
            Column(
                f"audit_{column.name}",
                column.type,
                nullable=column.nullable,
                info={"context_column": True},
            )
        )

    table_columns = [
        Column(col.name, col.type, nullable=True)
        for col in table.columns.values()
        if col.name not in ignore_columns
    ]

    return Table(
        table_name,
        metadata,
        primary_key_column,
        Column(AUDIT_OPERATION, types.Unicode(1), nullable=False),
        Column(AUDIT_TIMESTAMP, types.DateTime(timezone=True), nullable=False),
        Column(AUDIT_CURRENT_USER, types.Unicode(64), nullable=False),
        *concrete_context_columns,
        *table_columns,
        schema=schema or table.schema,
    )


@dataclass
class AuditFunction(Function):
    """Stub for the function backing an audit trigger.

    Audit tables are declared before any connection (and so, dialect) is known, so
    this stub only carries the name, and is resolved into a concrete function (or
    nothing) once the dialect is.
    """

    resolver: Callable[[str], Function | None] = field(
        kw_only=True, compare=False, repr=False
    )

    def resolve(self, dialect_name: str) -> Function | None:
        return self.resolver(dialect_name)


@dataclass
class AuditTrigger(BaseTrigger):
    """Stub for an audit trigger, resolved into a concrete trigger by dialect."""

    resolver: Callable[[str], BaseTrigger | None] = field(
        kw_only=True, compare=False, repr=False
    )

    def resolve(self, dialect_name: str) -> BaseTrigger | None:
        return self.resolver(dialect_name)

    def to_sql_create(self):
        raise NotImplementedError(
            f"Audit trigger '{self.name}' must be resolved for a dialect first."
        )


def _audit_elements(
    audit_table: Table,
    quote: Callable[[str], str],
    context_value: Callable[[Column], str],
) -> tuple[list[str], list[str], list[str]]:
    audit_columns = []
    old_elements = []
    new_elements = []
    for column in audit_table.columns:
        if column.name == AUDIT_PK:
            continue

        audit_columns.append(quote(column.name))

        if column.name in {
            AUDIT_PK,
            AUDIT_OPERATION,
            AUDIT_TIMESTAMP,
            AUDIT_CURRENT_USER,
        }:
            continue

        if column.info.get("context_column"):
            value = context_value(column)
            old_elements.append(value)
            new_elements.append(value)
        else:
            old_elements.append(f"OLD.{quote(column.name)}")
            new_elements.append(f"NEW.{quote(column.name)}")

    return audit_columns, old_elements, new_elements


def _operation_elements(op: str, old_elements: list[str], new_elements: list[str]):
    return ", ".join(old_elements if op == "DELETE" else new_elements)


def _postgresql_function(
    name: str, op: str, audit_table: Table, schema: str | None
) -> Function:
    audit_columns, old_elements, new_elements = _audit_elements(
        audit_table, quote_identifier, postgresql.context_value
    )
    audit_columns_str = ", ".join(audit_columns)
    elements = _operation_elements(op, old_elements, new_elements)

    return Function(
        name,
        f"""
            BEGIN
            INSERT INTO {quote_name(audit_table.fullname)} ({audit_columns_str})
            SELECT '{op[0]}', now(), current_user, {elements};
            RETURN NULL;
            END
            """,
        returns="TRIGGER",
        language="plpgsql",
        schema=schema,
    )


def _resolve_function(
    dialect_name: str, name: str, op: str, audit_table: Table, schema: str | None
) -> Function | None:
    if dialect_name == "postgresql":
        return _postgresql_function(name, op, audit_table, schema)

    if dialect_name in {"mysql", "sqlite"}:
        # These triggers carry their body inline, so there is no backing function.
        return None

    raise NotImplementedError(f"Audit tables are not supported for '{dialect_name}'.")


def _unsupported_sqlite_context_value(column: Column) -> str:
    raise NotImplementedError(
        f"Audit context columns ('{column.name}') are not supported for 'sqlite',"
        " which has no session variables."
    )


def _sqlite_trigger(
    name: str, op: str, table: Table, audit_table: Table
) -> BaseTrigger:
    if audit_table.schema:
        raise NotImplementedError(
            "Audit tables in a schema are not supported for 'sqlite'."
        )

    audit_columns, old_elements, new_elements = _audit_elements(
        audit_table, quote_identifier, _unsupported_sqlite_context_value
    )
    audit_columns_str = ", ".join(audit_columns)
    elements = _operation_elements(op.upper(), old_elements, new_elements)
    # SQLite has no notion of a database user.
    body = (
        f"INSERT INTO {quote_name(audit_table.fullname)} ({audit_columns_str})"  # noqa: S608
        f" VALUES ('{op[0].upper()}', CURRENT_TIMESTAMP, 'sqlite', {elements})"
    )
    return sqlite.Trigger.after(op, on=table.fullname, execute=body, name=name)


def _resolve_trigger(
    dialect_name: str,
    name: str,
    op: str,
    table: Table,
    audit_table: Table,
    function_qualified_name: str,
) -> BaseTrigger:
    if dialect_name == "postgresql":
        return postgresql.Trigger.after(
            op,
            on=table.fullname,
            execute=function_qualified_name,
            name=name,
        ).for_each_row()

    if dialect_name == "mysql":
        audit_columns, old_elements, new_elements = _audit_elements(
            audit_table, mysql.quote, mysql.context_value
        )
        audit_columns_str = ", ".join(audit_columns)
        elements = _operation_elements(op.upper(), old_elements, new_elements)
        audit_table_name = ".".join(
            mysql.quote(part) for part in audit_table.fullname.split(".")
        )
        body = (
            f"INSERT INTO {audit_table_name} ({audit_columns_str})"  # noqa: S608
            f" VALUES ('{op[0].upper()}', NOW(), CURRENT_USER(), {elements})"
        )
        return mysql.Trigger.after(op, on=table.fullname, execute=body, name=name)

    if dialect_name == "sqlite":
        return _sqlite_trigger(name, op, table, audit_table)

    raise NotImplementedError(f"Audit tables are not supported for '{dialect_name}'.")


def _audit_function_name(metadata: MetaData, table: Table) -> str:
    naming_convention = cast(
        str,
        metadata.naming_convention.get(
            "audit_function", "%(schema)s_%(table_name)s_audit"
        ),
    )
    return naming_convention % {
        "schema": table.schema or "public",
        "table_name": table.name,
    }


def _audit_trigger_name(metadata: MetaData, table: Table) -> str:
    naming_convention = cast(
        str,
        metadata.naming_convention.get(
            "audit_trigger", "%(schema)s_%(table_name)s_audit"
        ),
    )
    return naming_convention % {
        "schema": table.schema or "public",
        "table_name": table.name,
    }


def _enabled_operations(insert: bool, update: bool, delete: bool) -> list[str]:
    return [
        op
        for enabled, op in [(insert, "insert"), (update, "update"), (delete, "delete")]
        if enabled
    ]


def _build_audit_functions(
    metadata: MetaData,
    table: Table,
    audit_table: Table,
    operations: list[str],
) -> dict[str, AuditFunction]:
    function_name = _audit_function_name(metadata, table)

    functions = {}
    for op in operations:
        name = "_".join([function_name, op])
        functions[op] = AuditFunction(
            name,
            "",
            schema=audit_table.schema,
            resolver=partial(
                _resolve_function,
                name=name,
                op=op.upper(),
                audit_table=audit_table,
                schema=audit_table.schema,
            ),
        )
    return functions


def _build_audit_triggers(
    metadata: MetaData,
    table: Table,
    audit_table: Table,
    operations: list[str],
    functions: dict[str, AuditFunction] | None = None,
) -> list[AuditTrigger]:
    trigger_name = _audit_trigger_name(metadata, table)
    function_name = _audit_function_name(metadata, table)

    triggers = []
    for op in operations:
        # Functions are created in the audit table's schema.
        function_qualified_name = qualify_name(
            audit_table.schema, "_".join([function_name, op])
        )
        name = "_".join([trigger_name, op])
        triggers.append(
            AuditTrigger(
                name,
                table.fullname,
                functions[op] if functions else function_qualified_name,
                resolver=partial(
                    _resolve_trigger,
                    name=name,
                    op=op,
                    table=table,
                    audit_table=audit_table,
                    function_qualified_name=function_qualified_name,
                ),
            )
        )
    return triggers


def create_audit_functions(
    metadata: MetaData,
    table: Table,
    audit_table: Table,
    insert: bool = True,
    update: bool = True,
    delete: bool = True,
) -> list[Function]:
    operations = _enabled_operations(insert, update, delete)
    functions: list[Function] = list(
        _build_audit_functions(metadata, table, audit_table, operations).values()
    )
    for function in functions:
        register_function(metadata, function)
    return functions


def create_audit_triggers(
    metadata: MetaData,
    table: Table,
    audit_table: Table,
    insert: bool = True,
    update: bool = True,
    delete: bool = True,
) -> list[BaseTrigger]:
    operations = _enabled_operations(insert, update, delete)
    triggers: list[BaseTrigger] = [
        *_build_audit_triggers(metadata, table, audit_table, operations)
    ]
    for trigger in triggers:
        register_trigger(metadata, trigger)
    return triggers


def set_context_values(connectable, **values):
    """Set transaction-local context values, to be included on audit-tables.

    On MySQL, the values are session variables, which (unlike postgres) outlive the
    transaction. As such, `None` explicitly resets the variable, rather than being skipped.
    """
    bind = connectable.get_bind() if isinstance(connectable, Session) else connectable
    dialect_name = get_dialect_name(bind)
    if dialect_name == "sqlite":
        raise NotImplementedError(
            "Audit context values are not supported for 'sqlite',"
            " which has no session variables."
        )

    for name, value in values.items():
        if dialect_name == "mysql":
            if not name.isidentifier():
                raise ValueError(f"Invalid context value name: '{name}'.")

            statement = text(f"SET @audit_{name} = :value").bindparams(
                value=None if value is None else str(value)
            )
            connectable.execute(statement)
            continue

        if value is None:
            continue

        # Equivalent to `SET LOCAL`, but accepts bind parameters.
        statement = text("SELECT set_config(:name, :value, true)").bindparams(
            name=f"audit.{name}", value=str(value)
        )
        connectable.execute(statement)


__all__ = [
    "audit",
    "audit_model",
    "audit_table",
    "create_audit_functions",
    "create_audit_table",
    "create_audit_triggers",
    "set_context_values",
]
