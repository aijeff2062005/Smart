import logging
from collections.abc import Mapping
from typing import Any

import requests

from src.configs import get_settings

logger = logging.getLogger(__name__)


class SegmentDMNService:
    def __init__(
        self,
        dmn_url: str | None = None,
        timeout_seconds: float = 5.0,
    ):
        self.dmn_url = dmn_url or get_settings().segment_detector_dmn_url
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def extract_output(response_data: Any) -> dict[str, Any]:
        if isinstance(response_data, Mapping):
            output = response_data.get("output")
            if isinstance(output, Mapping):
                return dict(output)
        return {}

    def detect_segment(
        self,
        *,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        try:
            logger.info(
                "Calling segment DMN | url=%s | payload=%s",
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
                "Segment DMN success | main_segment=%s | sub_segment=%s",
                output.get("main_segment") or output.get("current_stage"),
                output.get("sub_segment") or output.get("current_status"),
            )
            return output
        except requests.RequestException as exc:
            logger.warning(
                "Failed to call segment DMN | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return {}
        except ValueError as exc:
            logger.warning(
                "Failed to decode segment DMN response | url=%s | error=%s",
                self.dmn_url,
                exc,
            )
            return {}
