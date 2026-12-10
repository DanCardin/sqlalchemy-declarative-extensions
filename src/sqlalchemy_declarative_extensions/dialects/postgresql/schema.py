from __future__ import annotations

from typing import TYPE_CHECKING, Collection

from sqlalchemy import (
    Column,
    String,
    Text,
    and_,
    bindparam,
    cast,
    column,
    exists,
    func,
    literal,
    table,
    text,
    union,
)
from sqlalchemy.dialects.postgresql import ARRAY, CHAR, REGCLASS, aggregate_order_by
from sqlalchemy.sql.functions import coalesce

from sqlalchemy_declarative_extensions.sqlalchemy import select

if TYPE_CHECKING:
    from sqlalchemy.sql.elements import BindParameter


char = CHAR(1)


def context_value(column: Column) -> str:
    setting_name = column.name.replace("_", ".", 1)
    missing_ok = str(column.nullable).lower()
    type_name = column.type.compile()
    return f"current_setting('{setting_name}', {missing_ok})::{type_name}"


def char_literals(*literals: str) -> Collection[BindParameter]:
    """Create a collection of CHAR literals."""
    return [literal(lit, char) for lit in literals]


tables = table(
    "tables",
    column("table_schema"),
    column("table_name"),
    schema="information_schema",
)

pg_class = table(
    "pg_class",
    column("oid"),
    column("relname"),
    column("relnamespace"),
    column("relacl"),
    column("relkind", char),
    column("relowner"),
)

pg_database = table(
    "pg_database",
    column("oid"),
    column("datname"),
)

pg_depend = table(
    "pg_depend",
    column("objid"),
    column("classid"),
    column("deptype"),
)

pg_extension = table(
    "pg_extension",
    column("oid"),
    column("extname"),
    column("extversion"),
    column("extconfig"),
)

pg_namespace = table(
    "pg_namespace",
    column("oid"),
    column("nspname"),
    column("nspowner"),
    column("nspacl"),
)

pg_roles = table(
    "pg_roles",
    column("oid"),
    column("rolname"),
)

pg_default_acl = table(
    "pg_default_acl",
    column("defaclrole"),
    column("defaclnamespace"),
    column("defaclobjtype"),
    column("defaclacl"),
)

pg_views = table(
    "pg_views",
    column("schemaname"),
    column("viewname"),
    column("definition"),
)

pg_matviews = table(
    "pg_matviews",
    column("schemaname"),
    column("matviewname"),
    column("definition"),
)

pg_proc = table(
    "pg_proc",
    column("oid"),
    column("proname"),
    column("prosrc"),
    column("pronamespace"),
    column("prolang"),
    column("prorettype"),
    column("prosecdef"),
    column("proparallel"),
    column("proisstrict"),
    column("proleakproof"),
    column("prokind"),
    column("provolatile"),
    column("pronargs"),
    column("proargnames"),
    column("proargmodes"),
    column("proargtypes"),
    column("proallargtypes"),
    column("proargdefaults"),
    column("proconfig"),
)

pg_language = table(
    "pg_language",
    column("oid"),
    column("lanname"),
)

pg_trigger = table(
    "pg_trigger",
    column("oid"),
    column("tgname"),
    column("tgtype"),
    column("tgrelid"),
    column("tgfoid"),
    column("tgargs"),
    column("tgqual"),
    column("tgisinternal"),
    column("tgoldtable"),
    column("tgnewtable"),
)

pg_type = table(
    "pg_type",
    column("oid"),
    column("typname"),
)


roles_query = text(
    """
    SELECT
      r.rolname,
      r.rolsuper,
      r.rolinherit,
      r.rolcreaterole,
      r.rolcreatedb,
      r.rolcanlogin,
      r.rolconnlimit,
      CASE
        WHEN r.rolvaliduntil = 'infinity' THEN NULL
        ELSE r.rolvaliduntil
      END,
      ARRAY(SELECT b.rolname
            FROM pg_catalog.pg_auth_members m
            JOIN pg_catalog.pg_roles b ON (m.roleid = b.oid)
            WHERE m.member = r.oid) as memberof,
      r.rolreplication,
      r.rolbypassrls
    FROM pg_catalog.pg_roles r
    WHERE r.rolname !~ '^pg_'
    ORDER BY 1;
    """
)


def _schema_not_pg(column=pg_namespace.c.nspname):
    return and_(
        column != "information_schema",
        column.notlike("pg_%"),
    )


def _schema_not_from_extension(namespace_oid_column=pg_namespace.c.oid):
    return _not_from_extension(namespace_oid_column, "pg_namespace")


def _not_from_extension(obj_id_col, class_name):
    return ~exists().where(pg_depend.c.objid == obj_id_col).where(
        pg_depend.c.classid == literal(class_name).cast(REGCLASS)
    ).where(pg_depend.c.deptype == literal("e"))


_schema_not_public = pg_namespace.c.nspname != "public"
_table_not_pg = pg_class.c.relname.notlike("pg_%")

schemas_query = (
    select(pg_namespace.c.nspname)
    .where(_schema_not_pg())
    .where(_schema_not_public)
    .where(_schema_not_from_extension())
)


databases_query = (
    select(pg_database.c.datname)
    .where(pg_database.c.datname.notin_(["template0", "template1"]))
    .where(_schema_not_public)
)

extensions_query = select(
    pg_extension.c.extname.label("name"), pg_extension.c.extversion.label("version")
)

schema_exists_query = text(
    "SELECT schema_name FROM information_schema.schemata WHERE schema_name = :schema"
)


default_acl_query = select(
    pg_roles.c.rolname.label("role_name"),
    pg_namespace.c.nspname.label("schema_name"),
    pg_default_acl.c.defaclobjtype.label("object_type"),
    pg_default_acl.c.defaclacl.cast(ARRAY(String)).label("acl"),
).select_from(
    pg_default_acl.join(pg_roles, pg_default_acl.c.defaclrole == pg_roles.c.oid).join(
        pg_namespace, pg_default_acl.c.defaclnamespace == pg_namespace.c.oid
    )
)

object_acl_relkinds = char_literals("r", "S", "f", "n", "T", "v")
namespace_acl_relkind = literal("n", char)
object_acl_query = union(
    select(
        pg_namespace.c.nspname.label("schema"),
        pg_class.c.relname.label("name"),
        pg_class.c.relkind.cast(char).label("relkind"),
        pg_roles.c.rolname.label("owner"),
        pg_class.c.relacl.cast(ARRAY(String)).label("acl"),
    )
    .select_from(
        pg_class.join(pg_namespace, pg_class.c.relnamespace == pg_namespace.c.oid).join(
            pg_roles, pg_class.c.relowner == pg_roles.c.oid
        )
    )
    .where(pg_class.c.relkind.cast(char).in_(object_acl_relkinds))
    .where(_table_not_pg)
    .where(_schema_not_pg()),
    select(
        literal(None).label("schema"),
        pg_namespace.c.nspname.label("name"),
        namespace_acl_relkind.label("relkind"),
        pg_roles.c.rolname.label("owner"),
        pg_namespace.c.nspacl.cast(ARRAY(String)),
    )
    .select_from(pg_namespace.join(pg_roles, pg_namespace.c.nspowner == pg_roles.c.oid))
    .where(_schema_not_pg())
    .where(_schema_not_public),
)

objects_query = (
    select(
        pg_namespace.c.nspname.label("schema"),
        pg_class.c.relname.label("object_name"),
        pg_class.c.relkind.cast(char).label("relkind"),
    )
    .select_from(
        pg_class.join(pg_namespace, pg_class.c.relnamespace == pg_namespace.c.oid)
    )
    .where(pg_class.c.relkind.cast(char).in_(object_acl_relkinds))
    .where(_table_not_pg)
    .where(_schema_not_pg())
    .where(_schema_not_from_extension())
)

view_relkinds = char_literals("v", "m")
materialized_relkind = literal("m", char)
views_query = (
    select(
        pg_namespace.c.nspname.label("schema"),
        pg_class.c.relname.label("name"),
        func.pg_get_viewdef(pg_class.c.oid).label("definition"),
        (pg_class.c.relkind.cast(char) == materialized_relkind).label("materialized"),
    )
    .select_from(
        pg_class.join(pg_namespace, pg_class.c.relnamespace == pg_namespace.c.oid)
    )
    .where(pg_class.c.relkind.cast(char).in_(view_relkinds))
    .where(_schema_not_pg(pg_namespace.c.nspname))
    .where(_schema_not_from_extension())
    .where(_not_from_extension(pg_class.c.oid, "pg_class"))
)

views_subquery = views_query.cte()
view_query = (
    select(views_subquery)
    .where(views_subquery.c.schema == bindparam("schema"))
    .where(views_subquery.c.name == bindparam("name"))
)


def get_types(arg_type_oids):
    arg_type = (
        func.unnest(arg_type_oids)
        .table_valued("unnested", with_ordinality="ordinality")
        .alias("unnested")
    )
    return (
        select(
            func.array_agg(aggregate_order_by(pg_type.c.typname, arg_type.c.ordinality))
        )
        .select_from(arg_type.join(pg_type, pg_type.c.oid == arg_type.c.unnested))
        .scalar_subquery()
    )


def get_defaults():
    arg_num = (
        func.generate_series(1, pg_proc.c.pronargs)
        .table_valued("arg_num", with_ordinality="ordinality")
        .alias("arg_num")
    )
    return (
        select(
            func.array_agg(
                func.pg_get_function_arg_default(pg_proc.c.oid, arg_num.c.arg_num)
            )
        )
        .select_from(arg_num)
        .scalar_subquery()
    )


def get_procedures_query(version_info):
    source = get_source_column(version_info)
    return (
        select(
            pg_proc.c.proname.label("name"),
            pg_namespace.c.nspname.label("schema"),
            pg_language.c.lanname.label("language"),
            pg_type.c.typname.label("return_type"),
            source.label("source"),
            pg_proc.c.prosecdef.label("security_definer"),
            pg_proc.c.proconfig.label("config"),
            pg_proc.c.prokind.label("kind"),
            pg_proc.c.proargnames.label("arg_names"),
            pg_proc.c.proargmodes.label("arg_modes"),
            func.coalesce(
                get_types(pg_proc.c.proallargtypes), get_types(pg_proc.c.proargtypes)
            ).label("arg_types"),
            get_defaults().label("arg_defaults"),
        )
        .select_from(
            pg_proc.join(pg_namespace, pg_proc.c.pronamespace == pg_namespace.c.oid)
            .join(pg_language, pg_proc.c.prolang == pg_language.c.oid)
            .join(pg_type, pg_proc.c.prorettype == pg_type.c.oid)
        )
        .where(pg_namespace.c.nspname.notin_(["pg_catalog", "information_schema"]))
        .where(pg_proc.c.prokind == "p")
        .where(_schema_not_from_extension())
        .where(_not_from_extension(pg_proc.c.oid, "pg_proc"))
    )


def get_functions_query(version_info):
    source = get_source_column(version_info)
    return (
        select(
            pg_proc.c.proname.label("name"),
            pg_namespace.c.nspname.label("schema"),
            pg_language.c.lanname.label("language"),
            pg_type.c.typname.label("base_return_type"),
            source.label("source"),
            pg_proc.c.prosecdef.label("security_definer"),
            pg_proc.c.proconfig.label("config"),
            cast(pg_proc.c.proparallel, Text).label("parallel"),
            pg_proc.c.proisstrict.label("strict"),
            pg_proc.c.proleakproof.label("leakproof"),
            cast(pg_proc.c.prokind, Text).label("kind"),
            func.pg_get_function_arguments(pg_proc.c.oid).label("parameters"),
            cast(pg_proc.c.provolatile, Text).label("volatility"),
            func.pg_get_function_result(pg_proc.c.oid).label("return_type_string"),
            pg_proc.c.proargnames.label("arg_names"),
            pg_proc.c.proargmodes.label("arg_modes"),
            func.coalesce(
                get_types(pg_proc.c.proallargtypes), get_types(pg_proc.c.proargtypes)
            ).label("arg_types"),
            get_defaults().label("arg_defaults"),
        )
        .select_from(
            pg_proc.join(pg_namespace, pg_proc.c.pronamespace == pg_namespace.c.oid)
            .join(pg_language, pg_proc.c.prolang == pg_language.c.oid)
            .join(pg_type, pg_proc.c.prorettype == pg_type.c.oid)
        )
        .where(pg_namespace.c.nspname.notin_(["pg_catalog", "information_schema"]))
        .where(pg_proc.c.prokind != "p")
        .where(_not_from_extension(pg_proc.c.oid, "pg_proc"))
    )


def get_source_column(version_info):
    """Postgres 14 introduced SQL-standard function and procedure bodies.

    When writing a function or procedure in SQL-standard syntax, the body is parsed
    immediately and stored as a parse tree. This allows better tracking of function
    dependencies, and can have security benefits.

    For these sqlbody functions, the pg_proc.prosrc column is an empty string.
    The pre-parsed SQL function body is stored in pg_proc.prosqlbody as pg_node_tree.
    The text representation can be returned along with the full ddl with
    pg_get_functiondef.
    Alternatively pg_get_function_sqlbody(pg_proc.oid) can be called to just get the
    body. This function is not documented, see source:
    https://doxygen.postgresql.org/ruleutils_8c.html#a99a3f975518b6b1707a3159c5f80427e
    """
    if version_info >= (14, 0):
        return coalesce(func.pg_get_function_sqlbody(pg_proc.c.oid), pg_proc.c.prosrc)
    return pg_proc.c.prosrc


rel_nsp = pg_namespace.alias("rel_nsp")
proc_nsp = pg_namespace.alias("proc_nsp")
triggers_query = (
    select(
        pg_trigger.c.tgname.label("name"),
        pg_trigger.c.tgtype.label("type"),
        func.regexp_match(
            func.pg_get_triggerdef(pg_trigger.c.oid),
            literal(r" WHEN \((.+)\) EXECUTE "),
            type_=ARRAY(String),
        )[1].label("when"),
        func.string_to_array(  # split arguments by \000
            func.encode(  # convert from hex to string, \x00 to \000
                func.btrim(pg_trigger.c.tgargs, b"\x00"),  # trim trailing \x00
                "escape",
            ),
            "\\000",
        ).label("args"),
        pg_class.c.relname.label("on_name"),
        rel_nsp.c.nspname.label("on_schema"),
        pg_proc.c.proname.label("execute_name"),
        proc_nsp.c.nspname.label("execute_schema"),
        pg_trigger.c.tgoldtable.label("old_table"),
        pg_trigger.c.tgnewtable.label("new_table"),
    )
    .select_from(
        pg_trigger.join(pg_class, pg_trigger.c.tgrelid == pg_class.c.oid)
        .join(rel_nsp, pg_class.c.relnamespace == rel_nsp.c.oid)
        .join(pg_proc, pg_trigger.c.tgfoid == pg_proc.c.oid)
        .join(proc_nsp, pg_proc.c.pronamespace == proc_nsp.c.oid)
    )
    .where(pg_trigger.c.tgisinternal.is_(False))
    .where(_schema_not_from_extension(rel_nsp.c.oid))
    .where(_not_from_extension(pg_trigger.c.oid, "pg_trigger"))
)
