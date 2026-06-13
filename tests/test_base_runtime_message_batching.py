import asyncio

import pytest

from src.agents.baselines import base_runtime


class _FakeRootAgent:
    def __init__(self):
        self.agent = object()

    def refresh_prompt_resources(self):
        return None


class _FakeSessionService:
    async def get_session(self, **kwargs):
        return object()

    async def create_session(self, **kwargs):
        return object()


class _FakeEvent:
    def __init__(self, text: str, *, final: bool = True):
        self.content = type(
            "FakeContent",
            (),
            {"parts": [type("FakePart", (), {"text": text})()]},
        )()
        self._final = final

    def is_final_response(self) -> bool:
        return self._final


@pytest.mark.anyio
async def test_base_runtime_batches_backlog_messages_for_same_user_and_session(monkeypatch):
    call_messages: list[str] = []
    started = asyncio.Event()
    release_first_call = asyncio.Event()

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

        async def run_async(self, *, new_message, **kwargs):
            text = new_message.parts[0].text
            call_messages.append(text)

            if len(call_messages) == 1:
                started.set()
                await release_first_call.wait()

            yield _FakeEvent(f"resp::{text}")

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)

    runtime = base_runtime.BaseRuntime(
        app_name="test-runtime",
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
    )

    async def _collect(message: str) -> list[str]:
        texts: list[str] = []
        async for event in runtime.run_async(
            user_id="user-1",
            session_id="session-1",
            message=message,
        ):
            texts.append(event.content.parts[0].text)
        return texts

    first_task = asyncio.create_task(_collect("first"))
    await started.wait()

    second_task = asyncio.create_task(_collect("second"))
    third_task = asyncio.create_task(_collect("third"))
    await asyncio.sleep(0)
    release_first_call.set()

    first_result, second_result, third_result = await asyncio.gather(
        first_task,
        second_task,
        third_task,
    )

    assert call_messages == [
        "first",
        f"second{runtime.message_separator}third",
    ]
    assert first_result == ["resp::first"]
    assert second_result == [f"resp::second{runtime.message_separator}third"]
    assert third_result == [f"resp::second{runtime.message_separator}third"]


@pytest.mark.anyio
async def test_base_runtime_does_not_batch_messages_across_different_sessions(monkeypatch):
    call_keys: list[tuple[str, str, str]] = []
    started = asyncio.Event()
    release_first_call = asyncio.Event()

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

        async def run_async(self, *, user_id, session_id, new_message, **kwargs):
            text = new_message.parts[0].text
            call_keys.append((user_id, session_id, text))

            if len(call_keys) == 1:
                started.set()
                await release_first_call.wait()

            yield _FakeEvent(f"resp::{session_id}::{text}")

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)

    runtime = base_runtime.BaseRuntime(
        app_name="test-runtime",
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
    )

    async def _collect(*, session_id: str, message: str) -> list[str]:
        texts: list[str] = []
        async for event in runtime.run_async(
            user_id="user-1",
            session_id=session_id,
            message=message,
        ):
            texts.append(event.content.parts[0].text)
        return texts

    first_task = asyncio.create_task(_collect(session_id="session-1", message="first"))
    await started.wait()

    second_task = asyncio.create_task(_collect(session_id="session-2", message="second"))
    await asyncio.sleep(0)
    release_first_call.set()

    first_result, second_result = await asyncio.gather(first_task, second_task)

    assert call_keys == [
        ("user-1", "session-1", "first"),
        ("user-1", "session-2", "second"),
    ]
    assert first_result == ["resp::session-1::first"]
    assert second_result == ["resp::session-2::second"]


@pytest.mark.anyio
async def test_base_runtime_can_disable_backlog_batching(monkeypatch):
    call_messages: list[str] = []
    started = asyncio.Event()
    release_first_call = asyncio.Event()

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

        async def run_async(self, *, new_message, **kwargs):
            text = new_message.parts[0].text
            call_messages.append(text)

            if len(call_messages) == 1:
                started.set()
                await release_first_call.wait()

            yield _FakeEvent(f"resp::{text}")

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)

    runtime = base_runtime.BaseRuntime(
        app_name="test-runtime",
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
        enable_backlog_batching=False,
    )

    async def _collect(message: str) -> list[str]:
        texts: list[str] = []
        async for event in runtime.run_async(
            user_id="user-1",
            session_id="session-1",
            message=message,
        ):
            texts.append(event.content.parts[0].text)
        return texts

    first_task = asyncio.create_task(_collect("first"))
    await started.wait()

    second_task = asyncio.create_task(_collect("second"))
    await asyncio.sleep(0)
    release_first_call.set()

    first_result, second_result = await asyncio.gather(first_task, second_task)

    assert call_messages == ["first", "second"]
    assert first_result == ["resp::first"]
    assert second_result == ["resp::second"]


@pytest.mark.anyio
async def test_base_runtime_serializes_across_runtime_instances_with_global_session_lock(monkeypatch):
    call_messages: list[str] = []
    started = asyncio.Event()
    release_first_call = asyncio.Event()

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

        async def run_async(self, *, new_message, **kwargs):
            text = new_message.parts[0].text
            call_messages.append(text)
            if text == "first":
                started.set()
                await release_first_call.wait()
            yield _FakeEvent(f"resp::{text}")

    monkeypatch.setattr(base_runtime, "App", FakeApp)
    monkeypatch.setattr(base_runtime, "Runner", FakeRunner)

    runtime_a = base_runtime.BaseRuntime(
        app_name="test-runtime-a",
        session_app_name="shared-session-namespace",
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
    )
    runtime_b = base_runtime.BaseRuntime(
        app_name="test-runtime-b",
        session_app_name="shared-session-namespace",
        root_agent=_FakeRootAgent(),
        session_service=_FakeSessionService(),
    )

    async def _collect(runtime, message: str) -> list[str]:
        texts: list[str] = []
        async for event in runtime.run_async(
            user_id="user-1",
            session_id="session-1",
            message=message,
        ):
            texts.append(event.content.parts[0].text)
        return texts

    first_task = asyncio.create_task(_collect(runtime_a, "first"))
    await started.wait()
    second_task = asyncio.create_task(_collect(runtime_b, "second"))
    await asyncio.sleep(0)

    assert call_messages == ["first"]

    release_first_call.set()
    first_result, second_result = await asyncio.gather(first_task, second_task)

    assert call_messages == ["first", "second"]
    assert first_result == ["resp::first"]
    assert second_result == ["resp::second"]
