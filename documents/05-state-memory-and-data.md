# State, Memory Và Data Dependencies

Tài liệu này mô tả nơi hệ thống lưu state, cách memory được dùng trong follow-up, và các nguồn dữ liệu phục vụ RAG/DMN. Đọc tài liệu này trước khi sửa callback, state key, resolver hoặc scripts sync dữ liệu.

## ADK session state

Google ADK session service được tạo trong:

```text
src/agents/baselines/session_service.py
```

Database URL được build từ:

```text
GG_ADK_POSTGRES_HOST
GG_ADK_POSTGRES_PORT
GG_ADK_POSTGRES_USER
GG_ADK_POSTGRES_PASSWORD
GG_ADK_POSTGRES_DB
```

Session key logic:

```text
app_name + user_id + session_id
```

Điểm cần nhớ:

- Cùng `user_id` và `session_id` sẽ reuse conversation state.
- `get_or_create_session()` chịu được race khi nhiều coroutine cùng tạo session.
- `append_event_with_session_retry()` xử lý stale-session error bằng cách reload và retry.
- `get_session_lock()` tạo lock theo logical session để tránh race khi append event thủ công.

## App names và state namespace

Mỗi agent/runtime có `app_name` riêng trong constants. Ví dụ:

| Constant | Value |
| --- | --- |
| `AGENT_X_AGENT_APP_NAME` | `agent_x_agent` |
| `CHATBOT_QA_AGENT_APP_NAME` | `chatbot_qa_agent` |
| `DOMAIN_PARALLEL_AGENT_APP_NAME` | `domain_parallel_agent` |
| `BUYER_MATCHING_AGENT_APP_NAME` | `buyer_matching_agent` |
| `PROPERTY_DETAIL_AGENT_APP_NAME` | `property_detail_agent` |
| `MARKET_INSIGHT_AGENT_APP_NAME` | `market_insight_agent` |

Khi đọc state bằng API chính, `AgentX` load session từ `CHATBOT_QA_AGENT_APP_NAME`. Đây là session app name được truyền vào root sequential runtime.

## Conversation unit memory

State key:

```text
conversation_unit_memory
```

Memory này được cập nhật sau khi `ChatbotQAAgent` hoặc `AgentX` có `unit_responses`. Mục tiêu:

- Lưu snapshot các unit response gần đây.
- Hỗ trợ follow-up như "căn số 2", "listing vừa rồi", "so sánh căn trước".
- Giúp domain query agent reuse context đúng intent.

Rủi ro khi sửa:

- Reuse memory quá rộng có thể làm câu trả lời bám context cũ nhưng sai câu hỏi mới.
- Cross-intent follow-up cần ưu tiên recency và intent phù hợp.
- Khi đổi shape của unit response, phải cập nhật callback/helper đọc memory.

## Orchestration state keys

Các state key chính nằm trong `src/constants/*` và helper mapping nằm ở:

```text
src/agents/callbacks/orchestration_state.py
```

Nhóm state quan trọng:

| State key | Ý nghĩa |
| --- | --- |
| `intent_routing_output` | Output từ `IntentRoutingAgent`. |
| `buyer_matching_query_plan` | Query plan cho buyer matching. |
| `buyer_matching_process_result` | Retrieval/enrichment result cho buyer matching. |
| `buyer_matching_response` | User-facing response của buyer matching. |
| `property_detail_query_plan` | Query plan cho property detail. |
| `property_detail_process_result` | Retrieval/enrichment result cho property detail. |
| `property_detail_response` | User-facing response của property detail. |
| `property_detail_attachments` | Attachments/selection map cho property detail. |
| `market_insight_query_plan` | Query plan cho market insight. |
| `market_insight_process_result` | Semantic retrieval result cho market insight. |
| `market_insight_response` | User-facing response của market insight. |
| `general_conversation_response` | Response small talk. |
| `out_of_scope_response` | Response fallback ngoài domain. |
| `response_composer_final_response` | Final response sau composer. |
| `playbook_guidance_response` | Guidance nếu playbook agent sinh output. |

Khi thêm intent/domain mới:

1. Thêm enum trong `PrimaryIntent`.
2. Thêm constants app/model/state keys.
3. Cập nhật resolver functions trong `orchestration_state.py`.
4. Cập nhật `DomainParallelAgent`.
5. Cập nhật streaming author resolver trong `AgentX` và `ChatbotQAAgent`.
6. Thêm prompt, schemas và tests.

## Customer info state

`CustomerInfoService` quản lý state liên quan hồ sơ khách và sales stage:

| State key | Ý nghĩa |
| --- | --- |
| `customer_info` | Hồ sơ khách đã merge/normalize. |
| `has_product_inquiry` | User có hỏi sản phẩm/listing không. |
| `has_scheduled` | User có tín hiệu đặt lịch không. |
| `has_commit_signal` | User có tín hiệu cam kết/chốt không. |
| `current_stage` | Stage hiện tại từ stage detector. |
| `current_status` | Status hiện tại dùng cho snapshot. |
| `playbook_output` | Output từ playbook DMN/service. |
| `playbook_last_question_code` | Câu hỏi playbook gần nhất. |
| `segment_main` | Segment chính. |
| `segment_sub` | Segment phụ. |
| `segment_status` | Trạng thái segment. |
| `segment_output` | Raw segment output. |
| `segment_answers` | Câu trả lời segment/questionnaire đã thu thập. |

API chính không trả toàn bộ state này. `AgentX._build_response_state()` gọi `CustomerInfoService.build_state_snapshot_from_mapping()` và loại một số field null.

## Redis

Redis settings:

```text
REDIS_HOST
REDIS_PORT
REDIS_DB
REDIS_PASSWORD
REDIS_PREFIX
REDIS_MAX_CONNECTIONS
CONVERSATION_STATE_TTL_SECONDS
```

Utility chính:

```text
src/utils/redis_utils.py
```

Key được prefix:

```text
{REDIS_PREFIX}:{key}
```

`RedisUtils.set_cache()` default TTL là `86400` giây nếu caller không truyền TTL. Conversation state TTL mặc định trong settings là `21600` giây.

Khi debug Redis:

- Kiểm tra host theo mode chạy (`localhost` vs `redis`).
- Kiểm tra prefix trước khi search key.
- Redis utility log warning nhưng không nhất thiết làm toàn bộ flow fail.

## Milvus collections

Milvus settings:

```text
MILVUS_HOST
MILVUS_PORT
MILVUS_USER
MILVUS_PASSWORD
MILVUS_DB_NAME
```

Collections chính:

| Collection | Env var | Dùng cho |
| --- | --- | --- |
| `property_resolution` | `RAG_PROPERTY_RESOLUTION_COLLECTION` | Buyer matching và property detail candidate retrieval. |
| `market_insight` | `RAG_MARKET_INSIGHT_COLLECTION` | Market insight semantic search. |

Các threshold/limit:

| Env var | Ý nghĩa |
| --- | --- |
| `RAG_PROPERTY_DETAIL_CANDIDATE_LIMIT` | Số candidate property detail. |
| `RAG_PROPERTY_DETAIL_SEMANTIC_SCORE_THRESHOLD` | Ngưỡng semantic score property detail. |
| `RAG_BUYER_MATCHING_CANDIDATE_LIMIT` | Số candidate buyer matching. |
| `RAG_BUYER_MATCHING_SEMANTIC_SCORE_THRESHOLD` | Ngưỡng semantic score buyer matching. |
| `RAG_MARKET_INSIGHT_CANDIDATE_LIMIT` | Số candidate market insight. |
| `RAG_MARKET_INSIGHT_SEMANTIC_SCORE_THRESHOLD` | Ngưỡng semantic score market insight. |
| `RAG_MARKET_INSIGHT_FALLBACK_CANDIDATE_COUNT` | Số fallback candidate khi cần. |

## Property resolution collection

Script tạo collection:

```bash
uv run python scripts/create_property_resolution_collection.py --create-db-if-missing --load
```

Options quan trọng:

| Option | Ý nghĩa |
| --- | --- |
| `--dim` | Embedding dimension, default từ `EMBEDDING_DIMENSION`. |
| `--drop-existing` | Drop collection cũ trước khi tạo lại. Cẩn thận vì mất dữ liệu. |
| `--load` | Load collection sau khi tạo. |
| `--create-db-if-missing` | Tạo Milvus database nếu chưa tồn tại. |

Schema có:

- Primary key `id`.
- Metadata listing/property như `lead_id`, `source`, `listing_type`, `title`, `content`.
- Địa chỉ có full-text fields như `province_name`, `district_name`, `ward_name`, `street_name`, `full_address`.
- Thuộc tính như `price`, `size`, `bedrooms`, `bathrooms`, directions, POIs.
- JSON fields như `attachments`, POI lists.
- `embedding_text` và vector `embedding`.

Script sync từ PostgreSQL:

```bash
uv run python scripts/sync_property_resolution_to_milvus.py --batch-size 200 --load
```

Options:

| Option | Ý nghĩa |
| --- | --- |
| `--collection` | Target collection, default `property_resolution`. |
| `--batch-size` | Số rows/upserts mỗi batch. |
| `--limit` | Giới hạn số rows sync để test nhanh. |
| `--truncate` | Xóa records trong collection trước khi sync. |
| `--load` | Load collection sau sync. |

Nguồn dữ liệu mặc định:

```text
PROPERTY_VIEW_NAME = property_listing_total
```

Config cần có:

- `PROPERTY_POSTGRES_*`
- `MILVUS_*`
- `EMBEDDING_*`

## Market insight collection

Script sync:

```bash
uv run python scripts/sync_market_insight_to_milvus.py --create-db-if-missing --load
```

Default CSV:

```text
market-insight-data/market_insight_rag_dataset.csv
```

Options:

| Option | Ý nghĩa |
| --- | --- |
| `--csv-path` | Path tới CSV. |
| `--collection` | Target collection, default `market_insight`. |
| `--dim` | Embedding dimension, default từ `EMBEDDING_DIMENSION`. |
| `--batch-size` | Batch size embed/insert. |
| `--drop-existing` | Drop collection trước khi tạo lại. |
| `--truncate` | Xóa dữ liệu hiện tại trước khi insert. |
| `--load` | Load collection sau sync. |
| `--create-db-if-missing` | Tạo Milvus DB nếu chưa có. |

Schema hiện đơn giản:

- `id` auto id.
- `content` text.
- `embedding` vector.

## Embedding, chunker và reranker

Embedding settings:

```text
EMBEDDING_BASE_URL
EMBEDDING_MODEL_NAME
EMBEDDING_API_KEY
EMBEDDING_DIMENSION
```

Reranker settings:

```text
RERANKER_BASE_URL
RERANKER_API_KEY
RERANKER_MODEL_NAME
RERANKER_TOP_N
```

Chunker settings:

```text
CHUNKER_CHUNK_SIZE
CHUNKER_CHUNK_OVERLAP
CHUNKER_MODEL_NAME
```

Điểm cần nhớ:

- `EMBEDDING_DIMENSION` phải khớp collection schema.
- Nếu đổi embedding model, cân nhắc recreate/resync collection.
- Reranker model nên hỗ trợ tiếng Việt/đa ngôn ngữ.

## DMN services

Settings:

```text
STAGE_DETECTOR_DMN_URL
PLAYBOOK_DMN_URL
SEGMENT_DETECTOR_DMN_URL
```

Nếu `PLAYBOOK_DMN_URL` hoặc `SEGMENT_DETECTOR_DMN_URL` rỗng, settings sẽ derive từ `STAGE_DETECTOR_DMN_URL`:

- URL kết thúc bằng `/stage_detector` sẽ derive playbook thành `/segment_playbook_table_v1`.
- URL kết thúc bằng `/stage_detector` sẽ derive segment thành `/segment_detector`.

Docker Compose chạy service:

```text
kogito-stage-detector
```

DMN resources nằm trong:

```text
real_estate_rule/src/main/resources
```

Files đáng chú ý:

- `stage_detector.dmn`
- `segment_detector.dmn`
- `playbook.dmn`
- `question_query_plan.dmn`
- `Addressing_rule.dmn`

Khi sửa DMN:

1. Sửa file `.dmn`.
2. Build lại service `kogito-stage-detector`.
3. Chạy health check `/q/health`.
4. Chạy lại test hoặc smoke conversation có liên quan stage/segment/playbook.

