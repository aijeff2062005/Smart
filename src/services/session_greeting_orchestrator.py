import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from src.agents.baselines.session_service import get_or_create_session
from src.configs import get_settings
from src.services.greeting_service import (
    GreetingService,
    build_default_greeting_message,
    resolve_greeting_display_name,
)

logger = logging.getLogger(__name__)


@dataclass
class GreetingDecision:
    should_greet: bool
    message: str | None
    reason: str


class SessionGreetingOrchestrator:
    def __init__(
        self,
        *,
        session_service: Any,
        app_name: str,
        greeting_service: GreetingService | None = None,
    ):
        self._session_service = session_service
        self._app_name = app_name
        self._greeting_service = greeting_service or GreetingService()

    async def resolve_first_contact(
        self,
        *,
        user_id: str,
        session_id: str,
        customer_info: dict[str, Any] | None = None,
        local_timestamp: datetime | None = None,
    ) -> GreetingDecision:
        try:
            session = await self._session_service.get_session(
                app_name=self._app_name,
                user_id=user_id,
                session_id=session_id,
            )
        except Exception:
            logger.warning(
                "Greeting session check failed; skipping greeting | user_id=%s | session_id=%s",
                user_id,
                session_id,
                exc_info=True,
            )
            return GreetingDecision(should_greet=False, message=None, reason="session_check_error")

        if session is not None:
            return GreetingDecision(should_greet=False, message=None, reason="existing_session")

        try:
            await get_or_create_session(
                self._session_service,
                app_name=self._app_name,
                user_id=user_id,
                session_id=session_id,
            )
        except Exception:
            logger.warning(
                "Failed to create session marker for first-contact greeting | user_id=%s | session_id=%s",
                user_id,
                session_id,
                exc_info=True,
            )

        try:
            message = await self._greeting_service.build_first_contact_greeting(
                user_id=user_id,
                customer_info=customer_info,
                session_state={},
                local_timestamp=local_timestamp,
            )
        except Exception:
            logger.warning(
                "Greeting generation failed; skipping greeting | user_id=%s | session_id=%s",
                user_id,
                session_id,
                exc_info=True,
            )
            settings = get_settings()
            timestamp = local_timestamp or datetime.now(UTC)
            local_time = timestamp.astimezone(ZoneInfo(settings.agent_x_greeting_timezone))
            display_name = resolve_greeting_display_name(
                user_id=user_id,
                customer_info=customer_info,
                session_state={},
            )
            message = build_default_greeting_message(display_name=display_name, local_timestamp=local_time)
            return GreetingDecision(should_greet=True, message=message.strip(), reason="new_session")

        if not message or not message.strip():
            settings = get_settings()
            timestamp = local_timestamp or datetime.now(UTC)
            local_time = timestamp.astimezone(ZoneInfo(settings.agent_x_greeting_timezone))
            display_name = resolve_greeting_display_name(
                user_id=user_id,
                customer_info=customer_info,
                session_state={},
            )
            fallback_message = build_default_greeting_message(display_name=display_name, local_timestamp=local_time)
            return GreetingDecision(should_greet=True, message=fallback_message.strip(), reason="new_session")

        return GreetingDecision(should_greet=True, message=message.strip(), reason="new_session")
