import pytest

from tests.utilities import successful_test_run


@pytest.mark.alembic
def test_function_create(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_create_pg_postgis(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_create_pg_sqlbody(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_update(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_drop(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_config_pg(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_leading_whitespace(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_rewriter(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
def test_function_create_with_params_postgresql(pytester):
    successful_test_run(pytester, count=1)


@pytest.mark.alembic
@pytest.mark.mysql
def test_function_create_with_params_mysql(pytester):
    successful_test_run(pytester, count=1)
