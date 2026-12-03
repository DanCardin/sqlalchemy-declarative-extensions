from pytest_mock_resources import create_postgres_fixture
from sqlalchemy import text

from sqlalchemy_declarative_extensions.dialects.postgresql import (
    DefaultGrant,
    Grant,
)

pg = create_postgres_fixture(scope="function", engine_kwargs={"echo": True})


def test_grant_names_with_quotes(pg):
    with pg.begin() as conn:
        conn.execute(text('CREATE ROLE "gr""antee"'))
        conn.execute(text('CREATE ROLE "ow""ner"'))
        conn.execute(text('CREATE SCHEMA "sch""ema"'))
        conn.execute(text('CREATE TABLE "sch""ema"."ta""ble" (id integer)'))

    grant = Grant.new("select", to='gr"antee').on_tables('sch"ema.ta"ble')
    default_grant = (
        DefaultGrant.on_tables_in_schema('sch"ema')
        .for_role('ow"ner')
        .grant("select", to='gr"antee')
    )

    with pg.begin() as conn:
        for statement in (grant, default_grant):
            conn.execute(text(str(statement.to_sql())))

    with pg.connect() as conn:
        has_privilege = conn.execute(
            text(
                "SELECT has_table_privilege("
                '\'gr"antee\', \'"sch""ema"."ta""ble"\', \'SELECT\')'
            )
        ).scalar()
        assert has_privilege is True

        default_acl = conn.execute(
            text(
                "SELECT defaclrole::regrole::text, defaclnamespace::regnamespace::text, "
                "acl.grantee::regrole::text, acl.privilege_type "
                "FROM pg_default_acl, aclexplode(defaclacl) AS acl"
            )
        ).all()
        assert default_acl == [('"ow""ner"', '"sch""ema"', '"gr""antee"', "SELECT")]

    with pg.begin() as conn:
        for statement in (grant.invert(), default_grant.invert()):
            conn.execute(text(str(statement.to_sql())))

    with pg.connect() as conn:
        has_privilege = conn.execute(
            text(
                "SELECT has_table_privilege("
                '\'gr"antee\', \'"sch""ema"."ta""ble"\', \'SELECT\')'
            )
        ).scalar()
        assert has_privilege is False

        default_acl = conn.execute(text("SELECT count(*) FROM pg_default_acl")).scalar()
        assert default_acl == 0
