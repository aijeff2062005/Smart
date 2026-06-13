import csv
from pathlib import Path

from scripts.test_intent_routing_agent import load_cases

from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)


def _routing_unit_payload(primary_intent: str = "general_conversation") -> dict[str, str]:
    return {
        "primary_intent": primary_intent,
        "interaction_mode": "direct_answer",
        "normalized_user_query": "Người dùng cung cấp thông tin qualification cho hồ sơ khách hàng.",
        "reasoning_brief": "Lượt này chỉ cung cấp thông tin cho luồng khai thác nhu cầu.",
    }


def test_intent_routing_output_supports_multiple_routing_units():
    output = IntentRoutingOutput.model_validate(
        {
            "routing_units": [
                {
                    "primary_intent": "buyer_matching",
                    "interaction_mode": "standalone_query",
                    "normalized_user_query": "Tìm căn 2 phòng ngủ ở Thảo Điền dưới 6 tỷ.",
                    "reasoning_brief": "Người dùng muốn được gợi ý các căn phù hợp theo tiêu chí.",
                },
                {
                    "primary_intent": "market_insight",
                    "interaction_mode": "standalone_query",
                    "normalized_user_query": "So sánh mặt bằng giá Thảo Điền với các khu lân cận.",
                    "reasoning_brief": "Người dùng đồng thời muốn có thêm góc nhìn thị trường khu vực.",
                },
            ]
        }
    )

    assert len(output.routing_units) == 2
    assert output.routing_units[0].primary_intent == PrimaryIntent.BUYER_MATCHING
    assert output.routing_units[1].interaction_mode == InteractionMode.STANDALONE_QUERY


def test_intent_routing_output_defaults_to_running_downstream_response():
    output = IntentRoutingOutput.model_validate({"routing_units": [_routing_unit_payload()]})

    assert output.skip_downstream_response is False


def test_intent_routing_output_can_skip_downstream_response_branch():
    output = IntentRoutingOutput.model_validate(
        {
            "skip_downstream_response": True,
            "routing_units": [_routing_unit_payload()],
        }
    )

    assert output.skip_downstream_response is True
    assert output.routing_units[0].primary_intent == PrimaryIntent.GENERAL_CONVERSATION


def test_load_cases_parses_expected_routing_units_json(tmp_path: Path):
    csv_path = tmp_path / "intent_routing_cases.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["case_id", "user_query", "conversation_context", "expected_routing_units"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "case_id": "mixed_turn",
                "user_query": "Tìm căn 2PN dưới 6 tỷ và cho biết thêm mặt bằng giá khu này",
                "conversation_context": "",
                "expected_routing_units": (
                    '[{"primary_intent":"buyer_matching","interaction_mode":"standalone_query",'
                    '"normalized_user_query":"Tìm căn 2 phòng ngủ dưới 6 tỷ.",'
                    '"reasoning_brief":"Người dùng muốn được gợi ý bất động sản phù hợp theo tiêu chí."},'
                    '{"primary_intent":"market_insight","interaction_mode":"standalone_query",'
                    '"normalized_user_query":"Cho biết mặt bằng giá của khu vực liên quan.",'
                    '"reasoning_brief":"Người dùng đồng thời muốn có thêm thông tin thị trường."}]'
                ),
            }
        )

    cases = load_cases(csv_path)

    assert len(cases) == 1
    assert cases[0].case_id == "mixed_turn"
    assert len(cases[0].expected_routing_units) == 2
    assert cases[0].expected_routing_units[0] == IntentRoutingUnit(
        primary_intent=PrimaryIntent.BUYER_MATCHING,
        interaction_mode=InteractionMode.STANDALONE_QUERY,
        normalized_user_query="Tìm căn 2 phòng ngủ dưới 6 tỷ.",
        reasoning_brief="Người dùng muốn được gợi ý bất động sản phù hợp theo tiêu chí.",
    )
