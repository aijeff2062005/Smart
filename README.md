# AgentX Chatbot Multi-Agent Backend

Backend orchestration cho chatbot đa agent trong domain bất động sản.

`README.md` là cổng vào nhanh theo hiện trạng source code. Phần phân tích sâu và tài liệu bàn giao nằm trong thư mục [`documents/`](documents/README.md).

## Hiện trạng hệ thống (ngắn gọn)

- Root orchestrator là `AgentX`.
- `AgentX` chạy song song 2 nhánh:
  - `ChatbotQAAgent`: tạo phản hồi cho người dùng.
  - `CustomerInfoCollectorAgent`: cập nhật hồ sơ khách, stage hội thoại, tín hiệu bán hàng.
- `ChatbotQAAgent` chạy tuần tự:
  - `IntentRoutingAgent` -> `DomainParallelAgent` -> `ResponseComposerAgent`.
- Domain xử lý song song trong `DomainParallelAgent` gồm:
  - `BuyerMatchingAgent`, `PropertyDetailAgent`, `MarketInsightAgent`, `GeneralConversationAgent`, `OutOfScopeAgent`.
- API chính expose qua FastAPI tại `/api/v1/agent-x/*` và API test từng agent tại `/api/v1/agents/*`.

## Kiến trúc runtime

```text
Client
  -> FastAPI / Chainlit / ADK Web
  -> AgentX (parallel)
      -> ChatbotQAAgent (sequential)
         -> IntentRoutingAgent
         -> DomainParallelAgent (parallel domain agents)
         -> ResponseComposerAgent
      -> CustomerInfoCollectorAgent
  -> state snapshot + response
```

## Entry points

### 1. FastAPI (khuyến nghị cho integration)

```bash
uv run uvicorn main:app --reload
```

- OpenAPI: `http://127.0.0.1:8000/docs`
- Scalar: `http://127.0.0.1:8000/scalar`

### 2. Chainlit (khuyến nghị cho QA hội thoại nhanh)

```bash
uv run chainlit run chainlit_app.py --host 0.0.0.0 --port 8010
```

- UI: `http://127.0.0.1:8010`
- Flow này dựng `AgentX(enable_exact_caching=False, enable_tracing=True)` để ưu tiên debug/reproduce conversation.

### 3. ADK Web (quan sát graph ADK)

```bash
uv run adk web adk_agents
```

## Chạy local

### 1. Cài dependencies

```bash
uv sync
```

### 2. Chuẩn bị môi trường

Repo đã có file mẫu [`.env.example`](.env.example):

```bash
cp .env.example .env
```

Sau đó điền đầy đủ các biến bắt buộc theo `src/configs/config.py`.

Nhóm biến quan trọng:

- `LOG_LEVEL`
- `LLM_*`
- `CONTEXT_COMPACTION_*`
- `AGENTOPS_*`
- `GG_ADK_POSTGRES_*`
- `PROPERTY_POSTGRES_*` (chỉ cần khi chạy script sync dữ liệu)
- `MILVUS_*`
- `EMBEDDING_*`
- `CHUNKER_*`
- `RERANKER_*`
- `REDIS_*` + `CONVERSATION_STATE_TTL_SECONDS`
- `STAGE_DETECTOR_*`
- `SUMMARIZATION_*`
- `QUERY_EXTRACTION_*`

### 3. Service phụ trợ cần sẵn sàng

- PostgreSQL cho ADK session (`GG_ADK_POSTGRES_*`).
- PostgreSQL cho nguồn dữ liệu sync property (`PROPERTY_POSTGRES_*`, chỉ khi chạy script sync).
- Redis cho state/cache utilities.
- Milvus cho retrieval.
- DMN stage detector service.

## Chạy bằng Docker Compose

### Runtime gần production

```bash
docker compose up --build
```

### Local dev với bind mount (hot reload)

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Khác biệt chính:

- `docker-compose.yml`: chạy từ image build.
- `docker-compose.dev.yml`: override command/volume để dev nhanh.

## API surface (tóm tắt)

### Orchestrated API

- `POST /api/v1/agent-x/messages`: 1 turn đồng bộ.
- `WS /api/v1/agent-x/messages/ws`: streaming theo delta + completed event.

### Agent-level test API

- Prefix: `/api/v1/agents`
- Dùng để test trực tiếp intent router, domain query-plan/process-result, response agents và fallback agents.

Chi tiết schema + endpoint đầy đủ: [`documents/04-api-reference.md`](documents/04-api-reference.md).

## State & memory: điều cần nhớ khi maintain

Luồng hội thoại hiện dựa nhiều vào structured state và conversation memory theo intent:

- `orchestration_state`: map `PrimaryIntent` <-> state keys.
- `conversation_memory`: lưu snapshot mới nhất theo intent để hỗ trợ follow-up/reuse.
- Có cơ chế skip query trong một số `interaction_mode` nếu snapshot đủ điều kiện.

Các vùng logic dễ mập mờ/rủi ro:

- Reuse snapshot quá đà có thể làm phản hồi “đúng context cũ nhưng sai context mới”.
- Follow-up kiểu reference listing (`căn số 2`, `listing trước`) có cross-intent lookup, cần kiểm tra kỹ recency/intent priority khi refactor.
- Nhiều dữ liệu phụ (attachments, selection map) được hydrate từ state; sửa contract state phải kiểm tra hồi quy ở response composer.

Phân tích đầy đủ: [`documents/05-state-memory-and-data.md`](documents/05-state-memory-and-data.md).

## Ghi chú về caching

- ADK context compaction/context cache vẫn là một phần của runtime.
- Exact caching có hạ tầng callback trong codebase, nhưng hiện không phải trọng tâm tối ưu ở giai đoạn này; khi QA/debug thường chạy với exact cache tắt (như Chainlit flow).

## Bộ tài liệu nên đọc theo thứ tự

1. [`documents/01-overview.md`](documents/01-overview.md)
2. [`documents/02-local-setup.md`](documents/02-local-setup.md)
3. [`documents/03-orchestration-workflows.md`](documents/03-orchestration-workflows.md)
4. [`documents/04-api-reference.md`](documents/04-api-reference.md)
5. [`documents/05-state-memory-and-data.md`](documents/05-state-memory-and-data.md)
6. [`documents/06-operations-and-troubleshooting.md`](documents/06-operations-and-troubleshooting.md)
7. [`documents/07-maintenance-guide.md`](documents/07-maintenance-guide.md)
8. [`documents/08-handover-checklist.md`](documents/08-handover-checklist.md)

## Cấu trúc repo

```text
.
├── README.md
├── main.py
├── chainlit_app.py
├── adk_agents/
├── documents/
├── src/
│   ├── agents/
│   ├── api/
│   ├── configs/
│   ├── constants/
│   ├── databases/
│   ├── models/
│   ├── repositories/
│   ├── schemas/
│   ├── services/
│   └── utils/
├── scripts/
├── tests/
├── real_estate_rule/
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml
```

## Lưu ý maintain

- Workspace có nhiều lớp callback/state mutation; nên ưu tiên sửa nhỏ, có test và kiểm tra session-state sau mỗi thay đổi.
- Khi sửa logic orchestration hoặc memory, đối chiếu đồng thời:
  - implementation agent,
  - prompt templates,
  - test regression.
