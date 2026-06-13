from functools import lru_cache

from pydantic import AliasChoices, Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    """LLM configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    base_url: str = Field(
        default=...,
        validation_alias=AliasChoices("LLM_SHARED_BASE_URL", "LLM_BASE_URL"),
    )
    response_model_name: str = Field(
        default=...,
        validation_alias=AliasChoices("LLM_RESPONSE_MODEL_NAME", "LLM_MODEL_NAME"),
    )
    reasoning_model_name: str = Field(
        default=...,
        validation_alias=AliasChoices("LLM_REASONING_MODEL_NAME", "LLM_MODEL_NAME"),
    )
    api_key: str = Field(
        default=...,
        validation_alias=AliasChoices("LLM_SHARED_API_KEY", "LLM_API_KEY"),
    )
    username_moderation_model_name: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_USERNAME_MODERATION_MODEL_NAME"),
    )
    broker_question_classifier_model_name: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_BROKER_QUESTION_CLASSIFIER_MODEL_NAME"),
    )

    @field_validator("base_url", "response_model_name", "reasoning_model_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    def get_model_name(self, purpose: str) -> str:
        if purpose == "response":
            return self.response_model_name
        if purpose == "reasoning":
            return self.reasoning_model_name
        if purpose == "username_moderation":
            return self.username_moderation_model_name or self.response_model_name
        if purpose == "broker_question_classifier":
            return self.broker_question_classifier_model_name or self.response_model_name
        raise ValueError(f"Unsupported LLM purpose: {purpose}")


class ContextCompactionSettings(BaseSettings):
    """Configuration for ADK context compaction."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    enabled: bool = Field(default=True, alias="CONTEXT_COMPACTION_ENABLED")
    model_name: str = Field(
        default="openrouter/qwen/qwen3.5-27b",
        alias="CONTEXT_COMPACTION_MODEL_NAME",
    )
    compaction_interval: int = Field(default=6, alias="CONTEXT_COMPACTION_INTERVAL")
    overlap_size: int = Field(default=2, alias="CONTEXT_COMPACTION_OVERLAP")
    custom_llm_provider: str = Field(default="openai", alias="CONTEXT_COMPACTION_CUSTOM_LLM_PROVIDER")
    enable_thinking: bool = Field(default=True, alias="CONTEXT_COMPACTION_ENABLE_THINKING")
    reasoning_effort: str = Field(default="high", alias="CONTEXT_COMPACTION_REASONING_EFFORT")

    @field_validator("model_name", "custom_llm_provider", "reasoning_effort")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("compaction_interval")
    @classmethod
    def validate_compaction_interval(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("CONTEXT_COMPACTION_INTERVAL must be greater than 0")
        return v

    @field_validator("overlap_size")
    @classmethod
    def validate_overlap_size(cls, v: int) -> int:
        if v < 0:
            raise ValueError("CONTEXT_COMPACTION_OVERLAP must be non-negative")
        return v

    @field_validator("reasoning_effort")
    @classmethod
    def validate_reasoning_effort(cls, v: str) -> str:
        allowed_values = {"xhigh", "high", "medium", "low", "minimal", "none"}
        normalized = v.strip().lower()
        if normalized not in allowed_values:
            raise ValueError(
                "CONTEXT_COMPACTION_REASONING_EFFORT must be one of: xhigh, high, medium, low, minimal, none"
            )
        return normalized


class EmbeddingSettings(BaseSettings):
    """Embedding configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    base_url: str = Field(default=..., alias="EMBEDDING_BASE_URL")
    model_name: str = Field(default=..., alias="EMBEDDING_MODEL_NAME")
    api_key: str = Field(default=..., alias="EMBEDDING_API_KEY")
    dimension: int = Field(default=..., alias="EMBEDDING_DIMENSION")

    @field_validator("base_url", "model_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("dimension")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("EMBEDDING_DIMENSION must be greater than 0")
        return v


class ChunkerSettings(BaseSettings):
    """Chunker configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    chunk_size: int = Field(default=..., alias="CHUNKER_CHUNK_SIZE")
    chunk_overlap: int = Field(default=..., alias="CHUNKER_CHUNK_OVERLAP")
    model_name: str = Field(default=..., alias="CHUNKER_MODEL_NAME")

    @field_validator("model_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("chunk_size", "chunk_overlap")
    @classmethod
    def validate_positive_ints(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if info.field_name == "chunk_size" and v <= 0:
            raise ValueError("CHUNKER_CHUNK_SIZE must be greater than 0")
        if info.field_name == "chunk_overlap" and v < 0:
            raise ValueError("CHUNKER_CHUNK_OVERLAP must be non-negative")
        return v


class AgentOpsSettings(BaseSettings):
    """AgentOps configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    api_key: str = Field(default=..., alias="AGENTOPS_API_KEY")
    endpoint: str = Field(default=..., alias="AGENTOPS_API_ENDPOINT")
    app_url: str = Field(default=..., alias="AGENTOPS_APP_URL")
    exporter_endpoint: str = Field(default=..., alias="AGENTOPS_EXPORTER_ENDPOINT")

    @field_validator("api_key", "endpoint", "app_url", "exporter_endpoint")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v


class MilvusSettings(BaseSettings):
    """Milvus configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default=..., alias="MILVUS_HOST")
    port: int = Field(default=..., alias="MILVUS_PORT")
    user: str | None = Field(default=None, alias="MILVUS_USER")
    password: str | None = Field(default=None, alias="MILVUS_PASSWORD")
    db_name: str = Field(default=..., alias="MILVUS_DB_NAME")

    @computed_field
    @property
    def uri(self) -> str:
        """Computed URI from host and port."""
        if self.host.startswith("http://") or self.host.startswith("https://"):
            return f"{self.host}:{self.port}"
        return f"http://{self.host}:{self.port}"

    @field_validator("host", "db_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("port")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("MILVUS_PORT must be greater than 0")
        return v


class RagSettings(BaseSettings):
    """RAG retrieval configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    property_resolution_collection: str = Field(
        default="property_resolution_smartland",
        alias="RAG_PROPERTY_RESOLUTION_COLLECTION",
    )
    property_detail_candidate_limit: int = Field(
        default=3,
        alias="RAG_PROPERTY_DETAIL_CANDIDATE_LIMIT",
    )
    property_detail_semantic_score_threshold: float = Field(
        default=0.6,
        alias="RAG_PROPERTY_DETAIL_SEMANTIC_SCORE_THRESHOLD",
    )
    buyer_matching_candidate_limit: int = Field(
        default=5,
        alias="RAG_BUYER_MATCHING_CANDIDATE_LIMIT",
    )
    buyer_matching_semantic_score_threshold: float = Field(
        default=0.5,
        alias="RAG_BUYER_MATCHING_SEMANTIC_SCORE_THRESHOLD",
    )
    market_insight_collection: str = Field(
        default="market_insight",
        alias="RAG_MARKET_INSIGHT_COLLECTION",
    )
    market_insight_candidate_limit: int = Field(
        default=10,
        alias="RAG_MARKET_INSIGHT_CANDIDATE_LIMIT",
    )
    market_insight_semantic_score_threshold: float = Field(
        default=0.5,
        alias="RAG_MARKET_INSIGHT_SEMANTIC_SCORE_THRESHOLD",
    )
    market_insight_fallback_candidate_count: int = Field(
        default=3,
        alias="RAG_MARKET_INSIGHT_FALLBACK_CANDIDATE_COUNT",
    )

    @field_validator("property_resolution_collection", "market_insight_collection")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator(
        "property_detail_candidate_limit",
        "buyer_matching_candidate_limit",
        "market_insight_candidate_limit",
        "market_insight_fallback_candidate_count",
    )
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError(f"{info.field_name} must be greater than 0")
        return v

    @field_validator(
        "property_detail_semantic_score_threshold",
        "buyer_matching_semantic_score_threshold",
        "market_insight_semantic_score_threshold",
    )
    @classmethod
    def validate_non_negative_float(cls, v: float, info) -> float:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v < 0:
            raise ValueError(f"{info.field_name} must be greater than or equal to 0")
        return v


class SummarizationAgentSettings(BaseSettings):
    """Configuration for the SummarizationAgent."""

    summarization_max_domains: int = Field(
        default=3,
        description="Maximum number of relevant domains to assign to a document",
        alias="SUMMARIZATION_MAX_DOMAINS",
    )
    summarization_max_keywords: int = Field(
        default=5,
        description="Maximum number of keywords to extract from a document",
        alias="SUMMARIZATION_MAX_KEYWORDS",
    )

    @field_validator("summarization_max_domains", "summarization_max_keywords")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("SUMMARIZATION_MAX_DOMAINS and SUMMARIZATION_MAX_KEYWORDS must be greater than 0")
        return v


class QueryExtractionAgentSettings(BaseSettings):
    """Configuration for the QueryExtractionAgent."""

    query_extraction_max_domains: int = Field(
        default=3,
        description="Maximum number of relevant domains to classify in a user query",
        alias="QUERY_EXTRACTION_MAX_DOMAINS",
    )
    query_extraction_max_keywords: int = Field(
        default=5,
        description="Maximum number of keywords to extract from a user query",
        alias="QUERY_EXTRACTION_MAX_KEYWORDS",
    )

    @field_validator("query_extraction_max_domains", "query_extraction_max_keywords")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("QUERY_EXTRACTION_MAX_DOMAINS and QUERY_EXTRACTION_MAX_KEYWORDS must be greater than 0")
        return v


class RerankerSettings(BaseSettings):
    """
    Configuration for the Reranker.

    NOTE:
    The reranker model should support multilingual semantic ranking
    (e.g. Vietnamese and English).
    Example models:
    - Qwen/Qwen3-Reranker-8B (DeepInfra)
    - BAAI/bge-reranker-v2-m3 (DeepInfra)
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    base_url: str = Field(default=..., alias="RERANKER_BASE_URL")
    api_key: str = Field(default=..., alias="RERANKER_API_KEY")
    model_name: str = Field(default=..., alias="RERANKER_MODEL_NAME")
    top_n: int = Field(default=..., alias="RERANKER_TOP_N")

    @field_validator("base_url", "model_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("top_n")
    @classmethod
    def validate_positive_int(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("RERANKER_TOP_N must be greater than 0")
        return v


class RedisSettings(BaseSettings):
    """Configuration for Redis."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default=..., alias="REDIS_HOST")
    port: int = Field(default=..., alias="REDIS_PORT")
    db: int = Field(default=0, alias="REDIS_DB")
    password: str | None = Field(default=None, alias="REDIS_PASSWORD")
    prefix: str = Field(default=..., alias="REDIS_PREFIX")
    max_connections: int = Field(default=..., alias="REDIS_MAX_CONNECTIONS")
    conversation_state_ttl_seconds: int = Field(
        default=21600,
        alias="CONVERSATION_STATE_TTL_SECONDS",
    )

    @field_validator("port", "db", "max_connections", "conversation_state_ttl_seconds")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v < 0:
            raise ValueError(f"{info.field_name} must be >= 0")
        return v


class StageDetectorSettings(BaseSettings):
    """Configuration for the external stage detector DMN endpoint."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    dmn_url: str = Field(default=..., alias="STAGE_DETECTOR_DMN_URL")

    @field_validator("dmn_url")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v


class PlaybookDMNSettings(BaseSettings):
    """Configuration for the external playbook DMN endpoint."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    dmn_url: str = Field(
        default="",
        validation_alias=AliasChoices("PLAYBOOK_DMN_URL"),
    )


class SegmentDMNSettings(BaseSettings):
    """Configuration for the external segment detector DMN endpoint."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    dmn_url: str = Field(
        default="",
        validation_alias=AliasChoices("SEGMENT_DETECTOR_DMN_URL"),
    )


class PropertyPostgresSettings(BaseSettings):
    """Configuration for the separate PostgreSQL instance reserved for property data access."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default=..., alias="PROPERTY_POSTGRES_HOST")
    port: int = Field(default=..., alias="PROPERTY_POSTGRES_PORT")
    user: str = Field(default=..., alias="PROPERTY_POSTGRES_USER")
    password: str = Field(default=..., alias="PROPERTY_POSTGRES_PASSWORD")
    db: str = Field(default=..., alias="PROPERTY_POSTGRES_DB")
    schema_name: str = Field(default="public", alias="PROPERTY_POSTGRES_SCHEMA")

    @computed_field
    @property
    def dsn(self) -> str:
        """Computed PostgreSQL DSN for the property data database."""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.db}"

    @field_validator("host", "user", "password", "db", "schema_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("port")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("PROPERTY_POSTGRES_PORT must be greater than 0")
        return v


class GGADKPostgresSettings(BaseSettings):
    """Configuration for the separate PostgreSQL instance reserved for Google ADK."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default=..., alias="GG_ADK_POSTGRES_HOST")
    port: int = Field(default=..., alias="GG_ADK_POSTGRES_PORT")
    user: str = Field(default=..., alias="GG_ADK_POSTGRES_USER")
    password: str = Field(default=..., alias="GG_ADK_POSTGRES_PASSWORD")
    db: str = Field(default=..., alias="GG_ADK_POSTGRES_DB")

    @computed_field
    @property
    def dsn(self) -> str:
        """Computed PostgreSQL DSN for the Google ADK database."""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.db}"

    @field_validator("host", "user", "password", "db")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        if not v or str(v).strip() == "":
            raise ValueError(f"{info.field_name} is required. Please set it in .env file.")
        return v

    @field_validator("port")
    @classmethod
    def validate_positive_int(cls, v: int, info) -> int:
        if v is None:
            raise ValueError(f"{info.field_name} is required.")
        if v <= 0:
            raise ValueError("GG_ADK_POSTGRES_PORT must be greater than 0")
        return v


class Settings(BaseSettings):
    """Application configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    llm: LLMSettings = Field(default_factory=LLMSettings)
    context_compaction: ContextCompactionSettings = Field(default_factory=ContextCompactionSettings)
    agentops: AgentOpsSettings = Field(default_factory=AgentOpsSettings)
    gg_adk_postgres: GGADKPostgresSettings = Field(default_factory=GGADKPostgresSettings)
    milvus: MilvusSettings = Field(default_factory=MilvusSettings)
    rag: RagSettings = Field(default_factory=RagSettings)
    summarization_agent: SummarizationAgentSettings = Field(default_factory=SummarizationAgentSettings)
    query_extraction_agent: QueryExtractionAgentSettings = Field(default_factory=QueryExtractionAgentSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    chunker: ChunkerSettings = Field(default_factory=ChunkerSettings)
    reranker: RerankerSettings = Field(default_factory=RerankerSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    stage_detector: StageDetectorSettings = Field(default_factory=StageDetectorSettings)
    playbook_dmn: PlaybookDMNSettings = Field(default_factory=PlaybookDMNSettings)
    segment_dmn: SegmentDMNSettings = Field(default_factory=SegmentDMNSettings)
    agent_x_first_contact_greeting_enabled: bool = Field(default=True, alias="AGENT_X_FIRST_CONTACT_GREETING_ENABLED")
    agent_x_greeting_on_connect_enabled: bool = Field(default=True, alias="AGENT_X_GREETING_ON_CONNECT_ENABLED")
    agent_x_greeting_llm_enabled: bool = Field(default=True, alias="AGENT_X_GREETING_LLM_ENABLED")
    agent_x_greeting_timezone: str = Field(default="Asia/Ho_Chi_Minh", alias="AGENT_X_GREETING_TIMEZONE")

    @property
    def embedding_base_url(self) -> str:
        return self.embedding.base_url

    @property
    def context_compaction_enabled(self) -> bool:
        return self.context_compaction.enabled

    @property
    def context_compaction_model_name(self) -> str:
        return self.context_compaction.model_name

    @property
    def context_compaction_interval(self) -> int:
        return self.context_compaction.compaction_interval

    @property
    def context_compaction_overlap(self) -> int:
        return self.context_compaction.overlap_size

    @property
    def context_compaction_custom_llm_provider(self) -> str:
        return self.context_compaction.custom_llm_provider

    @property
    def context_compaction_enable_thinking(self) -> bool:
        return self.context_compaction.enable_thinking

    @property
    def context_compaction_reasoning_effort(self) -> str:
        return self.context_compaction.reasoning_effort

    @property
    def embedding_api_key(self) -> str:
        return self.embedding.api_key

    @property
    def embedding_model_name(self) -> str:
        return self.embedding.model_name

    @property
    def embedding_dimension(self) -> int:
        return self.embedding.dimension

    @property
    def chunker_chunk_size(self) -> int:
        return self.chunker.chunk_size

    @property
    def chunker_chunk_overlap(self) -> int:
        return self.chunker.chunk_overlap

    @property
    def chunker_model_name(self) -> str:
        return self.chunker.model_name

    @property
    def reranker_base_url(self) -> str:
        return self.reranker.base_url

    @property
    def reranker_api_key(self) -> str:
        return self.reranker.api_key

    @property
    def reranker_model_name(self) -> str:
        return self.reranker.model_name

    @property
    def reranker_top_n(self) -> int:
        return self.reranker.top_n

    @property
    def summarization_max_domains(self) -> int:
        return self.summarization_agent.summarization_max_domains

    @property
    def summarization_max_keywords(self) -> int:
        return self.summarization_agent.summarization_max_keywords

    @property
    def agentops_api_key(self) -> str:
        return self.agentops.api_key

    @property
    def agentops_endpoint(self) -> str:
        return self.agentops.endpoint

    @property
    def agentops_app_url(self) -> str:
        return self.agentops.app_url

    @property
    def agentops_exporter_endpoint(self) -> str:
        return self.agentops.exporter_endpoint

    @property
    def gg_adk_postgres_host(self) -> str:
        return self.gg_adk_postgres.host

    @property
    def gg_adk_postgres_port(self) -> int:
        return self.gg_adk_postgres.port

    @property
    def gg_adk_postgres_user(self) -> str:
        return self.gg_adk_postgres.user

    @property
    def gg_adk_postgres_password(self) -> str:
        return self.gg_adk_postgres.password

    @property
    def gg_adk_postgres_db(self) -> str:
        return self.gg_adk_postgres.db

    @property
    def gg_adk_postgres_dsn(self) -> str:
        return self.gg_adk_postgres.dsn

    @property
    def milvus_host(self) -> str:
        return self.milvus.host

    @property
    def milvus_port(self) -> int:
        return self.milvus.port

    @property
    def milvus_user(self) -> str | None:
        return self.milvus.user

    @property
    def milvus_password(self) -> str | None:
        return self.milvus.password

    @property
    def milvus_db_name(self) -> str:
        return self.milvus.db_name

    @property
    def milvus_uri(self) -> str:
        return self.milvus.uri

    @property
    def rag_property_resolution_collection(self) -> str:
        return self.rag.property_resolution_collection

    @property
    def rag_property_detail_candidate_limit(self) -> int:
        return self.rag.property_detail_candidate_limit

    @property
    def rag_property_detail_semantic_score_threshold(self) -> float:
        return self.rag.property_detail_semantic_score_threshold

    @property
    def rag_buyer_matching_candidate_limit(self) -> int:
        return self.rag.buyer_matching_candidate_limit

    @property
    def rag_buyer_matching_semantic_score_threshold(self) -> float:
        return self.rag.buyer_matching_semantic_score_threshold

    @property
    def rag_market_insight_collection(self) -> str:
        return self.rag.market_insight_collection

    @property
    def rag_market_insight_candidate_limit(self) -> int:
        return self.rag.market_insight_candidate_limit

    @property
    def rag_market_insight_semantic_score_threshold(self) -> float:
        return self.rag.market_insight_semantic_score_threshold

    @property
    def rag_market_insight_fallback_candidate_count(self) -> int:
        return self.rag.market_insight_fallback_candidate_count

    @property
    def redis_host(self) -> str:
        return self.redis.host

    @property
    def redis_port(self) -> int:
        return self.redis.port

    @property
    def redis_db(self) -> int:
        return self.redis.db

    @property
    def redis_password(self) -> str | None:
        return self.redis.password

    @property
    def redis_prefix(self) -> str:
        return self.redis.prefix

    @property
    def redis_max_connections(self) -> int:
        return self.redis.max_connections

    @property
    def conversation_state_ttl_seconds(self) -> int:
        return self.redis.conversation_state_ttl_seconds

    @property
    def stage_detector_dmn_url(self) -> str:
        return self.stage_detector.dmn_url

    @property
    def playbook_dmn_url(self) -> str:
        explicit_url = (self.playbook_dmn.dmn_url or "").strip()
        if explicit_url:
            return explicit_url

        stage_url = (self.stage_detector.dmn_url or "").strip()
        if stage_url.endswith("/stage_detector"):
            return f"{stage_url.rsplit('/stage_detector', 1)[0]}/segment_playbook_table_v1"
        return stage_url

    @property
    def segment_detector_dmn_url(self) -> str:
        explicit_url = (self.segment_dmn.dmn_url or "").strip()
        if explicit_url:
            return explicit_url

        stage_url = (self.stage_detector.dmn_url or "").strip()
        if stage_url.endswith("/stage_detector"):
            return f"{stage_url.rsplit('/stage_detector', 1)[0]}/segment_detector"
        return stage_url


@lru_cache
def get_settings() -> Settings:
    """Get the cached settings instance."""
    return Settings()
