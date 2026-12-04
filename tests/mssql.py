"""A pytest-mock-resources style fixture for SQL Server, which PMR does not provide itself."""

from __future__ import annotations

import uuid
from typing import ClassVar, Iterable

import pytest
import sqlalchemy
from pytest_mock_resources.config import DockerContainerConfig, fallback
from pytest_mock_resources.container.base import ContainerCheckFailed, get_container
from sqlalchemy import text
from sqlalchemy.engine import URL


class MssqlConfig(DockerContainerConfig):
    """Define the configuration object for SQL Server.

    Note the `mssql/server` image is only published for amd64, and takes noticeably
    longer to start than the postgres one.
    """

    name = "mssql"
    _fields: ClassVar[Iterable] = {
        "image",
        "host",
        "port",
        "ci_port",
        "username",
        "password",
        "root_database",
    }
    _fields_defaults: ClassVar[dict] = {
        "image": "mcr.microsoft.com/mssql/server:2022-latest",
        "port": 1533,
        "ci_port": 1433,
        "username": "sa",
        # SQL Server enforces a password complexity policy.
        "password": "Passw0rd!Strong",
        "root_database": "master",
    }

    @fallback
    def username(self):
        raise NotImplementedError()

    @fallback
    def password(self):
        raise NotImplementedError()

    @fallback
    def root_database(self):
        raise NotImplementedError()

    def ports(self):
        return {1433: self.port}

    def environment(self):
        return {
            "ACCEPT_EULA": "Y",
            "MSSQL_SA_PASSWORD": self.password,
        }

    def check_fn(self):
        try:
            get_sqlalchemy_engine(self, self.root_database).dispose()
        except sqlalchemy.exc.DBAPIError:
            raise ContainerCheckFailed(
                f"Unable to connect to a presumed SQL Server test container via given config: {self}"
            )


def get_sqlalchemy_engine(config: MssqlConfig, database_name: str, **engine_kwargs):
    url = URL.create(
        "mssql+pymssql",
        username=config.username,
        password=config.password,
        host=config.host,
        port=config.port,
        database=database_name,
    )

    engine = sqlalchemy.create_engine(url, **engine_kwargs)

    # Verify engine is connected
    with engine.connect():
        pass
    return engine


@pytest.fixture(scope="session")
def pmr_mssql_config():
    return MssqlConfig()


@pytest.fixture(scope="session")
def pmr_mssql_container(pytestconfig, pmr_mssql_config):
    pytest.importorskip("pymssql")
    yield from get_container(pytestconfig, pmr_mssql_config, interval=1, retries=120)


def create_mssql_fixture(*, scope="function", engine_kwargs=None):
    """Produce a fixture yielding an engine bound to a fresh database on a shared server."""

    @pytest.fixture(scope=scope)
    def _(pmr_mssql_container, pmr_mssql_config):
        database_name = f"pmr_{uuid.uuid4().hex}"

        root_engine = get_sqlalchemy_engine(
            pmr_mssql_config,
            pmr_mssql_config.root_database,
            isolation_level="AUTOCOMMIT",
        )
        with root_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {database_name}"))

        engine = get_sqlalchemy_engine(
            pmr_mssql_config, database_name, **(engine_kwargs or {})
        )
        try:
            yield engine
        finally:
            engine.dispose()
            with root_engine.connect() as conn:
                conn.execute(
                    text(
                        f"ALTER DATABASE {database_name} SET SINGLE_USER WITH ROLLBACK IMMEDIATE"
                    )
                )
                conn.execute(text(f"DROP DATABASE {database_name}"))
            root_engine.dispose()

    return _
