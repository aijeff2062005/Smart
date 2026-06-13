from unittest.mock import MagicMock, patch

from src.utils.redis_utils import RedisUtils


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_get_cache_hit(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    mock_redis.get.return_value = b"hello"

    result = RedisUtils.get_cache("mykey")

    print("\nTEST: cache hit")
    print("Key:", "testprefix:mykey")
    print("Value from redis:", result)

    assert result == "hello"


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_get_cache_miss(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    mock_redis.get.return_value = None

    result = RedisUtils.get_cache("mykey")

    print("\nTEST: cache miss")
    print("Key:", "testprefix:mykey")
    print("Value from redis:", result)

    assert result is None


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_set_cache(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    RedisUtils.set_cache("mykey", "value", ttl=100)

    print("\nTEST: set cache")
    print("Key:", "testprefix:mykey")
    print("Stored value:", "value")
    print("TTL:", 100)

    mock_redis.setex.assert_called_once_with(name="testprefix:mykey", time=100, value="value")


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_get_cache_decode_bytes(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    mock_redis.get.return_value = b"cached_value"

    result = RedisUtils.get_cache("test")

    print("\nTEST: decode bytes")
    print("Key:", "testprefix:test")
    print("Decoded value:", result)

    assert result == "cached_value"


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_get_cache_exception(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    mock_redis.get.side_effect = Exception("Redis error")

    result = RedisUtils.get_cache("test")

    print("\nTEST: redis exception on get")
    print("Key:", "testprefix:test")
    print("Result returned:", result)

    assert result is None


@patch("src.utils.redis_utils.get_settings")
@patch("src.utils.redis_utils.get_redis_client")
def test_set_cache_exception(mock_get_redis, mock_get_settings):

    mock_redis = MagicMock()
    mock_get_redis.return_value = mock_redis

    mock_settings = MagicMock()
    mock_settings.redis.prefix = "testprefix"
    mock_get_settings.return_value = mock_settings

    mock_redis.setex.side_effect = Exception("Redis error")

    RedisUtils.set_cache("test", "value")

    print("\nTEST: redis exception on set")
    print("Key:", "testprefix:test")
    print("Value:", "value")

    mock_redis.setex.assert_called_once()
