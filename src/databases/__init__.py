from typing import TYPE_CHECKING, Any

__all__ = [
    "GGADKPostgresDB",
    "MilvusDB",
    "PropertyPostgresDB",
    "RedisClientDB",
    "close_shared_data_clients",
    "get_gg_adk_postgres_client",
    "get_milvus_client",
    "get_postgres_client",
    "get_property_postgres_client",
    "get_redis_client",
    "initialize_shared_data_clients",
]


if TYPE_CHECKING:
    from .bootstrap import close_shared_data_clients, initialize_shared_data_clients
    from .gg_adk_postgres_client import GGADKPostgresDB, get_gg_adk_postgres_client
    from .milvus_client import MilvusDB, get_milvus_client
    from .postgres_client import get_postgres_client
    from .property_postgres_client import PropertyPostgresDB, get_property_postgres_client
    from .redis_client import RedisClientDB, get_redis_client


def __getattr__(name: str) -> Any:
    if name in {"GGADKPostgresDB", "get_gg_adk_postgres_client"}:
        from .gg_adk_postgres_client import GGADKPostgresDB, get_gg_adk_postgres_client

        return {
            "GGADKPostgresDB": GGADKPostgresDB,
            "get_gg_adk_postgres_client": get_gg_adk_postgres_client,
        }[name]
    if name in {"close_shared_data_clients", "initialize_shared_data_clients"}:
        from .bootstrap import close_shared_data_clients, initialize_shared_data_clients

        return {
            "close_shared_data_clients": close_shared_data_clients,
            "initialize_shared_data_clients": initialize_shared_data_clients,
        }[name]
    if name in {"MilvusDB", "get_milvus_client"}:
        from .milvus_client import MilvusDB, get_milvus_client

        return {
            "MilvusDB": MilvusDB,
            "get_milvus_client": get_milvus_client,
        }[name]
    if name in {"PropertyPostgresDB", "get_property_postgres_client"}:
        from .property_postgres_client import PropertyPostgresDB, get_property_postgres_client

        return {
            "PropertyPostgresDB": PropertyPostgresDB,
            "get_property_postgres_client": get_property_postgres_client,
        }[name]
    if name in {"RedisClientDB", "get_redis_client"}:
        from .redis_client import RedisClientDB, get_redis_client

        return {
            "RedisClientDB": RedisClientDB,
            "get_redis_client": get_redis_client,
        }[name]
    if name == "get_postgres_client":
        from .postgres_client import get_postgres_client

        return get_postgres_client
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
