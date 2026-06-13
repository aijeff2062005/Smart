import logging
from types import SimpleNamespace

from src.agents.callbacks.exact_caching_callbacks import ExactCachingUtils
from src.agents.callbacks.logging_callbacks import LoggingUtils
from src.configs import reset_observability_context, set_observability_context
from src.logging_config import ObservabilityContextFilter
from src.utils.logging_utils import summarize_payload_for_log


def test_extract_context_metadata_uses_compact_session_identifier(monkeypatch):
    import src.configs

    monkeypatch.setattr(
        src.configs,
        "get_observability_context",
        lambda: {"request_id": "req-123", "trace_name": "POST /agents"},
    )

    rich_session = SimpleNamespace(
        id="session-123",
        app_name="chatbot_qa_agent",
        user_id="user-456",
        state={"cache_key": "abcdef"},
        events=["very", "large", "history"],
    )
    context = SimpleNamespace(
        agent_name="buyer_matching_response_agent",
        user_id="user-456",
        session_id=rich_session,
    )

    metadata = LoggingUtils.extract_context_metadata(context)

    assert metadata == {
        "agent": "buyer_matching_response_agent",
        "user_id": "user-456",
        "session_id": "session-123",
        "invocation_id": "-",
        "request_id": "req-123",
        "trace_name": "POST /agents",
    }


def test_generate_cache_key_log_does_not_dump_payload(caplog):
    request = SimpleNamespace(
        contents=[SimpleNamespace(parts=[SimpleNamespace(text="Tìm nhà ở Thủ Đức khoảng 5 tỷ")])],
        model_name="gpt-4o-mini",
        temperature=0.2,
    )
    context = SimpleNamespace(
        agent_name="property_detail_agent",
        instruction="very long prompt that should not appear in logs",
    )

    with caplog.at_level(logging.DEBUG, logger="src.agents.callbacks.exact_caching_callbacks"):
        cache_key = ExactCachingUtils.generate_cache_key(request, context)

    assert len(cache_key) == 64
    assert "Generated cache key" in caplog.text
    assert "Tìm nhà ở Thủ Đức khoảng 5 tỷ" not in caplog.text
    assert "very long prompt that should not appear in logs" not in caplog.text


def test_summarize_payload_for_log_keeps_trace_single_line():
    rendered = summarize_payload_for_log(
        {
            "message": "Xin chao",
            "query_plan": {
                "semantic_query": "midtown 2pn",
                "filters": {"project": "Midtown"},
            },
        }
    )

    assert "\n" not in rendered
    assert "payload_keys=message,query_plan" in rendered
    assert "message=Xin chao" in rendered
    assert "query_plan_keys=filters,semantic_query" in rendered
    assert '"semantic_query": "midtown 2pn"' not in rendered


def test_observability_context_filter_adds_trace_fields_to_log_record():
    token = set_observability_context(request_id="req-123", trace_name="POST /agents")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )

    try:
        assert ObservabilityContextFilter().filter(record)
    finally:
        reset_observability_context(token)

    assert record.request_id == "req-123"
    assert record.trace_name == "POST /agents"
