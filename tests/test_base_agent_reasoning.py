from pathlib import Path

from src.agents.baselines.base_agent import AgentConfig, BaseAgent


def _build_prompt_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    description_path = tmp_path / "description.md"
    static_instruction_path = tmp_path / "static_instruction.md"
    instruction_path = tmp_path / "instruction.md"
    description_path.write_text("Test description", encoding="utf-8")
    static_instruction_path.write_text("Test static instruction", encoding="utf-8")
    instruction_path.write_text("Test instruction", encoding="utf-8")
    return description_path, static_instruction_path, instruction_path


def test_base_agent_sets_reasoning_effort_none_when_thinking_disabled(monkeypatch, tmp_path):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    BaseAgent(
        AgentConfig(
            model_name="test-agent",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            enable_thinking=False,
            enable_exact_caching=False,
            enable_tracing=False,
        )
    )

    assert captured["lite_llm_kwargs"] == {
        "api_base": "https://api.example.com/v1",
        "api_key": "test-key",
        "model": "test-reasoning-model",
        "custom_llm_provider": "openai",
        "seed": 0,
        "extra_body": {
            "enable_thinking": False,
            "reasoning": {"effort": "none"},
            "chat_template_kwargs": {"enable_thinking": False},
        },
    }


def test_base_agent_disables_exact_caching_by_default(monkeypatch, tmp_path):
    class FakeLiteLlm:
        def __init__(self, **kwargs):
            pass

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    agent = BaseAgent(
        AgentConfig(
            model_name="test-agent",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            enable_tracing=False,
        )
    )

    assert agent.config.enable_exact_caching is False
    assert not any(callback.__name__.startswith("exact_cache_") for callback in agent.before_model_callbacks)
    assert not any(callback.__name__.startswith("exact_cache_") for callback in agent.after_model_callbacks)


def test_base_agent_preserves_existing_reasoning_config(monkeypatch, tmp_path):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    BaseAgent(
        AgentConfig(
            model_name="test-agent",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            enable_thinking=False,
            extra_llm_params={
                "extra_body": {
                    "reasoning": {"effort": "medium", "summary": "auto"},
                }
            },
            enable_exact_caching=False,
            enable_tracing=False,
        )
    )

    assert captured["lite_llm_kwargs"]["extra_body"]["reasoning"] == {
        "effort": "medium",
        "summary": "auto",
    }


def test_base_agent_uses_response_model_when_requested(monkeypatch, tmp_path):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    BaseAgent(
        AgentConfig(
            model_name="test-agent",
            model_purpose="response",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            enable_exact_caching=False,
            enable_tracing=False,
        )
    )

    assert captured["lite_llm_kwargs"]["model"] == "test-response-model"


def test_base_agent_passes_static_instruction_to_llm_agent(monkeypatch, tmp_path):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            captured["llm_agent_kwargs"] = kwargs
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    BaseAgent(
        AgentConfig(
            model_name="test-agent",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            enable_exact_caching=False,
            enable_tracing=False,
        )
    )

    assert captured["llm_agent_kwargs"]["static_instruction"] == "Test static instruction"


def test_base_agent_prefers_instruction_provider_when_present(monkeypatch, tmp_path):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeLlmAgent:
        def __init__(self, **kwargs):
            captured["llm_agent_kwargs"] = kwargs
            self.description = kwargs["description"]
            self.static_instruction = kwargs["static_instruction"]
            self.instruction = kwargs["instruction"]

    description_path, static_instruction_path, instruction_path = _build_prompt_files(tmp_path)

    def instruction_provider(_readonly_context):
        return "dynamic instruction"

    monkeypatch.setattr("src.agents.baselines.base_agent.LiteLlm", FakeLiteLlm)
    monkeypatch.setattr("src.agents.baselines.base_agent.LlmAgent", FakeLlmAgent)

    BaseAgent(
        AgentConfig(
            model_name="test-agent",
            description_path=description_path,
            static_instruction_path=static_instruction_path,
            instruction_path=instruction_path,
            instruction_provider=instruction_provider,
            enable_exact_caching=False,
            enable_tracing=False,
        )
    )

    assert captured["llm_agent_kwargs"]["instruction"] is instruction_provider
