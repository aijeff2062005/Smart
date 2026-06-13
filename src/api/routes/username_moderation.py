import logging

from fastapi import APIRouter, HTTPException, status

from src.schemas.username_moderation import UsernameModerationApiResponse, UsernameRequest
from src.schemas.webhook import WebhookErrorResponse
from src.services.username_moderation_service import moderate_username_service

router = APIRouter(prefix="/api/v1", tags=["Username Moderation"])
logger = logging.getLogger(__name__)


@router.post(
    "/validate_username",
    response_model=UsernameModerationApiResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": WebhookErrorResponse, "description": "Bad Request"},
        500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
    },
)
async def check_username(request: UsernameRequest) -> UsernameModerationApiResponse:
    try:
        result = await moderate_username_service(request.username)
        return UsernameModerationApiResponse(
            message="Check username valid done",
            data=result,
        )
    except ValueError as exc:
        logger.warning("Username moderation configuration error: %s", exc)
        raise HTTPException(status_code=500, detail="Username moderation is not configured.") from exc
    except Exception as exc:
        logger.exception("Unhandled exception while validating username.", exc_info=exc)
        raise HTTPException(status_code=500, detail="GenAI system error") from exc
