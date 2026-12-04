from __future__ import annotations

from dataclasses import dataclass, replace

import pytest
from sqlalchemy import Column, MetaData, Table, text, types
from sqlalchemy.dialects import mssql
from sqlalchemy.engine import Dialect

from sqlalchemy_declarative_extensions import register_sqlalchemy_events
from sqlalchemy_declarative_extensions.dialects.mssql.query import (
    strip_view_header,
    views_from_rows,
)
from sqlalchemy_declarative_extensions.sqlalchemy import select
from sqlalchemy_declarative_extensions.view import View
from sqlalchemy_declarative_extensions.view.base import Views, register_view
from sqlalchemy_declarative_extensions.view.compare import (
    DropViewOp,
    UpdateViewOp,
    compare_views,
)
from tests.mssql import create_mssql_fixture


@pytest.mark.parametrize(
    "definition",
    [
        "CREATE VIEW foo AS SELECT 1 AS a",
        "create view dbo.foo as\nSELECT 1 AS a",
        "CREATE VIEW [dbo].[foo] AS SELECT 1 AS a",
        "CREATE OR ALTER VIEW [my schema].[fo]]o] AS SELECT 1 AS a",
        'CREATE VIEW "dbo"."foo" AS SELECT 1 AS a',
        "CREATE VIEW dbo.foo (a) AS SELECT 1",
        "CREATE VIEW dbo.foo WITH SCHEMABINDING AS SELECT 1 AS a",
        "CREATE VIEW dbo.foo(a) WITH SCHEMABINDING, VIEW_METADATA\nAS\nSELECT 1 AS a",
        "  CREATE\tVIEW\n[dbo] . [foo]\nAS\n\nSELECT 1 AS a",
    ],
)
def test_strip_view_header(definition: str):
    result = strip_view_header(definition)
    assert result.startswith("SELECT 1")


def test_strip_view_header_keeps_later_as():
    result = strip_view_header("CREATE VIEW foo AS SELECT a AS b FROM t")
    assert result == "SELECT a AS b FROM t"


@dataclass
class Row:
    schema: str
    name: str
    definition: str | None


@dataclass
class Engine:
    dialect: Dialect


@dataclass
class Conn:
    engine: Engine


def test_views_from_rows():
    rows = [
        Row("dbo", "a", "CREATE VIEW [dbo].[a] AS SELECT 1 AS x"),
        Row("foo", "b", "CREATE VIEW [foo].[b] AS SELECT 2 AS x"),
        Row("dbo", "c", None),
    ]

    views = views_from_rows(rows, "dbo")
    assert views == [
        View("a", "SELECT 1 AS x", schema=None),
        View("b", "SELECT 2 AS x", schema="foo"),
    ]

    assert views_from_rows(rows, "dbo", ignore=["foo.*"]) == views[:1]


def test_render_definition_normalizes_with_tsql():
    pytest.importorskip("sqlglot")

    conn = Conn(Engine(mssql.dialect()))

    declared = View("a", "select [x] from [dbo].[t]")
    existing = View("a", "SELECT x FROM dbo.t")
    assert declared.render_definition(conn) == existing.render_definition(conn)  # type: ignore


mssql_engine = create_mssql_fixture()


def test_create_and_compare_view_mssql(mssql_engine):
    metadata = MetaData()
    foo = Table(
        "foo",
        metadata,
        Column("id", types.Integer(), primary_key=True, autoincrement=False),
    )
    register_view(
        metadata,
        View("bar", select(foo.c.id).where(foo.c.id > 10)),
    )
    register_sqlalchemy_events(metadata, views=True)

    metadata.create_all(mssql_engine)

    with mssql_engine.begin() as conn:
        conn.execute(text("INSERT INTO foo (id) VALUES (1), (12), (13)"))
        assert [r.id for r in conn.execute(text("SELECT id FROM bar"))] == [12, 13]

        views = Views.extract(metadata)
        assert compare_views(conn, views) == []

        # A changed definition is detected, and an update drops then recreates the view.
        changed = Views().are(View("bar", select(foo.c.id).where(foo.c.id > 12)))
        (op,) = compare_views(conn, changed)
        assert isinstance(op, UpdateViewOp)
        for statement in op.to_sql(conn.dialect):
            conn.execute(text(statement))

        assert [r.id for r in conn.execute(text("SELECT id FROM bar"))] == [13]
        assert compare_views(conn, changed) == []

        assert [type(op) for op in compare_views(conn, Views())] == [DropViewOp]


def _names(ops):
    return sorted(op.view.name for op in ops)


def test_ignore_views_mssql(mssql_engine):
    metadata = MetaData()
    foo = Table(
        "foo",
        metadata,
        Column("id", types.Integer(), primary_key=True, autoincrement=False),
    )
    declared = View("declared", select(foo.c.id))
    register_view(metadata, declared)
    register_sqlalchemy_events(metadata, views=True)
    metadata.create_all(mssql_engine)

    with mssql_engine.begin() as conn:
        conn.execute(text("CREATE VIEW ignored_one AS SELECT id FROM foo"))
        conn.execute(text("CREATE VIEW other AS SELECT id FROM foo"))

        views = Views().are(declared)
        assert _names(compare_views(conn, views)) == ["ignored_one", "other"]

        # Globs hide existing views from comparison, so they're never dropped.
        views = replace(views, ignore=["ignored_*"])
        assert _names(compare_views(conn, views)) == ["other"]

        # `include` restricts management to matching views, so anything else is left alone.
        views = replace(views, ignore=[], include=["ignored_*"])
        assert _names(compare_views(conn, views)) == ["ignored_one"]

        views = replace(views, ignore=[], include=None, ignore_unspecified=True)
        assert compare_views(conn, views) == []
