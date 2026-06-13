from typing import TYPE_CHECKING, Any

__all__ = [
    "ChunkerUtils",
    "Embedder",
    "GGADKPostgresUtils",
    "MilvusUtils",
    "PostgresUtils",
    "PropertyPostgresUtils",
    "RedisUtils",
    "read_markdown_file",
]


if TYPE_CHECKING:
    from .chunker_utils import ChunkerUtils
    from .embedder_utils import Embedder
    from .file_utils import read_markdown_file
    from .gg_adk_postgres_utils import GGADKPostgresUtils
    from .milvus_utils import MilvusUtils
    from .postgres_utils import PostgresUtils, PropertyPostgresUtils
    from .redis_utils import RedisUtils


def __getattr__(name: str) -> Any:
    if name == "ChunkerUtils":
        from .chunker_utils import ChunkerUtils

        return ChunkerUtils
    if name == "Embedder":
        from .embedder_utils import Embedder

        return Embedder
    if name == "read_markdown_file":
        from .file_utils import read_markdown_file

        return read_markdown_file
    if name == "GGADKPostgresUtils":
        from .gg_adk_postgres_utils import GGADKPostgresUtils

        return GGADKPostgresUtils
    if name == "MilvusUtils":
        from .milvus_utils import MilvusUtils

        return MilvusUtils
    if name == "PostgresUtils":
        from .postgres_utils import PostgresUtils

        return PostgresUtils
    if name == "PropertyPostgresUtils":
        from .postgres_utils import PropertyPostgresUtils

        return PropertyPostgresUtils
    if name == "RedisUtils":
        from .redis_utils import RedisUtils

        return RedisUtils
    raise AttributeError(f"module 'src.utils' has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
