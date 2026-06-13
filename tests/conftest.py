import os

import pytest

DEFAULT_ENV = {
    "LOG_LEVEL": "INFO",
    "LLM_SHARED_BASE_URL": "https://api.example.com/v1",
    "LLM_RESPONSE_MODEL_NAME": "test-response-model",
    "LLM_REASONING_MODEL_NAME": "test-reasoning-model",
    "LLM_SHARED_API_KEY": "test-key",
    "CONTEXT_COMPACTION_ENABLED": "true",
    "CONTEXT_COMPACTION_MODEL_NAME": "openrouter/qwen/qwen3.5-27b",
    "CONTEXT_COMPACTION_INTERVAL": "6",
    "CONTEXT_COMPACTION_OVERLAP": "2",
    "CONTEXT_COMPACTION_CUSTOM_LLM_PROVIDER": "openai",
    "CONTEXT_COMPACTION_ENABLE_THINKING": "true",
    "CONTEXT_COMPACTION_REASONING_EFFORT": "high",
    "GG_ADK_POSTGRES_HOST": "localhost",
    "GG_ADK_POSTGRES_PORT": "5432",
    "GG_ADK_POSTGRES_USER": "ggadk_user",
    "GG_ADK_POSTGRES_PASSWORD": "ggadk_password",
    "GG_ADK_POSTGRES_DB": "ggadk_db",
    "AGENTOPS_API_KEY": "disabled-for-tests",
    "AGENTOPS_API_ENDPOINT": "https://agentops.example.com",
    "AGENTOPS_APP_URL": "https://app.agentops.example.com",
    "AGENTOPS_EXPORTER_ENDPOINT": "https://exporter.agentops.example.com",
    "MILVUS_HOST": "localhost",
    "MILVUS_PORT": "19530",
    "MILVUS_USER": "",
    "MILVUS_PASSWORD": "",
    "MILVUS_DB_NAME": "test_milvus_db",
    "EMBEDDING_BASE_URL": "https://embedding.example.com/v1",
    "EMBEDDING_MODEL_NAME": "test-embedding-model",
    "EMBEDDING_API_KEY": "test-embedding-key",
    "EMBEDDING_DIMENSION": "1024",
    "CHUNKER_CHUNK_SIZE": "500",
    "CHUNKER_CHUNK_OVERLAP": "50",
    "CHUNKER_MODEL_NAME": "gpt-4o-mini",
    "RERANKER_BASE_URL": "https://reranker.example.com/v1/inference",
    "RERANKER_API_KEY": "test-reranker-key",
    "RERANKER_MODEL_NAME": "test-reranker-model",
    "RERANKER_TOP_N": "5",
    "REDIS_HOST": "localhost",
    "REDIS_PORT": "6379",
    "REDIS_DB": "0",
    "REDIS_PASSWORD": "",
    "REDIS_PREFIX": "test",
    "REDIS_MAX_CONNECTIONS": "10",
    "CONVERSATION_STATE_TTL_SECONDS": "21600",
    "STAGE_DETECTOR_DMN_URL": "https://dmn.example.com/stage_detector",
}


for key, value in DEFAULT_ENV.items():
    os.environ.setdefault(key, value)


@pytest.fixture(autouse=True)
def _disable_app_data_client_bootstrap(monkeypatch):
    import main

    monkeypatch.setattr(main, "initialize_shared_data_clients", lambda: None, raising=False)
    monkeypatch.setattr(main, "close_shared_data_clients", lambda: None, raising=False)
