from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import Column, types

from sqlalchemy_declarative_extensions import (
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.audit import audit
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True


@audit()
class Foo(Base):
    __tablename__ = "foo"

    id = Column(types.Integer(), primary_key=True)
    weird = Column('we"ird.name', types.Unicode())


register_sqlalchemy_events(Base.metadata, functions=True, triggers=True)

pg = create_postgres_fixture(engine_kwargs={"echo": True}, session=True)


def test_column_name_with_double_quote(pg):
    Base.metadata.create_all(bind=pg.connection())
    pg.commit()

    foo = Foo(id=1, weird="value")
    pg.add(foo)
    pg.commit()

    foo.weird = "updated"
    pg.commit()

    pg.delete(foo)
    pg.commit()

    audit_table = Foo.__audit_table__
    rows = pg.query(
        audit_table.c.audit_operation, audit_table.c['we"ird.name']
    ).order_by(audit_table.c.audit_pk)
    # Inserts and updates record NEW values, deletes record OLD values.
    assert rows.all() == [("I", "value"), ("U", "updated"), ("D", "updated")]
