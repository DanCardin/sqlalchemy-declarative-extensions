from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.engine import Connection

from sqlalchemy_declarative_extensions.role.compare import UseRoleOp
from sqlalchemy_declarative_extensions.schema import Schemas
from sqlalchemy_declarative_extensions.schema.compare import compare_schemas
from sqlalchemy_declarative_extensions.sql import match_name, raw_sql


def schema_ddl(schemas: Schemas, schema_filter: list[str] | None = None):
    def receive_after_create(metadata: MetaData, connection: Connection, **_):
        result = compare_schemas(connection, schemas)
        for op in result:
            if not isinstance(op, UseRoleOp) and not match_name(
                op.schema.name, schema_filter
            ):
                continue

            for statement in op.to_sql():
                if isinstance(statement, str):
                    connection.execute(raw_sql(statement))
                else:
                    connection.execute(statement)

    return receive_after_create
