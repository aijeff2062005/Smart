import pytest
from google.adk.errors.already_exists_error import AlreadyExistsError

from src.agents.baselines import base_runtime
from src.constants import INTENT_ROUTING_AGENT_APP_NAME, PROPERTY_DETAIL_QUERY_APP_NAME


class _FakeRootAgent:
    def __init__(self):
        self.agent = object()


class _FakeSessionService:
    def __init__(self):
        self.get_calls = []
        self.create_calls = []
        self.session = None

    async def get_session(self, **kwargs):
        self.get_calls.append(kwargs)
        return self.session

    async def create_session(self, **kwargs):
        self.create_calls.append(kwargs)
        self.session = object()
        return self.session


def test_base_runtime_uses_runtime_app_name_as_default_session_namespace(monkeypatch):
    runner_kwargs = {}

    class FakeApp:
        def __init__(self, *, name, root_agent, plugins, events_compaction_config, context_cache_config):
            self.name = name
            self.root_agent = root_agent
            self.plugins = plugins
            self.events_compaction_config = events_compaction_config
            self.context_cache_config = context_cache_config
            self.resumability_config = None

    class FakeRunner:
        def __init__(self, **kwargs):
            runner_kwargs.update(kwargs)

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)

    runtime = base_runtime.BaseRuntime(
        app_name=INTENT_ROUTING_AGENT_APP_NAME,
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
    )

    assert runtime.runtime_name == INTENT_ROUTING_AGENT_APP_NAME
    assert runtime.session_app_name == INTENT_ROUTING_AGENT_APP_NAME
    assert runtime.app.name == INTENT_ROUTING_AGENT_APP_NAME
    assert runner_kwargs["app_name"] == INTENT_ROUTING_AGENT_APP_NAME


@pytest.mark.anyio
async def test_ensure_session_async_reads_and_writes_runtime_session_namespace(monkeypatch):
    class FakeApp:
        def __init__(self, *, name, root_agent, plugins, events_compaction_config, context_cache_config):
            self.name = name
            self.root_agent = root_agent
            self.plugins = plugins
            self.events_compaction_config = events_compaction_config
            self.context_cache_config = context_cache_config
            self.resumability_config = None

    class FakeRunner:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)
    session_service = _FakeSessionService()

    runtime = base_runtime.BaseRuntime(
        app_name=PROPERTY_DETAIL_QUERY_APP_NAME,
        root_agent=_FakeRootAgent(),
        session_service=session_service,
    )

    await runtime._ensure_session_async(user_id="user-1", session_id="session-1")

    assert session_service.get_calls == [
        {
            "app_name": PROPERTY_DETAIL_QUERY_APP_NAME,
            "user_id": "user-1",
            "session_id": "session-1",
        },
        {
            "app_name": PROPERTY_DETAIL_QUERY_APP_NAME,
            "user_id": "user-1",
            "session_id": "session-1",
        },
    ]
    assert session_service.create_calls == [
        {
            "app_name": PROPERTY_DETAIL_QUERY_APP_NAME,
            "user_id": "user-1",
            "session_id": "session-1",
        }
    ]


@pytest.mark.anyio
async def test_ensure_session_async_ignores_duplicate_session_create_race(monkeypatch):
    class FakeApp:
        def __init__(self, *, name, root_agent, plugins, events_compaction_config, context_cache_config):
            self.name = name
            self.root_agent = root_agent
            self.plugins = plugins
            self.events_compaction_config = events_compaction_config
            self.context_cache_config = context_cache_config
            self.resumability_config = None

    class FakeRunner:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class DuplicateCreateSessionService(_FakeSessionService):
        async def create_session(self, **kwargs):
            self.create_calls.append(kwargs)
            self.session = object()
            raise AlreadyExistsError("Session already exists.")

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)
    session_service = DuplicateCreateSessionService()

    runtime = base_runtime.BaseRuntime(
        app_name=PROPERTY_DETAIL_QUERY_APP_NAME,
        root_agent=_FakeRootAgent(),
        session_service=session_service,
    )

    await runtime._ensure_session_async(user_id="user-1", session_id="session-1")

    assert len(session_service.get_calls) == 2
    assert session_service.create_calls == [
        {
            "app_name": PROPERTY_DETAIL_QUERY_APP_NAME,
            "user_id": "user-1",
            "session_id": "session-1",
        }
    ]
