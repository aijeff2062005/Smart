import logging
from typing import Any

from pymilvus import CollectionSchema, MilvusClient

from src.databases.milvus_client import get_milvus_client

logger = logging.getLogger(__name__)

_DEFAULT_BATCH_SIZE = 1000


class MilvusUtils:
    """Generic utility class for Milvus vector database operations.

    Provides a schema-agnostic abstraction layer for connection health,
    collection management, index management, data insertion, vector search,
    and query/delete operations. Designed for reuse across multiple
    collections with different schemas.
    """

    def __init__(self, client: MilvusClient | None = None):
        self.client = client or get_milvus_client()

    # ------------------------------------------------------------------
    # Connection Health
    # ------------------------------------------------------------------

    def check_connection(self) -> bool:
        """Verify that the Milvus connection is alive.

        Returns:
            True if the server responds, False otherwise.
        """
        try:
            self.client.list_collections()
            return True
        except Exception as exc:
            logger.warning(f"Milvus connection check failed: {exc}")
            return False

    # ------------------------------------------------------------------
    # Collection Management
    # ------------------------------------------------------------------

    def has_collection(self, collection_name: str) -> bool:
        """Check whether a collection exists."""
        return self.client.has_collection(collection_name=collection_name)

    def create_collection_if_not_exists(
        self, collection_name: str, dimension: int, metric_type: str = "COSINE"
    ) -> None:
        """Create a collection using the simplified MilvusClient API.

        Sets up a basic collection with default ``id`` and ``vector`` fields.
        For collections with custom schemas, use ``create_collection_with_schema``.
        """
        if self.has_collection(collection_name):
            logger.info(f"Collection '{collection_name}' already exists.")
            return

        logger.info(f"Creating collection '{collection_name}' with dimension {dimension}...")
        self.client.create_collection(
            collection_name=collection_name,
            dimension=dimension,
            metric_type=metric_type,
        )
        logger.info(f"Successfully created collection '{collection_name}'.")

    def create_collection_with_schema(
        self,
        collection_name: str,
        schema: CollectionSchema,
        index_params: Any = None,
    ) -> None:
        """Create a collection with a custom schema and optional index parameters.

        Supports fully-typed field definitions, ARRAY fields, nullable fields,
        and custom vector index configurations (e.g. HNSW).

        The operation is idempotent — if the collection already exists it is skipped.

        Args:
            collection_name: Name of the collection to create.
            schema: A pymilvus ``CollectionSchema`` defining all fields.
            index_params: Optional index parameters from
                ``MilvusClient.prepare_index_params()``.
        """
        if self.has_collection(collection_name):
            logger.info(f"Collection '{collection_name}' already exists. Skipping creation.")
            return

        logger.info(f"Creating collection '{collection_name}' with custom schema...")
        self.client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
        )
        logger.info(f"Successfully created collection '{collection_name}'.")

    def drop_collection(self, collection_name: str) -> None:
        """Drop a collection if it exists."""
        if self.has_collection(collection_name):
            self.client.drop_collection(collection_name=collection_name)
            logger.info(f"Dropped collection '{collection_name}'.")
        else:
            logger.warning(f"Collection '{collection_name}' does not exist.")

    def load_collection(self, collection_name: str) -> None:
        """Load a collection into memory for search and query operations."""
        try:
            self.client.load_collection(collection_name=collection_name)
            logger.info(f"Collection '{collection_name}' loaded into memory.")
        except Exception as exc:
            logger.error(f"Failed to load collection '{collection_name}': {exc}")
            raise

    def release_collection(self, collection_name: str) -> None:
        """Release a collection from memory to free resources."""
        try:
            self.client.release_collection(collection_name=collection_name)
            logger.info(f"Collection '{collection_name}' released from memory.")
        except Exception as exc:
            logger.error(f"Failed to release collection '{collection_name}': {exc}")
            raise

    def describe_collection(self, collection_name: str) -> dict[str, Any]:
        """Return metadata describing the specified collection.

        Returns:
            A dict containing collection information such as schema,
            number of entities, and consistency level.
        """
        try:
            return self.client.describe_collection(collection_name=collection_name)
        except Exception as exc:
            logger.error(f"Failed to describe collection '{collection_name}': {exc}")
            raise

    # ------------------------------------------------------------------
    # Index Management
    # ------------------------------------------------------------------

    def create_index(
        self,
        collection_name: str,
        field_name: str,
        index_params: dict[str, Any],
    ) -> None:
        """Create a vector index on the specified field.

        Args:
            collection_name: Target collection.
            field_name: The vector field to index.
            index_params: Index configuration, e.g.::

                {
                    "index_type": "HNSW",
                    "metric_type": "COSINE",
                    "params": {"M": 16, "efConstruction": 200},
                }
        """
        try:
            prepared = self.client.prepare_index_params()
            prepared.add_index(
                field_name=field_name,
                index_type=index_params.get("index_type", "HNSW"),
                metric_type=index_params.get("metric_type", "COSINE"),
                params=index_params.get("params", {}),
            )
            self.client.create_index(
                collection_name=collection_name,
                index_params=prepared,
            )
            logger.info(f"Created index on '{field_name}' in collection '{collection_name}'.")
        except Exception as exc:
            logger.error(f"Failed to create index on '{field_name}' in collection '{collection_name}': {exc}")
            raise

    def has_index(self, collection_name: str, field_name: str) -> bool:
        """Check whether an index exists on the given field.

        Returns:
            True if at least one index exists on the field, False otherwise.
        """
        try:
            indexes = self.client.list_indexes(collection_name=collection_name)
            return field_name in indexes
        except Exception as exc:
            logger.error(f"Failed to check index on '{field_name}' in collection '{collection_name}': {exc}")
            raise

    def drop_index(self, collection_name: str, field_name: str) -> None:
        """Drop the index on the specified field."""
        try:
            self.client.drop_index(
                collection_name=collection_name,
                index_name=field_name,
            )
            logger.info(f"Dropped index on '{field_name}' in collection '{collection_name}'.")
        except Exception as exc:
            logger.error(f"Failed to drop index on '{field_name}' in collection '{collection_name}': {exc}")
            raise

    # ------------------------------------------------------------------
    # Data Insertion
    # ------------------------------------------------------------------

    def insert_data(self, collection_name: str, data: list[dict[str, Any]]) -> dict[str, Any]:
        """Insert records into the specified collection.

        Args:
            collection_name: Target collection.
            data: List of dicts — each dict maps field names to values.
        """
        try:
            result = self.client.insert(collection_name=collection_name, data=data)
            logger.info(f"Inserted {len(data)} entities into '{collection_name}'.")
            return result
        except Exception as exc:
            logger.error(f"Failed to insert data into '{collection_name}': {exc}")
            raise

    def batch_insert(
        self,
        collection_name: str,
        data: list[dict[str, Any]],
        batch_size: int = _DEFAULT_BATCH_SIZE,
    ) -> list[dict[str, Any]]:
        """Insert records in fixed-size batches to avoid memory issues.

        Args:
            collection_name: Target collection.
            data: Full list of records.
            batch_size: Number of records per batch (default 1000).

        Returns:
            A list of insert results, one per batch.
        """
        results: list[dict[str, Any]] = []
        total = len(data)

        for start in range(0, total, batch_size):
            batch = data[start : start + batch_size]
            result = self.insert_data(collection_name, batch)
            results.append(result)
            logger.debug(
                f"Batch insert progress: {min(start + batch_size, total)}/{total} entities into '{collection_name}'."
            )

        logger.info(
            f"Batch insert completed: {total} entities into '{collection_name}' across {len(results)} batch(es)."
        )
        return results

    def flush_collection(self, collection_name: str) -> None:
        """Flush a collection to persist inserted data to storage."""
        try:
            self.client.flush(collection_name=collection_name)
            logger.info(f"Flushed collection '{collection_name}'.")
        except Exception as exc:
            logger.error(f"Failed to flush collection '{collection_name}': {exc}")
            raise

    # ------------------------------------------------------------------
    # Vector Search
    # ------------------------------------------------------------------

    def search_vectors(
        self,
        collection_name: str,
        query_vectors: list[list[float]],
        limit: int = 5,
        output_fields: list[str] | None = None,
        filter_expr: str = "",
        search_params: dict[str, Any] | None = None,
        anns_field: str = "vector",
    ) -> list[list[dict[str, Any]]]:
        """Search for similar vectors in the specified collection.

        Args:
            collection_name: Target collection.
            query_vectors: List of query embedding vectors.
            limit: Maximum number of results per query vector (top_k).
            output_fields: Fields to include in results.
            filter_expr: Boolean filter expression, e.g.
                ``'university_code == "HCMUT"'``.
            search_params: Optional search tuning parameters, e.g.
                ``{"metric_type": "COSINE", "params": {"ef": 64}}``.
            anns_field: Name of the vector field to search against.
        """
        try:
            return self.client.search(
                collection_name=collection_name,
                data=query_vectors,
                limit=limit,
                output_fields=output_fields,
                filter=filter_expr,
                search_params=search_params,
                anns_field=anns_field,
            )
        except Exception as exc:
            logger.error(f"Error searching in '{collection_name}': {exc}")
            raise

    # ------------------------------------------------------------------
    # Query / Delete Utilities
    # ------------------------------------------------------------------

    def query_by_filter(
        self,
        collection_name: str,
        filter_expr: str,
        output_fields: list[str] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve records matching a boolean filter expression.

        Args:
            collection_name: Target collection.
            filter_expr: Boolean expression, e.g. ``'status == "active"'``.
            output_fields: Fields to include in results.
            limit: Maximum number of records to return.
        """
        try:
            return self.client.query(
                collection_name=collection_name,
                filter=filter_expr,
                output_fields=output_fields,
                limit=limit,
            )
        except Exception as exc:
            logger.error(f"Error querying '{collection_name}' with filter '{filter_expr}': {exc}")
            raise

    def get_by_primary_key(
        self,
        collection_name: str,
        ids: list[Any],
        output_fields: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve records by their primary key values.

        Args:
            collection_name: Target collection.
            ids: List of primary key values.
            output_fields: Fields to include in results.
        """
        try:
            return self.client.get(
                collection_name=collection_name,
                ids=ids,
                output_fields=output_fields,
            )
        except Exception as exc:
            logger.error(f"Error getting entities by PK from '{collection_name}': {exc}")
            raise

    def delete_data(self, collection_name: str, filter_expr: str) -> dict[str, Any]:
        """Delete records matching a filter expression.

        Args:
            collection_name: Target collection.
            filter_expr: Boolean expression, e.g. ``'id in [1, 2]'``.
        """
        try:
            result = self.client.delete(collection_name=collection_name, filter=filter_expr)
            logger.info(f"Deleted entities from '{collection_name}' matching filter: {filter_expr}.")
            return result
        except Exception as exc:
            logger.error(f"Error deleting data from '{collection_name}': {exc}")
            raise
