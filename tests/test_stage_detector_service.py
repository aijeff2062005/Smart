from unittest.mock import Mock, patch

import requests

from src.services.stage_detector_service import StageDetectorService


def test_detect_stage_returns_dmn_next_stage():
    mock_response = Mock()
    mock_response.json.return_value = {
        "output": {"next_stage": "qualification"},
    }
    mock_response.raise_for_status.return_value = None

    service = StageDetectorService(dmn_url="https://dmn.example.com/stage_detector")

    with patch("src.services.stage_detector_service.requests.post", return_value=mock_response) as mock_post:
        stage = service.detect_stage(
            payload={
                "has_product_inquiry": True,
                "has_detected_purpose": True,
                "has_collected_phone": True,
                "has_collected_budget": False,
                "has_scheduled": False,
                "has_commit_signal": False,
            },
            current_stage="interest",
        )

    assert stage == "qualification"
    mock_post.assert_called_once_with(
        "https://dmn.example.com/stage_detector",
        json={
            "has_product_inquiry": True,
            "has_detected_purpose": True,
            "has_collected_phone": True,
            "has_collected_budget": False,
            "has_scheduled": False,
            "has_commit_signal": False,
        },
        timeout=5.0,
    )


def test_detect_stage_accepts_string_output_shape_from_dmn():
    mock_response = Mock()
    mock_response.json.return_value = {
        "output": "decision",
        "has_product_inquiry": True,
        "has_detected_purpose": True,
        "has_collected_phone": True,
        "has_collected_budget": True,
        "has_scheduled": False,
        "has_commit_signal": False,
    }
    mock_response.raise_for_status.return_value = None

    service = StageDetectorService(dmn_url="https://dmn.example.com/stage_detector")

    with patch("src.services.stage_detector_service.requests.post", return_value=mock_response):
        stage = service.detect_stage(
            payload={
                "has_product_inquiry": True,
                "has_detected_purpose": True,
                "has_collected_phone": True,
                "has_collected_budget": True,
                "has_scheduled": False,
                "has_commit_signal": False,
            },
            current_stage=None,
        )

    assert stage == "decision"


def test_detect_stage_falls_back_to_existing_stage_on_request_error():
    service = StageDetectorService(dmn_url="https://dmn.example.com/stage_detector")

    with patch(
        "src.services.stage_detector_service.requests.post",
        side_effect=requests.RequestException("boom"),
    ):
        stage = service.detect_stage(
            payload={
                "has_product_inquiry": False,
                "has_detected_purpose": False,
                "has_collected_phone": False,
                "has_collected_budget": False,
                "has_scheduled": False,
                "has_commit_signal": False,
            },
            current_stage="decision",
        )

    assert stage == "decision"


def test_detect_stage_falls_back_to_awareness_without_existing_stage():
    mock_response = Mock()
    mock_response.json.return_value = {"output": {"next_stage": "unknown-stage"}}
    mock_response.raise_for_status.return_value = None

    service = StageDetectorService(dmn_url="https://dmn.example.com/stage_detector")

    with patch("src.services.stage_detector_service.requests.post", return_value=mock_response):
        stage = service.detect_stage(
            payload={
                "has_product_inquiry": False,
                "has_detected_purpose": False,
                "has_collected_phone": False,
                "has_collected_budget": False,
                "has_scheduled": False,
                "has_commit_signal": False,
            },
            current_stage=None,
        )

    assert stage == "awareness"
