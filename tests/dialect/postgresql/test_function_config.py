from dataclasses import replace

import pytest
from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions import Functions, Procedures
from sqlalchemy_declarative_extensions.dialects.postgresql import (
    Function,
    Procedure,
    Trigger,
)
from sqlalchemy_declarative_extensions.dialects.postgresql.function import (
    trigger_function,
)
from sqlalchemy_declarative_extensions.dialects.postgresql.function_config import (
    config_to_sql,
    normalize_config,
    parse_proconfig,
    split_list_value,
)
from sqlalchemy_declarative_extensions.function.compare import (
    UpdateFunctionOp,
    compare_functions,
)
from sqlalchemy_declarative_extensions.procedure.compare import (
    UpdateProcedureOp,
    compare_procedures,
)

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def make_function(config=None, definition="SELECT current_setting('search_path');"):
    return Function(
        "show_path",
        definition,
        returns="text",
        security="definer",
        config=config,
    ).normalize()


def execute(connection, statements):
    for statement in statements:
        connection.execute(text(statement))


def get_proconfig(connection, name):
    return connection.execute(
        text("SELECT proconfig FROM pg_proc WHERE proname = :name"), {"name": name}
    ).scalar()


# Rendering / normalization (no database).


def test_render_set_clauses():
    function = make_function(
        {"search_path": ["pg_catalog", "pg_temp"], "statement_timeout": 5000}
    )
    assert function.to_sql_create() == [
        'CREATE FUNCTION "show_path"() RETURNS text SECURITY DEFINER'
        " SET search_path = 'pg_catalog', 'pg_temp'"
        " SET statement_timeout = '5000'"
        " LANGUAGE sql AS $$SELECT current_setting('search_path');$$;"
    ]


def test_render_quotes_literals():
    assert config_to_sql({"search_path": ["$user", "it's", ""]}) == [
        "SET search_path = '$user', 'it''s', ''"
    ]


def test_render_rejects_invalid_names():
    with pytest.raises(ValueError, match="Invalid configuration parameter name"):
        config_to_sql({"bad name": "x"})
    with pytest.raises(ValueError, match="Invalid configuration parameter name"):
        config_to_sql({"work_mem\n": "1"})


def test_render_accepts_non_ascii_custom_names():
    assert config_to_sql({"myapp.größe": "1"}) == ["SET myapp.größe = '1'"]


def test_render_no_config():
    assert config_to_sql(None) == []
    assert config_to_sql({}) == []


def test_normalize_names_and_values():
    assert normalize_config(
        {"TimeZone": "UTC", "search_path": "public", "work_mem": ["64MB"]}
    ) == {"search_path": ("public",), "timezone": "UTC", "work_mem": "64MB"}


def test_normalize_is_idempotent():
    function = make_function({"search_path": ["a", "b"], "work_mem": "64MB"})
    assert function.normalize() == function


@pytest.mark.parametrize(
    "config, message",
    [
        ({"search_path": "pg_catalog, pg_temp"}, "takes a list of elements"),
        ({"search_path": []}, "at least one element"),
        ({"work_mem": ["1MB", "2MB"]}, "takes a single value"),
        ({"Work_Mem": "1MB", "work_mem": "2MB"}, "Duplicate configuration parameter"),
    ],
)
def test_normalize_rejects_ambiguous_values(config, message):
    with pytest.raises(ValueError, match=message):
        normalize_config(config)


@pytest.mark.parametrize(
    "value",
    [None, True, b"x", {"a": "b"}, {"a"}, iter(["a"])],
)
def test_normalize_rejects_unsupported_types(value):
    with pytest.raises(TypeError, match="takes a string or a number"):
        normalize_config({"myapp.flag": value})
    with pytest.raises(TypeError):
        normalize_config({"search_path": value})


def test_normalize_rejects_non_string_list_elements():
    with pytest.raises(TypeError, match="elements must be strings"):
        normalize_config({"search_path": ["public", 1]})


def test_normalize_numbers():
    assert normalize_config({"cpu_tuple_cost": 0.5, "work_mem": 64}) == {
        "cpu_tuple_cost": "0.5",
        "work_mem": "64",
    }


@pytest.mark.parametrize(
    "stored, elements",
    [
        ("pg_catalog, pg_temp", ("pg_catalog", "pg_temp")),
        ('"$user", public', ("$user", "public")),
        ('"MySchema", public', ("MySchema", "public")),
        ('"a""b", public', ('a"b', "public")),
        ('"a, b"', ("a, b",)),
        ('""', ("",)),
        ("  a ,b  ", ("a", "b")),
    ],
)
def test_split_list_value(stored, elements):
    assert split_list_value(stored) == elements


@pytest.mark.parametrize(
    "stored, message",
    [
        ('"unterminated', "Unterminated quoted element"),
        ('"a" b', "Unexpected character"),
    ],
)
def test_split_list_value_rejects_malformed(stored, message):
    with pytest.raises(ValueError, match=message):
        split_list_value(stored)


def test_config_is_normalized_at_declaration():
    function = Function("f", "SELECT 1;", config={"Search_Path": ["a"], "work_mem": 64})
    assert function.config == {"search_path": ("a",), "work_mem": "64"}
    assert function == Function(
        "f", "SELECT 1;", config={"search_path": ("a",), "work_mem": "64"}
    )

    # So an equivalent trigger function declared twice is not a conflict.
    functions = Functions()
    functions.append(
        trigger_function("t", "BEGIN RETURN NEW; END", config={"Search_Path": ["a"]})
    )
    functions.append(
        trigger_function("t", "BEGIN RETURN NEW; END", config={"search_path": "a"})
    )
    assert len(functions.functions) == 1


def test_invalid_config_is_rejected_at_declaration():
    with pytest.raises(ValueError, match="takes a list of elements"):
        Function("f", "SELECT 1;", config={"search_path": "pg_catalog, pg_temp"})
    with pytest.raises(ValueError, match="takes a list of elements"):
        Procedure("p", "SELECT 1;", config={"search_path": "a, b"})


def test_parse_proconfig():
    assert parse_proconfig(None) is None
    assert parse_proconfig(
        ["search_path=pg_catalog, pg_temp", "TimeZone=UTC", "application_name=a, b"]
    ) == {
        "application_name": "a, b",
        "search_path": ("pg_catalog", "pg_temp"),
        "timezone": "UTC",
    }


def test_parse_proconfig_never_raises():
    """Reading the database must not fail on settings this library would not render."""
    assert parse_proconfig(
        [
            "my.größe=1",
            "foo-bar.x=1",
            'search_path="unterminated',
            "application_name=a=b",
        ]
    ) == {
        "application_name": "a=b",
        "foo-bar.x": "1",
        "my.größe": "1",
        "search_path": ('"unterminated',),
    }


@pytest.mark.parametrize("cls", [Function, Procedure])
def test_with_config(cls):
    item = cls("f", "SELECT 1;").with_config(
        {"myapp.flag": "on"}, search_path=["public"]
    )
    assert item.config == {"myapp.flag": "on", "search_path": ("public",)}

    # Replaces all settings; passing the existing ones along keeps them.
    assert item.with_config(work_mem="64MB").config == {"work_mem": "64MB"}
    assert item.with_config(item.config, work_mem="64MB").config == {
        "myapp.flag": "on",
        "search_path": ("public",),
        "work_mem": "64MB",
    }
    assert item.with_config().config is None


def test_trigger_function_config():
    function = trigger_function(
        "f", "BEGIN RETURN NEW; END", config={"search_path": ["pg_catalog"]}
    )
    assert function.config == {"search_path": ("pg_catalog",)}


# Against a database.


@pytest.mark.parametrize(
    "config",
    [
        {"search_path": ["pg_catalog", "pg_temp"]},
        {"search_path": ["$user", "public"]},
        {"search_path": ["MySchema", "public"]},
        {"search_path": ['a"b', "a, b"]},
        {"search_path": [""]},
        {"temp_tablespaces": ""},
        {"TimeZone": "UTC"},
        {"work_mem": "64MB"},
        {"statement_timeout": 5000},
        {"application_name": "it's, a b"},
        {"myapp.flag": "X"},
        {
            "search_path": ["pg_catalog", "pg_temp"],
            "statement_timeout": "5s",
            "lock_timeout": "1s",
        },
    ],
)
def test_create_then_compare_has_no_diff(pg, config):
    function = make_function(config)
    with pg.connect() as connection:
        execute(connection, function.to_sql_create())
        assert compare_functions(connection, Functions([function])) == []


def test_round_trip_update(pg):
    function = make_function({"search_path": ["pg_catalog", "pg_temp"]})
    with pg.connect() as connection:
        execute(connection, function.to_sql_create())
        assert connection.execute(text("SELECT show_path()")).scalar() == (
            "pg_catalog, pg_temp"
        )
        assert compare_functions(connection, Functions([function])) == []

        # Changing the value produces an update, which applies the new value.
        changed = make_function({"search_path": ["public", "pg_temp"]})
        diff = compare_functions(connection, Functions([changed]))
        assert len(diff) == 1
        assert isinstance(diff[0], UpdateFunctionOp)
        assert "SET search_path = 'public', 'pg_temp'" in diff[0].to_sql()[0]

        execute(connection, diff[0].to_sql())
        assert get_proconfig(connection, "show_path") == ["search_path=public, pg_temp"]
        assert compare_functions(connection, Functions([changed])) == []

        # Removing the config produces an update which removes it.
        removed = make_function()
        diff = compare_functions(connection, Functions([removed]))
        assert len(diff) == 1
        execute(connection, diff[0].to_sql())
        assert get_proconfig(connection, "show_path") is None
        assert compare_functions(connection, Functions([removed])) == []


def test_update_of_other_attribute_keeps_config(pg):
    """`CREATE OR REPLACE` resets unmentioned settings, so they must be re-rendered."""
    config = {"search_path": ["pg_catalog", "pg_temp"]}
    with pg.connect() as connection:
        execute(connection, make_function(config).to_sql_create())

        changed = make_function(config, definition="SELECT 'changed';")
        diff = compare_functions(connection, Functions([changed]))
        assert len(diff) == 1
        execute(connection, diff[0].to_sql())

        assert get_proconfig(connection, "show_path") == [
            "search_path=pg_catalog, pg_temp"
        ]
        assert compare_functions(connection, Functions([changed])) == []


def test_undeclared_config_is_a_diff(pg):
    """A setting applied outside the model, e.g. by `ALTER FUNCTION`, is detected."""
    with pg.connect() as connection:
        execute(connection, make_function().to_sql_create())
        execute(connection, ["ALTER FUNCTION show_path() SET search_path = pg_catalog"])

        diff = compare_functions(connection, Functions([make_function()]))
        assert len(diff) == 1
        assert isinstance(diff[0], UpdateFunctionOp)

        declared = make_function({"search_path": ["pg_catalog"]})
        assert compare_functions(connection, Functions([declared])) == []


def test_trigger_function_config_applies(pg):
    function = trigger_function(
        "set_note",
        "BEGIN NEW.note := current_setting('search_path'); RETURN NEW; END",
        security="definer",
        config={"search_path": ["pg_catalog", "pg_temp"]},
    )
    trigger = Trigger.before(
        "insert", on="foo", execute=function, name="foo_note"
    ).for_each_row()
    with pg.connect() as connection:
        execute(connection, ["CREATE TABLE foo (id int, note text)"])
        execute(connection, function.normalize().to_sql_create())
        execute(connection, [trigger.to_sql_create()])
        execute(connection, ["INSERT INTO foo (id) VALUES (1)"])
        note = connection.execute(text("SELECT note FROM foo")).scalar()
        assert note == "pg_catalog, pg_temp"
        assert compare_functions(connection, Functions([function.normalize()])) == []


def test_procedure_config(pg):
    procedure = Procedure(
        "noop",
        "SELECT 1;",
        security="definer",
        config={"search_path": ["pg_catalog", "pg_temp"]},
    ).normalize()
    with pg.connect() as connection:
        execute(connection, procedure.to_sql_create())
        assert get_proconfig(connection, "noop") == ["search_path=pg_catalog, pg_temp"]
        assert compare_procedures(connection, Procedures([procedure])) == []

        changed = procedure.with_config(search_path=["public"]).normalize()
        diff = compare_procedures(connection, Procedures([changed]))
        assert len(diff) == 1
        assert isinstance(diff[0], UpdateProcedureOp)
        execute(connection, diff[0].to_sql())
        assert compare_procedures(connection, Procedures([changed])) == []

        # Removing the config produces an update which removes it.
        removed = replace(procedure, config=None)
        diff = compare_procedures(connection, Procedures([removed]))
        assert len(diff) == 1
        execute(connection, diff[0].to_sql())
        assert get_proconfig(connection, "noop") is None
        assert compare_procedures(connection, Procedures([removed])) == []


def test_undeclared_procedure_config_is_a_diff(pg):
    procedure = Procedure("noop", "SELECT 1;").normalize()
    with pg.connect() as connection:
        execute(connection, procedure.to_sql_create())
        execute(connection, ["ALTER PROCEDURE noop() SET search_path = pg_catalog"])

        diff = compare_procedures(connection, Procedures([procedure]))
        assert len(diff) == 1
        assert isinstance(diff[0], UpdateProcedureOp)
