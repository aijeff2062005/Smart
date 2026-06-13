from types import SimpleNamespace

from src.utils.streaming_utils import compute_text_delta, extract_event_text, is_streaming_text_event


def test_extract_event_text_joins_text_parts():
    event = SimpleNamespace(
        content=SimpleNamespace(
            parts=[
                SimpleNamespace(text="Xin"),
                SimpleNamespace(text=None),
                SimpleNamespace(text=" chao"),
            ]
        )
    )

    assert extract_event_text(event) == "Xin chao"


def test_is_streaming_text_event_skips_final_response_events():
    event = SimpleNamespace(is_final_response=lambda: True)

    assert is_streaming_text_event(event) is False


def test_is_streaming_text_event_keeps_non_final_events():
    event = SimpleNamespace(is_final_response=lambda: False)

    assert is_streaming_text_event(event) is True


def test_compute_text_delta_with_cumulative_snapshots():
    streamed_text = ""

    delta_text, streamed_text = compute_text_delta(streamed_text, "Xin")
    assert delta_text == "Xin"
    assert streamed_text == "Xin"

    delta_text, streamed_text = compute_text_delta(streamed_text, "Xin chao")
    assert delta_text == " chao"
    assert streamed_text == "Xin chao"

    delta_text, streamed_text = compute_text_delta(streamed_text, "Xin chao")
    assert delta_text == ""
    assert streamed_text == "Xin chao"


def test_compute_text_delta_with_token_deltas():
    streamed_text = ""

    delta_text, streamed_text = compute_text_delta(streamed_text, "Xin")
    assert delta_text == "Xin"
    assert streamed_text == "Xin"

    delta_text, streamed_text = compute_text_delta(streamed_text, " chao")
    assert delta_text == " chao"
    assert streamed_text == "Xin chao"


def test_compute_text_delta_avoids_duplicate_when_cumulative_snapshot_is_rewritten():
    streamed_text = ""

    delta_text, streamed_text = compute_text_delta(
        streamed_text,
        ("Thị trường nhà phố tại khu vực này đang có xu hướng tăng trưởng mạnh. óm lại, khu vực này có tiềm năng tốt."),
    )
    assert delta_text.startswith("Thị trường nhà phố")

    delta_text, streamed_text = compute_text_delta(
        streamed_text,
        (
            "Thị trường nhà phố tại khu vực này đang có xu hướng tăng trưởng mạnh. "
            "Tóm lại, khu vực này có tiềm năng tốt."
        ),
    )
    assert delta_text == ""
    assert streamed_text.endswith("Tóm lại, khu vực này có tiềm năng tốt.")

    delta_text, streamed_text = compute_text_delta(
        streamed_text,
        (
            "Thị trường nhà phố tại khu vực này đang có xu hướng tăng trưởng mạnh. "
            "Tóm lại, khu vực này có tiềm năng tốt. Nếu bạn muốn, mình có thể so sánh thêm với khu lân cận."
        ),
    )
    assert delta_text == " Nếu bạn muốn, mình có thể so sánh thêm với khu lân cận."

