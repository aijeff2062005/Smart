import pytest

from src.utils.embedder_utils import Embedder


def test_embedder_basic_operations():
    """Test basic text embedding operations using Embedder."""

    embedder = Embedder()

    # 1. Get dimension test
    dimension = embedder.get_dimension()
    assert dimension > 0, "Dimension should be a positive integer"
    assert dimension == embedder.dimensions, "Returned dimension should match configured dimensions"

    # 2. Test Single Text Embedding
    text = "This is a test document for embedding."
    single_embedding = embedder.embed(text)

    # Assert basic properties of single embedding
    assert isinstance(single_embedding, list)
    assert len(single_embedding) == dimension
    assert isinstance(single_embedding[0], float)

    # 3. Test Batch Text Embedding
    texts = [
        "document one test",
        "document two test",
        "document three test",
        "   ",  # Blank text to test empty handling logic
        "",  # Empty string
    ]
    batch_embeddings = embedder.embed_batch(texts)

    # Assert batch results match input length
    assert len(batch_embeddings) == 5

    # Valid documents should have embeddings of correct dimension
    for i in range(3):
        assert isinstance(batch_embeddings[i], list)
        assert len(batch_embeddings[i]) == dimension
        assert isinstance(batch_embeddings[i][0], float)

    # Empty documents should return an empty list
    assert batch_embeddings[3] == []
    assert batch_embeddings[4] == []

    # 4. Test Error Handling for Invalid Single Embed
    with pytest.raises(ValueError, match="Cannot embed empty text"):
        embedder.embed("")

    with pytest.raises(ValueError, match="Cannot embed empty text"):
        embedder.embed("   ")
