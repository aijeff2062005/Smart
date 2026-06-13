import logging

from pymilvus import MilvusClient

from src.configs.config import get_settings

logger = logging.getLogger(__name__)


class MilvusDB:
    """Milvus database connection manager."""

    _client: MilvusClient | None = None

    @classmethod
    def get_client(cls) -> MilvusClient:
        """Get or initialize the Milvus client."""
        if cls._client is None:
            settings = get_settings()

            logger.info("Initializing Milvus client.")

            try:
                # Use uri with credentials if provided, else just uri
                if settings.milvus_user and settings.milvus_password:
                    cls._client = MilvusClient(
                        uri=settings.milvus_uri,
                        user=settings.milvus_user,
                        password=settings.milvus_password,
                        db_name=settings.milvus_db_name,
                    )
                else:
                    cls._client = MilvusClient(uri=settings.milvus_uri, db_name=settings.milvus_db_name)
                logger.debug(
                    f"Successfully connected to Milvus at {settings.milvus_uri}, DB: {settings.milvus_db_name}"
                )
            except Exception as e:
                logger.error(f"Failed to connect to Milvus at {settings.milvus_uri}: {e}")
                raise

        return cls._client

    @classmethod
    def close(cls):
        """Close the Milvus connection if open."""
        if cls._client is not None:
            cls._client.close()
            cls._client = None
            logger.info("Milvus client connection closed.")


def get_milvus_client() -> MilvusClient:
    """Helper function to get Milvus client."""
    return MilvusDB.get_client()
