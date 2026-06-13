from src.agents import context_compaction_agent
from src.configs.config import get_settings


def test_context_compaction_agent_builds_events_config_from_env(monkeypatch):
    captured: dict[str, object] = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured["lite_llm_kwargs"] = kwargs

    class FakeSummarizer:
        def __init__(self, llm, prompt_template=None):
            captured["llm"] = llm
            captured["prompt_template"] = prompt_template

    class FakeEventsCompactionConfig:
        def __init__(self, *, compaction_interval, overlap_size, summarizer):
            self.compaction_interval = compaction_interval
            self.overlap_size = overlap_size
            self.summarizer = summarizer

    monkeypatch.setenv("CONTEXT_COMPACTION_MODEL_NAME", "openrouter/qwen/qwen3.5-27b")
    monkeypatch.setenv("CONTEXT_COMPACTION_INTERVAL", "7")
    monkeypatch.setenv("CONTEXT_COMPACTION_OVERLAP", "3")
    monkeypatch.setenv("CONTEXT_COMPACTION_ENABLE_THINKING", "true")
    monkeypatch.setenv("CONTEXT_COMPACTION_REASONING_EFFORT", "high")
    get_settings.cache_clear()

    monkeypatch.setattr(context_compaction_agent, "LiteLlm", FakeLiteLlm)
    monkeypatch.setattr(context_compaction_agent, "LlmEventSummarizer", FakeSummarizer)
    monkeypatch.setattr(context_compaction_agent, "EventsCompactionConfig", FakeEventsCompactionConfig)

    agent = context_compaction_agent.ContextCompactionAgent()
    config = agent.build_events_compaction_config()

    assert config is not None
    assert config.compaction_interval == 7
    assert config.overlap_size == 3
    assert captured["lite_llm_kwargs"] == {
        "model": "openrouter/qwen/qwen3.5-27b",
        "api_base": "https://api.example.com/v1",
        "api_key": "test-key",
        "custom_llm_provider": "openai",
        "seed": 0,
        "temperature": 0.0,
        "extra_body": {
            "enable_thinking": True,
            "reasoning": {"effort": "high", "exclude": True},
            "chat_template_kwargs": {"enable_thinking": True},
        },
    }

    get_settings.cache_clear()


def test_context_compaction_agent_returns_none_when_disabled(monkeypatch):
    monkeypatch.setenv("CONTEXT_COMPACTION_ENABLED", "false")
    get_settings.cache_clear()

    agent = context_compaction_agent.ContextCompactionAgent()

    assert agent.build_events_compaction_config() is None

    get_settings.cache_clear()
