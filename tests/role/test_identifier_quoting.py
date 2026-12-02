from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects import get_roles
from sqlalchemy_declarative_extensions.dialects.postgresql import Role

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def execute(conn, commands):
    for command in commands:
        conn.execute(text(command))


def test_role_names_with_quotes(pg):
    parent = Role('par"ent')
    child = Role("o'child", in_roles=[parent])

    with pg.begin() as conn:
        execute(conn, parent.to_sql_create())
        execute(conn, child.to_sql_create())

    with pg.connect() as conn:
        roles = get_roles(conn, exclude=[pg.pmr_credentials.username])
    assert [(r.name, r.in_roles) for r in roles] == [
        ("o'child", ['par"ent']),
        ('par"ent', None),
    ]

    with pg.begin() as conn:
        execute(conn, child.to_sql_drop())
        execute(conn, parent.to_sql_drop())

    with pg.connect() as conn:
        roles = get_roles(conn, exclude=[pg.pmr_credentials.username])
    assert roles == []


def test_update_with_use_role(pg):
    admin = Role("admin", createrole=True)
    target = Role("target")

    with pg.begin() as conn:
        execute(conn, admin.to_sql_create())
        execute(conn, target.to_sql_create())

    from_role = Role("target", use_role=admin)
    to_role = Role("target", createdb=True)

    with pg.begin() as conn:
        execute(conn, from_role.to_sql_update(to_role))

    with pg.connect() as conn:
        roles = get_roles(conn, exclude=[pg.pmr_credentials.username])
    assert [r for r in roles if r.name == "target"] == [to_role]
