from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import Column, types

from sqlalchemy_declarative_extensions import (
    Function,
    Functions,
    Triggers,
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.dialects.postgresql import Trigger
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    functions = Functions().are(
        Function(
            "record_arguments",
            """
            BEGIN
            INSERT INTO arguments (args) VALUES (array_to_string(TG_ARGV, '|'));
            RETURN NEW;
            END
            """,
            language="plpgsql",
            returns="trigger",
        )
    )
    triggers = Triggers().are(
        Trigger.after("insert", on="foo", execute="record_arguments")
        .named("on_insert_foo")
        .for_each_row()
        .with_arguments("it's", 'a "quote"'),
    )


class Foo(Base):
    __tablename__ = "foo"

    id = Column(types.Integer(), primary_key=True)


class Arguments(Base):
    __tablename__ = "arguments"

    id = Column(types.Integer(), primary_key=True)
    args = Column(types.Unicode())


register_sqlalchemy_events(Base.metadata, functions=True, triggers=True)

pg = create_postgres_fixture(engine_kwargs={"echo": True}, session=True)


def test_arguments_with_quotes(pg):
    Base.metadata.create_all(bind=pg.connection())
    pg.commit()

    pg.add(Foo(id=1))
    pg.commit()

    assert pg.query(Arguments.args).scalar() == 'it\'s|a "quote"'
