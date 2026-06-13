import argparse
import csv
import json
import logging
import sys
from pathlib import Path

from pymilvus import CollectionSchema, DataType, FieldSchema, MilvusClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.configs.config import get_settings  # noqa: E402
from src.utils.embedder_utils import Embedder  # noqa: E402
from src.utils.milvus_utils import MilvusUtils  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_COLLECTION_NAME = "market_insight"
DEFAULT_CSV_PATH = PROJECT_ROOT / "market-insight-data" / "market_insight_rag_dataset.csv"


def build_schema(embedding_dim: int) -> CollectionSchema:
    return CollectionSchema(
        fields=[
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=8192),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=embedding_dim),
        ],
        description="Market insight vectors for semantic search over embedding_text content.",
        enable_dynamic_field=False,
    )


def build_index_params(utils: MilvusUtils) -> object:
    index_params = utils.client.prepare_index_params()
    index_params.add_index(
        field_name="embedding",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 16, "efConstruction": 200},
    )
    return index_params


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a simple Milvus collection for market insight and sync embedding_text from CSV."
    )
    parser.add_argument(
        "--csv-path",
        default=str(DEFAULT_CSV_PATH),
        help=f"Path to the CSV file. Defaults to '{DEFAULT_CSV_PATH}'.",
    )
    parser.add_argument(
        "--collection",
        default=DEFAULT_COLLECTION_NAME,
        help=f"Target Milvus collection. Defaults to '{DEFAULT_COLLECTION_NAME}'.",
    )
    parser.add_argument(
        "--dim",
        type=int,
        default=get_settings().embedding_dimension,
        help="Embedding dimension for the FLOAT_VECTOR field. Defaults to EMBEDDING_DIMENSION.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of rows to embed and insert per batch.",
    )
    parser.add_argument(
        "--drop-existing",
        action="store_true",
        help="Drop the target collection before recreating it.",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Delete existing data in the target collection before inserting new rows.",
    )
    parser.add_argument(
        "--load",
        action="store_true",
        help="Load the collection into memory after sync completes.",
    )
    parser.add_argument(
        "--create-db-if-missing",
        action="store_true",
        help="Create the configured Milvus database first if it does not exist.",
    )
    return parser.parse_args()


def create_bootstrap_client() -> MilvusClient:
    settings = get_settings()
    if settings.milvus_user and settings.milvus_password:
        return MilvusClient(
            uri=settings.milvus_uri,
            user=settings.milvus_user,
            password=settings.milvus_password,
        )
    return MilvusClient(uri=settings.milvus_uri)


def ensure_database_exists(create_if_missing: bool) -> None:
    settings = get_settings()
    client = create_bootstrap_client()

    try:
        existing_databases = set(client.list_databases())
        if settings.milvus_db_name in existing_databases:
            logger.info("Milvus database '%s' already exists.", settings.milvus_db_name)
            return

        if not create_if_missing:
            available = ", ".join(sorted(existing_databases)) or "(none)"
            raise RuntimeError(
                f"Milvus database '{settings.milvus_db_name}' does not exist. "
                f"Available databases: {available}. "
                "Run with --create-db-if-missing to create it automatically."
            )

        logger.info("Creating Milvus database '%s'...", settings.milvus_db_name)
        client.create_database(db_name=settings.milvus_db_name)
        logger.info("Successfully created Milvus database '%s'.", settings.milvus_db_name)
    finally:
        client.close()


def ensure_collection_exists(
    milvus: MilvusUtils,
    collection_name: str,
    embedding_dim: int,
    drop_existing: bool,
) -> None:
    if drop_existing and milvus.has_collection(collection_name):
        logger.info("Dropping existing collection '%s'...", collection_name)
        milvus.drop_collection(collection_name)

    schema = build_schema(embedding_dim)
    index_params = build_index_params(milvus)
    milvus.create_collection_with_schema(
        collection_name=collection_name,
        schema=schema,
        index_params=index_params,
    )


def truncate_collection(milvus: MilvusUtils, collection_name: str) -> None:
    logger.info("Deleting all existing rows in '%s'...", collection_name)
    milvus.delete_data(collection_name=collection_name, filter_expr="id >= 0")


def load_rows(csv_path: Path) -> list[str]:
    with csv_path.open("r", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise RuntimeError(f"CSV file '{csv_path}' is empty.")

    if "embedding_text" not in rows[0]:
        raise RuntimeError(f"CSV file '{csv_path}' must contain an 'embedding_text' column.")

    contents = []
    for row in rows:
        value = str(row.get("embedding_text", "")).strip()
        if value:
            contents.append(value)

    if not contents:
        raise RuntimeError(f"CSV file '{csv_path}' does not contain any usable embedding_text values.")

    return contents


def batched(items: list[str], batch_size: int):
    for start in range(0, len(items), batch_size):
        yield start, items[start : start + batch_size]


def sync_csv_to_milvus(
    milvus: MilvusUtils,
    embedder: Embedder,
    collection_name: str,
    contents: list[str],
    batch_size: int,
) -> int:
    inserted = 0

    for batch_start, batch_contents in batched(contents, batch_size):
        logger.info(
            "Embedding batch starting at row %s (%s items)...",
            batch_start + 1,
            len(batch_contents),
        )
        embeddings = embedder.embed_batch(batch_contents)

        payload = []
        for content, embedding in zip(batch_contents, embeddings, strict=True):
            if not embedding:
                logger.warning("Skipping one row because embedding generation returned an empty vector.")
                continue
            payload.append(
                {
                    "content": content,
                    "embedding": embedding,
                }
            )

        if not payload:
            continue

        milvus.insert_data(collection_name=collection_name, data=payload)
        inserted += len(payload)
        logger.info("Inserted %s rows into '%s'.", inserted, collection_name)

    return inserted


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s | %(name)s | %(message)s")

    args = parse_args()
    csv_path = Path(args.csv_path).expanduser().resolve()
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    ensure_database_exists(create_if_missing=args.create_db_if_missing)

    milvus = MilvusUtils()
    embedder = Embedder(dimensions=args.dim)

    ensure_collection_exists(
        milvus=milvus,
        collection_name=args.collection,
        embedding_dim=args.dim,
        drop_existing=args.drop_existing,
    )

    if args.truncate:
        truncate_collection(milvus, args.collection)

    contents = load_rows(csv_path)
    inserted_count = sync_csv_to_milvus(
        milvus=milvus,
        embedder=embedder,
        collection_name=args.collection,
        contents=contents,
        batch_size=args.batch_size,
    )

    milvus.flush_collection(args.collection)
    if args.load:
        milvus.load_collection(args.collection)

    summary = {
        "collection": args.collection,
        "csv_path": str(csv_path),
        "rows_read": len(contents),
        "rows_inserted": inserted_count,
        "description": milvus.describe_collection(args.collection),
    }
    print(json.dumps(summary, indent=2, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
