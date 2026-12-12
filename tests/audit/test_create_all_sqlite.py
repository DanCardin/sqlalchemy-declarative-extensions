import pytest
from pytest_mock_resources import create_sqlite_fixture
from sqlalchemy import Column, types

from sqlalchemy_declarative_extensions import (
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.audit import audit, set_context_values
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base
from sqlalchemy_declarative_extensions.trigger.base import Triggers
from sqlalchemy_declarative_extensions.trigger.compare import compare_triggers

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True


@audit()
class Foo(Base):
    __tablename__ = "foo"

    id = Column(types.Integer(), primary_key=True)
    name = Column(types.Unicode(50))


register_sqlalchemy_events(Base.metadata, functions=True, triggers=True)

sqlite = create_sqlite_fixture(session=True)


def test_audit_table(sqlite):
    Base.metadata.create_all(bind=sqlite.connection())
    sqlite.commit()

    foo1 = Foo(id=1, name=None)
    foo2 = Foo(id=2, name=None)
    sqlite.add_all([foo1, foo2, Foo(id=3, name="asdf")])
    sqlite.commit()

    foo1.name = "wow!"
    sqlite.delete(foo2)
    sqlite.commit()

    audit_rows = sqlite.execute(Foo.__audit_table__.select()).fetchall()
    assert [(a, b, d, e) for a, b, _, _, d, e in audit_rows] == [
        (1, "I", 1, None),
        (2, "I", 2, None),
        (3, "I", 3, "asdf"),
        (4, "U", 1, "wow!"),
        (5, "D", 2, None),
    ]


def test_no_diff_after_create(sqlite):
    Base.metadata.create_all(bind=sqlite.connection())
    sqlite.commit()

    triggers = Triggers.extract(Base.metadata)
    assert triggers
    assert compare_triggers(sqlite.connection(), triggers) == []


def test_context_values_unsupported(sqlite):
    with pytest.raises(NotImplementedError):
        set_context_values(sqlite.connection(), user_id=1)
