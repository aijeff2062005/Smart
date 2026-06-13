from pathlib import Path


def test_property_detail_query_prompt_normalizes_colloquial_wording():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "property_detail_query.md"
    )
    description_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "descriptions"
        / "property_detail_query.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    description_content = description_path.read_text(encoding="utf-8")

    assert "`semantic_query` must read like a neutral retrieval query, not like spoken chat" in static_content
    assert "normalize colloquial wording such as `tài chính`, `tầm`, `khoảng`, `đổ lại`, `quay đầu`" in static_content
    assert "Do not place price, size, rooms, floors, or toilets into `semantic_query`" in static_content
    assert "Treat money wording as a budget or listing-price constraint and output filters in VND" in static_content
    assert "`tỷ` means billion VND and `triệu` means million VND" in static_content
    assert "Capped price wording such as `ngân sách`, `dưới`, `tối đa`, `đổ lại`, or `quay đầu`" in static_content
    assert "Range wording such as `3 đến 5 tỷ`, `3-5 tỷ`, or `3 tỷ tới 5 tỷ`" in static_content
    assert "Approximate wording such as `khoảng`, `tầm`, `ước chừng`, `cỡ`, `quanh`, or `xấp xỉ`" in static_content
    assert "preserve the cap intent" in static_content
    assert "budget in `tỷ`, prefer `listing_type = \"Mua bán\"`" in static_content
    assert "good `semantic_query`: `nhà`, `filters.district_name`: `Quận 7`" in static_content
    assert "When the user states a canonical province/city, district, or ward" in static_content
    assert "remove that exact location level from `semantic_query`" in static_content
    assert "`province_name`" in static_content
    assert "`district_name`" in static_content
    assert "`ward_name`" in static_content
    assert "normalize colloquial user wording into retrieval-friendly Vietnamese" in description_content
    assert "Do not keep low-signal spoken filler or slang in `semantic_query`" in description_content
    assert "Do not duplicate numeric constraints in `semantic_query`" in description_content
    assert "Do not keep canonical province, district, or ward only in `semantic_query`" in description_content


def test_market_insight_query_prompt_normalizes_colloquial_wording():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "market_insight_query.md"
    )
    description_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "descriptions"
        / "market_insight_query.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    description_content = description_path.read_text(encoding="utf-8")

    assert "`semantic_query` must read like a neutral retrieval query, not like spoken chat." in static_content
    assert "good `semantic_query`: `thị trường căn hộ Quận 7 năm nay`" in static_content
    assert "remove low-signal spoken filler such as `coi thử`, `giờ sao rồi`, `giùm mình`, `nha`, or `ta`" in static_content
    assert "normalize colloquial user wording into retrieval-friendly Vietnamese" in description_content
    assert "keep low-signal spoken filler in `semantic_query`" in description_content


def test_intent_routing_prompt_normalizes_user_query_wording():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "intent_routing_agent.md"
    )
    description_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "descriptions"
        / "intent_routing_agent.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    description_content = description_path.read_text(encoding="utf-8")

    assert "`normalized_user_query` must sound like a clean downstream handoff query, not like spoken chat." in static_content
    assert "good `normalized_user_query`: `Mua nhà Quận 7 để ở với ngân sách tối đa khoảng 10 tỷ.`" in static_content
    assert "good `normalized_user_query`: `Tìm hiểu giá nhà khu Đông hiện tại.`" in static_content
    assert "Normalize spoken Vietnamese into a cleaner downstream handoff query" in description_content
    assert "do not use `contextual_followup` only because the turn refers to `căn này`" in static_content
    assert "if the latest turn asks for a fact or attribute about an already loaded concrete property" in static_content
    assert "`pháp lý`" in static_content
    assert "with a clear limitation that the loaded record does not include that attribute" in static_content
    assert "`pháp lý căn này ra sao`" in static_content
    assert "Use `direct_answer` when the active payload can answer either with the fact itself or with the limitation" in description_content
    assert "Do not default to `contextual_followup` only because the turn depends on prior context." in description_content
    assert "A bare declaration of role, intent, need, or owned asset is not a QA request." in static_content
    assert "`Tôi có căn hộ muốn cho thuê` -> `skip_downstream_response=false`, `primary_intent=leasing_supporter`" in static_content
    assert "`Tôi có căn hộ muốn cho thuê, giá thuê khu này khoảng bao nhiêu?` -> `skip_downstream_response=false`" in static_content
    assert "The QA/domain branch exists to answer the user's questions or explicit requests." in description_content
    assert "Landlord lease declarations such as `Tôi có căn hộ muốn cho thuê`" in description_content
    assert "one named project with a general request to understand, review, or get advice on options inside that same project -> `property_detail`" in static_content
    assert "one named project plus explicit buying constraints such as budget, room count, size, candidate-search wording, or affordability -> `buyer_matching`" in static_content
    assert "one named project plus analytical wording such as `giá`, `so sánh`, `xu hướng`, `tiến độ`, `pháp lý`, `đầu tư`, or `mặt bằng giá` -> `market_insight`" in static_content
    assert "`Tôi cần tìm hiểu về dự án The Global City` -> `primary_intent=property_detail`" in static_content
    assert "`Tôi muốn mua dự án Vạn Phúc City bạn có thể tư vấn không` -> `primary_intent=property_detail`" in static_content
    assert "`Tôi có 60 tỷ ở Đường Đỗ Xuân Hợp` -> `primary_intent=buyer_matching`" in static_content
    assert "`Tôi có 60 tỷ muốn tìm căn ở The Global City` -> `primary_intent=buyer_matching`" in static_content
    assert "`Cho tôi phân tích tiến độ và pháp lý dự án The Global City` -> `primary_intent=market_insight`" in static_content
    assert "`So sánh giá The Global City với Eaton Park` -> `primary_intent=market_insight`" in static_content
    assert "When a turn names one concrete project, decide by the main job" in description_content
    assert "general project understanding, viewing options, or broad advice inside that project -> `property_detail`" in description_content
    assert "buying/search constraints such as budget, room count, size, or candidate-search wording -> `buyer_matching`" in description_content
    assert "analysis wording such as `giá`, `so sánh`, `xu hướng`, `tiến độ`, `pháp lý`, `đầu tư`, or `mặt bằng giá` -> `market_insight`" in description_content


def test_property_detail_query_prompt_accepts_named_project_scope():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "property_detail_query.md"
    )
    description_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "descriptions"
        / "property_detail_query.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    description_content = description_path.read_text(encoding="utf-8")

    assert "A named project alone can already be a valid property scope for this agent." in static_content
    assert "if the latest turn names one concrete project and asks to understand or view options in that project, keep that project as the main identity signal in `semantic_query`" in static_content
    assert "do not ask for clarification only because one named project may contain several listings" in static_content
    assert "Do not ask for clarification only because the user names one project but not an exact listing yet; let downstream retrieval resolve candidates inside that project first." in static_content
    assert "a standalone named-project query where the project itself is the initial property scope" in description_content
    assert "A named project alone can already be a grounded property scope; do not ask for clarification only because that project contains several listings." in description_content


def test_structured_output_examples_include_normalized_queries():
    buyer_schema_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "structured_outputs"
        / "buyer_matching_agent.py"
    )
    property_schema_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "structured_outputs"
        / "property_detail_agent.py"
    )
    market_schema_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "structured_outputs"
        / "market_insight_agent.py"
    )
    intent_schema_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "structured_outputs"
        / "intent_routing_agent.py"
    )

    buyer_content = buyer_schema_path.read_text(encoding="utf-8")
    property_content = property_schema_path.read_text(encoding="utf-8")
    market_content = market_schema_path.read_text(encoding="utf-8")
    intent_content = intent_schema_path.read_text(encoding="utf-8")

    assert '"mua nhà để ở"' in buyer_content
    assert '"căn hộ đường Nguyễn Văn Hưởng"' in buyer_content
    assert '"ward_name": "Phường An Khánh"' in buyer_content
    assert '"district_name": "Quận 7"' in buyer_content
    assert '"semantic_query": "nhà"' in property_content
    assert '"district_name": "Quận 7"' in property_content
    assert '"thị trường căn hộ Quận 7 năm nay"' in market_content
    assert '"Mua nhà Quận 7 để ở với ngân sách tối đa khoảng 10 tỷ."' in intent_content
