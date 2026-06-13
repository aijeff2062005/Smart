import logging
from abc import ABC, abstractmethod
from typing import Any

import requests
from tenacity import before_sleep_log, retry, stop_after_attempt, wait_exponential

from src.configs.config import get_settings

logger = logging.getLogger(__name__)

# Constants
DEFAULT_BATCH_SIZE = 100


class BaseReranker(ABC):
    """
    Abstract Base Class for Reranker providers.
    Defines the standard interface for all reranker implementations.
    """

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model_name: str | None = None,
        top_n: int | None = None,
    ):
        """
        Initialize Reranker with API configuration.

        Args:
            base_url: Base URL of the reranker service.
            api_key: API key for authentication.
            model_name: Name of the reranker model.
            top_n: Number of top documents to return.
        """
        settings = get_settings()
        self.base_url = base_url or settings.reranker.base_url
        self.api_key = api_key or settings.reranker.api_key
        self.model_name = model_name or settings.reranker.model_name
        self.top_n = top_n if top_n is not None else settings.reranker.top_n

    @abstractmethod
    def _call_provider_api(
        self,
        query: str,
        documents: list[str],
    ) -> list[dict[str, Any]]:
        """
        Implementation-specific method to call the provider API.

        Must return a list of dictionaries, each containing at least:
        - "index": The index of the document in the incoming `documents` list.
        - "relevance_score": The float score assigned by the reranker.
        """
        pass

    def rerank_documents(
        self,
        query: str,
        documents: list[dict[str, Any]],
        content_key: str = "content",
        batch_size: int = DEFAULT_BATCH_SIZE,
        threshold: float = 0.0,
    ) -> list[dict[str, Any]]:
        """
        Rerank a list of documents.

        Args:
            query: User's query.
            documents: List of document dictionaries.
            content_key: Field in document dict holding the text to rank.
            batch_size: Max documents to send in a single request.
            threshold: Minimum relevance score to keep a document.

        Returns:
            Sorted and filtered list of documents with `relevance_score`.
        """
        if not documents:
            return []

        doc_texts = [str(doc.get(content_key, "")) for doc in documents]
        all_results_with_scores = []

        for i in range(0, len(doc_texts), batch_size):
            batch_texts = doc_texts[i : i + batch_size]
            batch_docs = documents[i : i + batch_size]

            try:
                results = self._call_provider_api(query, batch_texts)
                for res in results:
                    idx = res.get("index")
                    score = res.get("relevance_score", 0.0)

                    if idx is not None and 0 <= idx < len(batch_docs):
                        doc_copy = batch_docs[idx].copy()
                        doc_copy["relevance_score"] = float(score)
                        all_results_with_scores.append(doc_copy)

            except Exception as e:
                logger.error(f"Reranker API failed for batch {i // batch_size + 1}: {e}")
                for doc in batch_docs:
                    doc_copy = doc.copy()
                    doc_copy["relevance_score"] = 0.0
                    all_results_with_scores.append(doc_copy)

        # Filter, Sort, and Truncate
        filtered_docs = [doc for doc in all_results_with_scores if doc.get("relevance_score", 0.0) >= threshold]
        filtered_docs.sort(key=lambda x: x.get("relevance_score", 0.0), reverse=True)

        if self.top_n > 0:
            return filtered_docs[: self.top_n]

        return filtered_docs


class DeepInfraReranker(BaseReranker):
    """
    Implementation for DeepInfra Reranker API.
    Ref: https://deepinfra.com/docs/api#inference
    """

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _call_provider_api(
        self,
        query: str,
        documents: list[str],
    ) -> list[dict[str, Any]]:
        headers = {
            "Authorization": f"bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {"queries": [query], "documents": documents}

        endpoint = self.base_url.rstrip("/")
        if self.model_name and self.model_name not in endpoint:
            endpoint = f"{endpoint}/{self.model_name}"

        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=30,
        )

        if response.status_code == 429:
            logger.warning("DeepInfra Rate limit hit (HTTP 429). Retrying...")

        response.raise_for_status()

        data = response.json()
        scores = data.get("scores", [])

        return [
            {
                "index": i,
                "relevance_score": float(score),
            }
            for i, score in enumerate(scores)
        ]
