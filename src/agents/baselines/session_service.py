import asyncio
import threading
from typing import Any

from google.adk.sessions import DatabaseSessionService
from google.adk.sessions.database_session_service import (
    _STALE_SESSION_ERROR_MESSAGE as _ADK_STALE_SESSION_ERROR_MESSAGE,
)
from sqlalchemy import URL

from src.configs import get_settings

_session_service: DatabaseSessionService | None = None
_session_locks: dict[str, asyncio.Lock] = {}
_session_locks_guard = threading.Lock()


def get_session_lock(*, app_name: str, user_id: str, session_id: str) -> asyncio.Lock:
    """
    Return a process-wide asyncio lock for a logical ADK session key.

    This lock must be shared across all code paths (runner + manual append_event)
    to prevent stale-session races.
    """
    lock_key = f"{app_name}:{user_id}:{session_id}"
    with _session_locks_guard:
        lock = _session_locks.get(lock_key)
        if lock is None:
            lock = asyncio.Lock()
            _session_locks[lock_key] = lock
    return lock


def build_gg_adk_session_db_url() -> str:
    """Build a SQLAlchemy URL for ADK session persistence."""
    settings = get_settings()
    url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.gg_adk_postgres_user,
        password=settings.gg_adk_postgres_password,
        host=settings.gg_adk_postgres_host,
        port=settings.gg_adk_postgres_port,
        database=settings.gg_adk_postgres_db,
    )
    return url.render_as_string(hide_password=False)


def get_gg_adk_session_service() -> DatabaseSessionService:
    """Return a shared ADK session service backed by PostgreSQL."""
    global _session_service

    if _session_service is None:
        _session_service = DatabaseSessionService(db_url=build_gg_adk_session_db_url())
    return _session_service


def _iter_exception_chain(exc: BaseException):
    """Yield the exception together with common wrapped causes."""
    pending = [exc]
    seen: set[int] = set()

    while pending:
        current = pending.pop(0)
        current_id = id(current)
        if current_id in seen:
            continue
        seen.add(current_id)
        yield current

        for related in (
            getattr(current, "orig", None),
            getattr(current, "__cause__", None),
            getattr(current, "__context__", None),
        ):
            if isinstance(related, BaseException):
                pending.append(related)


def is_stale_session_error(exc: Exception) -> bool:
    """Return True when ADK rejects append_event because the session object is stale."""
    return any(
        isinstance(candidate, ValueError) and candidate.args == (_ADK_STALE_SESSION_ERROR_MESSAGE,)
        for candidate in _iter_exception_chain(exc)
    )


async def get_or_create_session(
    session_service: Any,
    *,
    app_name: str,
    user_id: str,
    session_id: str,
) -> Any | None:
    """
    Load an ADK session, creating it if needed.

    This is resilient to concurrent creators racing on the same
    ``app_name + user_id + session_id`` primary key.
    """
    session = await session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
    )
    if session is not None:
        return session

    try:
        await session_service.create_session(
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
        )
    except Exception:
        session = await session_service.get_session(
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            raise
        return session

    return await session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
    )


async def append_event_with_session_retry(
    session_service: Any,
    *,
    app_name: str,
    user_id: str,
    session_id: str,
    event: Any,
    max_attempts: int = 3,
) -> Any | None:
    """
    Append an event against the freshest available session object.

    ADK session storage rejects appends made with a stale loaded session
    instance, so this helper reloads and retries a few times.
    """
    for attempt in range(max_attempts):
        session = await get_or_create_session(
            session_service,
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            return None

        try:
            await session_service.append_event(session, event)
            return session
        except Exception as exc:
            if not is_stale_session_error(exc) or attempt == max_attempts - 1:
                raise
            await asyncio.sleep(0)

    return None


async def close_gg_adk_session_service() -> None:
    """Dispose the shared ADK session service if it has been initialized."""
    global _session_service

    if _session_service is None:
        return

    await _session_service.close()
    _session_service = None
