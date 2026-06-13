from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
ANALYSIS_DIR = ROOT_DIR / "market-insight-data" / "analysis"
OUTPUT_CSV = ROOT_DIR / "market-insight-data" / "market_insight_rag_dataset.csv"
TARGET_ROWS = 300
MIN_CONTENT_LENGTH = 140

DISTRICT_DISPLAY_NAMES = {
    "binhthanh": "Bình Thạnh",
    "govap": "Gò Vấp",
    "phunhuan": "Phú Nhuận",
    "tanbinh": "Tân Bình",
    "tanphu": "Tân Phú",
    "thuduc": "Thủ Đức",
}

SECTION_ALIASES = {
    "Giới thiệu chung": "Tổng quan khu vực",
    "Biến động thị trường": "Biến động thị trường",
    "Xu hướng tăng giảm về giá": "Mặt bằng giá và xu hướng tăng giảm",
    "Tình hình bất động sản": "Tình hình các phân khúc",
    "Tiện ích xung quanh": "Tiện ích và kết nối",
    "Dự án sắp tới triển khai": "Nguồn cung tương lai và hạ tầng",
}


@dataclass
class Chunk:
    source_file: str
    title: str
    content: str


EMBEDDING_SUBSTITUTIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bTP\.\s*HCM\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bHCMC\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bQ([1-4])\s+(\d{4})\b"), r"quý \1 năm \2"),
    (re.compile(r"\bQ([1-4])\b"), r"quý \1"),
    (re.compile(r"\bCBD\b", flags=re.I), "khu trung tâm"),
    (re.compile(r"\bnon-CBD\b", flags=re.I), "ngoài khu trung tâm"),
    (re.compile(r"\bGrade A\b", flags=re.I), "hạng A"),
    (re.compile(r"\bGrade B\b", flags=re.I), "hạng B"),
    (
        re.compile(r"\bFDI\b", flags=re.I),
        "vốn đầu tư trực tiếp nước ngoài FDI",
    ),
    (re.compile(r"\bGDP\b", flags=re.I), "tổng sản phẩm quốc nội GDP"),
    (
        re.compile(r"\bGRDP\b", flags=re.I),
        "tổng sản phẩm trên địa bàn GRDP",
    ),
    (
        re.compile(r"\bCPI\b", flags=re.I),
        "chỉ số giá tiêu dùng CPI",
    ),
    (
        re.compile(r"\bVN-Index\b", flags=re.I),
        "chỉ số chứng khoán Việt Nam VN-Index",
    ),
    (
        re.compile(r"\bNLA\b", flags=re.I),
        "diện tích cho thuê thuần NLA",
    ),
    (
        re.compile(r"\bRBF\b", flags=re.I),
        "nhà xưởng xây sẵn RBF",
    ),
    (
        re.compile(r"\bRBW\b", flags=re.I),
        "nhà kho xây sẵn RBW",
    ),
    (
        re.compile(r"\bESG\b", flags=re.I),
        "môi trường xã hội quản trị ESG",
    ),
    (
        re.compile(r"\bCNTT\b", flags=re.I),
        "công nghệ thông tin CNTT",
    ),
]


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def build_embedding_text(title: str, content: str) -> str:
    title_parts = [normalize_whitespace(part) for part in title.split("|")]
    title_block = "\n".join(
        [
            f"Tiêu đề: {title_parts[0]}",
            f"Chủ đề: {title_parts[1] if len(title_parts) > 1 else title_parts[0]}",
        ]
    )
    embedding_text = f"{title_block}\nNội dung: {content}"

    for pattern, replacement in EMBEDDING_SUBSTITUTIONS:
        embedding_text = pattern.sub(replacement, embedding_text)

    embedding_text = re.sub(
        r"Thành phố Hồ Chí Minh\s*\(\s*Thành phố Hồ Chí Minh\s*\)",
        "Thành phố Hồ Chí Minh",
        embedding_text,
    )
    embedding_text = re.sub(r"\s+([,.;:])", r"\1", embedding_text)
    embedding_text = re.sub(r"\bquý ([1-4]) năm (\d{4})\b", r"quý \1 năm \2", embedding_text)
    embedding_text = re.sub(r"\bquý ([1-4])\b", r"quý \1", embedding_text)
    return "\n".join(normalize_whitespace(line) for line in embedding_text.splitlines() if line.strip())


def clean_text(raw_text: str) -> str:
    cleaned = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.split("</content>")[0]
    cleaned = re.sub(r"<parameter[^>]*>.*", "", cleaned, flags=re.S)
    return cleaned.strip()


def split_paragraphs(text: str) -> list[str]:
    return [normalize_whitespace(paragraph) for paragraph in text.split("\n\n") if paragraph.strip()]


def protect_abbreviations(text: str) -> tuple[str, dict[str, str]]:
    replacements = {
        "TP.HCM": "TP__HCM",
        "TP. HCM": "TP__HCM",
        "m²/tháng": "m2__thang",
        "USD/m²": "USD__m2",
        "VND/m²": "VND__m2",
        "Q.": "Q__",
    }
    protected = text
    for original, replacement in replacements.items():
        protected = protected.replace(original, replacement)
    reverse = {value: key for key, value in replacements.items()}
    return protected, reverse


def restore_abbreviations(text: str, reverse: dict[str, str]) -> str:
    restored = text
    for replacement, original in reverse.items():
        restored = restored.replace(replacement, original)
    return restored


def split_atomic_units(text: str) -> list[str]:
    protected, reverse = protect_abbreviations(text)
    sentence_parts = [
        restore_abbreviations(part.strip(), reverse)
        for part in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỵ0-9])", protected)
        if part.strip()
    ]

    atomic_units: list[str] = []
    for sentence in sentence_parts:
        if len(sentence) <= 360:
            atomic_units.append(sentence)
            continue

        clause_parts = [
            normalize_whitespace(part)
            for part in re.split(r"(?<=;)\s+|(?<=:)\s+(?=[A-ZÀ-Ỵ0-9])", sentence)
            if normalize_whitespace(part)
        ]
        if len(clause_parts) == 1:
            atomic_units.append(sentence)
        else:
            atomic_units.extend(clause_parts)
    return atomic_units


def group_units(units: list[str], desired_groups: int) -> list[str]:
    if not units:
        return []

    group_count = max(1, min(desired_groups, len(units)))
    total_length = sum(len(unit) for unit in units)
    target_length = max(180, total_length // group_count)

    groups: list[str] = []
    current: list[str] = []
    current_length = 0

    for index, unit in enumerate(units):
        remaining_units = len(units) - index
        remaining_groups = group_count - len(groups)

        should_flush = current and current_length >= target_length and remaining_units >= remaining_groups
        if should_flush:
            groups.append(" ".join(current))
            current = []
            current_length = 0

        current.append(unit)
        current_length += len(unit)

        must_flush = remaining_units == remaining_groups - 1
        if must_flush and current:
            groups.append(" ".join(current))
            current = []
            current_length = 0

    if current:
        groups.append(" ".join(current))

    return [normalize_whitespace(group) for group in groups if normalize_whitespace(group)]


def district_name_from_path(path: Path, heading: str) -> str:
    match = re.search(r"thị trường bất động sản (.*?),\s*TP", heading, flags=re.I)
    if match:
        return normalize_whitespace(match.group(1))

    if path.stem.startswith("quan"):
        return f"Quận {path.stem.replace('quan', '')}"

    return DISTRICT_DISPLAY_NAMES.get(path.stem, path.stem.replace("_", " ").title())


def quarterly_label_from_path(path: Path) -> str:
    match = re.search(r"_Q([1-4])_(\d{4})$", path.stem)
    if not match:
        return path.stem
    quarter, year = match.groups()
    return f"HCMC Q{quarter} {year}"


def infer_theme(section: str, text: str, is_quarterly: bool) -> str:
    lowered = text.lower()
    section_key = section.lower()

    if "gdp" in lowered or "fdi" in lowered or "xuất khẩu" in lowered or "cpi" in lowered:
        return "Bối cảnh vĩ mô, thương mại và dòng vốn"
    if "văn phòng" in lowered or "grade a" in lowered or "grade b" in lowered:
        return "Văn phòng, hấp thụ và nhu cầu thuê"
    if "bán lẻ" in lowered or "cbd" in lowered or "trung tâm thương mại" in lowered:
        return "Bán lẻ, mặt bằng prime và sức hút thương hiệu"
    if "căn hộ" in lowered or "sơ cấp" in lowered or "thứ cấp" in lowered:
        return "Căn hộ, nguồn cung và mặt bằng giá"
    if "biệt thự" in lowered or "nhà phố" in lowered:
        return "Biệt thự, nhà phố và xu hướng vùng ven"
    if "công nghiệp" in lowered or "rbf" in lowered or "rbw" in lowered or "ha" in lowered:
        return "Bất động sản công nghiệp và kho xưởng"
    if "tiện ích" in section_key or any(
        keyword in lowered for keyword in ["metro", "sân bay", "bệnh viện", "trường học", "công viên"]
    ):
        return "Tiện ích, kết nối và chất lượng sống"
    if "dự án" in section_key or any(
        keyword in lowered for keyword in ["giai đoạn", "mở rộng", "thủ thiêm", "metro", "dự kiến"]
    ):
        return "Dự án tương lai, hạ tầng và nguồn cung mới"
    if "rủi ro" in lowered or "cơ hội" in lowered or "luật" in lowered or "pháp lý" in lowered:
        return "Rủi ro, pháp lý và cơ hội đầu tư"
    if "giá" in section_key:
        return "Diễn biến giá và so sánh khu vực"
    if "biến động" in section_key:
        return "Nhịp vận động thị trường theo giai đoạn"
    if "tình hình" in section_key:
        return "Tình hình từng phân khúc bất động sản"
    if is_quarterly:
        return "Tổng quan thị trường và triển vọng"
    return SECTION_ALIASES.get(section, section)


def build_title(source_label: str, section: str, text: str, is_quarterly: bool) -> str:
    theme = infer_theme(section, text, is_quarterly=is_quarterly)
    return f"{source_label} | {theme}"


def chunk_section(
    source_file: str,
    source_label: str,
    section: str,
    text: str,
    desired_groups: int,
    is_quarterly: bool,
) -> list[Chunk]:
    units = split_atomic_units(text)
    groups = group_units(units, desired_groups)

    enriched_groups: list[str] = []
    for index, group in enumerate(groups):
        enriched = group
        left = index - 1
        right = index + 1
        while len(enriched) < MIN_CONTENT_LENGTH and (left >= 0 or right < len(groups)):
            if left >= 0:
                enriched = f"{groups[left]} {enriched}"
                left -= 1
            if len(enriched) >= MIN_CONTENT_LENGTH:
                break
            if right < len(groups):
                enriched = f"{enriched} {groups[right]}"
                right += 1
        enriched_groups.append(normalize_whitespace(enriched))

    chunks: list[Chunk] = []
    for group in enriched_groups:
        title = build_title(source_label, section, group, is_quarterly=is_quarterly)
        content = normalize_whitespace(f"{source_label}. {group}")
        chunks.append(Chunk(source_file=source_file, title=title, content=content))
    return chunks


def district_chunk_plan(section: str) -> int:
    return {
        "Giới thiệu chung": 2,
        "Biến động thị trường": 4,
        "Xu hướng tăng giảm về giá": 4,
        "Tình hình bất động sản": 3,
        "Tiện ích xung quanh": 1,
        "Dự án sắp tới triển khai": 1,
    }.get(section, 1)


def quarterly_chunk_plan(text: str) -> int:
    lowered = text.lower()
    if any(keyword in lowered for keyword in ["gdp", "fdi", "xuất khẩu", "cpi", "du lịch"]):
        return 4
    if "văn phòng" in lowered:
        return 2
    if "bán lẻ" in lowered:
        return 2
    if "căn hộ" in lowered:
        return 2
    if "biệt thự" in lowered or "nhà phố" in lowered:
        return 1
    if "công nghiệp" in lowered or "rbf" in lowered or "rbw" in lowered:
        return 2
    return 2


def build_district_chunks(path: Path) -> list[Chunk]:
    paragraphs = split_paragraphs(clean_text(path.read_text(encoding="utf-8")))
    heading = paragraphs[0]
    source_label = district_name_from_path(path, heading)

    chunks: list[Chunk] = []
    for paragraph in paragraphs[1:]:
        if ":" not in paragraph:
            continue
        section, body = paragraph.split(":", 1)
        section = section.strip()
        body = body.strip()
        desired_groups = district_chunk_plan(section)
        chunks.extend(
            chunk_section(
                source_file=path.name,
                source_label=source_label,
                section=section,
                text=body,
                desired_groups=desired_groups,
                is_quarterly=False,
            )
        )
    return chunks


def build_quarterly_chunks(path: Path) -> list[Chunk]:
    paragraphs = split_paragraphs(clean_text(path.read_text(encoding="utf-8")))
    source_label = quarterly_label_from_path(path)

    chunks: list[Chunk] = []
    for index, paragraph in enumerate(paragraphs, start=1):
        section = f"Đoạn {index}"
        desired_groups = quarterly_chunk_plan(paragraph)
        chunks.extend(
            chunk_section(
                source_file=path.name,
                source_label=source_label,
                section=section,
                text=paragraph,
                desired_groups=desired_groups,
                is_quarterly=True,
            )
        )
    return chunks


def deduplicate_chunks(chunks: list[Chunk]) -> list[Chunk]:
    seen: set[str] = set()
    deduped: list[Chunk] = []
    for chunk in chunks:
        key = normalize_whitespace(chunk.content).lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(chunk)
    return deduped


def select_balanced_rows(chunks_by_file: dict[str, list[Chunk]], target_rows: int) -> list[Chunk]:
    ordered_files = sorted(
        chunks_by_file,
        key=lambda name: (0 if name.startswith("analysis_CBRE") else 1, name),
    )
    selected: list[Chunk] = []

    preferred_pool = {
        file_name: [chunk for chunk in chunks if len(chunk.content) >= 120]
        for file_name, chunks in chunks_by_file.items()
    }
    fallback_pool = {
        file_name: [chunk for chunk in chunks if len(chunk.content) < 120]
        for file_name, chunks in chunks_by_file.items()
    }

    for pool in (preferred_pool, fallback_pool):
        while len(selected) < target_rows:
            added_in_round = False
            for file_name in ordered_files:
                source_chunks = pool[file_name]
                if not source_chunks:
                    continue
                selected.append(source_chunks.pop(0))
                added_in_round = True
                if len(selected) == target_rows:
                    break
            if not added_in_round:
                break

    return selected


def build_dataset() -> list[Chunk]:
    chunks_by_file: dict[str, list[Chunk]] = {}

    for path in sorted(ANALYSIS_DIR.glob("*.txt")):
        if path.name.startswith("analysis_CBRE"):
            candidates = build_quarterly_chunks(path)
        else:
            candidates = build_district_chunks(path)
        chunks_by_file[path.name] = deduplicate_chunks(candidates)

    selected = select_balanced_rows(chunks_by_file, TARGET_ROWS)
    if len(selected) < TARGET_ROWS:
        raise RuntimeError(f"Không đủ dữ liệu để tạo {TARGET_ROWS} dòng. Hiện chỉ có {len(selected)} dòng.")
    return selected


def write_csv(rows: list[Chunk]) -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["title", "content", "embedding_text"])
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "title": row.title,
                    "content": row.content,
                    "embedding_text": build_embedding_text(row.title, row.content),
                }
            )


def main() -> None:
    rows = build_dataset()
    write_csv(rows)
    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
