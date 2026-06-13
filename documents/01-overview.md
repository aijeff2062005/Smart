# Tổng Quan Hệ Thống

Tài liệu này giải thích `agentx-chatbot` ở mức hệ thống: service chịu trách nhiệm gì, gồm những agent nào, phụ thuộc vào dữ liệu nào, chạy qua những luồng chính nào và đâu là giới hạn hiện tại.

Nếu cần chạy project ngay, xem [02-local-setup.md](02-local-setup.md). Nếu cần gọi API, xem [04-api-reference.md](04-api-reference.md).

## Trách nhiệm của service

`agentx-chatbot` là backend orchestration cho chatbot bất động sản. Service nhận message từ client, phân loại ý định, gọi các agent phù hợp, truy xuất dữ liệu liên quan và trả câu trả lời cuối cùng kèm state snapshot.

Service tập trung vào các bài toán chính:

1. `POST /api/v1/agent-x/messages`
   - Nhận một lượt hội thoại đồng bộ.
   - Chạy root `AgentX`.
   - Trả plain-text response, `extra_data` và snapshot `state`.

2. `WS /api/v1/agent-x/messages/ws`
   - Nhận message qua WebSocket.
   - Stream text delta trong lúc agent chạy.
   - Gửi event `completed` khi lượt trả lời kết thúc.

3. `POST /api/v1/agents/*`
   - Test từng agent hoặc từng bước nội bộ.
   - Hữu ích cho QA, debug prompt, debug retrieval và kiểm tra response-writing riêng.

Ngoài API chính, project có:

- `chainlit_app.py` để QA hội thoại nhanh.
- `adk_agents/` để mở bằng ADK Web và quan sát agent graph.
- `scripts/` để test agent, tạo/sync Milvus collection.
- `real_estate_rule/` để chạy Kogito DMN service cho stage/segment/playbook.

## Kiến trúc mức cao

```text
Client / Chainlit / ADK Web
        |
        v
FastAPI app in main.py
        |
        v
AgentX
  |
  +-- Parallel fanout
  |     |
  |     +-- ChatbotQAAgent
  |     |     |
  |     |     +-- IntentRoutingAgent
  |     |     +-- DomainParallelAgent
  |     |           |
  |     |           +-- BuyerMatchingAgent
  |     |           +-- PropertyDetailAgent
  |     |           +-- MarketInsightAgent
  |     |           +-- GeneralConversationAgent
  |     |           +-- OutOfScopeAgent
  |     |
  |     +-- CustomerInfoCollectorAgent
  |
  +-- ResponseComposerAgent
        |
        v
Final response + extra_data + state snapshot
```

`AgentX` không chỉ gọi một agent trả lời. Nó vừa chạy nhánh trả lời người dùng, vừa chạy nhánh cập nhật hồ sơ khách hàng/stage/tín hiệu bán hàng, sau đó dùng `ResponseComposerAgent` để quyết định final response khi có nhiều unit response hoặc playbook guidance.

## Runtime lifecycle

`main.py` dùng FastAPI lifespan hook để quản lý vòng đời application.

Startup:

1. Gọi `initialize_agentops()` để chuẩn bị observability.
2. Gọi `initialize_shared_data_clients()` để pre-warm Milvus client.
3. Khởi tạo các agent và lưu vào `app.state`.
4. Lắp graph:
   - `DomainParallelAgent` nhận các domain agents.
   - `ChatbotQAAgent` nhận `IntentRoutingAgent` và `DomainParallelAgent`.
   - `AgentX` nhận `ChatbotQAAgent`, `CustomerInfoCollectorAgent` và `ResponseComposerAgent`.

Runtime:

1. HTTP request được middleware bọc bằng AgentOps trace, trừ `/docs`, `/redoc`, `/openapi.json`, `/scalar`, `/favicon.ico`.
2. API route lấy agent từ `app.state` qua dependency.
3. Google ADK session được lưu trong PostgreSQL cấu hình bởi `GG_ADK_POSTGRES_*`.
4. State/memory được đọc/ghi qua ADK session state và một số Redis utility.
5. Domain retrieval dùng Milvus, embedding endpoint, reranker và PostgreSQL property data tùy flow.

Shutdown:

1. Gọi `shutdown_agentops()`.
2. Gọi `close_shared_data_clients()` để đóng Milvus client.
3. Xóa agent instances khỏi `app.state`.
4. Đóng shared Google ADK session service.

## Dependency chính

| Dependency | Vai trò |
| --- | --- |
| FastAPI / Uvicorn | HTTP API server, OpenAPI và Scalar docs. |
| Google ADK | Agent runtime, event stream, session state và graph execution. |
| LiteLLM | Lớp gọi LLM qua shared gateway/model config. |
| PostgreSQL ADK | Lưu ADK sessions, events và state. |
| PostgreSQL property data | Source dữ liệu property cho scripts sync và enrichment. |
| Redis | Cache/state utility, prefix theo `REDIS_PREFIX`, TTL conversation state. |
| Milvus | Vector database cho property resolution và market insight retrieval. |
| Embedding endpoint | Sinh embedding cho query và dữ liệu sync vào Milvus. |
| Reranker endpoint | Rerank candidate snippets/listings trước khi response agent viết câu trả lời. |
| Kogito DMN | Stage detector, segment detector và playbook rules. |
| AgentOps | Observability/tracing cho request và agent execution. |
| Chainlit | Internal tester UI cho hội thoại. |
| uv | Quản lý dependency, virtualenv và command runner. |

## Module map

| Module | Nội dung |
| --- | --- |
| `main.py` | FastAPI app, lifespan, router include, exception handler, tracing middleware. |
| `src/api` | Dependency injection và route definitions. |
| `src/agents` | Agent orchestration, domain agents, callbacks, prompt loading và runtime wrappers. |
| `src/agents/prompts` | Prompt resources chia theo descriptions, static instructions và instructions. |
| `src/agents/structured_outputs` | Pydantic models cho output có cấu trúc của LLM agents. |
| `src/services` | Semantic resolver, DMN service, customer info service, stage detector. |
| `src/utils` | Milvus, Redis, Postgres, embedding, reranker, chunker, logging và attachment helpers. |
| `src/databases` | Shared database clients và bootstrap/cleanup. |
| `src/configs` | Settings, AgentOps config, common enums/metadata. |
| `src/constants` | State keys, app/model names, domain constants và response rules. |
| `src/schemas` | API request/response schemas và domain process-result schemas. |
| `scripts` | Sync data, create collections, manual/eval test scripts. |
| `tests` | Unit và API tests hiện có. |
| `real_estate_rule` | Java/Kogito DMN service và DMN resources. |
| `documents` | Bộ tài liệu bàn giao này. |

## Các agent chính

| Agent | Vai trò |
| --- | --- |
| `AgentX` | Root orchestrator, chạy QA + customer collector song song rồi compose final response. |
| `ChatbotQAAgent` | Luồng trả lời chính: intent routing -> domain parallel. |
| `IntentRoutingAgent` | Phân tách message thành `routing_units` gồm intent, interaction mode và normalized query. |
| `DomainParallelAgent` | Chạy các domain agents song song, rồi gom response theo routing unit. |
| `BuyerMatchingAgent` | Hiểu nhu cầu tìm bất động sản, retrieval candidate và viết recommendation. |
| `PropertyDetailAgent` | Trả lời chi tiết một hoặc nhiều listing/property cụ thể. |
| `MarketInsightAgent` | Trả lời insight thị trường từ collection market insight. |
| `GeneralConversationAgent` | Xử lý greeting, cảm ơn, small talk nhẹ. |
| `OutOfScopeAgent` | Từ chối/chuyển hướng các yêu cầu ngoài domain bất động sản. |
| `CustomerInfoCollectorAgent` | Cập nhật customer profile, stage, segment và tín hiệu bán hàng. |
| `ResponseComposerAgent` | Compose final response khi có nhiều response unit hoặc playbook guidance. |

## Intent và interaction mode

Intent nằm trong `src/agents/structured_outputs/intent_routing_agent.py`.

| Intent | Ý nghĩa |
| --- | --- |
| `buyer_matching` | Người dùng muốn tìm/gợi ý bất động sản theo tiêu chí. |
| `property_detail` | Người dùng hỏi thông tin chi tiết về listing/property cụ thể. |
| `market_insight` | Người dùng hỏi bối cảnh, xu hướng, giá, so sánh thị trường. |
| `general_conversation` | Chào hỏi, cảm ơn, trao đổi nhẹ. |
| `out_of_scope` | Câu hỏi ngoài phạm vi hỗ trợ. |

Interaction mode:

| Mode | Ý nghĩa |
| --- | --- |
| `standalone_query` | Câu hỏi đủ độc lập để xử lý ngay. |
| `contextual_followup` | Câu hỏi phụ thuộc context trước đó. |
| `clarification_needed` | Cần hỏi lại để làm rõ. |
| `direct_answer` | Có thể trả lời trực tiếp, không cần retrieval phức tạp. |

## Config surface

Settings được định nghĩa trong `src/configs/config.py` và đọc từ `.env` hoặc environment variables.

| Nhóm | Env vars |
| --- | --- |
| Logging | `LOG_LEVEL` |
| LLM gateway | `LLM_SHARED_BASE_URL`, `LLM_SHARED_API_KEY`, `LLM_RESPONSE_MODEL_NAME`, `LLM_REASONING_MODEL_NAME` |
| Context compaction | `CONTEXT_COMPACTION_*` |
| AgentOps | `AGENTOPS_API_KEY`, `AGENTOPS_API_ENDPOINT`, `AGENTOPS_APP_URL`, `AGENTOPS_EXPORTER_ENDPOINT` |
| ADK Postgres | `GG_ADK_POSTGRES_HOST`, `GG_ADK_POSTGRES_PORT`, `GG_ADK_POSTGRES_USER`, `GG_ADK_POSTGRES_PASSWORD`, `GG_ADK_POSTGRES_DB` |
| Property Postgres | `PROPERTY_POSTGRES_HOST`, `PROPERTY_POSTGRES_PORT`, `PROPERTY_POSTGRES_USER`, `PROPERTY_POSTGRES_PASSWORD`, `PROPERTY_POSTGRES_DB`, `PROPERTY_POSTGRES_SCHEMA` |
| Milvus | `MILVUS_HOST`, `MILVUS_PORT`, `MILVUS_USER`, `MILVUS_PASSWORD`, `MILVUS_DB_NAME` |
| RAG | `RAG_PROPERTY_RESOLUTION_COLLECTION`, `RAG_*_CANDIDATE_LIMIT`, `RAG_*_SEMANTIC_SCORE_THRESHOLD` |
| Embedding | `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_API_KEY`, `EMBEDDING_DIMENSION` |
| Chunker | `CHUNKER_CHUNK_SIZE`, `CHUNKER_CHUNK_OVERLAP`, `CHUNKER_MODEL_NAME` |
| Reranker | `RERANKER_BASE_URL`, `RERANKER_API_KEY`, `RERANKER_MODEL_NAME`, `RERANKER_TOP_N` |
| Redis | `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB`, `REDIS_PASSWORD`, `REDIS_PREFIX`, `REDIS_MAX_CONNECTIONS`, `CONVERSATION_STATE_TTL_SECONDS` |
| DMN | `STAGE_DETECTOR_DMN_URL`, optional `PLAYBOOK_DMN_URL`, optional `SEGMENT_DETECTOR_DMN_URL` |
| Local Milvus support | `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_API_PORT`, `MINIO_CONSOLE_PORT`, `ATTU_PORT` |

## Giới hạn hiện tại

- Bộ tài liệu này không mô tả CI/CD hoặc production deployment vì repo hiện chỉ cung cấp local/Docker Compose setup.
- Startup pre-warm Milvus client; nếu Milvus/config lỗi, API có thể fail trước khi nhận request.
- WebSocket request không hỗ trợ `sale_profile`; nếu gửi field này sẽ bị reject.
- Nhiều behavior quan trọng nằm ở prompt và callback state mutation, nên refactor cần test hồi quy theo conversation.
- Exact caching có hạ tầng callback nhưng khi QA qua Chainlit thường nên tắt để dễ reproduce.
- RAG phụ thuộc collection đã được tạo và load đúng schema/dimension. Sai `EMBEDDING_DIMENSION` hoặc collection name sẽ làm retrieval lỗi hoặc trả rỗng.
- `PROPERTY_POSTGRES_*` chỉ cần cho scripts/property enrichment path; khi chạy flow không dùng property data có thể vẫn cần config hợp lệ nếu code path khởi tạo settings đụng tới nhóm này.

