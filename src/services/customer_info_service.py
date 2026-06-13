import ast
import json
import re
import unicodedata
from collections.abc import Mapping
from enum import Enum
from typing import Any, ClassVar

from google.adk.sessions import State

from src.agents.baselines.session_service import get_gg_adk_session_service
from src.constants import CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME, PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY
from src.schemas.customer_info import (
    SEGMENT_ANSWER_FIELD_NAMES,
    CollectorStateSnapshot,
    CustomerInfo,
    CustomerInfoExtractionResult,
    PurposeCode,
    SegmentSignalExtractionResult,
    normalize_segment_answer_value,
)


class CustomerInfoService:
    DECISION_STAGE = "decision"
    SCHEDULE_BUTTON_NAME = "Đặt lịch xem nhà"
    SCHEDULE_BUTTON_LINK = None
    CUSTOMER_INFO_STATE_KEY = "customer_info"
    HAS_PRODUCT_INQUIRY_STATE_KEY = "has_product_inquiry"
    HAS_SCHEDULED_STATE_KEY = "has_scheduled"
    HAS_COMMIT_SIGNAL_STATE_KEY = "has_commit_signal"
    CURRENT_STAGE_STATE_KEY = "current_stage"
    CURRENT_STATUS_STATE_KEY = "current_status"
    PLAYBOOK_OUTPUT_STATE_KEY = "playbook_output"
    PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY = "playbook_last_question_code"
    SEGMENT_MAIN_STATE_KEY = "segment_main"
    SEGMENT_SUB_STATE_KEY = "segment_sub"
    SEGMENT_STATUS_STATE_KEY = "segment_status"
    SEGMENT_OUTPUT_STATE_KEY = "segment_output"
    SEGMENT_ANSWERS_STATE_KEY = "segment_answers"
    COLLECTOR_SESSION_SUFFIX = ":customer_info_collector"
    MAIN_SEGMENTS: ClassVar[set[str]] = {"LANDLORD", "OWNER_OCCUPIED", "TENANT", "BUYER"}
    PURPOSE_TO_MAIN_SEGMENT: ClassVar[dict[PurposeCode, str]] = {
        PurposeCode.RENT_OUT: "LANDLORD",
        PurposeCode.SELL: "OWNER_OCCUPIED",
        PurposeCode.RENT: "TENANT",
        PurposeCode.BUY: "BUYER",
    }
    SEGMENT_BOOLEAN_KEYS: ClassVar[tuple[str, ...]] = (
        "has_landlord_property_count",
        "has_landlord_management_mode",
        "has_landlord_rental_goal",
        "has_owner_disposal_intent",
        "has_owner_post_sale_plan",
        "has_owner_disposal_timeline",
        "has_tenant_rental_purpose",
        "has_tenant_lease_duration",
        "has_tenant_relocation_origin",
        "has_buyer_purchase_purpose",
        "has_buyer_post_purchase_expectation",
        "has_buyer_renovation_readiness",
    )
    SEGMENT_ANSWER_FIELD_TO_FLAG: ClassVar[dict[str, str]] = {
        "landlord_property_count": "has_landlord_property_count",
        "landlord_management_mode": "has_landlord_management_mode",
        "landlord_rental_goal": "has_landlord_rental_goal",
        "owner_disposal_intent": "has_owner_disposal_intent",
        "owner_post_sale_plan": "has_owner_post_sale_plan",
        "owner_disposal_timeline": "has_owner_disposal_timeline",
        "tenant_rental_purpose": "has_tenant_rental_purpose",
        "tenant_lease_duration": "has_tenant_lease_duration",
        "tenant_relocation_origin": "has_tenant_relocation_origin",
        "buyer_purchase_purpose": "has_buyer_purchase_purpose",
        "buyer_post_purchase_expectation": "has_buyer_post_purchase_expectation",
        "buyer_renovation_readiness": "has_buyer_renovation_readiness",
    }

    def __init__(
        self,
        session_service: Any = None,
        session_app_name: str = CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
    ):
        self.session_service = session_service or get_gg_adk_session_service()
        self.session_app_name = session_app_name

    @classmethod
    def build_collector_session_id(cls, session_id: str) -> str:
        return f"{session_id}{cls.COLLECTOR_SESSION_SUFFIX}"

    @classmethod
    def _build_schedule_button(cls) -> dict[str, Any]:
        return {
            "name": cls.SCHEDULE_BUTTON_NAME,
            "link": cls.SCHEDULE_BUTTON_LINK,
        }

    @classmethod
    def sync_schedule_button_with_stage_in_state(cls, state: State) -> None:
        existing_extra_data = state.get("extra_data", {})
        if not isinstance(existing_extra_data, dict):
            existing_extra_data = {}

        raw_buttons = existing_extra_data.get("buttons")
        buttons = (
            [dict(button) for button in raw_buttons if isinstance(button, Mapping)]
            if isinstance(raw_buttons, list)
            else []
        )
        buttons = [button for button in buttons if button.get("name") != cls.SCHEDULE_BUTTON_NAME]

        if cls.get_current_stage_from_state(state) == cls.DECISION_STAGE:
            buttons.append(cls._build_schedule_button())

        if buttons:
            existing_extra_data["buttons"] = buttons
        else:
            existing_extra_data.pop("buttons", None)

        if existing_extra_data:
            state["extra_data"] = existing_extra_data
        else:
            state["extra_data"] = {}

    @staticmethod
    def normalize_bool(raw_value: Any) -> bool:
        if isinstance(raw_value, bool):
            return raw_value

        if isinstance(raw_value, str):
            return raw_value.strip().lower() in {"1", "true", "yes", "y"}

        if isinstance(raw_value, (int, float)):
            return bool(raw_value)

        return False

    @classmethod
    def normalize_customer_info(cls, raw_value: CustomerInfo | Mapping[str, Any] | str | None) -> CustomerInfo | None:
        if raw_value is None:
            return None

        if isinstance(raw_value, CustomerInfo):
            return raw_value

        if isinstance(raw_value, str):
            stripped_value = raw_value.strip()
            if not stripped_value:
                return None

            try:
                parsed_value = json.loads(stripped_value)
            except Exception:
                return None

            if not isinstance(parsed_value, Mapping):
                return None

            return CustomerInfo.model_validate(parsed_value)

        if isinstance(raw_value, Mapping):
            return CustomerInfo.model_validate(dict(raw_value))

        return None

    @classmethod
    def normalize_extraction_result(
        cls,
        raw_value: CustomerInfoExtractionResult | Mapping[str, Any] | str | None,
    ) -> CustomerInfoExtractionResult | None:
        if raw_value is None:
            return None

        if isinstance(raw_value, CustomerInfoExtractionResult):
            return raw_value

        if isinstance(raw_value, str):
            stripped_value = raw_value.strip()
            if not stripped_value:
                return None

            try:
                parsed_value = json.loads(stripped_value)
            except Exception:
                return None

            if not isinstance(parsed_value, Mapping):
                return None

            return CustomerInfoExtractionResult.model_validate(parsed_value)

        if isinstance(raw_value, Mapping):
            return CustomerInfoExtractionResult.model_validate(dict(raw_value))

        return None

    @classmethod
    def normalize_segment_signal_result(
        cls,
        raw_value: SegmentSignalExtractionResult | Mapping[str, Any] | str | None,
    ) -> SegmentSignalExtractionResult | None:
        if raw_value is None:
            return None

        if isinstance(raw_value, SegmentSignalExtractionResult):
            return raw_value

        if isinstance(raw_value, str):
            stripped_value = raw_value.strip()
            if not stripped_value:
                return None

            try:
                parsed_value = json.loads(stripped_value)
            except Exception:
                return None

            if not isinstance(parsed_value, Mapping):
                return None

            return SegmentSignalExtractionResult.model_validate(parsed_value)

        if isinstance(raw_value, Mapping):
            return SegmentSignalExtractionResult.model_validate(dict(raw_value))

        return None

    @staticmethod
    def has_any_value(customer_info: CustomerInfo | None) -> bool:
        if customer_info is None:
            return False

        return any(value is not None and str(value).strip() for value in customer_info.model_dump().values())

    @classmethod
    def merge_customer_info(
        cls,
        existing_customer_info: CustomerInfo | Mapping[str, Any] | str | None,
        customer_info_patch: CustomerInfo | Mapping[str, Any] | str | None,
    ) -> CustomerInfo | None:
        merged_customer_info = cls.normalize_customer_info(existing_customer_info) or CustomerInfo()
        normalized_patch = cls.normalize_customer_info(customer_info_patch)

        if normalized_patch is None:
            return merged_customer_info if cls.has_any_value(merged_customer_info) else None

        for field_name in CustomerInfo.model_fields:
            field_value = getattr(normalized_patch, field_name)
            if field_value is None:
                continue

            # Keep Enum instances intact. StrEnum is also a str, so handling
            # plain strings first would accidentally downgrade enums to raw str.
            if isinstance(field_value, Enum):
                setattr(merged_customer_info, field_name, field_value)
                continue

            if isinstance(field_value, PurposeCode):
                setattr(merged_customer_info, field_name, field_value)
                continue

            if isinstance(field_value, str):
                normalized_value = field_value.strip()
                if not normalized_value:
                    continue
                setattr(merged_customer_info, field_name, normalized_value)
                continue

            setattr(merged_customer_info, field_name, field_value)

        return merged_customer_info if cls.has_any_value(merged_customer_info) else None

    @classmethod
    def merge_customer_info_into_state(
        cls,
        state: State,
        customer_info_patch: CustomerInfo | Mapping[str, Any] | str | None,
    ) -> CustomerInfo | None:
        merged_customer_info = cls.merge_customer_info(
            existing_customer_info=state.get(cls.CUSTOMER_INFO_STATE_KEY),
            customer_info_patch=customer_info_patch,
        )
        if merged_customer_info is None:
            state.update({cls.CUSTOMER_INFO_STATE_KEY: None})
            return None

        state[cls.CUSTOMER_INFO_STATE_KEY] = merged_customer_info.model_dump(mode="json")
        return merged_customer_info

    @classmethod
    def merge_hidden_signals_into_state(
        cls,
        state: State,
        extraction_result: CustomerInfoExtractionResult | Mapping[str, Any] | str | None,
    ) -> dict[str, bool]:
        normalized_result = cls.normalize_extraction_result(extraction_result)
        signal_mapping = {
            cls.HAS_PRODUCT_INQUIRY_STATE_KEY: (
                normalized_result.has_product_inquiry if normalized_result is not None else False
            ),
            cls.HAS_SCHEDULED_STATE_KEY: (normalized_result.has_scheduled if normalized_result is not None else False),
            cls.HAS_COMMIT_SIGNAL_STATE_KEY: (
                normalized_result.has_commit_signal if normalized_result is not None else False
            ),
        }
        merged_signals: dict[str, bool] = {}

        for state_key, patch_value in signal_mapping.items():
            merged_value = cls.normalize_bool(state.get(state_key)) or bool(patch_value)
            state[state_key] = merged_value
            merged_signals[state_key] = merged_value

        return merged_signals

    @classmethod
    def normalize_segment_answers(cls, raw_value: Any) -> dict[str, str]:
        if raw_value is None:
            return {}

        if isinstance(raw_value, str):
            stripped_value = raw_value.strip()
            if not stripped_value:
                return {}
            try:
                raw_value = json.loads(stripped_value)
            except Exception:
                return {}

        if isinstance(raw_value, CustomerInfoExtractionResult | SegmentSignalExtractionResult):
            source: Mapping[str, Any] = {
                field_name: getattr(raw_value, field_name, None) for field_name in SEGMENT_ANSWER_FIELD_NAMES
            }
        elif isinstance(raw_value, Mapping):
            nested_answers = raw_value.get(cls.SEGMENT_ANSWERS_STATE_KEY)
            source = nested_answers if isinstance(nested_answers, Mapping) else raw_value
        else:
            return {}

        segment_answers: dict[str, str] = {}
        for field_name in SEGMENT_ANSWER_FIELD_NAMES:
            normalized_value = normalize_segment_answer_value(field_name, source.get(field_name))
            if normalized_value is not None:
                segment_answers[field_name] = normalized_value
        return segment_answers

    @classmethod
    def clear_segment_classification_state(cls, state: State) -> None:
        state[cls.SEGMENT_ANSWERS_STATE_KEY] = {}
        state[cls.SEGMENT_MAIN_STATE_KEY] = None
        state[cls.SEGMENT_SUB_STATE_KEY] = None
        state[cls.SEGMENT_STATUS_STATE_KEY] = None
        state[cls.SEGMENT_OUTPUT_STATE_KEY] = None
        state[cls.PLAYBOOK_OUTPUT_STATE_KEY] = None
        state[cls.PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY] = None
        for flag_key in cls.SEGMENT_BOOLEAN_KEYS:
            state[flag_key] = False

    @classmethod
    def merge_segment_answers_into_state(
        cls,
        state: State,
        extraction_result: CustomerInfoExtractionResult
        | SegmentSignalExtractionResult
        | Mapping[str, Any]
        | str
        | None,
    ) -> dict[str, str]:
        existing_answers = cls.normalize_segment_answers(state.get(cls.SEGMENT_ANSWERS_STATE_KEY))
        patch_answers = cls.normalize_segment_answers(extraction_result)
        merged_answers = {**existing_answers, **patch_answers}

        state[cls.SEGMENT_ANSWERS_STATE_KEY] = merged_answers
        for field_name, flag_key in cls.SEGMENT_ANSWER_FIELD_TO_FLAG.items():
            state[flag_key] = bool(merged_answers.get(field_name))
        return merged_answers

    @classmethod
    def merge_segment_signal_result_into_state(
        cls,
        state: State,
        segment_signal_result: SegmentSignalExtractionResult | Mapping[str, Any] | str | None,
    ) -> dict[str, str]:
        normalized_result = cls.normalize_segment_signal_result(segment_signal_result)
        if normalized_result is None:
            return cls.merge_segment_answers_into_state(state, None)

        existing_customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        existing_purpose = existing_customer_info.purpose if existing_customer_info is not None else None
        incoming_purpose = normalized_result.purpose
        if incoming_purpose:
            cls.merge_customer_info_into_state(state, CustomerInfo(purpose=incoming_purpose))
            if existing_purpose and incoming_purpose != existing_purpose:
                cls.clear_segment_classification_state(state)

        return cls.merge_segment_answers_into_state(state, normalized_result)

    @classmethod
    def merge_extraction_result_into_state(
        cls,
        state: State,
        extraction_result: CustomerInfoExtractionResult | Mapping[str, Any] | str | None,
    ) -> CustomerInfo | None:
        normalized_result = cls.normalize_extraction_result(extraction_result)
        existing_customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        public_customer_info = normalized_result.to_customer_info() if normalized_result is not None else None
        incoming_purpose = public_customer_info.purpose if public_customer_info is not None else None
        existing_purpose = existing_customer_info.purpose if existing_customer_info is not None else None
        merged_customer_info = cls.merge_customer_info_into_state(state, public_customer_info)
        if incoming_purpose and existing_purpose and incoming_purpose != existing_purpose:
            cls.clear_segment_classification_state(state)
        cls.merge_hidden_signals_into_state(state, normalized_result)
        cls.merge_segment_answers_into_state(state, normalized_result)
        return merged_customer_info

    @classmethod
    def get_current_stage_from_state(cls, state: Any) -> str | None:
        raw_stage = state.get(cls.CURRENT_STAGE_STATE_KEY)
        if raw_stage is None:
            return None

        normalized_stage = str(raw_stage).strip()
        return normalized_stage or None

    @classmethod
    def set_current_stage_in_state(cls, state: State, current_stage: str | None) -> str | None:
        if current_stage is None:
            state[cls.CURRENT_STAGE_STATE_KEY] = None
            cls.sync_schedule_button_with_stage_in_state(state)
            return None

        normalized_stage = str(current_stage).strip().lower()
        state[cls.CURRENT_STAGE_STATE_KEY] = normalized_stage
        cls.sync_schedule_button_with_stage_in_state(state)
        return normalized_stage

    @classmethod
    def get_current_status_from_state(cls, state: Any) -> str | None:
        raw_status = state.get(cls.CURRENT_STATUS_STATE_KEY)
        if raw_status is None:
            return None

        normalized_status = str(raw_status).strip()
        return normalized_status or None

    @staticmethod
    def _normalize_segment_value(raw_value: Any, *, uppercase: bool = False) -> str | None:
        if raw_value is None:
            return None

        normalized_value = unicodedata.normalize("NFKC", str(raw_value))
        normalized_value = re.sub(r"\s+", " ", normalized_value).strip()
        normalized_value = normalized_value.strip("/")
        if not normalized_value:
            return None

        return normalized_value.upper() if uppercase else normalized_value

    @classmethod
    def get_segment_main_from_state(cls, state: Any) -> str | None:
        return cls._normalize_segment_value(state.get(cls.SEGMENT_MAIN_STATE_KEY), uppercase=True)

    @classmethod
    def get_segment_sub_from_state(cls, state: Any) -> str | None:
        return cls._normalize_segment_value(state.get(cls.SEGMENT_SUB_STATE_KEY))

    @classmethod
    def get_latest_segments_from_state(cls, state: Any) -> str | None:
        segment_main = cls.get_segment_main_from_state(state)
        segment_sub = cls.get_segment_sub_from_state(state)
        if segment_main is None or segment_sub is None:
            return None
        return f"{segment_main}/{segment_sub}"

    @classmethod
    def set_current_status_in_state(cls, state: State, current_status: str | None) -> str | None:
        if current_status is None:
            state[cls.CURRENT_STATUS_STATE_KEY] = None
            return None

        normalized_status = str(current_status).strip().lower()
        state[cls.CURRENT_STATUS_STATE_KEY] = normalized_status
        return normalized_status

    @classmethod
    def build_stage_detector_payload_from_state(cls, state: Any) -> dict[str, bool]:
        customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))

        return {
            "has_product_inquiry": cls.normalize_bool(state.get(cls.HAS_PRODUCT_INQUIRY_STATE_KEY)),
            "has_detected_purpose": bool(customer_info and customer_info.purpose),
            "has_collected_phone": bool(customer_info and customer_info.phone),
            "has_collected_budget": bool(customer_info and (customer_info.budget or customer_info.timeline)),
            "has_scheduled": cls.normalize_bool(state.get(cls.HAS_SCHEDULED_STATE_KEY)),
            "has_commit_signal": cls.normalize_bool(state.get(cls.HAS_COMMIT_SIGNAL_STATE_KEY)),
        }

    @classmethod
    def build_playbook_payload_from_state(cls, state: Any) -> dict[str, Any]:
        customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        raw_segment = state.get(cls.SEGMENT_MAIN_STATE_KEY)
        if not raw_segment and customer_info is not None and customer_info.purpose:
            raw_segment = cls.PURPOSE_TO_MAIN_SEGMENT.get(customer_info.purpose)

        resolved_main_segment = str(raw_segment).strip().upper() if raw_segment else "NONE"
        if resolved_main_segment == "OWNER":
            resolved_main_segment = "OWNER_OCCUPIED"
        if resolved_main_segment not in cls.MAIN_SEGMENTS:
            resolved_main_segment = "NONE"

        segment_answers = cls.normalize_segment_answers(state.get(cls.SEGMENT_ANSWERS_STATE_KEY))

        def has_answer(field_name: str) -> bool:
            flag_key = cls.SEGMENT_ANSWER_FIELD_TO_FLAG[field_name]
            return bool(segment_answers.get(field_name)) or cls.normalize_bool(state.get(flag_key))

        return {
            "resolved_main_segment": resolved_main_segment,
            "has_landlord_property_count": has_answer("landlord_property_count"),
            "has_landlord_management_mode": has_answer("landlord_management_mode"),
            "has_landlord_rental_goal": has_answer("landlord_rental_goal"),
            "has_owner_disposal_intent": has_answer("owner_disposal_intent"),
            "has_owner_post_sale_plan": has_answer("owner_post_sale_plan"),
            "has_owner_disposal_timeline": has_answer("owner_disposal_timeline"),
            "has_tenant_rental_purpose": has_answer("tenant_rental_purpose"),
            "has_tenant_lease_duration": has_answer("tenant_lease_duration"),
            "has_tenant_relocation_origin": has_answer("tenant_relocation_origin"),
            "has_buyer_purchase_purpose": has_answer("buyer_purchase_purpose"),
            "has_buyer_post_purchase_expectation": has_answer("buyer_post_purchase_expectation"),
            "has_buyer_renovation_readiness": has_answer("buyer_renovation_readiness"),
        }

    @classmethod
    def get_last_playbook_question_code_from_state(cls, state: Any) -> str | None:
        raw_value = state.get(cls.PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY)
        if raw_value is None:
            return None
        normalized_value = str(raw_value).strip()
        return normalized_value or None

    @classmethod
    def set_last_playbook_question_code_in_state(cls, state: State, question_code: str | None) -> str | None:
        if question_code is None:
            state[cls.PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY] = None
            return None
        normalized_value = str(question_code).strip()
        state[cls.PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY] = normalized_value or None
        return normalized_value or None

    @staticmethod
    def normalize_playbook_cta_hint(raw_cta_hint: Any) -> list[Any] | None:
        cta_hint = raw_cta_hint
        if isinstance(cta_hint, str):
            try:
                cta_hint = json.loads(cta_hint)
            except json.JSONDecodeError:
                try:
                    cta_hint = ast.literal_eval(cta_hint)
                except (SyntaxError, ValueError):
                    return None
        if not isinstance(cta_hint, list):
            return None
        return cta_hint

    @classmethod
    def build_segment_signal_prompt_context_from_state(cls, state: Any) -> dict[str, Any]:
        customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        playbook_output = state.get(cls.PLAYBOOK_OUTPUT_STATE_KEY)
        current_segment_question: dict[str, Any] = {}
        current_answer_options: list[dict[str, Any]] = []

        if isinstance(playbook_output, Mapping):
            for key in ("question_code", "answer_hint"):
                value = playbook_output.get(key)
                if isinstance(value, str) and value.strip():
                    current_segment_question[key] = value.strip()

            normalized_cta_hint = cls.normalize_playbook_cta_hint(playbook_output.get("cta_hint"))
            if normalized_cta_hint is not None:
                for option in normalized_cta_hint:
                    if not isinstance(option, Mapping):
                        continue
                    sanitized_option = {
                        str(key): value
                        for key, value in option.items()
                        if str(key) != "option_id" and value is not None and str(value).strip()
                    }
                    if sanitized_option:
                        current_answer_options.append(sanitized_option)

        return {
            "current_purpose": customer_info.purpose if customer_info is not None else None,
            "current_segment_answers": cls.normalize_segment_answers(state.get(cls.SEGMENT_ANSWERS_STATE_KEY)),
            "current_segment_question": current_segment_question or None,
            "current_answer_options": current_answer_options or None,
        }

    @classmethod
    def build_playbook_cta_prompt_context_from_state(cls, state: Any) -> list[dict[str, Any]] | None:
        playbook_output = state.get(cls.PLAYBOOK_OUTPUT_STATE_KEY)
        if not isinstance(playbook_output, Mapping):
            return None

        normalized_cta_hint = cls.normalize_playbook_cta_hint(playbook_output.get("cta_hint"))
        if normalized_cta_hint is None:
            return None

        cta_options: list[dict[str, Any]] = []
        for option in normalized_cta_hint:
            if not isinstance(option, Mapping):
                continue

            sanitized_option = {
                str(key): value
                for key, value in option.items()
                if str(key) != "option_id" and value is not None and str(value).strip()
            }
            if sanitized_option:
                cta_options.append(sanitized_option)

        return cta_options or None

    @classmethod
    def store_playbook_output_in_state(cls, state: State, playbook_output: Mapping[str, Any] | None) -> None:
        normalized_output = dict(playbook_output) if isinstance(playbook_output, Mapping) else None
        state[cls.PLAYBOOK_OUTPUT_STATE_KEY] = normalized_output or None
        existing_extra_data = state.get("extra_data", {})
        if not isinstance(existing_extra_data, dict):
            existing_extra_data = {}
        # Prevent stale CTA buttons from leaking across turns when the new
        # playbook output has no cta_hint.
        existing_extra_data.pop("buttons", None)
        state["extra_data"] = existing_extra_data
        # Keep the response guidance in sync with the current DMN output.
        # Otherwise PlaybookGuidanceAgent can reuse an old answer_hint and
        # repeat a previous CTA question after the user has already answered it.
        state[PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY] = None

        if isinstance(normalized_output, dict):
            answer_hint = normalized_output.get("answer_hint")
            if isinstance(answer_hint, str) and answer_hint.strip():
                state[PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY] = answer_hint.strip()

            question_code = normalized_output.get("question_code")
            question_code = question_code.strip() if isinstance(question_code, str) else ""
            normalized_cta_hint = cls.normalize_playbook_cta_hint(normalized_output.get("cta_hint"))
            if isinstance(normalized_cta_hint, list):
                for index, option in enumerate(normalized_cta_hint):
                    if not isinstance(option, dict):
                        continue
                    option_id = option.get("option_id")
                    if isinstance(option_id, str) and option_id.strip():
                        continue
                    if question_code:
                        option["option_id"] = f"{question_code}_{chr(65 + index)}"
                existing_extra_data["buttons"] = normalized_cta_hint
                state["extra_data"] = existing_extra_data
                normalized_output["cta_hint"] = normalized_cta_hint

        cls.set_last_playbook_question_code_in_state(
            state,
            question_code=normalized_output.get("question_code") if isinstance(normalized_output, dict) else None,
        )
        cls.sync_schedule_button_with_stage_in_state(state)

    @classmethod
    def build_segment_detector_payload_from_state(
        cls,
        state: Any,
    ) -> dict[str, Any]:
        customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        segment_answers = cls.normalize_segment_answers(state.get(cls.SEGMENT_ANSWERS_STATE_KEY))

        payload: dict[str, Any] = {
            "purpose": customer_info.purpose if customer_info is not None else None,
        }
        for field_name in SEGMENT_ANSWER_FIELD_NAMES:
            payload[field_name] = segment_answers.get(field_name)
        return payload

    @classmethod
    def has_segment_detector_input_from_state(cls, state: Any) -> bool:
        customer_info = cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY))
        segment_answers = cls.normalize_segment_answers(state.get(cls.SEGMENT_ANSWERS_STATE_KEY))
        return bool(customer_info and customer_info.purpose) or any(segment_answers.values())

    @classmethod
    def build_state_snapshot_from_mapping(cls, state: Any) -> CollectorStateSnapshot:
        return CollectorStateSnapshot(
            customer_info=cls.normalize_customer_info(state.get(cls.CUSTOMER_INFO_STATE_KEY)),
            current_stage=cls.get_current_stage_from_state(state),
            current_status=cls.get_current_status_from_state(state),
            latest_segments=cls.get_latest_segments_from_state(state),
        )

    async def get_customer_info(
        self,
        *,
        user_id: str,
        session_id: str,
    ) -> CustomerInfo | None:
        collector_session_id = self.build_collector_session_id(session_id)
        session = await self.session_service.get_session(
            app_name=self.session_app_name,
            user_id=user_id,
            session_id=collector_session_id,
        )
        if session is None:
            return None

        session_state = getattr(session, "state", {}) or {}
        return self.normalize_customer_info(session_state.get(self.CUSTOMER_INFO_STATE_KEY))

    async def get_state_snapshot(
        self,
        *,
        user_id: str,
        session_id: str,
    ) -> CollectorStateSnapshot | None:
        collector_session_id = self.build_collector_session_id(session_id)
        session = await self.session_service.get_session(
            app_name=self.session_app_name,
            user_id=user_id,
            session_id=collector_session_id,
        )
        if session is None:
            return None

        session_state = getattr(session, "state", {}) or {}
        return self.build_state_snapshot_from_mapping(session_state)
