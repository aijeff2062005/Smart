"""
Embedder for generating text embeddings using an OpenAI-compatible API.

Designed for the RAG ingestion pipeline:
chunk → embedding → Milvus storage.
"""

import logging

from openai import OpenAI
from tenacity import before_sleep_log, retry, stop_after_attempt, wait_exponential

from src.configs.config import get_settings

logger = logging.getLogger(__name__)


DEFAULT_BATCH_SIZE = 1024
DEFAULT_MODEL_NAME = get_settings().embedding_model_name


class Embedder:
    """
    Text embedding utility using OpenAI-compatible API.

    Default model: Qwen3-Embedding-8B (local service).
    """

    def __init__(
        self,
        base_url: str = get_settings().embedding_base_url,
        api_key: str = get_settings().embedding_api_key,
        model_name: str = get_settings().embedding_model_name,
        dimensions: int = get_settings().embedding_dimension,
    ):
        """
        Initialize Embedder with API configuration.

        Args:
            base_url: Base URL of the OpenAI-compatible embedding service.
            api_key: API key for authentication.
            model_name: Name of the embedding model.
        """
        self.model_name = model_name
        self.dimensions = dimensions
        self.client = OpenAI(
            base_url=base_url,
            api_key=api_key,
        )

        logger.debug(f"Initialized Embedder with model={model_name}, base_url={base_url}")

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _create_embeddings_with_retry(self, input_data: str | list[str]) -> list[list[float]]:
        """Internal method to call OpenAI API with retry logic."""
        try:
            response = self.client.embeddings.create(
                model=self.model_name,
                input=input_data,
                dimensions=self.dimensions,
            )
            return [data.embedding for data in response.data]
        except Exception as e:
            logger.error(f"Embedding API request failed: {e}")
            raise

    def _validate_dimension(self, vector: list[float]) -> None:
        """Validate that the vector dimension matches the configured dimension."""
        if len(vector) != self.dimensions:
            error_msg = f"Dimension mismatch: expected {self.dimensions}, got {len(vector)}"
            logger.error(error_msg)
            raise ValueError(error_msg)

    def embed(self, text: str) -> list[float]:
        """
        Generate embedding for a single text.

        Args:
            text: The text to embed.

        Returns:
            List of floats representing the embedding vector.

        Raises:
            ValueError: If text is empty.
        """
        if not text or not text.strip():
            raise ValueError("Cannot embed empty text")

        embedding = self._create_embeddings_with_retry(text.strip())[0]

        self._validate_dimension(embedding)
        logger.debug(f"Generated embedding with dimension={len(embedding)}")

        return embedding

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """
        Generate embeddings for a batch of texts.

        Args:
            texts: List of texts to embed.
        Returns:
            List of embedding vectors (same order as input texts).
            Empty list for invalid/empty texts.
        """
        if not texts:
            return []

        valid_texts = []
        valid_indices = []
        for i, text in enumerate(texts):
            if text and text.strip():
                valid_texts.append(text.strip())
                valid_indices.append(i)

        if not valid_texts:
            return [[] for _ in texts]

        all_embeddings: list[list[float] | None] = [None] * len(texts)

        for batch_start in range(0, len(valid_texts), DEFAULT_BATCH_SIZE):
            batch_end = min(batch_start + DEFAULT_BATCH_SIZE, len(valid_texts))
            batch_texts = valid_texts[batch_start:batch_end]

            batch_embeddings = self._create_embeddings_with_retry(batch_texts)

            for j, embedding_vector in enumerate(batch_embeddings):
                self._validate_dimension(embedding_vector)
                original_idx = valid_indices[batch_start + j]
                all_embeddings[original_idx] = embedding_vector

            logger.debug(f"Embedded batch {batch_start // DEFAULT_BATCH_SIZE + 1}, texts={len(batch_texts)}")

        for i in range(len(texts)):
            if all_embeddings[i] is None:
                all_embeddings[i] = []

        return all_embeddings

    def get_dimension(self) -> int:
        """
        Get the dimension of embeddings from this model.

        Returns:
            Embedding dimension (e.g., 4096 for Qwen3-Embedding-8B).
        """
        test_embedding = self.embed("test")
        return len(test_embedding)


if __name__ == "__main__":
    text = "mua nhà Quận 7 để ở"
    embedder = Embedder()
    print(embedder.embed(text))
