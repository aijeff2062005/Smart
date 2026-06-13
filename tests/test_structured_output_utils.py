from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput, PrimaryIntent
from src.utils.structured_output_utils import parse_structured_output


def test_parse_structured_output_unwraps_output_key():
    raw_output = """
    {
      "intent_routing": {
        "routing_units": [
          {
            "primary_intent": "general_conversation",
            "interaction_mode": "direct_answer",
            "normalized_user_query": "Xin chao",
            "reasoning_brief": "Loi chao hoi don gian."
          }
        ]
      }
    }
    """

    result = parse_structured_output(
        raw_output=raw_output,
        schema_model=IntentRoutingOutput,
        output_key="intent_routing",
    )

    assert result.routing_units[0].primary_intent == PrimaryIntent.GENERAL_CONVERSATION


def test_parse_structured_output_reads_json_code_fence():
    raw_output = """
    Mình trả về JSON như sau:
    ```json
    {
      "routing_units": [
        {
          "primary_intent": "out_of_scope",
          "interaction_mode": "direct_answer",
          "normalized_user_query": "Lam bai tap toan dum toi",
          "reasoning_brief": "Khong thuoc pham vi bat dong san."
        }
      ]
    }
    ```
    """

    result = parse_structured_output(
        raw_output=raw_output,
        schema_model=IntentRoutingOutput,
    )

    assert result.routing_units[0].primary_intent == PrimaryIntent.OUT_OF_SCOPE


def test_parse_structured_output_reads_balanced_json_from_mixed_text():
    raw_output = """
    Ket qua hop le:
    {
      "routing_units": [
        {
          "primary_intent": "buyer_matching",
          "interaction_mode": "standalone_query",
          "normalized_user_query": "Tim can 2 phong ngu duoi 6 ty",
          "reasoning_brief": "Nguoi dung muon duoc goi y can phu hop."
        }
      ]
    }
    Cam on.
    """

    result = parse_structured_output(
        raw_output=raw_output,
        schema_model=IntentRoutingOutput,
    )

    assert result.routing_units[0].primary_intent == PrimaryIntent.BUYER_MATCHING
