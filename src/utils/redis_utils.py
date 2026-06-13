import logging
from typing import Any

from src.configs.config import get_settings
from src.databases.redis_client import get_redis_client

logger = logging.getLogger(__name__)


class RedisUtils:
    """Utility class for Redis cache operations."""

    @staticmethod
    def get_cache(key: str) -> Any | None:
        try:
            redis_client = get_redis_client()
            settings = get_settings()
            full_key = f"{settings.redis.prefix}:{key}"

            logger.debug("Redis GET key=%s", full_key)

            cached = redis_client.get(full_key)

            if cached is not None:
                if isinstance(cached, bytes):
                    cached = cached.decode("utf-8")
                return cached
            return None
        except Exception as e:
            logger.warning("Redis get failed: %s", e)
            return None

    @staticmethod
    def set_cache(key: str, value: Any, ttl: int = 86400) -> None:
        try:
            redis_client = get_redis_client()
            settings = get_settings()
            full_key = f"{settings.redis.prefix}:{key}"

            logger.debug("Redis SET key=%s ttl=%s", full_key, ttl)

            redis_client.setex(name=full_key, time=ttl, value=value)

        except Exception as e:
            logger.warning("Redis set failed: %s", e)
