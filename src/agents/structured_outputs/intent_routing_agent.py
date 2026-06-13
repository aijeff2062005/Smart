from enum import StrEnum

from pydantic import BaseModel, Field


class PrimaryIntent(StrEnum):
    PROPERTY_DETAIL = "property_detail"
    MARKET_INSIGHT = "market_insight"
    BUYER_MATCHING = "buyer_matching"
    RENTING_MATCHING = "renting_matching"
    SELLING_SUPPORTER = "selling_supporter"
    LEASING_SUPPORTER = "leasing_supporter"
    GENERAL_CONVERSATION = "general_conversation"
    OUT_OF_SCOPE = "out_of_scope"


class InteractionMode(StrEnum):
    STANDALONE_QUERY = "standalone_query"
    CONTEXTUAL_FOLLOWUP = "contextual_followup"
    CLARIFICATION_NEEDED = "clarification_needed"
    DIRECT_ANSWER = "direct_answer"


class IntentRoutingUnit(BaseModel):
    primary_intent: PrimaryIntent = Field(
        description="The main business intent category for this routing unit.",
        examples=["property_detail"],
    )
    interaction_mode: InteractionMode = Field(
        description="How this routing unit behaves in the conversation flow.",
        examples=["contextual_followup"],
    )
    normalized_user_query: str = Field(
        description="A concise and normalized Vietnamese query for this routing unit.",
        examples=[
            "Kiểm tra giá bán của căn đang được nhắc tới trong hội thoại.",
            "Mua nhà Quận 7 để ở với ngân sách tối đa khoảng 10 tỷ.",
        ],
    )
    reasoning_brief: str = Field(
        description="A short explanation of why this routing unit was created.",
        examples=[
            "Người dùng hỏi thuộc tính của một căn cụ thể và dùng tham chiếu 'căn này', nên đây là property_detail dạng follow-up theo context."
        ],
    )


class IntentRoutingOutput(BaseModel):
    skip_downstream_response: bool = Field(
        default=False,
        description=(
            "True when the latest turn only provides customer-profile, qualification, role/owned-asset, "
            "or playbook-answer information and should not trigger downstream QA/domain response agents."
        ),
        examples=[False],
    )
    routing_units: list[IntentRoutingUnit] = Field(
        description="Ordered routing units extracted from the latest user turn.",
        min_length=1,
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "skip_downstream_response": False,
                    "routing_units": [
                        {
                            "primary_intent": "buyer_matching",
                            "interaction_mode": "standalone_query",
                            "normalized_user_query": "Tìm các căn 2 phòng ngủ ở Thảo Điền dưới 6 tỷ.",
                            "reasoning_brief": "Người dùng muốn được gợi ý bất động sản phù hợp theo tiêu chí.",
                        },
                        {
                            "primary_intent": "market_insight",
                            "interaction_mode": "standalone_query",
                            "normalized_user_query": "So sánh mặt bằng giá khu Thảo Điền với các khu lân cận.",
                            "reasoning_brief": "Người dùng đồng thời muốn có thêm góc nhìn về thị trường khu vực.",
                        },
                        {
                            "primary_intent": "buyer_matching",
                            "interaction_mode": "standalone_query",
                            "normalized_user_query": "Mua nhà Quận 7 để ở với ngân sách tối đa khoảng 10 tỷ.",
                            "reasoning_brief": "Người dùng muốn tìm bất động sản phù hợp theo khu vực và ngân sách, nhưng câu gốc cần được chuẩn hóa để downstream truy hồi tốt hơn.",
                        },
                    ],
                }
            ]
        }
    }
