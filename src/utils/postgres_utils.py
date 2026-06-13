import logging
from collections.abc import Callable
from typing import Any, cast

from psycopg import Connection

from src.databases.postgres_client import (
    get_gg_adk_postgres_client,
    get_postgres_client,
    get_property_postgres_client,
)

logger = logging.getLogger(__name__)


ClientFactory = Callable[[], Connection]


class BasePostgresUtils:
    """Reusable PostgreSQL query helper parameterized by a client factory."""

    log_label = "PostgreSQL"
    client_factory: ClientFactory | None = None

    def __init__(self, client: Connection | None = None):
        if client is not None:
            self.client = client
        else:
            factory = type(self).client_factory
            if factory is None:
                raise ValueError(f"{self.__class__.__name__} must define client_factory")
            self.client = factory()

    def check_connection(self) -> bool:
        """Verify that the PostgreSQL connection is alive."""
        try:
            with self.client.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() is not None
        except Exception as exc:
            logger.warning("%s connection check failed: %s", self.log_label, exc)
            return False

    def execute(
        self,
        query: str,
        params: tuple[Any, ...] | dict[str, Any] | None = None,
    ) -> None:
        """Execute a statement that does not need a result set."""
        try:
            with self.client.cursor() as cursor:
                cursor.execute(cast(Any, query), params)
        except Exception as exc:
            logger.error("Failed to execute %s query: %s", self.log_label, exc)
            raise

    def fetch_one(
        self,
        query: str,
        params: tuple[Any, ...] | dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Fetch a single row from PostgreSQL."""
        try:
            with self.client.cursor() as cursor:
                cursor.execute(cast(Any, query), params)
                row = cursor.fetchone()
                return cast(dict[str, Any] | None, row)
        except Exception as exc:
            logger.error("Failed to fetch one row from %s: %s", self.log_label, exc)
            raise

    def fetch_all(
        self,
        query: str,
        params: tuple[Any, ...] | dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch all rows from PostgreSQL."""
        try:
            with self.client.cursor() as cursor:
                cursor.execute(cast(Any, query), params)
                rows = list(cursor.fetchall())
                return cast(list[dict[str, Any]], rows)
        except Exception as exc:
            logger.error("Failed to fetch rows from %s: %s", self.log_label, exc)
            raise

    def table_exists(self, table_name: str, schema_name: str = "public") -> bool:
        """Check whether a table exists in PostgreSQL."""
        row = self.fetch_one(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
            LIMIT 1
            """,
            (schema_name, table_name),
        )
        return row is not None


class PostgresUtils(BasePostgresUtils):
    """Query helper for the app's default PostgreSQL instance."""

    log_label = "PostgreSQL"
    client_factory = staticmethod(lambda: get_postgres_client())


class GGADKPostgresUtils(BasePostgresUtils):
    """Query helper for the Google ADK PostgreSQL instance."""

    log_label = "Google ADK PostgreSQL"
    client_factory = staticmethod(lambda: get_gg_adk_postgres_client())


class PropertyPostgresUtils(BasePostgresUtils):
    """Query helper for the property PostgreSQL instance (sync workloads)."""

    log_label = "Property PostgreSQL"
    client_factory = staticmethod(lambda: get_property_postgres_client())
