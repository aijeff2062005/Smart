from pathlib import Path


def test_buyer_matching_prompt_forbids_inventing_extra_numeric_constraints():
    prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "buyer_matching_query.md"
    )

    content = prompt_path.read_text(encoding="utf-8")

    assert "Populate a filter only when that exact constraint is explicitly stated" in content
    assert "Do not infer additional lifestyle defaults" in content
    assert (
        "if the user only mentions budget, do not invent `size`, `rooms`, `floors`, or `toilets` constraints" in content
    )
    assert "user says `có căn nào tầm 3 tỷ không` -> do not add `rooms`, `size`, `floors`, or `toilets`" in content


def test_buyer_matching_query_prompt_normalizes_colloquial_budget_wording():
    prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "buyer_matching_query.md"
    )

    content = prompt_path.read_text(encoding="utf-8")

    assert "`semantic_query` must read like a neutral search query, not like spoken chat." in content
    assert "Normalize colloquial wording into retrieval-friendly phrasing." in content
    assert "normalize `tài chính`, `tầm`, `khoảng`, `đổ lại`, `quay đầu`" in content
    assert "Do not place price, size, rooms, floors, or toilets into `semantic_query`" in content
    assert "Treat money wording as a budget constraint and output filters in VND" in content
    assert "`tỷ` means billion VND and `triệu` means million VND" in content
    assert "Capped budget wording such as `ngân sách`, `dưới`, `tối đa`, `đổ lại`, or `quay đầu`" in content
    assert "Range wording such as `3 đến 5 tỷ`, `3-5 tỷ`, or `3 tỷ tới 5 tỷ`" in content
    assert "Approximate wording such as `khoảng`, `tầm`, `ước chừng`, `cỡ`, `quanh`, or `xấp xỉ`" in content
    assert "preserve the cap intent" in content
    assert '`mua nhà`, `tìm căn để mua`, or buyer purpose `BUY` -> `listing_type = "Mua bán"`' in content
    assert "budget in `tỷ`, prefer `listing_type = \"Mua bán\"`" in content
    assert "good `semantic_query`: `mua nhà để ở`, `filters.district_name`: `Quận 7`" in content
    assert "bad `semantic_query`: `mua nhà Quận 7 để ở, tài chính khoảng 10 tỷ, quay đầu`" in content
    assert "Keep numeric constraints in `filters` instead of repeating them in `semantic_query`." in content
    assert "When the user states a canonical province/city, district, or ward" in content
    assert "remove that exact location level from `semantic_query`" in content
    assert "good `semantic_query`: `căn hộ đường Nguyễn Văn Hưởng`" in content
    assert "bad `semantic_query`: `căn hộ ở phường An Khánh, đường Nguyễn Văn Hưởng`" in content
    assert "`province_name`" in content
    assert "`district_name`" in content
    assert "`ward_name`" in content


def test_buyer_matching_response_prompt_preserves_numeric_listing_facts():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "buyer_matching_response.md"
    )
    runtime_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "instructions"
        / "buyer_matching_response.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    runtime_content = runtime_prompt_path.read_text(encoding="utf-8")

    assert "treat numeric candidate facts as immutable source data" in static_content
    assert "never swap one numeric field for another" in static_content
    assert "if the payload says `floors: 3`, write `3 tầng` or omit floors entirely; never write `4 tầng`" in static_content
    assert "Read toon arrays literally:" in runtime_content
    assert "the header inside `{}` defines the exact field order" in runtime_content
    assert "quoted values stay a single field even if they contain commas or look numeric" in runtime_content
    assert "Field glossary for real-estate records:" in runtime_content
    assert "correct phrasing: `nhà số 41, 3 tầng, 4 phòng ngủ, 5 nhà vệ sinh`" in runtime_content
    assert "map values back to the header before writing natural language" in runtime_content
    assert "Treat every numeric value in the payload as literal source data." in runtime_content
    assert "If you mention a number, copy it exactly from the payload or leave it out." in runtime_content
    assert "```toon" in runtime_content


def test_buyer_matching_prompts_avoid_mixed_language_customer_phrasing():
    prompt_root = Path(__file__).resolve().parents[1] / "src" / "agents" / "prompts"

    response_content = (
        prompt_root / "static_instructions" / "buyer_matching_response.md"
    ).read_text(encoding="utf-8")
    query_content = (
        prompt_root / "static_instructions" / "buyer_matching_query.md"
    ).read_text(encoding="utf-8")

    assert "Để shortlist đúng gu hơn" not in response_content
    assert "shortlist đúng gu hơn" not in response_content
    assert "do not use `shortlist` in customer-facing Vietnamese" in response_content
    assert "do not combine English terms" in query_content
