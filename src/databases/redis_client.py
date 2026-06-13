import logging

import redis
from redis.connection import ConnectionPool

from src.configs.config import get_settings

logger = logging.getLogger(__name__)


class RedisClientDB:
    """Redis client for caching and session management."""

    _client: redis.Redis | None = None
    _pool: ConnectionPool | None = None

    @classmethod
    def get_client(cls) -> redis.Redis:
        """Get or initialize the Redis client."""
        if cls._client is None:
            settings = get_settings()

            logger.info("Initializing Redis client.")

            try:
                cls._pool = ConnectionPool(
                    host=settings.redis_host,
                    port=settings.redis_port,
                    db=settings.redis_db,
                    password=settings.redis_password,
                    max_connections=settings.redis_max_connections,
                    socket_timeout=5,
                    socket_connect_timeout=3,
                    health_check_interval=30,
                    retry_on_timeout=True,
                )
                cls._client = redis.Redis(
                    connection_pool=cls._pool,
                    decode_responses=True,
                )
                cls._client.ping()
                logger.debug(
                    "Successfully connected to Redis at %s:%s, DB: %s",
                    settings.redis_host,
                    settings.redis_port,
                    settings.redis_db,
                )
            except Exception as e:
                logger.error(f"Failed to connect to Redis at {settings.redis_host}:{settings.redis_port}: {e}")
                cls._client = None
                raise

        if cls._client is None:
            raise RuntimeError("Redis client is not available")
        return cls._client

    @classmethod
    def close(cls):
        """Close the Redis connection if open."""
        if cls._client is not None:
            cls._client.close()
            cls._client = None
            logger.info("Redis client connection closed.")


def get_redis_client() -> redis.Redis:
    """Helper function to get Redis client."""
    return RedisClientDB.get_client()
