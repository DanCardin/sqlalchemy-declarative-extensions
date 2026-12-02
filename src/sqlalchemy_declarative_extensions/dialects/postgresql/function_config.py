"""Function/procedure-local configuration parameters, i.e. `SET name = value`.

PostgreSQL stores these in `pg_proc.proconfig` as `name=value` strings. The value is
stored as written, except that elements of list-valued settings (such as
`search_path`) are double-quoted when they are not plain identifiers. This library
renders every element as a single-quoted string literal, which round-trips.
"""

from __future__ import annotations

import re
from typing import Dict, Mapping, Sequence, Tuple, Union

from sqlalchemy_declarative_extensions.sql import quote_literal

ConfigValue = Union[str, int, float, Sequence[str]]
NormalizedConfig = Dict[str, Union[str, Tuple[str, ...]]]

#: Settings whose value is a list of elements. Mirrors `variable_is_guc_list_quote`
#: in PostgreSQL's `pg_dump`, i.e. the settings marked `GUC_LIST_QUOTE`.
LIST_SETTINGS = frozenset(
    {
        "local_preload_libraries",
        "oauth_validator_libraries",
        "output_plugin_libraries",
        "search_path",
        "session_preload_libraries",
        "shared_preload_libraries",
        "temp_tablespaces",
        "unix_socket_directories",
    }
)

# A setting name as PostgreSQL accepts it unquoted: dot-separated parts made of
# letters, `_` and non-ASCII characters, plus digits and `$` after the first character.
_name_part = r"[a-z_\u0080-\U0010ffff][a-z0-9_$\u0080-\U0010ffff]*"
_name_regex = re.compile(rf"{_name_part}(?:\.{_name_part})*")

# Like PostgreSQL, fold only ASCII letters; other characters are kept as written.
_ascii_lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def normalize_config(
    config: Mapping[str, ConfigValue] | None,
) -> NormalizedConfig | None:
    """Normalize declared (or already normalized) settings for comparison.

    Names are lowercased, since PostgreSQL treats them case-insensitively. Values
    are plain: a string or number is a single value, a list holds elements. The
    values of list-valued settings become tuples; all other values become strings.
    Name validity is checked when rendering, see `config_to_sql`.
    """
    if not config:
        return None

    result: NormalizedConfig = {}
    for raw_name, value in config.items():
        name = raw_name.translate(_ascii_lower)
        if name in result:
            raise ValueError(
                f"Duplicate configuration parameter {raw_name!r}: names are "
                "case-insensitive."
            )

        if name in LIST_SETTINGS:
            result[name] = _normalize_list_value(name, value)
        else:
            result[name] = _normalize_scalar_value(name, value)

    return dict(sorted(result.items()))


def _normalize_list_value(name: str, value: ConfigValue) -> tuple[str, ...]:
    match value:
        case []:
            raise ValueError(
                f'`{name}` requires at least one element; use [""] for empty.'
            )
        case [*elements]:
            for element in elements:
                if not isinstance(element, str):
                    raise TypeError(
                        f"`{name}` elements must be strings, got {element!r}."
                    )
            return tuple(elements)
        case str() if "," in value:
            raise ValueError(
                f"`{name}` takes a list of elements, and a string is always one "
                f'element, so {value!r} is rejected: use e.g. ["pg_catalog", "pg_temp"].'
            )
        case _:
            return (_normalize_scalar_value(name, value),)


def _normalize_scalar_value(name: str, value: object) -> str:
    if isinstance(value, (list, tuple)):
        if len(value) != 1:
            raise ValueError(f"`{name}` takes a single value, got {value!r}.")
        value = value[0]

    match value:
        case str():
            return value
        case int() | float() if not isinstance(value, bool):
            return str(value)
        case _:
            raise TypeError(
                f"`{name}` takes a string or a number (or a list of strings for "
                f"list-valued settings), got {value!r}."
            )


def config_to_sql(config: Mapping[str, ConfigValue] | None) -> list[str]:
    """Render `SET` clauses, each element as a string literal (as `pg_dump` does)."""
    normalized = normalize_config(config)
    if not normalized:
        return []

    clauses = []
    for name, value in normalized.items():
        if not _name_regex.fullmatch(name):
            raise ValueError(f"Invalid configuration parameter name: {name!r}")

        elements = (value,) if isinstance(value, str) else value
        rendered = ", ".join(quote_literal(e) for e in elements)
        clauses.append(f"SET {name} = {rendered}")
    return clauses


def parse_proconfig(proconfig: Sequence[str] | None) -> NormalizedConfig | None:
    """Parse reflected `pg_proc.proconfig` entries into normalized settings.

    Never raises: an entry that cannot be split is kept as a single element, so
    reading the database cannot fail on settings this library does not manage.
    """
    if not proconfig:
        return None

    result: NormalizedConfig = {}
    for entry in proconfig:
        name, _, value = entry.partition("=")
        name = name.translate(_ascii_lower)
        if name in LIST_SETTINGS:
            try:
                result[name] = split_list_value(value)
            except ValueError:
                result[name] = (value,)
        else:
            result[name] = value

    return dict(sorted(result.items()))


def split_list_value(value: str) -> tuple[str, ...]:
    """Split a stored list value like `"$user", public` into its elements.

    Follows `SplitGUCList` for the values PostgreSQL stores: elements are comma
    separated, surrounding whitespace is ignored, and double-quoted elements may
    contain commas and `""` escapes.
    """
    elements = []
    index = 0
    length = len(value)
    while True:
        while index < length and value[index].isspace():
            index += 1

        if index < length and value[index] == '"':
            index += 1
            parts = []
            while True:
                end = value.find('"', index)
                if end == -1:
                    raise ValueError(f"Unterminated quoted element in {value!r}")
                parts.append(value[index:end])
                index = end + 1
                if index < length and value[index] == '"':
                    parts.append('"')
                    index += 1
                    continue
                break
            elements.append("".join(parts))
        else:
            end = value.find(",", index)
            if end == -1:
                end = length
            elements.append(value[index:end].rstrip())
            index = end

        while index < length and value[index].isspace():
            index += 1

        if index >= length:
            return tuple(elements)

        if value[index] != ",":
            raise ValueError(f"Unexpected character in {value!r} at {index}")
        index += 1
