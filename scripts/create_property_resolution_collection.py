import argparse
import json
import logging
import sys
from pathlib import Path

from pymilvus import CollectionSchema, DataType, FieldSchema, MilvusClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.configs.config import get_settings  # noqa: E402
from src.utils.milvus_utils import MilvusUtils  # noqa: E402

logger = logging.getLogger(__name__)

COLLECTION_NAME = "property_resolution"
ADDRESS_TEXT_FIELDS: tuple[tuple[str, int], ...] = (
    ("province_name", 255),
    ("district_name", 255),
    ("ward_name", 255),
    ("street_name", 512),
    ("street_number", 255),
    ("full_address", 1024),
)


def build_address_text_field(name: str, max_length: int) -> FieldSchema:
    """Build a VARCHAR field configured for full-text search."""
    return FieldSchema(
        name=name,
        dtype=DataType.VARCHAR,
        max_length=max_length,
        enable_analyzer=True,
        enable_match=True,
    )


def build_schema(embedding_dim: int) -> CollectionSchema:
    """Build the Milvus schema for property candidate resolution."""
    return CollectionSchema(
        fields=[
            FieldSchema(name="id", dtype=DataType.VARCHAR, max_length=128, is_primary=True, auto_id=False),
            FieldSchema(name="lead_id", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="source", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="lead_type", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="listing_type", dtype=DataType.VARCHAR, max_length=128),
            FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=1024),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=8192),
            FieldSchema(name="property_category", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="house_type", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="apartment_type", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="land_type", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="commercial_type", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="latitude", dtype=DataType.DOUBLE),
            FieldSchema(name="longitude", dtype=DataType.DOUBLE),
            FieldSchema(name="project_name", dtype=DataType.VARCHAR, max_length=512),
            *[build_address_text_field(name=name, max_length=max_length) for name, max_length in ADDRESS_TEXT_FIELDS],
            FieldSchema(name="price", dtype=DataType.INT64),
            FieldSchema(name="size", dtype=DataType.DOUBLE),
            FieldSchema(name="floors", dtype=DataType.INT64),
            FieldSchema(name="bedrooms", dtype=DataType.INT64),
            FieldSchema(name="bathrooms", dtype=DataType.INT64),
            FieldSchema(name="reception_rooms", dtype=DataType.INT64),
            FieldSchema(name="dining_rooms", dtype=DataType.INT64),
            FieldSchema(name="furnishing_status", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="property_direction", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="balcony_direction", dtype=DataType.VARCHAR, max_length=255),
            FieldSchema(name="food_poi_count", dtype=DataType.INT64),
            FieldSchema(name="food_poi", dtype=DataType.JSON),
            FieldSchema(name="religious_poi_count", dtype=DataType.INT64),
            FieldSchema(name="religious_poi", dtype=DataType.JSON),
            FieldSchema(name="finance_poi_count", dtype=DataType.INT64),
            FieldSchema(name="finance_poi", dtype=DataType.JSON),
            FieldSchema(name="healthcare_poi_count", dtype=DataType.INT64),
            FieldSchema(name="healthcare_poi", dtype=DataType.JSON),
            FieldSchema(name="retail_poi_count", dtype=DataType.INT64),
            FieldSchema(name="retail_poi", dtype=DataType.JSON),
            FieldSchema(name="public_services_poi_count", dtype=DataType.INT64),
            FieldSchema(name="public_services_poi", dtype=DataType.JSON),
            FieldSchema(name="police_station_poi_count", dtype=DataType.INT64),
            FieldSchema(name="police_station_poi", dtype=DataType.JSON),
            FieldSchema(name="education_poi_count", dtype=DataType.INT64),
            FieldSchema(name="education_poi", dtype=DataType.JSON),
            FieldSchema(name="entertainment_poi_count", dtype=DataType.INT64),
            FieldSchema(name="entertainment_poi", dtype=DataType.JSON),
            FieldSchema(name="leisure_poi_count", dtype=DataType.INT64),
            FieldSchema(name="leisure_poi", dtype=DataType.JSON),
            FieldSchema(name="transport_poi_count", dtype=DataType.INT64),
            FieldSchema(name="transport_poi", dtype=DataType.JSON),
            FieldSchema(name="legal_information", dtype=DataType.VARCHAR, max_length=1024),
            FieldSchema(name="attachments", dtype=DataType.JSON),
            FieldSchema(name="embedding_text", dtype=DataType.VARCHAR, max_length=16384),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=embedding_dim),
        ],
        description="Property resolution vectors for retrieving potential listing ids before Postgres detail lookup.",
        enable_dynamic_field=False,
    )


def build_index_params(utils: MilvusUtils) -> object:
    """Build the vector index configuration."""
    index_params = utils.client.prepare_index_params()
    for field_name, _ in ADDRESS_TEXT_FIELDS:
        index_params.add_index(field_name=field_name, index_type="INVERTED")
    index_params.add_index(
        field_name="embedding",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 16, "efConstruction": 200},
    )
    return index_params


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create the Milvus collection 'property_resolution'.")
    parser.add_argument(
        "--dim",
        type=int,
        default=get_settings().embedding_dimension,
        help="Embedding dimension for the FLOAT_VECTOR field. Defaults to EMBEDDING_DIMENSION.",
    )
    parser.add_argument(
        "--drop-existing",
        action="store_true",
        help="Drop the existing collection before recreating it.",
    )
    parser.add_argument(
        "--load",
        action="store_true",
        help="Load the collection into memory after creation.",
    )
    parser.add_argument(
        "--create-db-if-missing",
        action="store_true",
        help="Create the configured Milvus database first if it does not exist.",
    )
    return parser.parse_args()


def create_bootstrap_client() -> MilvusClient:
    """Create a Milvus client without selecting a database."""
    settings = get_settings()
    if settings.milvus_user and settings.milvus_password:
        return MilvusClient(
            uri=settings.milvus_uri,
            user=settings.milvus_user,
            password=settings.milvus_password,
        )
    return MilvusClient(uri=settings.milvus_uri)


def ensure_database_exists(create_if_missing: bool) -> None:
    """Create the configured Milvus database if requested and missing."""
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


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s | %(name)s | %(message)s")

    args = parse_args()
    ensure_database_exists(create_if_missing=args.create_db_if_missing)
    utils = MilvusUtils()

    if args.drop_existing and utils.has_collection(COLLECTION_NAME):
        logger.info("Dropping existing collection '%s'...", COLLECTION_NAME)
        utils.drop_collection(COLLECTION_NAME)

    schema = build_schema(args.dim)
    index_params = build_index_params(utils)

    utils.create_collection_with_schema(
        collection_name=COLLECTION_NAME,
        schema=schema,
        index_params=index_params,
    )

    if args.load:
        utils.load_collection(COLLECTION_NAME)

    description = utils.describe_collection(COLLECTION_NAME)
    print(json.dumps(description, indent=2, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
