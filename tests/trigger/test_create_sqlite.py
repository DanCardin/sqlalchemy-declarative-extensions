from pytest_mock_resources import create_sqlite_fixture
from sqlalchemy import Column, text, types

from sqlalchemy_declarative_extensions import (
    Triggers,
    declarative_database,
    register_sqlalchemy_events,
)
from sqlalchemy_declarative_extensions.dialects.sqlite import Trigger
from sqlalchemy_declarative_extensions.sqlalchemy import declarative_base
from sqlalchemy_declarative_extensions.trigger.compare import (
    CreateTriggerOp,
    DropTriggerOp,
    UpdateTriggerOp,
    compare_triggers,
)

_Base = declarative_base()


@declarative_database
class Base(_Base):  # type: ignore
    __abstract__ = True

    triggers = Triggers().are(
        Trigger.after(
            "INSERT",
            on="foo",
            execute="UPDATE foo SET id = id * 2 WHERE id = NEW.id",
            name="on_insert_foo",
        )
    )


class Foo(Base):
    __tablename__ = "foo"

    id = Column(types.Integer(), primary_key=True)


register_sqlalchemy_events(Base.metadata, triggers=True)

sqlite = create_sqlite_fixture(session=True)


def test_create(sqlite):
    Base.metadata.create_all(bind=sqlite.connection())
    sqlite.commit()

    sqlite.add_all([Foo(id=5), Foo(id=6)])
    sqlite.commit()

    assert sorted(r.id for r in sqlite.query(Foo).all()) == [10, 12]

    diff = compare_triggers(sqlite.connection(), Base.metadata.info["triggers"])
    assert diff == []


def test_update(sqlite):
    sqlite.execute(text("CREATE TABLE foo (id integer primary key);"))
    sqlite.execute(
        text(
            "CREATE TRIGGER on_insert_foo AFTER INSERT ON foo"
            " BEGIN UPDATE foo SET id = id + 1 WHERE id = NEW.id; END;"
        )
    )
    sqlite.commit()

    diff = compare_triggers(sqlite.connection(), Base.metadata.info["triggers"])
    assert len(diff) == 1
    assert isinstance(diff[0], UpdateTriggerOp)

    Base.metadata.create_all(bind=sqlite.connection())
    sqlite.commit()

    sqlite.add(Foo(id=5))
    sqlite.commit()
    assert [r.id for r in sqlite.query(Foo).all()] == [10]

    assert compare_triggers(sqlite.connection(), Base.metadata.info["triggers"]) == []


def test_drop_unspecified(sqlite):
    sqlite.execute(text("CREATE TABLE foo (id integer primary key);"))
    sqlite.execute(
        text("CREATE TRIGGER stray BEFORE DELETE ON foo" " BEGIN SELECT 1; END;")
    )
    sqlite.commit()

    triggers = Triggers().are()
    diff = compare_triggers(sqlite.connection(), triggers)
    assert [type(d) for d in diff] == [DropTriggerOp]

    ignoring = Triggers(ignore_unspecified=True)
    assert compare_triggers(sqlite.connection(), ignoring) == []


def test_create_op(sqlite):
    sqlite.execute(text("CREATE TABLE foo (id integer primary key);"))
    diff = compare_triggers(sqlite.connection(), Base.metadata.info["triggers"])
    assert [type(d) for d in diff] == [CreateTriggerOp]
