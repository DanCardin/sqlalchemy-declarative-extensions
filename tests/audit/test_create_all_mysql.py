from pytest_mock_resources import create_mysql_fixture
from sqlalchemy import Column, types

from sqlalchemy_declarative_extensions import (
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.audit import audit
from sqlalchemy_declarative_extensions.function.base import Functions
from sqlalchemy_declarative_extensions.function.compare import compare_functions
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

mysql = create_mysql_fixture(engine_kwargs={"echo": True}, session=True)


def test_audit_table(mysql):
    Base.metadata.create_all(bind=mysql.connection())
    mysql.commit()

    foo1 = Foo(id=1, name=None)
    foo2 = Foo(id=2, name=None)
    mysql.add(foo1)
    mysql.add(foo2)
    mysql.add(Foo(id=3, name="asdf"))
    mysql.commit()

    foo1.name = "wow!"
    mysql.delete(foo2)
    mysql.commit()

    result = [f.id for f in mysql.query(Foo).order_by(Foo.id.asc()).all()]
    assert result == [1, 3]

    audit_rows = mysql.execute(Foo.__audit_table__.select()).fetchall()
    audit_rows = [(a, b, *c) for a, b, _, _, *c in audit_rows]
    assert audit_rows == [
        (1, "I", 1, None),
        (2, "I", 2, None),
        (3, "I", 3, "asdf"),
        (4, "U", 1, "wow!"),
        (5, "D", 2, None),
    ]


def test_no_diff_after_create(mysql):
    """Audit objects, once created, are stable under comparison."""
    Base.metadata.create_all(bind=mysql.connection())
    mysql.commit()

    connection = mysql.connection()
    triggers = Triggers.extract(Base.metadata)
    functions = Functions.extract(Base.metadata)
    assert triggers and functions
    assert compare_triggers(connection, triggers) == []
    assert compare_functions(connection, functions) == []
