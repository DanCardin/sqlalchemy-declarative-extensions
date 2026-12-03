from sqlalchemy_declarative_extensions import Functions, declarative_database
from sqlalchemy_declarative_extensions.dialects.postgresql import Function
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    functions = Functions().are(
        Function(
            "show_path",
            "SELECT current_setting('search_path');",
            returns="text",
            security="definer",
            config={"search_path": ["pg_catalog", "pg_temp"]},
        )
    )
