import pytest

from src.agents.baselines import session_service


def test_build_gg_adk_session_db_url_escapes_special_characters(monkeypatch):
    monkeypatch.setenv("GG_ADK_POSTGRES_HOST", "postgres-adk")
    monkeypatch.setenv("GG_ADK_POSTGRES_PORT", "5432")
    monkeypatch.setenv("GG_ADK_POSTGRES_USER", "google-adk")
    monkeypatch.setenv("GG_ADK_POSTGRES_PASSWORD", "p@ss%word!")
    monkeypatch.setenv("GG_ADK_POSTGRES_DB", "google_adk_database")

    session_service.get_settings.cache_clear()

    try:
        db_url = session_service.build_gg_adk_session_db_url()
        assert db_url == ("postgresql+psycopg://google-adk:p%40ss%25word%21@postgres-adk:5432/google_adk_database")
    finally:
        session_service.get_settings.cache_clear()


def test_get_gg_adk_session_service_is_singleton(monkeypatch):
    created_urls: list[str] = []

    class FakeDatabaseSessionService:
        def __init__(self, db_url: str):
            created_urls.append(db_url)

    monkeypatch.setattr(session_service, "_session_service", None)
    monkeypatch.setattr(
        session_service,
        "build_gg_adk_session_db_url",
        lambda: "postgresql+psycopg://user:pass@host:5432/db",
    )
    monkeypatch.setattr(session_service, "DatabaseSessionService", FakeDatabaseSessionService)

    first = session_service.get_gg_adk_session_service()
    second = session_service.get_gg_adk_session_service()

    assert first is second
    assert created_urls == ["postgresql+psycopg://user:pass@host:5432/db"]


def test_is_stale_session_error_matches_exact_adk_error_shape():
    exc = ValueError(session_service._ADK_STALE_SESSION_ERROR_MESSAGE)

    assert session_service.is_stale_session_error(exc) is True


def test_is_stale_session_error_rejects_unrelated_value_error():
    exc = ValueError("The session has been modified")

    assert session_service.is_stale_session_error(exc) is False


@pytest.mark.anyio
async def test_get_or_create_session_returns_existing_session_when_create_races():
    created_session = object()

    class FakeSessionService:
        def __init__(self):
            self.get_call_count = 0

        async def get_session(self, **kwargs):
            self.get_call_count += 1
            return None if self.get_call_count == 1 else created_session

        async def create_session(self, **kwargs):
            raise RuntimeError("concurrent create lost the race")

    session = await session_service.get_or_create_session(
        FakeSessionService(),
        app_name="app",
        user_id="user",
        session_id="session",
    )

    assert session is created_session


@pytest.mark.anyio
async def test_get_or_create_session_reraises_create_error_when_session_still_missing():
    class FakeSessionService:
        async def get_session(self, **kwargs):
            return None

        async def create_session(self, **kwargs):
            raise RuntimeError("database unavailable")

    with pytest.raises(RuntimeError, match="database unavailable"):
        await session_service.get_or_create_session(
            FakeSessionService(),
            app_name="app",
            user_id="user",
            session_id="session",
        )
