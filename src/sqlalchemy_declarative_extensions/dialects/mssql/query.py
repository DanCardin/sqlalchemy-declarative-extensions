from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from sqlalchemy_declarative_extensions.sql import filter_ignored
from sqlalchemy_declarative_extensions.view.base import View

views_query = text(
    """
        SELECT s.name AS [schema], v.name AS name, m.definition AS definition
        FROM sys.views AS v
        JOIN sys.schemas AS s ON s.schema_id = v.schema_id
        JOIN sys.sql_modules AS m ON m.object_id = v.object_id
        WHERE v.is_ms_shipped = 0
    """
)

_identifier = r'(?:\[(?:[^\]]|\]\])+\]|"(?:[^"]|"")+"|[^\s.\[\]"(]+)'
_view_header = re.compile(
    rf"""
    \A\s*CREATE\s+(?:OR\s+ALTER\s+)?VIEW\s+
    {_identifier}(?:\s*\.\s*{_identifier})*   # (schema-)qualified name
    \s*(?:\([^)]*\))?                         # column list
    \s*(?:WITH\s+\w+(?:\s*,\s*\w+)*)?         # options, e.g. SCHEMABINDING
    \s*\bAS\b\s*
    """,
    re.IGNORECASE | re.VERBOSE,
)


def strip_view_header(definition: str) -> str:
    """Strip the `CREATE VIEW <name> AS` header SQL Server stores in `sys.sql_modules`.

    Unlike other databases, SQL Server retains the original statement verbatim.
    """
    return _view_header.sub("", definition, count=1)


def views_from_rows(
    rows: Iterable[Any],
    default_schema: str | None,
    ignore: Iterable[str] = (),
    include: Iterable[str] | None = None,
) -> list[View]:
    views = [
        View(
            row.name,
            strip_view_header(row.definition),
            schema=row.schema if row.schema != default_schema else None,
        )
        for row in rows
        # NULL for encrypted views, which we cannot compare.
        if row.definition is not None
    ]
    return filter_ignored(views, ignore, include=include)


def get_views_mssql(
    connection: Connection,
    ignore: Iterable[str] = (),
    include: Iterable[str] | None = None,
):
    rows = connection.execute(views_query).fetchall()
    return views_from_rows(
        rows, connection.dialect.default_schema_name, ignore, include
    )
