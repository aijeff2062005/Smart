import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import (
    Any,
    Protocol,
    TypeVar,
    cast,
    runtime_checkable,
)

from google.adk.agents.llm_agent import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.lite_llm import LiteLlm
from google.genai.types import GenerateContentConfig, HttpOptions, HttpRetryOptions
from pydantic import BaseModel, Field

from src.agents.prompt_utils import TemplateContextValue
from src.configs import get_settings
from src.constants import MODEL_PURPOSE_REASONING, ModelPurpose
from src.utils.file_utils import read_markdown_file
from src.utils.structured_output_utils import parse_structured_output as parse_structured_output_payload

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


@runtime_checkable
class AgentProtocol(Protocol):
    """Protocol for any agent that can be used in Parallel or Sequential agents."""

    agent: Any  # The underlying ADK agent instance

    def refresh_prompt_resources(self) -> None:
        """Refresh prompt resources before running the agent."""


class AgentConfig[T: BaseModel](BaseModel):
    """
    Configuration for an Agent.
    If T is BaseModel, the agent returns non-structured text.
    """

    model_name: str
    model_purpose: ModelPurpose = MODEL_PURPOSE_REASONING
    description_path: Path
    static_instruction_path: Path | None = None
    instruction_path: Path | None = None
    temperature: float = 0.3
    top_p: float = 0.8
    top_k: int = 20
    max_output_tokens: int | None = 1024
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    seed: int | None = 0
    enable_thinking: bool | None = False
    custom_llm_provider: str = "openai"
    structured_output: type[T] | None = None
    structured_output_key: str | None = None
    instruction_provider: Callable[[ReadonlyContext], str | Awaitable[str]] | None = None
    template_context: dict[str, TemplateContextValue] = Field(default_factory=dict)
    description_template_context: dict[str, TemplateContextValue] = Field(default_factory=dict)
    static_instruction_template_context: dict[str, TemplateContextValue] = Field(default_factory=dict)
    instruction_template_context: dict[str, TemplateContextValue] = Field(default_factory=dict)

    # LLM Specific params (LiteLLM)
    extra_llm_params: dict[str, Any] = Field(default_factory=dict)

    tools: list[Callable] = Field(default_factory=list)

    before_model_callback: list[Callable] = Field(default_factory=list)
    after_model_callback: list[Callable] = Field(default_factory=list)
    before_agent_callback: list[Callable] = Field(default_factory=list)
    after_agent_callback: list[Callable] = Field(default_factory=list)

    before_tool_callback: list[Callable] = Field(default_factory=list)
    after_tool_callback: list[Callable] = Field(default_factory=list)

    enable_tracing: bool = True
    enable_exact_caching: bool = False


class BaseAgent[T: BaseModel]:
    """Base class for all agents."""

    @staticmethod
    def _preview_text(value: str, max_length: int = 160) -> str:
        normalized = " ".join(value.split())
        if len(normalized) <= max_length:
            return normalized
        return f"{normalized[:max_length]}..."

    def __init__(self, config: AgentConfig[T]):
        """
        Initialize the base agent with configuration.

        Args:
            config (AgentConfig): The agent configuration.
        """
        self.config = config
        settings = get_settings()

        # Store settings for potential use in callbacks or other methods
        self.before_model_callbacks = config.before_model_callback
        self.after_model_callbacks = config.after_model_callback
        self.before_agent_callbacks = config.before_agent_callback
        self.after_agent_callbacks = config.after_agent_callback
        self.before_tool_callbacks = config.before_tool_callback
        self.after_tool_callbacks = config.after_tool_callback

        # Load resources
        self.description_template = read_markdown_file(config.description_path)
        self.static_instruction_template = self._read_optional_markdown_file(config.static_instruction_path)
        self.instruction_template = self._read_optional_markdown_file(config.instruction_path)
        self.instruction_provider = config.instruction_provider
        self.description = self.description_template
        self.static_instruction = self.static_instruction_template
        self.instruction = self.instruction_template

        self.refresh_prompt_resources()

        if config.enable_exact_caching:
            try:
                from src.agents.callbacks.exact_caching_callbacks import (
                    exact_cache_lookup,
                    exact_cache_store,
                )

                self.after_model_callbacks.append(exact_cache_store)
                self.before_model_callbacks.append(exact_cache_lookup)

                logger.debug("[%s] Exact caching callbacks enabled.", config.model_name)

            except Exception as e:
                logger.warning(
                    "[%s] Failed to enable exact caching callbacks: %s",
                    config.model_name,
                    e,
                    exc_info=True,
                )

        if config.enable_tracing:
            try:
                from src.agents.callbacks.logging_callbacks import (
                    log_after_model,
                    log_after_tool,
                    log_before_model,
                    log_before_tool,
                )

                self.before_model_callbacks.append(log_before_model)
                self.after_model_callbacks.append(log_after_model)
                self.before_tool_callbacks.append(log_before_tool)
                self.after_tool_callbacks.append(log_after_tool)

                logger.debug("[%s] Logging callbacks enabled", config.model_name)

            except Exception as e:
                logger.exception(
                    "Error occurred while setting up tracing callbacks for [%s]: %s",
                    config.model_name,
                    e,
                )

        extra_llm_params = dict(config.extra_llm_params)
        extra_body = dict(extra_llm_params.get("extra_body") or {})

        if config.enable_thinking is not None:
            chat_template_kwargs = dict(extra_body.get("chat_template_kwargs") or {})
            chat_template_kwargs.setdefault("enable_thinking", config.enable_thinking)
            extra_body.setdefault("enable_thinking", config.enable_thinking)
            if config.enable_thinking is False:
                reasoning = dict(extra_body.get("reasoning") or {})
                reasoning.setdefault("effort", "none")
                extra_body["reasoning"] = reasoning
            extra_body["chat_template_kwargs"] = chat_template_kwargs

        if extra_body:
            extra_llm_params["extra_body"] = extra_body

        llm_model_name = settings.llm.get_model_name(config.model_purpose)

        # Prepare LiteLlm model with flexible params
        llm_model = LiteLlm(
            api_base=settings.llm.base_url,
            api_key=settings.llm.api_key,
            model=llm_model_name,
            custom_llm_provider=config.custom_llm_provider,
            seed=config.seed,
            **extra_llm_params,
        )

        # Initialize underlying ADK agent
        self.agent = LlmAgent(
            model=llm_model,
            name=config.model_name,
            instruction=self.instruction_provider or self.instruction,
            static_instruction=self.static_instruction or None,
            description=self.description,
            generate_content_config=GenerateContentConfig(
                temperature=config.temperature,
                top_p=config.top_p,
                top_k=config.top_k,
                max_output_tokens=config.max_output_tokens,
                presence_penalty=config.presence_penalty,
                frequency_penalty=config.frequency_penalty,
                seed=config.seed,
                http_options=HttpOptions(
                    retry_options=HttpRetryOptions(
                        initial_delay=1,
                        attempts=3,
                        max_delay=2,
                    ),
                ),
            ),
            output_schema=config.structured_output,
            output_key=config.structured_output_key,
            tools=config.tools,
            before_model_callback=self.before_model_callbacks,
            after_model_callback=self.after_model_callbacks,
            before_agent_callback=self.before_agent_callbacks,
            after_agent_callback=self.after_agent_callbacks,
            before_tool_callback=self.before_tool_callbacks,
            after_tool_callback=self.after_tool_callbacks,
        )

        self._log_initialization()

    @staticmethod
    def _resolve_template_value(value: TemplateContextValue) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, Callable):
            return value()
        return str(value)

    @staticmethod
    def _read_optional_markdown_file(file_path: Path | None) -> str:
        if file_path is None:
            return ""
        return read_markdown_file(file_path)

    @classmethod
    def _render_template(
        cls,
        template: str,
        *context_groups: dict[str, TemplateContextValue],
    ) -> str:
        rendered_template = template
        for context_group in context_groups:
            for key, value in context_group.items():
                resolved_value = cls._resolve_template_value(value)
                rendered_template = rendered_template.replace(key, resolved_value)
        return rendered_template

    def refresh_prompt_resources(self) -> None:
        description = self._render_template(
            self.description_template,
            self.config.template_context,
            self.config.description_template_context,
        )
        static_instruction = self._render_template(
            self.static_instruction_template,
            self.config.template_context,
            self.config.static_instruction_template_context,
        )
        instruction = self._render_template(
            self.instruction_template,
            self.config.template_context,
            self.config.instruction_template_context,
        )

        self.description = description
        self.static_instruction = static_instruction
        self.instruction = instruction

        if hasattr(self, "agent"):
            self.agent.description = self.description
            self.agent.static_instruction = self.static_instruction or None
            self.agent.instruction = self.instruction_provider or self.instruction

    def _log_initialization(self):
        """Log the agent initialization details."""
        settings = get_settings()
        logger.info(
            "Initialized agent | agent=%s | llm_model=%s | llm_purpose=%s | tracing=%s | exact_caching=%s | tools=%s",
            self.config.model_name,
            settings.llm.get_model_name(self.config.model_purpose),
            self.config.model_purpose,
            self.config.enable_tracing,
            self.config.enable_exact_caching,
            len(self.config.tools),
        )
        logger.debug("[%s] Base URL: %s", self.config.model_name, settings.llm.base_url)
        logger.debug(
            "[%s] Prompt resources | description_chars=%s | static_instruction_chars=%s | instruction_chars=%s | description_preview=%s | static_instruction_preview=%s | instruction_preview=%s",
            self.config.model_name,
            len(self.description),
            len(self.static_instruction),
            len(self.instruction),
            self._preview_text(self.description),
            self._preview_text(self.static_instruction),
            self._preview_text(self.instruction),
        )

    def parse_structured_output(self, raw_output: str) -> T:
        if self.config.structured_output is None:
            raise ValueError(f"Agent `{self.config.model_name}` does not define a structured output schema.")

        return cast(
            T,
            parse_structured_output_payload(
                raw_output=raw_output,
                schema_model=self.config.structured_output,
                output_key=self.config.structured_output_key,
            ),
        )
