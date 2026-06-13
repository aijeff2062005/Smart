import logging

from google.adk.apps.app import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models.lite_llm import LiteLlm

from src.configs import get_settings
from src.constants import CONTEXT_COMPACTION_AGENT_NAME

logger = logging.getLogger(__name__)


class ContextCompactionAgent:
    """Build ADK context-compaction configuration backed by a dedicated LiteLLM model."""

    def __init__(self):
        settings = get_settings()
        self.name = CONTEXT_COMPACTION_AGENT_NAME
        self._llm_settings = settings.llm
        self._settings = settings.context_compaction
        self._summarizer: LlmEventSummarizer | None = None

    @property
    def enabled(self) -> bool:
        return self._settings.enabled

    @property
    def model_name(self) -> str:
        return self._settings.model_name

    def build_events_compaction_config(self) -> EventsCompactionConfig | None:
        if not self.enabled:
            logger.info("Context compaction is disabled.")
            return None

        logger.info(
            "Context compaction enabled | model=%s | interval=%s | overlap=%s",
            self.model_name,
            self._settings.compaction_interval,
            self._settings.overlap_size,
        )
        return EventsCompactionConfig(
            compaction_interval=self._settings.compaction_interval,
            overlap_size=self._settings.overlap_size,
            summarizer=self._build_summarizer(),
        )

    def _build_summarizer(self) -> LlmEventSummarizer:
        if self._summarizer is None:
            self._summarizer = LlmEventSummarizer(llm=self._build_llm())
        return self._summarizer

    def _build_llm(self) -> LiteLlm:
        extra_body = {
            "enable_thinking": self._settings.enable_thinking,
            "reasoning": {
                "effort": self._settings.reasoning_effort,
                "exclude": True,
            },
            "chat_template_kwargs": {"enable_thinking": self._settings.enable_thinking},
        }
        return LiteLlm(
            model=self.model_name,
            api_base=self._llm_settings.base_url,
            api_key=self._llm_settings.api_key,
            custom_llm_provider=self._settings.custom_llm_provider,
            seed=0,
            temperature=0.0,
            extra_body=extra_body,
        )
