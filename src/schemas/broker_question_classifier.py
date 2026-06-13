from enum import StrEnum

from pydantic import BaseModel, Field


class BrokerModule(StrEnum):
    POST_MANAGEMENT = "post_management"
    PROPERTY_MANAGEMENT = "property_management"
    LEAD_MANAGEMENT = "lead_management"
    CAMPAIGN_MANAGEMENT = "campaign_management"
    CROSS_MODULE = "cross_module"
    AI_COPILOT = "ai_copilot"
    OTHERS = "others"


class ClassificationConfidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AuthRequiredReason(StrEnum):
    NONE = "none"
    BROKER_MODULE = "broker_module"
    CUSTOMER_GROUP_2 = "customer_group_2"


class BrokerQuestionClassification(BaseModel):
    module: BrokerModule = Field(description="The classified broker module.")
    confidence: ClassificationConfidence = Field(description="Model's confidence in the classification.")
    reasoning: str = Field(description="Short Vietnamese explanation of why this module was chosen.")
    auth_required: bool = Field(
        default=False,
        description="Whether the question requires login and should be blocked for anonymous users.",
    )
    auth_required_reason: AuthRequiredReason = Field(
        default=AuthRequiredReason.NONE,
        description="Why this question requires login when auth_required is true.",
    )
