# Operations Và Troubleshooting

Tài liệu này dùng khi chạy local/Docker Compose hoặc debug lỗi runtime. Không bao gồm hướng dẫn CI/CD hoặc production deployment.

## Environment variables

Checklist `.env` tối thiểu:

| Nhóm | Biến |
| --- | --- |
| Logging | `LOG_LEVEL` |
| LLM | `LLM_SHARED_BASE_URL`, `LLM_SHARED_API_KEY`, `LLM_RESPONSE_MODEL_NAME`, `LLM_REASONING_MODEL_NAME` |
| AgentOps | `AGENTOPS_API_KEY`, `AGENTOPS_API_ENDPOINT`, `AGENTOPS_APP_URL`, `AGENTOPS_EXPORTER_ENDPOINT` |
| ADK Postgres | `GG_ADK_POSTGRES_HOST`, `GG_ADK_POSTGRES_PORT`, `GG_ADK_POSTGRES_USER`, `GG_ADK_POSTGRES_PASSWORD`, `GG_ADK_POSTGRES_DB` |
| Redis | `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB`, `REDIS_PREFIX`, `REDIS_MAX_CONNECTIONS`, `CONVERSATION_STATE_TTL_SECONDS` |
| Milvus | `MILVUS_HOST`, `MILVUS_PORT`, `MILVUS_DB_NAME` |
| RAG | `RAG_PROPERTY_RESOLUTION_COLLECTION`, `RAG_MARKET_INSIGHT_COLLECTION`, thresholds và limits |
| Embedding | `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_API_KEY`, `EMBEDDING_DIMENSION` |
| Reranker | `RERANKER_BASE_URL`, `RERANKER_API_KEY`, `RERANKER_MODEL_NAME`, `RERANKER_TOP_N` |
| DMN | `STAGE_DETECTOR_DMN_URL` |

Optional hoặc theo flow:

- `PLAYBOOK_DMN_URL`, `SEGMENT_DETECTOR_DMN_URL`
- `PROPERTY_POSTGRES_*`
- `MINIO_*`, `ATTU_PORT`

## Docker behavior

`docker-compose.yml` chạy các service sau:

| Service | Health check |
| --- | --- |
| `api` | GET `http://127.0.0.1:8000/docs` trong container. |
| `chainlit` | GET `http://127.0.0.1:8001/` trong container. |
| `kogito-stage-detector` | GET `http://127.0.0.1:8080/q/health`. |
| `postgres-adk` | `pg_isready`. |
| `redis` | `redis-cli ping`. |
| `standalone` | GET `http://localhost:9091/healthz`. |
| `minio` | `mc ready local`. |
| `etcd` | `etcdctl endpoint health`. |

App containers phụ thuộc health của Postgres, Redis, Milvus và Kogito.

## Health check thủ công

FastAPI:

```bash
curl http://127.0.0.1:8000/docs
curl http://127.0.0.1:8000/scalar
```

Kogito:

```bash
curl http://127.0.0.1:8080/q/health
```

Redis:

```bash
redis-cli -h localhost -p 6379 ping
```

Milvus standalone:

```bash
curl http://127.0.0.1:9091/healthz
```

Docker logs:

```bash
docker compose logs -f api
docker compose logs -f chainlit
docker compose logs -f kogito-stage-detector
docker compose logs -f standalone
```

## Logging và tracing

Logging:

- `LOG_LEVEL` điều khiển mức log chung.
- Format log chung có `request_id` và `trace` để nối log app với HTTP/AgentOps trace.
- API routes log request/response dạng summary một dòng ở `INFO`; payload summary chi tiết hơn chỉ bật ở `DEBUG`.
- Middleware gắn `x-request-id` vào HTTP response.

AgentOps:

- `main.py` gọi `initialize_agentops()` lúc startup.
- HTTP middleware tạo trace name dạng `{METHOD} {PATH}`.
- Excluded paths: `/docs`, `/redoc`, `/openapi.json`, `/scalar`, `/favicon.ico`.
- Trace end state là success nếu status `< 400`, failure nếu `>= 400` hoặc exception.

Khi log quá ồn:

- Kiểm tra `LOG_LEVEL`.
- Kiểm tra tests liên quan logging noise controls.
- Không log secret, full payload, hoặc JSON nhiều dòng vào trace runtime khi thêm log mới.

## API không startup

Triệu chứng:

- `uvicorn` crash trong lifespan.
- Docker `api` restart liên tục.
- `/docs` không mở được.

Kiểm tra:

1. `.env` có đủ required vars không.
2. `GG_ADK_POSTGRES_*` đúng host/port/user/password/db không.
3. `MILVUS_*` đúng host/port/db không, vì startup pre-warm Milvus client.
4. AgentOps config có rỗng không.
5. Kogito service đã health chưa nếu app/container phụ thuộc Compose.

Command hữu ích:

```bash
docker compose ps
docker compose logs --tail=200 api
```

## Request trả `400`

Nguyên nhân thường gặp:

- Thiếu `user_id`, `session_id` hoặc `message`.
- Gửi field lạ vì schema `extra="forbid"`.
- WebSocket gửi `message` thay vì `data`.
- WebSocket gửi `sale_profile`.

HTTP validation error luôn trả:

```json
{
  "extra_data": {},
  "state": {},
  "detail": "Invalid request payload."
}
```

## Request trả `503`

Nguyên nhân thường gặp:

- Agent flow bắt exception và trả `None`.
- LLM endpoint lỗi hoặc timeout.
- Retrieval dependency lỗi làm downstream agent không tạo response.
- Response text rỗng và không có unit response fallback.

Cách debug:

1. Test endpoint agent-level tương ứng.
2. Nếu AgentX lỗi, test `/intent-routing/messages` trước.
3. Test domain `/query-plan`, rồi `/query-result`, rồi `/messages`.
4. Kiểm tra logs `AgentX process_message failed` hoặc `{AgentName} process_message failed`.

## Request trả `500`

Nguyên nhân thường gặp:

- Exception không được agent catch ở route/middleware.
- Bug schema/serialization.
- Config object không validate.

Cách debug:

```bash
docker compose logs --tail=300 api
```

Tìm log:

```text
Unhandled exception while processing request.
```

## LLM hoặc prompt lỗi

Triệu chứng:

- Agent trả output rỗng.
- Structured output validation fail.
- Query plan thiếu field hoặc sai enum.
- Response bịa ngoài context.

Kiểm tra:

1. `LLM_SHARED_BASE_URL` và `LLM_SHARED_API_KEY`.
2. `LLM_RESPONSE_MODEL_NAME` cho response-facing agent.
3. `LLM_REASONING_MODEL_NAME` cho extraction/business logic agent.
4. Prompt ở `src/agents/prompts/instructions`.
5. Structured output model ở `src/agents/structured_outputs`.
6. Tests guardrail trong `tests/test_*prompt*`.

Khi sửa prompt:

- Chạy test liên quan prompt guardrails.
- Test agent-level endpoint để xem output raw.
- Test AgentX end-to-end một hội thoại nhiều lượt.

## Milvus search failed hoặc trả rỗng

Nguyên nhân thường gặp:

- Milvus chưa chạy hoặc DB chưa tồn tại.
- Collection chưa tạo.
- Collection chưa load.
- `EMBEDDING_DIMENSION` không khớp schema.
- Dữ liệu chưa sync.
- Threshold quá cao.

Kiểm tra:

```bash
curl http://127.0.0.1:9091/healthz
```

Nếu cần tạo property collection:

```bash
uv run python scripts/create_property_resolution_collection.py --create-db-if-missing --load
```

Nếu cần sync property:

```bash
uv run python scripts/sync_property_resolution_to_milvus.py --limit 100 --load
```

Nếu cần sync market insight:

```bash
uv run python scripts/sync_market_insight_to_milvus.py --create-db-if-missing --load
```

## Redis lỗi

Triệu chứng:

- Log warning `Redis get failed` hoặc `Redis set failed`.
- State/cache không được reuse.
- Conversation state mất nhanh hơn mong đợi.

Kiểm tra:

```bash
redis-cli -h localhost -p 6379 ping
```

Kiểm tra config:

- `REDIS_HOST`
- `REDIS_PORT`
- `REDIS_DB`
- `REDIS_PASSWORD`
- `REDIS_PREFIX`
- `CONVERSATION_STATE_TTL_SECONDS`

Redis utility prefix key theo `{REDIS_PREFIX}:{key}`.

## ADK Postgres lỗi

Triệu chứng:

- Session không tạo được.
- Conversation không nhớ context.
- Log liên quan SQLAlchemy/Postgres connection.

Kiểm tra:

```bash
docker compose logs --tail=200 postgres-adk
```

Nếu chạy ngoài Docker, đảm bảo:

- DB tồn tại.
- User/password đúng.
- App host dùng `localhost`, container dùng `postgres-adk`.

## DMN lỗi

Triệu chứng:

- Stage/segment/playbook không cập nhật.
- `CustomerInfoCollectorAgent` lỗi hoặc state thiếu `current_stage`.
- Kogito container unhealthy.

Kiểm tra:

```bash
curl http://127.0.0.1:8080/q/health
docker compose logs --tail=200 kogito-stage-detector
```

Kiểm tra URL:

- `STAGE_DETECTOR_DMN_URL`
- `PLAYBOOK_DMN_URL`
- `SEGMENT_DETECTOR_DMN_URL`

Nếu optional URL rỗng, settings derive từ `STAGE_DETECTOR_DMN_URL`.

## Chainlit không gọi được AgentX

Kiểm tra:

1. Chainlit process có dùng cùng `.env` không.
2. Port đúng chưa:
   - local command thường dùng `8010`.
   - Docker Compose dùng `8001`.
3. FastAPI không bắt buộc phải chạy riêng nếu Chainlit khởi tạo agent trực tiếp.
4. Các dependency Milvus/Postgres/Redis/DMN vẫn phải sẵn sàng.

## WebSocket streaming không có delta

Behavior hiện tại:

- Completed event luôn chứa full response trong `data`, kể cả khi trước đó đã stream delta.
- Nếu không stream được delta nhưng agent có final response, client vẫn có thể render completed event như fallback.

Kiểm tra:

- Routing có nhiều intent không. Khi nhiều intent, stream author thường là `ResponseComposerAgent`.
- Single intent stream author được resolve theo domain response model.
- Client có xử lý cả `streaming` và `completed` event không.

## Khi response sai context

Debug theo thứ tự:

1. Gọi `/intent-routing/messages`.
2. Kiểm tra `interaction_mode`.
3. Gọi domain `/query-plan`.
4. Gọi domain `/query-result`.
5. Kiểm tra conversation memory trong ADK session nếu có quyền DB.
6. Kiểm tra `conversation_unit_memory` và state keys liên quan.
7. Sửa prompt/callback nhỏ, rồi chạy test hồi quy.
