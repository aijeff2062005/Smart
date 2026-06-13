import pytest

from src.schemas.customer_info import CustomerInfo, CustomerInfoExtractionResult, SegmentSignalExtractionResult
from src.services.customer_info_service import CustomerInfoService


def test_merge_customer_info_overwrites_only_non_empty_patch_values():
    merged = CustomerInfoService.merge_customer_info(
        existing_customer_info=CustomerInfo(phone="0901234567", budget="tầm 5 tỷ"),
        customer_info_patch=CustomerInfo(budget="dưới 6 tỷ", location="Quận 7"),
    )

    assert merged == CustomerInfo(
        phone="0901234567",
        budget="dưới 6 tỷ",
        location="Quận 7",
    )


def test_merge_customer_info_keeps_existing_values_when_patch_is_null():
    merged = CustomerInfoService.merge_customer_info(
        existing_customer_info=CustomerInfo(name="Nam", timeline="tháng sau"),
        customer_info_patch=CustomerInfo(),
    )

    assert merged == CustomerInfo(name="Nam", timeline="tháng sau")


def test_merge_customer_info_preserves_enum_type_for_purpose():
    merged = CustomerInfoService.merge_customer_info(
        existing_customer_info=CustomerInfo(purpose="BUY"),
        customer_info_patch=CustomerInfo(purpose="RENT"),
    )

    assert merged is not None
    assert merged.purpose == "RENT"
    assert isinstance(merged.purpose, type(CustomerInfo(purpose="RENT").purpose))


def test_merge_customer_info_into_state_stores_full_customer_info_payload():
    state = {"customer_info": {"name": "Nam", "phone": "0901234567"}}

    merged = CustomerInfoService.merge_customer_info_into_state(
        state=state,
        customer_info_patch=CustomerInfo(location="Quận 7"),
    )

    assert merged == CustomerInfo(name="Nam", phone="0901234567", location="Quận 7")
    assert state["customer_info"] == {
        "name": "Nam",
        "phone": "0901234567",
        "email": None,
        "budget": None,
        "purpose": None,
        "location": "Quận 7",
        "timeline": None,
    }


def test_merge_hidden_signals_into_state_keeps_true_values_once_detected():
    state = {
        "has_product_inquiry": True,
        "has_scheduled": False,
        "has_commit_signal": False,
    }

    merged_signals = CustomerInfoService.merge_hidden_signals_into_state(
        state=state,
        extraction_result=CustomerInfoExtractionResult(
            has_product_inquiry=False,
            has_scheduled=True,
            has_commit_signal=False,
        ),
    )

    assert merged_signals == {
        "has_product_inquiry": True,
        "has_scheduled": True,
        "has_commit_signal": False,
    }
    assert state["has_product_inquiry"] is True
    assert state["has_scheduled"] is True


def test_build_stage_detector_payload_from_state_uses_budget_or_timeline():
    payload = CustomerInfoService.build_stage_detector_payload_from_state(
        {
            "customer_info": {
                "name": "Nam",
                "phone": "0901234567",
                "email": None,
                "budget": None,
                "purpose": "mua",
                "location": "Quận 7",
                "timeline": "2 tháng nữa",
            },
            "has_product_inquiry": True,
            "has_scheduled": False,
            "has_commit_signal": False,
        }
    )

    assert payload == {
        "has_product_inquiry": True,
        "has_detected_purpose": True,
        "has_collected_phone": True,
        "has_collected_budget": True,
        "has_scheduled": False,
        "has_commit_signal": False,
    }


def test_merge_segment_answers_from_free_text_into_state():
    state = {}

    CustomerInfoService.merge_segment_answers_into_state(
        state=state,
        extraction_result=SegmentSignalExtractionResult(
            landlord_rental_goal="Tối ưu dòng tiền và lợi nhuận từ danh mục"
        ),
    )

    assert state["segment_answers"] == {"landlord_rental_goal": "PORTFOLIO_CASHFLOW"}
    assert state["has_landlord_rental_goal"] is True
    assert state["has_landlord_property_count"] is False


def test_build_segment_detector_payload_uses_segment_answer_enums_without_option_id():
    state = {
        "customer_info": {
            "name": None,
            "phone": None,
            "email": None,
            "budget": None,
            "purpose": "cho thuê",
            "location": None,
            "timeline": None,
        },
        "segment_answers": {
            "landlord_property_count": "ONE",
            "landlord_rental_goal": "PORTFOLIO_CASHFLOW",
        },
    }

    payload = CustomerInfoService.build_segment_detector_payload_from_state(state)

    assert payload["purpose"] == "RENT_OUT"
    assert payload["landlord_property_count"] == "ONE"
    assert payload["landlord_rental_goal"] == "PORTFOLIO_CASHFLOW"
    assert "option_id" not in payload
    assert "question_code" not in payload


def test_build_playbook_payload_uses_segment_answers_and_owner_occupied():
    payload = CustomerInfoService.build_playbook_payload_from_state(
        {
            "customer_info": {
                "name": None,
                "phone": None,
                "email": None,
                "budget": None,
                "purpose": "SELL",
                "location": None,
                "timeline": None,
            },
            "segment_answers": {"owner_disposal_intent": "MOVE_HOME"},
        }
    )

    assert payload["resolved_main_segment"] == "OWNER_OCCUPIED"
    assert payload["has_owner_disposal_intent"] is True
    assert payload["has_owner_post_sale_plan"] is False


def test_build_state_snapshot_includes_latest_segments():
    snapshot = CustomerInfoService.build_state_snapshot_from_mapping(
        {
            "segment_main": "buyer",
            "segment_sub": "  Buy-to-Stay  ",
        }
    )

    assert snapshot.latest_segments == "BUYER/Buy-to-Stay"


def test_purpose_change_clears_previous_segment_answers():
    state = {
        "customer_info": {"purpose": "BUY"},
        "segment_answers": {"buyer_purchase_purpose": "LIVE_LONG_TERM"},
        "segment_main": "BUYER",
        "segment_sub": "Buy-to-Stay",
        "segment_status": "Buy-to-Stay",
        "has_buyer_purchase_purpose": True,
    }

    CustomerInfoService.merge_extraction_result_into_state(
        state=state,
        extraction_result=CustomerInfoExtractionResult(purpose="RENT_OUT"),
    )

    assert state["customer_info"]["purpose"] == "RENT_OUT"
    assert state["segment_answers"] == {}
    assert state["segment_main"] is None
    assert state["segment_sub"] is None
    assert state["has_buyer_purchase_purpose"] is False


def test_merge_segment_signal_result_updates_purpose_and_segment_answers():
    state = {"customer_info": {"purpose": "RENT_OUT"}}

    CustomerInfoService.merge_segment_signal_result_into_state(
        state=state,
        segment_signal_result=SegmentSignalExtractionResult(
            purpose=None,
            landlord_rental_goal="Tối ưu dòng tiền và lợi nhuận từ danh mục",
        ),
    )

    assert state["customer_info"]["purpose"] == "RENT_OUT"
    assert state["segment_answers"] == {"landlord_rental_goal": "PORTFOLIO_CASHFLOW"}
    assert state["has_landlord_rental_goal"] is True


def test_segment_signal_prompt_context_strips_option_id_from_answer_options():
    context = CustomerInfoService.build_segment_signal_prompt_context_from_state(
        {
            "customer_info": {"purpose": "BUY"},
            "segment_answers": {"buyer_purchase_purpose": "LIVE_LONG_TERM"},
            "playbook_output": {
                "question_code": "Q-B2",
                "answer_hint": "Bạn kỳ vọng điều gì sau khi mua?",
                "cta_hint": [
                    {"option_id": "Q-B2_A", "name": "Dòng tiền cho thuê ổn định"},
                    {"option_id": "Q-B2_B", "name": "Mua giữ dài hạn chờ tăng giá"},
                ],
            },
        }
    )

    assert context["current_purpose"] == "BUY"
    assert context["current_segment_answers"] == {"buyer_purchase_purpose": "LIVE_LONG_TERM"}
    assert context["current_segment_question"] == {
        "question_code": "Q-B2",
        "answer_hint": "Bạn kỳ vọng điều gì sau khi mua?",
    }
    assert context["current_answer_options"] == [
        {"name": "Dòng tiền cho thuê ổn định"},
        {"name": "Mua giữ dài hạn chờ tăng giá"},
    ]


def test_normalize_playbook_cta_hint_parses_json_null_values():
    assert CustomerInfoService.normalize_playbook_cta_hint(
        '[{"name":"Tự quản lý","link":null,"option_id":"Q-L2_A"}]'
    ) == [{"name": "Tự quản lý", "link": None, "option_id": "Q-L2_A"}]


def test_store_playbook_output_clears_stale_buttons_when_cta_missing():
    state = {
        "extra_data": {
            "buttons": [{"option_id": "OLD_A", "name": "Cũ"}],
            "other_key": "keep",
        }
    }

    CustomerInfoService.store_playbook_output_in_state(
        state=state,
        playbook_output={"question_code": "Q-NO-CTA", "answer_hint": "Không có CTA mới"},
    )

    assert state["extra_data"] == {"other_key": "keep"}


def test_store_playbook_output_clears_stale_answer_guidance_when_answer_hint_missing():
    state = {
        "playbook_answer_guidance": "Bạn đang quản lý danh mục thế nào?",
        "extra_data": {"buttons": [{"option_id": "Q-L2_A", "name": "Tự quản lý"}]},
    }

    CustomerInfoService.store_playbook_output_in_state(
        state=state,
        playbook_output={"question_code": "Q-NO-CTA", "answer_hint": None, "cta_hint": None},
    )

    assert state["playbook_answer_guidance"] is None
    assert state["extra_data"] == {}


def test_store_playbook_output_sets_buttons_for_current_turn():
    state = {"extra_data": {"buttons": [{"option_id": "OLD_A", "name": "Cũ"}]}}

    CustomerInfoService.store_playbook_output_in_state(
        state=state,
        playbook_output={
            "question_code": "Q-L2",
            "answer_hint": "Gợi ý mới",
            "cta_hint": [{"name": "Tự quản lý"}],
        },
    )

    assert state["extra_data"]["buttons"] == [{"name": "Tự quản lý", "option_id": "Q-L2_A"}]


def test_build_playbook_cta_prompt_context_strips_option_ids():
    context = CustomerInfoService.build_playbook_cta_prompt_context_from_state(
        {
            "playbook_output": {
                "cta_hint": [
                    {"option_id": "Q-B2_A", "name": "Dòng tiền cho thuê ổn định"},
                    {"option_id": "Q-B2_B", "name": "Mua giữ dài hạn chờ tăng giá", "link": None},
                ]
            }
        }
    )

    assert context == [
        {"name": "Dòng tiền cho thuê ổn định"},
        {"name": "Mua giữ dài hạn chờ tăng giá"},
    ]


@pytest.mark.anyio
async def test_get_customer_info_reads_from_collector_session_state():
    calls = []

    class FakeSession:
        def __init__(self):
            self.state = {
                "customer_info": {
                    "name": "Lan",
                    "phone": "0901234567",
                    "email": None,
                    "budget": "tầm 3 tỷ",
                    "purpose": "mua",
                    "location": "Quận 2",
                    "timeline": None,
                }
            }

    class FakeSessionService:
        async def get_session(self, **kwargs):
            calls.append(kwargs)
            return FakeSession()

    service = CustomerInfoService(session_service=FakeSessionService())

    customer_info = await service.get_customer_info(
        user_id="user-1",
        session_id="session-1",
    )

    assert calls == [
        {
            "app_name": "customer_info_collector_agent",
            "user_id": "user-1",
            "session_id": "session-1:customer_info_collector",
        }
    ]
    assert customer_info == CustomerInfo(
        name="Lan",
        phone="0901234567",
        budget="tầm 3 tỷ",
        purpose="mua",
        location="Quận 2",
    )


@pytest.mark.anyio
async def test_get_state_snapshot_reads_customer_info_and_current_stage():
    class FakeSession:
        def __init__(self):
            self.state = {
                "customer_info": {
                    "name": "Lan",
                    "phone": "0901234567",
                    "email": None,
                    "budget": "tầm 3 tỷ",
                    "purpose": "mua",
                    "location": "Quận 2",
                    "timeline": None,
                },
                "current_stage": "qualification",
                "has_product_inquiry": True,
                "has_scheduled": False,
                "has_commit_signal": False,
            }

    class FakeSessionService:
        async def get_session(self, **_kwargs):
            return FakeSession()

    service = CustomerInfoService(session_service=FakeSessionService())

    snapshot = await service.get_state_snapshot(
        user_id="user-1",
        session_id="session-1",
    )

    assert snapshot is not None
    assert snapshot.current_stage == "qualification"
    assert snapshot.customer_info == CustomerInfo(
        name="Lan",
        phone="0901234567",
        budget="tầm 3 tỷ",
        purpose="mua",
        location="Quận 2",
    )
