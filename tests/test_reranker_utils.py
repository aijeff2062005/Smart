from unittest.mock import MagicMock, patch

import pytest

from src.utils.reranker_utils import DeepInfraReranker


@pytest.fixture
def mock_settings():
    with patch("src.utils.reranker_utils.get_settings") as mock:
        mock.return_value.reranker.base_url = "https://api.deepinfra.com/v1/inference"
        mock.return_value.reranker.api_key = "fake_key"
        mock.return_value.reranker.model_name = "Qwen/Qwen3-Reranker-8B"
        mock.return_value.reranker.top_n = 5
        yield mock


def test_deepinfra_reranker_call_api(mock_settings):
    reranker = DeepInfraReranker()

    query = "Học phí ngành CNTT?"
    documents = ["Học phí CNTT là 30 triệu.", "Ngành sư phạm miễn học phí."]

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"scores": [0.9, 0.1]}

    with patch("requests.post", return_value=mock_response) as mock_post:
        results = reranker._call_provider_api(query, documents)

        assert len(results) == 2
        assert results[0]["index"] == 0
        assert results[0]["relevance_score"] == 0.9
        assert results[1]["index"] == 1
        assert results[1]["relevance_score"] == 0.1

        # Verify call arguments
        args, kwargs = mock_post.call_args
        assert args[0] == "https://api.deepinfra.com/v1/inference/Qwen/Qwen3-Reranker-8B"
        assert kwargs["json"]["queries"] == [query]
        assert kwargs["json"]["documents"] == documents


def test_rerank_documents_with_threshold(mock_settings):
    reranker = DeepInfraReranker()

    query = "test"
    docs = [{"content": "doc1", "id": 1}, {"content": "doc2", "id": 2}]

    # Mock lower level API call
    with patch.object(DeepInfraReranker, "_call_provider_api") as mock_api:
        mock_api.return_value = [
            {"index": 0, "relevance_score": 0.8},
            {"index": 1, "relevance_score": 0.2},
        ]

        # Test with threshold 0.5
        results = reranker.rerank_documents(query, docs, threshold=0.5)

        assert len(results) == 1
        assert results[0]["id"] == 1
        assert results[0]["relevance_score"] == 0.8
