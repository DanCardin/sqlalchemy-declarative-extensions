# Functions

```python
from sqlalchemy.orm import declarative_base
from sqlalchemy_declarative_extensions import declarative_database, Functions

# Import dialect-specific Function for full feature support
from sqlalchemy_declarative_extensions.dialects.postgresql import Function
# from sqlalchemy_declarative_extensions.dialects.mysql import Function

_Base = declarative_base()

@declarative_database
class Base(_Base):
    __abstract__ = True

    functions = Functions().are(
        Function("gimme", "SELECT 1;", returns="INTEGER"),
        Function(
            "fancy_trigger",
            """
            BEGIN
            INSERT INTO foo (id) select NEW.id + 1;
            RETURN NULL;
            END
            """,
            language="plpgsql",
            returns="trigger",
        ),
        Function(
            "gimme_rows",
            '''
            SELECT id, name
            FROM dem_rowz
            WHERE group_id = _group_id;
            ''',
            language="sql",
            parameters=["_group_id int"],
            returns="TABLE(id int, name text)",
            volatility='stable', # PostgreSQL specific characteristic
        )

        # Example MySQL function
        # Function(
        #    "gimme_concat",
        #    "RETURN CONCAT(label, ': ', CAST(val AS CHAR));",
        #    parameters=["val INT", "label VARCHAR(50)"],
        #    returns="VARCHAR(100)",
        #    deterministic=True, # MySQL specific
        #    data_access='NO SQL', # MySQL specific
        #    security='INVOKER', # MySQL specific
        # ),
    )
```

```{note}
Functions options are wildly different across dialects. As such, you should likely always use
the dialect-specific `Function` object (e.g., `sqlalchemy_declarative_extensions.dialects.postgresql.Function`
or `sqlalchemy_declarative_extensions.dialects.mysql.Function`) to access all available features.
The base `Function` provides only the most common subset of options.
```

```{note}
Function comparison logic now supports parsing and comparing function parameters (including name and type)
and various dialect-specific characteristics:

*   **PostgreSQL:** `LANGUAGE`, `VOLATILITY`, `SECURITY`, `SET` (`config`), `RETURNS TABLE(...)` syntax.
*   **MySQL:** `DETERMINISTIC`, `DATA ACCESS`, `SECURITY`.

The comparison logic handles normalization (e.g., mapping `integer` to `int4` in PostgreSQL) to ensure
accurate idempotency checks during Alembic autogeneration.
```

```{eval-rst}
.. autoapimodule:: sqlalchemy_declarative_extensions.function.base
   :members: Functions, Function, register_function, Procedure
```

Note, there also exist dialect-specific variants which you must use in order to make use of
any dialect-specific options.

```{eval-rst}
.. autoapimodule:: sqlalchemy_declarative_extensions.dialects.postgresql.function
   :members: Function, Procedure
```

```{eval-rst}
.. autoapimodule:: sqlalchemy_declarative_extensions.dialects.mysql.function
   :members: Function
```

## Configuration parameters (PostgreSQL)

The PostgreSQL `Function` and `Procedure` accept `config`, rendered as
`SET name = value` clauses. The parameter is set when the function is entered and
restored when it exits.

This is most commonly used to pin the `search_path` of a `SECURITY DEFINER`
function, as recommended by the PostgreSQL docs on
[writing SECURITY DEFINER functions safely](https://www.postgresql.org/docs/current/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY):

```python
from sqlalchemy_declarative_extensions import Functions
from sqlalchemy_declarative_extensions.dialects.postgresql import Function

functions = Functions().are(
    Function(
        "current_user_name",
        "SELECT current_user::text;",
        returns="text",
        security="definer",
        config={"search_path": ["pg_catalog", "pg_temp"], "statement_timeout": "5s"},
    ),
)
```

Declared settings are compared with the function in the database, and settings
present in the database but not declared are reported as a difference. This
includes settings applied outside the model, e.g. with `ALTER FUNCTION ... SET`:
declare them in `config`, since updates use `CREATE OR REPLACE`, which resets any
setting not included in the statement.

Values are plain, not SQL: the library quotes them. A string or number is a single
value. The list-valued settings (`search_path`, `temp_tablespaces`,
`local_preload_libraries`, `session_preload_libraries`, `shared_preload_libraries`,
`unix_socket_directories` and the other settings PostgreSQL marks `GUC_LIST_QUOTE`)
take a list of elements and are compared element-wise. A string is always one
element, so `"pg_catalog, pg_temp"` is rejected for them; pass
`["pg_catalog", "pg_temp"]`. All other values are compared as text.

`with_config(...)` returns a copy with all settings replaced, e.g.
`function.with_config(search_path=["public"])`. Settings with dotted names (custom
settings) go in the mapping argument: `function.with_config({"myapp.flag": "on"})`.
To keep the existing settings, pass them along: `function.with_config(function.config, work_mem="64MB")`.

`trigger_function(...)` accepts `config` too.

```{note}
* Names are compared case-insensitively. Values are compared as written, since that
  is how PostgreSQL stores them, e.g. `"64MB"` and `65536` are different values.
* `SET ... FROM CURRENT` is not supported, since PostgreSQL stores the resolved value.
* A function with `SET` clauses is not inlined by the planner (relevant for small
  `LANGUAGE sql` functions).
```
