import logging
from collections.abc import Mapping
from typing import Any, ClassVar

import requests

from src.configs import get_settings

logger = logging.getLogger(__name__)


class StageDetectorService:
    DEFAULT_STAGE = "awareness"
    VALID_STAGES = frozenset(
        {
            "awareness",
            "interest",
            "consideration",
            "qualification",
            "decision",
            "adoption",
            "retention",
        }
    )
    VALID_STATUS: ClassVar[dict[str, str]] = {
        "awareness": "cold touch",
        "interest": "exploring",
        "consideration": "connected",
        "qualification": "deep advisory",
        "decision": "site visit scheduled",
        "adoption": "processing",
        "retention": "loyal customer",
    }

    def __init__(
        self,
        dmn_url: str | None = None,
        timeout_seconds: float = 5.0,
    ):
        self.dmn_url = dmn_url or get_settings().stage_detector_dmn_url
        self.timeout_seconds = timeout_seconds

    @classmethod
    def normalize_stage(cls, raw_stage: Any) -> str | None:
        if raw_stage is None:
            return None

        normalized_stage = str(raw_stage).strip().lower()
        if not normalized_stage:
            return None

        if normalized_stage not in cls.VALID_STAGES:
            return None

        return normalized_stage

    @classmethod
    def resolve_fallback_stage(cls, current_stage: str | None) -> str:
        return cls.normalize_stage(current_stage) or cls.DEFAULT_STAGE

    @classmethod
    def resolve_status_for_stage(cls, current_stage: Any) -> str | None:
        normalized_stage = cls.normalize_stage(current_stage)
        if normalized_stage is None:
            return None
        return cls.VALID_STATUS.get(normalized_stage)

    @classmethod
    def extract_next_stage(cls, response_data: Any) -> Any:
        if isinstance(response_data, Mapping):
            output = response_data.get("output")
            if isinstance(output, Mapping):
                return output.get("next_stage")
            if output is not None:
                return output
            return response_data.get("next_stage")

        return None

    def detect_stage(
        self,
        *,
        payload: Mapping[str, bool],
        current_stage: str | None = None,
    ) -> str:
        try:
            response = requests.post(
                self.dmn_url,
                json=dict(payload),
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            response_data = response.json()
        except requests.RequestException as exc:
            logger.warning(
                "Failed to call stage detector DMN | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return self.resolve_fallback_stage(current_stage)
        except ValueError as exc:
            logger.warning(
                "Failed to decode stage detector DMN response | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return self.resolve_fallback_stage(current_stage)

        next_stage = self.extract_next_stage(response_data)
        normalized_stage = self.normalize_stage(next_stage)
        if normalized_stage is not None:
            return normalized_stage

        logger.warning(
            "Stage detector DMN returned invalid stage | payload=%s | response=%s",
            payload,
            response_data,
        )
        return self.resolve_fallback_stage(current_stage)
