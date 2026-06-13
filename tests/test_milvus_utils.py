import time

import pytest

from src.utils.milvus_utils import MilvusUtils

_TEST_COLLECTION = "test_collection_for_utils"
_DIMENSION = 4


@pytest.fixture
def milvus_utils():
    """Provide a MilvusUtils instance with automatic cleanup."""
    utils = MilvusUtils()
    utils.drop_collection(_TEST_COLLECTION)
    yield utils
    utils.drop_collection(_TEST_COLLECTION)


# ------------------------------------------------------------------
# Connection health
# ------------------------------------------------------------------


def test_check_connection(milvus_utils: MilvusUtils):
    """Connection check should return True when Milvus is reachable."""
    assert milvus_utils.check_connection() is True


# ------------------------------------------------------------------
# Collection management
# ------------------------------------------------------------------


def test_create_and_has_collection(milvus_utils: MilvusUtils):
    """has_collection should return True after collection creation."""
    assert milvus_utils.has_collection(_TEST_COLLECTION) is False

    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)

    assert milvus_utils.has_collection(_TEST_COLLECTION) is True


def test_create_collection_idempotent(milvus_utils: MilvusUtils):
    """Creating a collection that already exists should not raise."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)

    assert milvus_utils.has_collection(_TEST_COLLECTION) is True


def test_describe_collection(milvus_utils: MilvusUtils):
    """describe_collection should return metadata about the collection."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)

    description = milvus_utils.describe_collection(_TEST_COLLECTION)

    assert isinstance(description, dict)
    assert description.get("collection_name") == _TEST_COLLECTION


def test_drop_collection(milvus_utils: MilvusUtils):
    """Dropping an existing collection should remove it."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    assert milvus_utils.has_collection(_TEST_COLLECTION) is True

    milvus_utils.drop_collection(_TEST_COLLECTION)

    assert milvus_utils.has_collection(_TEST_COLLECTION) is False


def test_drop_nonexistent_collection(milvus_utils: MilvusUtils):
    """Dropping a non-existent collection should not raise."""
    milvus_utils.drop_collection("nonexistent_collection_xyz")


# ------------------------------------------------------------------
# Data insertion
# ------------------------------------------------------------------

_SAMPLE_DATA = [
    {"id": 1, "vector": [0.1, 0.2, 0.3, 0.4], "text": "document one"},
    {"id": 2, "vector": [0.4, 0.3, 0.2, 0.1], "text": "document two"},
    {"id": 3, "vector": [0.1, 0.1, 0.1, 0.1], "text": "document three"},
]


def test_insert_data(milvus_utils: MilvusUtils):
    """insert_data should return insert_count equal to number of records."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)

    result = milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)

    assert result.get("insert_count") == len(_SAMPLE_DATA)


def test_batch_insert(milvus_utils: MilvusUtils):
    """batch_insert should handle data in chunks and return one result per batch."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)

    results = milvus_utils.batch_insert(_TEST_COLLECTION, _SAMPLE_DATA, batch_size=2)

    assert len(results) == 2  # ceil(3 / 2) = 2 batches
    total_inserted = sum(r.get("insert_count", 0) for r in results)
    assert total_inserted == len(_SAMPLE_DATA)


# ------------------------------------------------------------------
# Vector search
# ------------------------------------------------------------------


def test_search_vectors(milvus_utils: MilvusUtils):
    """search_vectors should return the most similar result."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)
    time.sleep(1)

    results = milvus_utils.search_vectors(
        collection_name=_TEST_COLLECTION,
        query_vectors=[[0.1, 0.2, 0.3, 0.4]],
        limit=1,
        output_fields=["text"],
    )

    assert len(results) == 1
    assert len(results[0]) == 1
    assert results[0][0]["entity"]["text"] == "document one"


def test_search_vectors_with_filter(milvus_utils: MilvusUtils):
    """search_vectors should respect filter expressions."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)
    time.sleep(1)

    results = milvus_utils.search_vectors(
        collection_name=_TEST_COLLECTION,
        query_vectors=[[0.1, 0.2, 0.3, 0.4]],
        limit=10,
        output_fields=["text"],
        filter_expr='text == "document two"',
    )

    assert len(results[0]) == 1
    assert results[0][0]["entity"]["text"] == "document two"


# ------------------------------------------------------------------
# Query / Delete utilities
# ------------------------------------------------------------------


def test_query_by_filter(milvus_utils: MilvusUtils):
    """query_by_filter should return matching records."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)
    time.sleep(1)

    results = milvus_utils.query_by_filter(
        collection_name=_TEST_COLLECTION,
        filter_expr="id in [1, 3]",
        output_fields=["text"],
    )

    assert len(results) == 2
    texts = {r["text"] for r in results}
    assert texts == {"document one", "document three"}


def test_get_by_primary_key(milvus_utils: MilvusUtils):
    """get_by_primary_key should retrieve specific entities."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)
    time.sleep(1)

    results = milvus_utils.get_by_primary_key(
        collection_name=_TEST_COLLECTION,
        ids=[2],
        output_fields=["text"],
    )

    assert len(results) == 1
    assert results[0]["text"] == "document two"


def test_delete_data(milvus_utils: MilvusUtils):
    """delete_data should remove matching entities."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.insert_data(_TEST_COLLECTION, _SAMPLE_DATA)
    time.sleep(1)

    milvus_utils.delete_data(_TEST_COLLECTION, filter_expr="id in [1, 2]")

    time.sleep(1)
    results = milvus_utils.search_vectors(
        collection_name=_TEST_COLLECTION,
        query_vectors=[[0.1, 0.2, 0.3, 0.4]],
        limit=10,
        output_fields=["text"],
    )

    assert len(results[0]) == 1
    assert results[0][0]["entity"]["text"] == "document three"


def test_search_on_dropped_collection_raises(milvus_utils: MilvusUtils):
    """Searching on a dropped collection should raise an exception."""
    milvus_utils.create_collection_if_not_exists(_TEST_COLLECTION, _DIMENSION)
    milvus_utils.drop_collection(_TEST_COLLECTION)

    with pytest.raises(Exception):
        milvus_utils.search_vectors(
            _TEST_COLLECTION,
            query_vectors=[[0.1, 0.2, 0.3, 0.4]],
            limit=1,
        )
