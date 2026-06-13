from pydantic import BaseModel, Field

from src.schemas.common import BaseApiResponse


class UsernameRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)


class ModerationResponse(BaseModel):
    is_valid_username: bool
    reason: str


class UsernameModerationApiResponse(BaseApiResponse):
    message: str
    data: ModerationResponse
