from pathlib import Path


def test_property_detail_response_prompt_preserves_numeric_listing_facts():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "property_detail_response.md"
    )
    runtime_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "instructions"
        / "property_detail_response.md"
    )

    content = static_prompt_path.read_text(encoding="utf-8")
    runtime_content = runtime_prompt_path.read_text(encoding="utf-8")

    assert "treat numeric property facts as immutable source data" in content
    assert "never swap fields such as `floors`, `rooms`, `toilets`, `size`, or `price`" in content
    assert 'if the payload says `floors: 3`, write `3 tầng` or omit floors entirely; never "repair" it into another number' in content
    assert "Read toon arrays literally:" in runtime_content
    assert "the header inside `{}` defines the exact field order" in runtime_content
    assert "quoted values stay a single field even if they contain commas or look numeric" in runtime_content
    assert "Field glossary for real-estate records:" in runtime_content
    assert "map values back to the header before writing natural language" in runtime_content
    assert "If you mention a numeric fact, copy it exactly from the payload or leave it out." in runtime_content
    assert "```toon" in runtime_content


def test_response_composer_prompt_preserves_exact_numeric_facts():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "response_composer_agent.md"
    )
    runtime_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "instructions"
        / "response_composer_agent.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    runtime_content = runtime_prompt_path.read_text(encoding="utf-8")

    assert "preserve exact numeric facts from unit responses when you mention them" in static_content
    assert 'If unit responses disagree on a numeric fact, do not reconcile or "fix" it yourself' in static_content
    assert "rewrite one numeric field into another during synthesis" in static_content
    assert "treat the domain unit response that directly answers the user's latest request as the source of truth" in static_content
    assert "never let playbook guidance introduce, upgrade, or contradict a factual claim" in static_content
    assert "infer legal certainty from generic phrases" in static_content
    assert "if playbook guidance contains factual property claims" in static_content
    assert "Read any embedded toon arrays literally:" in runtime_content
    assert "the header inside `{}` defines the exact field order" in runtime_content
    assert 'do not "fix" or normalize a row during synthesis' in runtime_content
    assert "Numeric facts inside unit responses are literal and must not be rewritten during synthesis." in runtime_content
    assert "```toon" in runtime_content

def test_response_composer_prompt_rewrites_mixed_language_customer_phrasing():
    static_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "static_instructions"
        / "response_composer_agent.md"
    )
    runtime_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "instructions"
        / "response_composer_agent.md"
    )

    static_content = static_prompt_path.read_text(encoding="utf-8")
    runtime_content = runtime_prompt_path.read_text(encoding="utf-8")

    assert "shortlist đúng gu hơn" not in static_content
    assert "rewrite it into natural Vietnamese before finalizing" in static_content
    assert "do not use `shortlist` in Vietnamese customer-facing replies" in static_content
    assert "Rewrite mixed English-Vietnamese wording" in runtime_content


def test_response_prompts_avoid_repetitive_confirm_back_openers():
    root = Path(__file__).resolve().parents[1]
    composer_static_path = root / "src" / "agents" / "prompts" / "static_instructions" / "response_composer_agent.md"
    composer_runtime_path = root / "src" / "agents" / "prompts" / "instructions" / "response_composer_agent.md"
    playbook_static_path = root / "src" / "agents" / "prompts" / "static_instructions" / "playbook_guidance_agent.md"
    playbook_runtime_path = root / "src" / "agents" / "prompts" / "instructions" / "playbook_guidance_agent.md"
    buyer_static_path = root / "src" / "agents" / "prompts" / "static_instructions" / "buyer_matching_response.md"
    property_static_path = root / "src" / "agents" / "prompts" / "static_instructions" / "property_detail_response.md"
    property_runtime_path = root / "src" / "agents" / "prompts" / "instructions" / "property_detail_response.md"
    market_static_path = root / "src" / "agents" / "prompts" / "static_instructions" / "market_insight_response.md"

    composer_static = composer_static_path.read_text(encoding="utf-8")
    composer_runtime = composer_runtime_path.read_text(encoding="utf-8")
    playbook_static = playbook_static_path.read_text(encoding="utf-8")
    playbook_runtime = playbook_runtime_path.read_text(encoding="utf-8")
    buyer_static = buyer_static_path.read_text(encoding="utf-8")
    property_static = property_static_path.read_text(encoding="utf-8")
    property_runtime = property_runtime_path.read_text(encoding="utf-8")
    market_static = market_static_path.read_text(encoding="utf-8")

    assert "do not start a follow-up by restating the known object or count" in composer_static
    assert "such as `Với 1 căn...`" in composer_static
    assert "Preserve the requested slot and options, but recast mechanical or repetitive lead-ins" in composer_runtime
    assert "avoid starting with repetitive confirm-back phrasing" in playbook_static
    assert "recast the sentence entirely" in playbook_static
    assert "Hiện anh/chị đang tự quản lý căn cho thuê này" in playbook_static
    assert "Khi tự quản lý căn này" in playbook_static
    assert "repair cramped spacing such as `Với1`" in playbook_runtime
    assert "do not restate already-known criteria as a first-sentence confirmation" in buyer_static
    assert "do not begin by confirming or restating the user's known property context" in property_static
    assert "avoid canned lead-ins such as `Mình cần xác nhận thêm...`" in property_static
    assert "Anh/chị cho mình tên dự án, khu vực hoặc mã căn" in property_static
    assert "if the user asks about one named project and the payload resolves several listings inside that same project, present a short shortlist of 2 to 3 standout options before asking which one they want to inspect further" in property_static
    assert "if the project scope is clear but the exact listing is not, prefer a shortlist over an immediate clarification question" in property_static
    assert "Trong dự án The Global City hiện có vài lựa chọn nổi bật theo tầm giá và diện tích khác nhau." in property_static
    assert "ask the next useful property identity question naturally" in property_runtime
    assert "avoid first-sentence confirm-back patterns such as `Với câu hỏi này...`" in market_static


def test_market_insight_response_runtime_prompt_decodes_toon_rows_literally():
    runtime_prompt_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "agents"
        / "prompts"
        / "instructions"
        / "market_insight_response.md"
    )

    runtime_content = runtime_prompt_path.read_text(encoding="utf-8")

    assert "Read toon arrays literally:" in runtime_content
    assert "the header inside `{}` defines the exact field order" in runtime_content
    assert "map values back to the header before summarizing" in runtime_content
    assert "If you mention a numeric fact, copy it exactly from the payload or state the limitation instead." in runtime_content
    assert "```toon" in runtime_content
