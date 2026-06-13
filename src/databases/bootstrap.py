import logging

from src.databases.milvus_client import MilvusDB

logger = logging.getLogger(__name__)


def initialize_shared_data_clients() -> None:
    """Pre-warm shared data clients used by the chatbot flows."""
    logger.info("Pre-warming shared data clients.")
    MilvusDB.get_client()


def close_shared_data_clients() -> None:
    """Close shared data clients initialized during app startup."""
    MilvusDB.close()
