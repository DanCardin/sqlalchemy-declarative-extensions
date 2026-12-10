import pytest
import sqlalchemy.exc
from pytest_mock_resources import create_mysql_fixture
from sqlalchemy import Column, types

from sqlalchemy_declarative_extensions import (
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.audit import audit, set_context_values
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True


context_columns = [
    Column("username", types.Unicode(50), nullable=False),
    Column("nickname", types.Unicode(50), nullable=True),
]


@audit(context_columns=context_columns)
class Foo(Base):
    __tablename__ = "foo"

    id = Column(types.Integer(), primary_key=True)
    name = Column(types.Unicode(50))


register_sqlalchemy_events(Base.metadata, functions=True, triggers=True)

mysql = create_mysql_fixture(engine_kwargs={"echo": True}, session=True)


def test_sets_session_values(mysql):
    Base.metadata.create_all(bind=mysql.connection())
    mysql.commit()

    set_context_values(mysql, username="foo@foo.com", nickname="bar")
    mysql.add(Foo(id=1, name=None))
    mysql.commit()

    audit_row = mysql.execute(Foo.__audit_table__.select()).fetchone()
    assert audit_row.audit_username == "foo@foo.com"
    assert audit_row.audit_nickname == "bar"


def test_none_resets_session_value(mysql):
    """Session variables outlive the transaction, so `None` must clear them."""
    Base.metadata.create_all(bind=mysql.connection())
    mysql.commit()

    set_context_values(mysql, username="foo@foo.com", nickname="bar")
    set_context_values(mysql, username="foo@foo.com", nickname=None)
    mysql.add(Foo(id=1, name=None))
    mysql.commit()

    audit_row = mysql.execute(Foo.__audit_table__.select()).fetchone()
    assert audit_row.audit_nickname is None


def test_missing_required_value_fails(mysql):
    Base.metadata.create_all(bind=mysql.connection())
    mysql.commit()

    mysql.add(Foo(id=1, name=None))
    with pytest.raises(sqlalchemy.exc.DBAPIError):
        mysql.commit()


def test_invalid_name_rejected(mysql):
    with pytest.raises(ValueError, match="Invalid context value name"):
        set_context_values(mysql, **{"x = 1; --": "a"})
