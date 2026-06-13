# Local Setup

Tài liệu này hướng dẫn chạy `agentx-chatbot` trên máy local và bằng Docker Compose. Phạm vi chỉ bao gồm dev/test runtime có trong repo, không bao gồm CI/CD hoặc production deployment.

## Yêu cầu

- Python `>=3.12`.
- `uv` để cài dependency và chạy command.
- Docker + Docker Compose nếu muốn chạy full stack local.
- Access tới LLM gateway, embedding endpoint và reranker endpoint.
- Secret/config cho PostgreSQL ADK, Redis, Milvus và DMN theo `.env.example`.

Kiểm tra nhanh:

```bash
python --version
uv --version
docker compose version
```

## Cài dependency

Từ root repo:

```bash
uv sync
```

Lệnh này tạo/sync virtualenv theo `pyproject.toml` và `uv.lock`.

## Tạo `.env`

Repo có file mẫu `.env.example`:

```bash
cp .env.example .env
```

Sau đó điền các nhóm biến chính:

| Nhóm | Khi nào bắt buộc |
| --- | --- |
| `LLM_*` | Bắt buộc cho tất cả agent gọi LLM. |
| `AGENTOPS_*` | Bắt buộc nếu code khởi tạo AgentOps theo config hiện tại. |
| `GG_ADK_POSTGRES_*` | Bắt buộc cho ADK session persistence. |
| `REDIS_*` | Cần cho cache/state utilities. |
| `MILVUS_*` | Cần cho RAG retrieval và startup pre-warm. |
| `EMBEDDING_*` | Cần cho retrieval/sync dữ liệu. |
| `RERANKER_*` | Cần cho các flow rerank candidate. |
| `STAGE_DETECTOR_DMN_URL` | Cần cho stage detector. |
| `PROPERTY_POSTGRES_*` | Cần khi sync property hoặc flow enrich property data. |
| `MINIO_*`, `ATTU_PORT` | Cần khi dùng Docker Compose Milvus local. |

Lưu ý host khi chạy:

| Service | Chạy app trên host | Chạy app trong Docker Compose |
| --- | --- | --- |
| Redis | `REDIS_HOST=localhost` | `REDIS_HOST=redis` |
| Milvus | `MILVUS_HOST=localhost` | `MILVUS_HOST=standalone` |
| ADK Postgres | `GG_ADK_POSTGRES_HOST=localhost` | `GG_ADK_POSTGRES_HOST=postgres-adk` |
| Kogito DMN | `http://localhost:8080/stage_detector` | `http://kogito-stage-detector:8080/stage_detector` |

`docker-compose.yml` override sẵn các host nội bộ cho container `api` và `chainlit`.

## Service phụ trợ

FastAPI app cần các service sau tùy flow:

- PostgreSQL ADK để lưu session/event/state.
- Redis để cache/state utility.
- Milvus + etcd + MinIO cho vector search.
- Kogito DMN service từ `real_estate_rule/`.
- LLM/embedding/reranker endpoint bên ngoài hoặc nội bộ team.

Nếu không chạy bằng Docker Compose, team mới cần đảm bảo các service trên đã có sẵn và `.env` trỏ đúng endpoint.

## Chạy FastAPI local

```bash
uv run uvicorn main:app --reload
```

URL:

- OpenAPI: `http://127.0.0.1:8000/docs`
- Scalar: `http://127.0.0.1:8000/scalar`

Smoke test:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/agent-x/messages \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "handover-user",
    "session_id": "handover-session",
    "message": "Xin chào, tôi muốn tìm căn hộ 2 phòng ngủ ở Quận 7",
    "customer_info": {},
    "sale_profile": {}
  }'
```

Nếu response là `503`, xem log agent để biết agent nào không trả output. Nếu response là `500`, kiểm tra LLM, Milvus, Postgres hoặc DMN config.

## Chạy Chainlit local

Chainlit phù hợp để QA hội thoại nhiều lượt.

```bash
uv run chainlit run chainlit_app.py --host 0.0.0.0 --port 8010
```

UI:

```text
http://127.0.0.1:8010
```

Theo README hiện tại, Chainlit flow dựng `AgentX(enable_exact_caching=False, enable_tracing=True)` để ưu tiên debug và reproduce conversation.

## Chạy ADK Web

ADK Web dùng để quan sát agent graph.

```bash
uv run adk web adk_agents
```

Entry point nằm ở:

```text
adk_agents/agent_x/agent.py
```

## Chạy bằng Docker Compose

Runtime gần production local:

```bash
docker compose up --build
```

Local dev với bind mount/hot reload:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Services chính:

| Service | Port | Vai trò |
| --- | --- | --- |
| `api` | `8000` | FastAPI. |
| `chainlit` | `8001` | Chainlit tester trong Compose. |
| `kogito-stage-detector` | `8080` | DMN endpoints. |
| `postgres-adk` | `5432` | Google ADK sessions. |
| `redis` | `6379` | Redis state/cache. |
| `standalone` | `19530`, `9091` | Milvus standalone. |
| `minio` | `9000`, `9001` | Object storage cho Milvus. |
| `etcd` | internal | Metadata store cho Milvus. |
| `attu` | `3001` | Milvus UI, chỉ chạy khi dùng profile `tools`. |

Chạy thêm Attu:

```bash
docker compose --profile tools up attu
```

## Chạy test

Chạy toàn bộ test:

```bash
uv run pytest
```

Chạy nhóm test cụ thể:

```bash
uv run pytest tests/test_agent_x.py
uv run pytest tests/test_agents_api.py
uv run pytest tests/test_streaming_utils.py
```

Một số test có thể mock dependency; một số flow runtime thực tế vẫn cần `.env` hợp lệ.

## Lint và format

Kiểm tra Ruff:

```bash
uv run ruff check .
```

Tự fix lỗi Ruff an toàn:

```bash
uv run ruff check . --fix
```

Format:

```bash
uv run ruff format .
```

## Type check

Project cấu hình `ty` trong `pyproject.toml`.

```bash
uv run ty check
```

Một số path đang được exclude trong config, ví dụ `real_estate_rule/**`, `tests`, một số route/schemas/agent cũ.

## Manual test scripts

Các script trong `scripts/` hữu ích khi cần đánh giá agent độc lập:

```bash
uv run python scripts/test_agent_x.py
uv run python scripts/test_agent_x_websocket.py
uv run python scripts/test_intent_routing_agent.py
uv run python scripts/test_general_conversation_agent.py
uv run python scripts/test_out_of_scope_agent.py
```

Các script sync dữ liệu Milvus được mô tả kỹ hơn trong [05-state-memory-and-data.md](05-state-memory-and-data.md).

