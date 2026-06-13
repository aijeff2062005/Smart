import argparse
import json
import logging
import os
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.embedder_utils import Embedder  # noqa: E402
from src.utils.milvus_utils import MilvusUtils  # noqa: E402
from src.utils.property_postgres_utils import PropertyPostgresUtils  # noqa: E402

logger = logging.getLogger(__name__)

COLLECTION_NAME = "property_resolution"
PROPERTY_VIEW_NAME = "property_listing_total"
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MAX_TITLE_LENGTH = 1024
MAX_CONTENT_LENGTH = 8192
MAX_EMBEDDING_TEXT_LENGTH = 16384
MAX_JSON_FIELD_BYTES = 60000

POI_GROUPS = (
    ("food", "Ăn uống"),
    ("religious", "Tôn giáo"),
    ("finance", "Tài chính"),
    ("healthcare", "Y tế"),
    ("retail", "Bán lẻ"),
    ("public_services", "Dịch vụ công"),
    ("police_station", "Công an"),
    ("education", "Giáo dục"),
    ("entertainment", "Giải trí"),
    ("leisure", "Thư giãn"),
    ("transport", "Giao thông"),
)

POI_SUBCATEGORY_LABELS = {
    "restaurant": "nhà hàng/quán ăn",
    "cafe": "quán cà phê",
    "school": "trường học",
    "kindergarten": "mầm non",
    "university": "đại học",
    "hospital": "bệnh viện",
    "clinic": "phòng khám",
    "pharmacy": "nhà thuốc",
    "supermarket": "siêu thị",
    "mall": "trung tâm thương mại",
    "bank": "ngân hàng",
    "atm": "ATM",
    "station": "nhà ga/trạm",
    "metro": "metro",
    "bus_stop": "trạm xe buýt",
    "police": "công an",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync property resolution records from PostgreSQL into Milvus.")
    parser.add_argument(
        "--collection",
        default=COLLECTION_NAME,
        help=f"Target Milvus collection. Defaults to '{COLLECTION_NAME}'.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=200,
        help="Number of PostgreSQL rows and Milvus upserts per batch.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of rows to sync from the property listing view.",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Delete existing records from the target collection before syncing.",
    )
    parser.add_argument(
        "--load",
        action="store_true",
        help="Load the collection into memory after sync completes.",
    )
    return parser.parse_args()


def normalize_whitespace(value: str) -> str:
    return " ".join(value.split())


def normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    text = normalize_whitespace(str(value).strip())
    if not text:
        return None
    return text


def normalize_project_name(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    return normalize_whitespace(text.replace("_", " "))


def truncate_text(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    return value[:max_length]


def normalize_decimal(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        return None


def normalize_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def json_size_bytes(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def compact_json_list(value: list[Any], max_bytes: int = MAX_JSON_FIELD_BYTES) -> list[Any]:
    compacted = []
    for item in value:
        candidate = [*compacted, item]
        if json_size_bytes(candidate) > max_bytes:
            break
        compacted.append(item)
    return compacted


def normalize_json_list(value: Any, max_bytes: int = MAX_JSON_FIELD_BYTES) -> list[Any]:
    if not isinstance(value, list):
        return []
    return compact_json_list(value, max_bytes=max_bytes)


def normalize_poi_list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        return []

    def _poi_distance_key(item: Any) -> float:
        if not isinstance(item, dict):
            return float("inf")
        distance = normalize_decimal(item.get("distance_m"))
        return distance if distance is not None else float("inf")

    sorted_poi_items = sorted(value, key=_poi_distance_key)
    return compact_json_list(sorted_poi_items)


def format_decimal_text(value: float | None) -> str | None:
    if value is None:
        return None
    return format_decimal_text_from_decimal(Decimal(str(value)))


def format_decimal_text_from_decimal(value: Decimal) -> str:
    number = value.normalize()
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_price_text(price: float | None) -> str | None:
    if price is None:
        return None

    amount = Decimal(str(price))
    one_billion = Decimal("1000000000")
    one_million = Decimal("1000000")

    if amount >= one_billion:
        return f"{format_decimal_text_from_decimal(amount / one_billion)} tỷ"
    if amount >= one_million:
        return f"{format_decimal_text_from_decimal(amount / one_million)} triệu"
    return format_decimal_text_from_decimal(amount)


def format_size_text(size: float | None) -> str | None:
    if size is None:
        return None
    return f"{format_decimal_text(size)} m2"


def normalize_size_to_m2(size: Any, unit: Any) -> float | None:
    normalized_size = normalize_decimal(size)
    if normalized_size is None:
        return None

    normalized_unit = normalize_text(unit)
    if normalized_unit in {"hecta", "ha"}:
        return normalized_size * 10000
    return normalized_size


def format_size_embedding_text(record: dict[str, Any]) -> str | None:
    size_m2 = record.get("size")
    original_size = record.get("size_original")
    original_unit = normalize_text(record.get("size_unit_string"))

    if size_m2 is None:
        return None

    size_m2_text = format_size_text(size_m2)
    if original_size is None or original_unit is None or original_unit == "m²":
        return size_m2_text

    original_size_text = format_decimal_text(original_size)
    if original_size_text is None:
        return size_m2_text

    return f"{original_size_text} {original_unit} ({size_m2_text})"


def format_distance_text(value: Any) -> str | None:
    distance = normalize_decimal(value)
    if distance is None:
        return None
    distance_decimal = Decimal(str(distance))
    if distance >= 1000:
        kilometers = (distance_decimal / Decimal("1000")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return f"{format_decimal_text_from_decimal(kilometers)} km"
    meters = distance_decimal.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{format_decimal_text_from_decimal(meters)} m"


def normalize_poi_subcategory(value: Any) -> str | None:
    subcategory = normalize_text(value)
    if subcategory is None:
        return None
    return POI_SUBCATEGORY_LABELS.get(subcategory.lower(), subcategory.replace("_", " "))


def format_poi_item(poi: Any) -> str | None:
    if not isinstance(poi, dict):
        return None

    name = normalize_text(poi.get("name"))
    if name is None:
        return None

    parts = [name]
    subcategory = normalize_poi_subcategory(poi.get("subcategory"))
    if subcategory:
        parts.append(f"({subcategory})")

    distance = format_distance_text(poi.get("distance_m"))
    if distance:
        parts.append(f"cách {distance}")

    return " ".join(parts)


def build_poi_text(record: dict[str, Any]) -> str | None:
    lines = []
    for group_key, group_label in POI_GROUPS:
        count = record.get(f"{group_key}_poi_count")
        if count is None or count <= 0:
            continue

        poi_items = normalize_poi_list(record.get(f"{group_key}_poi"))

        def _poi_distance_key(item: Any) -> float:
            if not isinstance(item, dict):
                return float("inf")
            distance = normalize_decimal(item.get("distance_m"))
            return distance if distance is not None else float("inf")

        sorted_poi_items = sorted(poi_items, key=_poi_distance_key)
        rendered_items = [rendered for poi in sorted_poi_items[:5] if (rendered := format_poi_item(poi)) is not None]
        if rendered_items:
            lines.append(f"- {group_label}: {'; '.join(rendered_items)}")
        else:
            lines.append(f"- {group_label}: có {count} địa điểm xung quanh")

    if not lines:
        return None
    return "\n".join(lines)


def append_text_line(lines: list[str], label: str, value: Any) -> None:
    text = normalize_text(value)
    if text:
        lines.append(f"- {label}: {text}")


def append_number_line(lines: list[str], label: str, value: int | float | None, suffix: str = "") -> None:
    if value is not None:
        lines.append(f"- {label}: {format_decimal_text(float(value))}{suffix}")


def build_embedding_text(record: dict[str, Any]) -> str:
    sections = []

    content_lines = []
    append_text_line(content_lines, "Tiêu đề", record.get("title"))
    append_text_line(content_lines, "Mô tả", record.get("content"))
    if content_lines:
        sections.append("Nội dung:\n" + "\n".join(content_lines))

    category_lines = []
    append_text_line(category_lines, "Nhóm", record.get("property_category"))
    append_text_line(category_lines, "Loại nhà", record.get("house_type"))
    append_text_line(category_lines, "Loại căn hộ", record.get("apartment_type"))
    append_text_line(category_lines, "Loại đất", record.get("land_type"))
    append_text_line(category_lines, "Loại thương mại", record.get("commercial_type"))
    if category_lines:
        sections.append("Nhóm bất động sản:\n" + "\n".join(category_lines))

    location_lines = []
    append_text_line(location_lines, "Địa chỉ", record.get("full_address"))
    append_text_line(location_lines, "Dự án", record.get("project_name"))
    street_parts = [part for part in (record.get("street_number"), record.get("street_name")) if part]
    if street_parts:
        location_lines.append(f"- Đường: {' '.join(street_parts)}")
    append_text_line(location_lines, "Phường/Xã", record.get("ward_name"))
    append_text_line(location_lines, "Quận/Huyện", record.get("district_name"))
    append_text_line(location_lines, "Tỉnh/Thành phố", record.get("province_name"))
    if location_lines:
        sections.append("Vị trí:\n" + "\n".join(location_lines))

    price_size_lines = []
    price_text = format_price_text(record.get("price"))
    if price_text:
        price_size_lines.append(f"- Giá: {price_text}")
    size_text = format_size_embedding_text(record)
    if size_text:
        price_size_lines.append(f"- Diện tích: {size_text}")
    if price_size_lines:
        sections.append("Giá và diện tích:\n" + "\n".join(price_size_lines))

    specs_lines = []
    append_number_line(specs_lines, "Số tầng", record.get("floors"))
    append_number_line(specs_lines, "Phòng ngủ", record.get("bedrooms"))
    append_number_line(specs_lines, "Phòng tắm", record.get("bathrooms"))
    append_number_line(specs_lines, "Phòng khách", record.get("reception_rooms"))
    append_number_line(specs_lines, "Phòng ăn", record.get("dining_rooms"))
    append_text_line(specs_lines, "Nội thất", record.get("furnishing_status"))
    append_text_line(specs_lines, "Hướng nhà", record.get("property_direction"))
    append_text_line(specs_lines, "Hướng ban công", record.get("balcony_direction"))
    if specs_lines:
        sections.append("Thông số bất động sản:\n" + "\n".join(specs_lines))

    legal_information = normalize_text(record.get("legal_information"))
    if legal_information:
        sections.append(f"Pháp lý:\n- {legal_information}")

    poi_text = build_poi_text(record)
    if poi_text:
        sections.append("Tiện ích xung quanh:\n" + poi_text)

    return "\n\n".join(sections)


def normalize_row(row: dict[str, Any]) -> dict[str, Any] | None:
    listing_id = normalize_text(row.get("property_listing_id"))
    title = normalize_text(row.get("subject"))

    if listing_id is None or title is None:
        return None

    normalized = {
        "id": listing_id,
        "lead_id": normalize_text(row.get("source_lead_id")),
        "source": normalize_text(row.get("source")),
        "lead_type": normalize_text(row.get("lead_type")),
        "listing_type": normalize_text(row.get("type")),
        "title": title,
        "content": normalize_text(row.get("body")),
        "property_category": normalize_text(row.get("category_name")),
        "house_type": normalize_text(row.get("house_type_name")),
        "apartment_type": normalize_text(row.get("apartment_type_name")),
        "land_type": normalize_text(row.get("land_type_name")),
        "commercial_type": normalize_text(row.get("commercial_type_name")),
        "latitude": normalize_decimal(row.get("latitude")),
        "longitude": normalize_decimal(row.get("longitude")),
        "project_name": normalize_project_name(row.get("project_name")),
        "province_name": normalize_text(row.get("region_name_v3")),
        "district_name": normalize_text(row.get("area_name")),
        "ward_name": normalize_text(row.get("ward_name_v3")),
        "street_name": normalize_text(row.get("street_name")),
        "street_number": normalize_text(row.get("street_number")),
        "full_address": normalize_text(row.get("address_v3")),
        "price": normalize_int(row.get("price")),
        "size": normalize_size_to_m2(row.get("size"), row.get("size_unit_string")),
        "size_original": normalize_decimal(row.get("size")),
        "size_unit_string": normalize_text(row.get("size_unit_string")),
        "floors": normalize_int(row.get("floors")),
        "bedrooms": normalize_int(row.get("bedrooms")),
        "bathrooms": normalize_int(row.get("bathrooms")),
        "reception_rooms": normalize_int(row.get("reception_rooms")),
        "dining_rooms": normalize_int(row.get("dining_rooms")),
        "furnishing_status": normalize_text(row.get("furnishing_sell_desc")),
        "property_direction": normalize_text(row.get("direction_desc")),
        "balcony_direction": normalize_text(row.get("balconydirection_desc")),
        "legal_information": normalize_text(row.get("property_legal_document_desc")),
        "attachments": normalize_json_list(row.get("images")),
    }
    for group_key, _ in POI_GROUPS:
        normalized[f"{group_key}_poi_count"] = normalize_int(row.get(group_key))
        normalized[f"{group_key}_poi"] = normalize_poi_list(row.get(f"{group_key}_poi"))

    normalized["title"] = truncate_text(normalized["title"], MAX_TITLE_LENGTH)
    normalized["content"] = truncate_text(normalized["content"], MAX_CONTENT_LENGTH)
    normalized["embedding_text"] = truncate_text(build_embedding_text(normalized), MAX_EMBEDDING_TEXT_LENGTH)
    return normalized


def quote_identifier(value: str) -> str:
    if not IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid PostgreSQL identifier: {value!r}")
    return f'"{value}"'


def build_select_query(schema_name: str, batch_size: int, offset: int, limit: int | None) -> str:
    effective_limit = batch_size if limit is None else min(batch_size, max(limit - offset, 0))
    qualified_view = f"{quote_identifier(schema_name)}.{quote_identifier(PROPERTY_VIEW_NAME)}"
    return f"""
        SELECT
            property_listing_id,
            source_lead_id,
            source,
            lead_type,
            type,
            subject,
            body,
            category_name,
            house_type_name,
            apartment_type_name,
            land_type_name,
            commercial_type_name,
            latitude,
            longitude,
            project_name,
            region_name_v3,
            area_name,
            ward_name_v3,
            street_name,
            street_number,
            address_v3,
            price,
            size,
            size_unit_string,
            floors,
            bedrooms,
            bathrooms,
            reception_rooms,
            dining_rooms,
            furnishing_sell_desc,
            direction_desc,
            balconydirection_desc,
            food,
            food_poi,
            religious,
            religious_poi,
            finance,
            finance_poi,
            healthcare,
            healthcare_poi,
            retail,
            retail_poi,
            public_services,
            public_services_poi,
            police_station,
            police_station_poi,
            education,
            education_poi,
            entertainment,
            entertainment_poi,
            leisure,
            leisure_poi,
            transport,
            transport_poi,
            property_legal_document_desc,
            images
        FROM {qualified_view}
        WHERE property_listing_id IS NOT NULL AND subject IS NOT NULL
        ORDER BY property_listing_id
        LIMIT {effective_limit} OFFSET {offset}
    """


def fetch_source_rows(
    postgres: PropertyPostgresUtils,
    schema_name: str,
    batch_size: int,
    limit: int | None,
):
    offset = 0
    while True:
        if limit is not None and offset >= limit:
            break

        query = build_select_query(schema_name=schema_name, batch_size=batch_size, offset=offset, limit=limit)
        rows = postgres.fetch_all(query)
        if not rows:
            break

        yield rows
        offset += len(rows)


def ensure_collection_exists(milvus: MilvusUtils, collection_name: str) -> None:
    if milvus.has_collection(collection_name):
        return
    raise RuntimeError(
        f"Milvus collection '{collection_name}' does not exist. "
        "Create it first with scripts/create_property_resolution_collection.py."
    )


def truncate_collection(milvus: MilvusUtils, collection_name: str) -> None:
    logger.info("Deleting all existing records from collection '%s'...", collection_name)
    milvus.delete_data(collection_name=collection_name, filter_expr='id != ""')


def sync_source(
    postgres: PropertyPostgresUtils,
    milvus: MilvusUtils,
    embedder: Embedder,
    collection_name: str,
    schema_name: str,
    batch_size: int,
    limit: int | None,
) -> int:
    synced_count = 0

    for raw_rows in fetch_source_rows(postgres=postgres, schema_name=schema_name, batch_size=batch_size, limit=limit):
        normalized_rows = []
        for row in raw_rows:
            normalized = normalize_row(row)
            if normalized is None:
                continue
            normalized_rows.append(normalized)

        if not normalized_rows:
            continue

        embedding_texts = [row["embedding_text"] for row in normalized_rows]
        embeddings = embedder.embed_batch(embedding_texts)

        upsert_payload = []
        for row, embedding in zip(normalized_rows, embeddings, strict=True):
            if not embedding:
                logger.warning("Skipping id=%s because embedding generation returned an empty vector.", row["id"])
                continue

            upsert_payload.append(
                {
                    "id": row["id"],
                    "lead_id": row["lead_id"] or "",
                    "source": row["source"] or "",
                    "lead_type": row["lead_type"] or "",
                    "listing_type": row["listing_type"] or "",
                    "title": row["title"],
                    "content": row["content"] or "",
                    "property_category": row["property_category"] or "",
                    "house_type": row["house_type"] or "",
                    "apartment_type": row["apartment_type"] or "",
                    "land_type": row["land_type"] or "",
                    "commercial_type": row["commercial_type"] or "",
                    "latitude": row["latitude"] if row["latitude"] is not None else 0.0,
                    "longitude": row["longitude"] if row["longitude"] is not None else 0.0,
                    "project_name": row["project_name"] or "",
                    "province_name": row["province_name"] or "",
                    "district_name": row["district_name"] or "",
                    "ward_name": row["ward_name"] or "",
                    "street_name": row["street_name"] or "",
                    "street_number": row["street_number"] or "",
                    "full_address": row["full_address"] or "",
                    "price": row["price"] if row["price"] is not None else 0,
                    "size": row["size"] if row["size"] is not None else 0.0,
                    "floors": row["floors"] if row["floors"] is not None else 0,
                    "bedrooms": row["bedrooms"] if row["bedrooms"] is not None else 0,
                    "bathrooms": row["bathrooms"] if row["bathrooms"] is not None else 0,
                    "reception_rooms": row["reception_rooms"] if row["reception_rooms"] is not None else 0,
                    "dining_rooms": row["dining_rooms"] if row["dining_rooms"] is not None else 0,
                    "furnishing_status": row["furnishing_status"] or "",
                    "property_direction": row["property_direction"] or "",
                    "balcony_direction": row["balcony_direction"] or "",
                    "food_poi_count": row["food_poi_count"] or 0,
                    "food_poi": row["food_poi"],
                    "religious_poi_count": row["religious_poi_count"] or 0,
                    "religious_poi": row["religious_poi"],
                    "finance_poi_count": row["finance_poi_count"] or 0,
                    "finance_poi": row["finance_poi"],
                    "healthcare_poi_count": row["healthcare_poi_count"] or 0,
                    "healthcare_poi": row["healthcare_poi"],
                    "retail_poi_count": row["retail_poi_count"] or 0,
                    "retail_poi": row["retail_poi"],
                    "public_services_poi_count": row["public_services_poi_count"] or 0,
                    "public_services_poi": row["public_services_poi"],
                    "police_station_poi_count": row["police_station_poi_count"] or 0,
                    "police_station_poi": row["police_station_poi"],
                    "education_poi_count": row["education_poi_count"] or 0,
                    "education_poi": row["education_poi"],
                    "entertainment_poi_count": row["entertainment_poi_count"] or 0,
                    "entertainment_poi": row["entertainment_poi"],
                    "leisure_poi_count": row["leisure_poi_count"] or 0,
                    "leisure_poi": row["leisure_poi"],
                    "transport_poi_count": row["transport_poi_count"] or 0,
                    "transport_poi": row["transport_poi"],
                    "legal_information": row["legal_information"] or "",
                    "attachments": row["attachments"],
                    "embedding_text": row["embedding_text"],
                    "embedding": embedding,
                }
            )

        if not upsert_payload:
            continue

        milvus.client.upsert(collection_name=collection_name, data=upsert_payload)
        synced_count += len(upsert_payload)
        logger.info(
            "Upserted %s records from '%s.%s' into '%s'.",
            len(upsert_payload),
            schema_name,
            PROPERTY_VIEW_NAME,
            collection_name,
        )

    return synced_count


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s | %(name)s | %(message)s")

    args = parse_args()
    if args.batch_size <= 0:
        raise ValueError("--batch-size must be greater than 0")
    if args.limit is not None and args.limit <= 0:
        raise ValueError("--limit must be greater than 0")

    postgres = PropertyPostgresUtils()
    milvus = MilvusUtils()
    embedder = Embedder()
    schema_name = os.getenv("PROPERTY_POSTGRES_SCHEMA", "public").strip() or "public"

    ensure_collection_exists(milvus, args.collection)

    if args.truncate:
        truncate_collection(milvus, args.collection)

    total_synced = sync_source(
        postgres=postgres,
        milvus=milvus,
        embedder=embedder,
        collection_name=args.collection,
        schema_name=schema_name,
        batch_size=args.batch_size,
        limit=args.limit,
    )

    milvus.flush_collection(args.collection)
    if args.load:
        milvus.load_collection(args.collection)

    logger.info("Sync completed. Total upserted records: %s", total_synced)


if __name__ == "__main__":
    main()
