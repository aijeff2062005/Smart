import logging
import os
from collections.abc import Callable
from typing import Any, cast

from psycopg import Connection, connect
from psycopg.rows import dict_row

from src.configs.config import Settings, get_settings

logger = logging.getLogger(__name__)


SettingsResolver = Callable[[Settings], tuple[str, int, str, str, str]]


class BasePostgresDB:
    """Reusable PostgreSQL connection manager parameterized by a settings resolver."""

    _client: Connection | None = None
    connection_label = "PostgreSQL"
    settings_resolver: SettingsResolver | None = None

    @classmethod
    def get_client(cls) -> Connection:
        """Get or initialize the PostgreSQL client for this configured target."""
        if cls.settings_resolver is None:
            raise ValueError(f"{cls.__name__} must define settings_resolver")

        if cls._client is None or cls._client.closed:
            settings = get_settings()
            host, port, user, password, dbname = cls.settings_resolver(settings)

            logger.info("Initializing %s client.", cls.connection_label)

            try:
                cls._client = connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    dbname=dbname,
                    autocommit=True,
                    row_factory=cast(Any, dict_row),
                )
                logger.debug(
                    "Successfully connected to %s at %s:%s, DB: %s",
                    cls.connection_label,
                    host,
                    port,
                    dbname,
                )
            except Exception as exc:
                logger.error(
                    "Failed to connect to %s at %s:%s: %s",
                    cls.connection_label,
                    host,
                    port,
                    exc,
                )
                raise

        return cls._client

    @classmethod
    def close(cls) -> None:
        """Close the PostgreSQL connection if open."""
        if cls._client is not None and not cls._client.closed:
            cls._client.close()
            cls._client = None
            logger.info("%s client connection closed.", cls.connection_label)


class GGADKPostgresDB(BasePostgresDB):
    """Connection manager for the PostgreSQL instance reserved for Google ADK."""

    connection_label = "Google ADK PostgreSQL"
    settings_resolver = lambda settings: (  # noqa: E731
        settings.gg_adk_postgres_host,
        settings.gg_adk_postgres_port,
        settings.gg_adk_postgres_user,
        settings.gg_adk_postgres_password,
        settings.gg_adk_postgres_db,
    )


def _get_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


class PropertyPostgresDB(BasePostgresDB):
    """Connection manager used by data sync jobs against property PostgreSQL."""

    connection_label = "Property PostgreSQL"

    @classmethod
    def get_client(cls) -> Connection:
        """Get or initialize the property PostgreSQL client for sync workflows."""
        if cls._client is None or cls._client.closed:
            host = _get_required_env("PROPERTY_POSTGRES_HOST")
            port = int(_get_required_env("PROPERTY_POSTGRES_PORT"))
            user = _get_required_env("PROPERTY_POSTGRES_USER")
            password = _get_required_env("PROPERTY_POSTGRES_PASSWORD")
            dbname = _get_required_env("PROPERTY_POSTGRES_DB")

            logger.info("Initializing %s client.", cls.connection_label)

            try:
                cls._client = connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    dbname=dbname,
                    autocommit=True,
                    row_factory=cast(Any, dict_row),
                )
                logger.debug(
                    "Successfully connected to %s at %s:%s, DB: %s",
                    cls.connection_label,
                    host,
                    port,
                    dbname,
                )
            except Exception as exc:
                logger.error(
                    "Failed to connect to %s at %s:%s: %s",
                    cls.connection_label,
                    host,
                    port,
                    exc,
                )
                raise

        return cls._client


def get_gg_adk_postgres_client() -> Connection:
    """Helper function to get the Google ADK PostgreSQL client."""
    return GGADKPostgresDB.get_client()


def get_postgres_client() -> Connection:
    """Compatibility helper that reuses the Google ADK PostgreSQL client."""
    return GGADKPostgresDB.get_client()


def get_property_postgres_client() -> Connection:
    """Helper function to get the property PostgreSQL client used by sync jobs."""
    return PropertyPostgresDB.get_client()
