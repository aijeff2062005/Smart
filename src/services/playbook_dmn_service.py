import logging
from collections.abc import Mapping
from typing import Any

import requests

from src.configs import get_settings

logger = logging.getLogger(__name__)


class PlaybookDMNService:
    def __init__(
        self,
        dmn_url: str | None = None,
        timeout_seconds: float = 5.0,
    ):
        self.dmn_url = dmn_url or get_settings().playbook_dmn_url
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def extract_output(response_data: Any) -> dict[str, Any]:
        if isinstance(response_data, Mapping):
            output = response_data.get("output")
            if isinstance(output, Mapping):
                return dict(output)
        return {}

    @staticmethod
    def extract_current_status(output: Mapping[str, Any]) -> str | None:
        raw_status = output.get("current_status")
        if raw_status is None:
            return None
        normalized = str(raw_status).strip().lower()
        return normalized or None

    def detect_playbook(
        self,
        *,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        try:
            logger.info(
                "Calling playbook DMN | url=%s | payload=%s",
                self.dmn_url,
                dict(payload),
            )
            response = requests.post(
                self.dmn_url,
                json=dict(payload),
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            response_data = response.json()
            output = self.extract_output(response_data)
            logger.info(
                "Playbook DMN success | rule_id=%s | question_code=%s | current_status=%s",
                output.get("rule_id"),
                output.get("question_code"),
                output.get("current_status"),
            )
            return output
        except requests.RequestException as exc:
            logger.warning(
                "Failed to call playbook DMN | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return {}
        except ValueError as exc:
            logger.warning(
                "Failed to decode playbook DMN response | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return {}
