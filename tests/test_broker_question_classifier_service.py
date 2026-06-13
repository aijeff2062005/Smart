from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.schemas.broker_question_classifier import (
    AuthRequiredReason,
    BrokerModule,
    BrokerQuestionClassification,
    ClassificationConfidence,
)
from src.services import broker_question_classifier_service
from src.services.broker_question_classifier_service import (
    classify_broker_question,
    is_broker_module_question,
)


def _fake_llm_response(content: str) -> SimpleNamespace:
    message = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice])


@pytest.fixture
def mock_settings():
    with patch.object(broker_question_classifier_service, "get_settings") as mock:
        settings = MagicMock()
        settings.llm.get_model_name.return_value = "gpt-4o-mini"
        settings.llm.base_url = "https://api.example.com/v1"
        settings.llm.api_key = "test-key"
        mock.return_value = settings
        yield mock


@pytest.mark.anyio
async def test_classify_returns_post_management(mock_settings):
    payload = (
        '{"module":"post_management","confidence":"high","auth_required":true,'
        '"auth_required_reason":"broker_module","reasoning":"Hỏi về hiệu suất bài đăng."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Bài đăng nào của tôi có nhiều inbox nhất tuần này?")

    assert isinstance(result, BrokerQuestionClassification)
    assert result.module == BrokerModule.POST_MANAGEMENT
    assert result.confidence == ClassificationConfidence.HIGH
    assert result.auth_required is True
    assert result.auth_required_reason == AuthRequiredReason.BROKER_MODULE


@pytest.mark.anyio
async def test_classify_returns_lead_management(mock_settings):
    payload = '{"module":"lead_management","confidence":"high","reasoning":"Hỏi về trạng thái lead."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Lead nào đang nguội dần?")

    assert result is not None
    assert result.module == BrokerModule.LEAD_MANAGEMENT


@pytest.mark.anyio
async def test_classify_returns_others_for_off_topic(mock_settings):
    payload = (
        '{"module":"others","confidence":"high","auth_required":false,'
        '"auth_required_reason":"none","reasoning":"Ngoài lĩnh vực broker."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Hôm nay thời tiết thế nào?")

    assert result is not None
    assert result.module == BrokerModule.OTHERS
    assert result.auth_required is False
    assert result.auth_required_reason == AuthRequiredReason.NONE


@pytest.mark.anyio
async def test_classify_returns_none_when_model_not_configured():
    with patch.object(broker_question_classifier_service, "get_settings") as mock:
        settings = MagicMock()
        settings.llm.get_model_name.return_value = ""
        mock.return_value = settings

        result = await classify_broker_question("Lead nào đang nguội dần?")

    assert result is None


@pytest.mark.anyio
async def test_classify_returns_none_when_litellm_raises(mock_settings):
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(side_effect=RuntimeError("LLM provider error")),
    ):
        result = await classify_broker_question("Lead nào đang nguội dần?")

    assert result is None


@pytest.mark.anyio
async def test_classify_returns_none_for_empty_input(mock_settings):
    result = await classify_broker_question("")
    assert result is None

    result_ws = await classify_broker_question("   ")
    assert result_ws is None


@pytest.mark.anyio
async def test_classify_returns_none_when_content_blank(mock_settings):
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response("")),
    ):
        result = await classify_broker_question("Lead nào đang nguội dần?")

    assert result is None


@pytest.mark.anyio
async def test_classify_returns_none_when_content_malformed(mock_settings):
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response("not a json")),
    ):
        result = await classify_broker_question("Lead nào đang nguội dần?")

    assert result is None


@pytest.mark.anyio
async def test_is_broker_module_question_true_for_valid_module(mock_settings):
    payload = '{"module":"campaign_management","confidence":"high","reasoning":"Hỏi về campaign."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        flag = await is_broker_module_question("Campaign nào đang đốt tiền nhưng không hiệu quả?")

    assert flag is True


@pytest.mark.anyio
async def test_is_broker_module_question_false_for_others(mock_settings):
    payload = '{"module":"others","confidence":"high","reasoning":"Ngoài phạm vi."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        flag = await is_broker_module_question("Cho tôi công thức nấu phở")

    assert flag is False


@pytest.mark.anyio
async def test_is_broker_module_question_false_when_classification_fails(mock_settings):
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        flag = await is_broker_module_question("Lead nào đang nguội dần?")

    assert flag is False


@pytest.mark.anyio
async def test_classify_returns_customer_group_2_fallback_when_llm_fails_for_detailed_valuation(mock_settings):
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        result = await classify_broker_question("Căn hộ đường Nguyễn Xiển, Quận 9 giá bao nhiêu?")

    assert result is not None
    assert result.module == BrokerModule.OTHERS
    assert result.auth_required is True
    assert result.auth_required_reason == AuthRequiredReason.CUSTOMER_GROUP_2


@pytest.mark.anyio
async def test_is_broker_module_question_false_for_customer_buying_intent(mock_settings):
    payload = '{"module":"others","confidence":"high","reasoning":"Customer signal: mình mua để ở."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        flag = await is_broker_module_question("Mình mua để ở, giá tầm bao nhiêu vậy?")

    assert flag is False


@pytest.mark.anyio
async def test_is_broker_module_question_false_for_customer_asking_inventory(mock_settings):
    payload = (
        '{"module":"others","confidence":"high","auth_required":true,'
        '"auth_required_reason":"customer_group_2","reasoning":"Khách hỏi inventory từ vai người mua."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        flag = await is_broker_module_question("Dự án này còn căn 2 phòng ngủ không?")

    assert flag is False


@pytest.mark.anyio
async def test_is_broker_module_question_false_for_customer_legal_question(mock_settings):
    payload = '{"module":"others","confidence":"high","reasoning":"Khách hỏi pháp lý dự án từ vai người mua."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        flag = await is_broker_module_question("Tầm 3 tỷ. Pháp lý dự án ổn không?")

    assert flag is False


@pytest.mark.anyio
async def test_classify_returns_others_for_customer_question(mock_settings):
    payload = '{"module":"others","confidence":"high","reasoning":"Khách hỏi thuộc tính căn từ vai người mua."}'
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Căn này có view sông không?")

    assert result is not None
    assert result.module == BrokerModule.OTHERS


@pytest.mark.anyio
async def test_classify_marks_customer_group_2_as_auth_required(mock_settings):
    payload = (
        '{"module":"others","confidence":"high","auth_required":true,'
        '"auth_required_reason":"customer_group_2","reasoning":"Khách hỏi tồn kho dự án cụ thể."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Vinhomes Grand Park còn căn nào?")

    assert result is not None
    assert result.module == BrokerModule.OTHERS
    assert result.auth_required is True
    assert result.auth_required_reason == AuthRequiredReason.CUSTOMER_GROUP_2


@pytest.mark.anyio
async def test_classify_allows_project_overview_for_anonymous(mock_settings):
    payload = (
        '{"module":"others","confidence":"high","auth_required":false,'
        '"auth_required_reason":"none","reasoning":"Overview dự án được phép cho anonymous."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Thông tin về Vinhomes Grand Park")

    assert result is not None
    assert result.auth_required is False
    assert result.auth_required_reason == AuthRequiredReason.NONE


@pytest.mark.anyio
async def test_classify_allows_generic_buyer_matching_for_anonymous(mock_settings):
    payload = (
        '{"module":"others","confidence":"high","auth_required":false,'
        '"auth_required_reason":"none","reasoning":"Buyer intent chung được phép."}'
    )
    with patch.object(
        broker_question_classifier_service.litellm,
        "acompletion",
        new=AsyncMock(return_value=_fake_llm_response(payload)),
    ):
        result = await classify_broker_question("Tôi có 3 tỷ tìm căn hộ ở Thủ Đức")

    assert result is not None
    assert result.auth_required is False
    assert result.auth_required_reason == AuthRequiredReason.NONE
