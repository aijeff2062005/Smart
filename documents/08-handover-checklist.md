# Handover Checklist

Checklist này dùng trong buổi bàn giao cuối cho team mới.

## 1. Context sản phẩm

- [ ] Team mới hiểu chatbot phục vụ domain bất động sản.
- [ ] Team mới hiểu `AgentX` là root orchestrator, không phải một LLM prompt đơn lẻ.
- [ ] Team mới biết các intent hiện có: `buyer_matching`, `property_detail`, `market_insight`, `general_conversation`, `out_of_scope`.
- [ ] Team mới biết Chainlit dùng để QA hội thoại nhanh.
- [ ] Team mới biết API chính nằm dưới `/api/v1/agent-x`.

## 2. Local setup

- [ ] Cài được Python `>=3.12`.
- [ ] Cài được `uv`.
- [ ] Chạy được `uv sync`.
- [ ] Tạo được `.env` từ `.env.example`.
- [ ] Điền đủ `LLM_*`.
- [ ] Điền đủ `AGENTOPS_*` hoặc thống nhất cách chạy khi không dùng AgentOps.
- [ ] Điền đủ `GG_ADK_POSTGRES_*`.
- [ ] Điền đủ `REDIS_*`.
- [ ] Điền đủ `MILVUS_*`.
- [ ] Điền đủ `EMBEDDING_*`.
- [ ] Điền đủ `RERANKER_*`.
- [ ] Điền đúng `STAGE_DETECTOR_DMN_URL`.

## 3. Docker Compose

- [ ] Chạy được `docker compose up --build`.
- [ ] `api` healthy.
- [ ] `chainlit` healthy.
- [ ] `postgres-adk` healthy.
- [ ] `redis` healthy.
- [ ] `standalone` Milvus healthy.
- [ ] `kogito-stage-detector` healthy.
- [ ] Mở được `http://127.0.0.1:8000/docs`.
- [ ] Mở được `http://127.0.0.1:8000/scalar`.
- [ ] Mở được Chainlit ở port Compose `8001`.

## 4. API validation

- [ ] Gọi được `POST /api/v1/agent-x/messages`.
- [ ] Gọi được WebSocket `/api/v1/agent-x/messages/ws`.
- [ ] Gọi được `/api/v1/agents/intent-routing/messages`.
- [ ] Gọi được `/api/v1/agents/buyer-matching/query-plan`.
- [ ] Gọi được `/api/v1/agents/property-detail/query-plan`.
- [ ] Gọi được `/api/v1/agents/market-insight/query-plan`.
- [ ] Team mới biết WebSocket dùng field `data`, không dùng `message`.
- [ ] Team mới biết WebSocket không nhận `sale_profile`.
- [ ] Team mới biết validation error trả `400`.
- [ ] Team mới biết agent unavailable trả `503`.

## 5. Orchestration

- [ ] Team mới hiểu `AgentXParallelFanoutAgent` chạy `ChatbotQAAgent` và `CustomerInfoCollectorAgent` song song.
- [ ] Team mới hiểu `ChatbotQAAgent` chạy `IntentRoutingAgent` rồi `DomainParallelAgent`.
- [ ] Team mới hiểu `DomainParallelAgent` chạy các domain agents song song.
- [ ] Team mới hiểu `ResponseComposerAgent` chạy sau fanout để tạo final response.
- [ ] Team mới biết cách debug bằng agent-level endpoints theo thứ tự query-plan -> query-result -> response.

## 6. State và memory

- [ ] Team mới biết ADK session lưu trong PostgreSQL.
- [ ] Team mới biết session key dựa trên `app_name`, `user_id`, `session_id`.
- [ ] Team mới biết `conversation_unit_memory` hỗ trợ follow-up.
- [ ] Team mới biết state snapshot API không phải full ADK state.
- [ ] Team mới biết các state key chính trong `src/constants/*`.
- [ ] Team mới biết sửa state key phải cập nhật `orchestration_state.py`, callbacks và tests.

## 7. Data dependency

- [ ] Team mới biết Milvus collection `property_resolution` dùng cho buyer matching/property detail.
- [ ] Team mới biết Milvus collection `market_insight` dùng cho market insight.
- [ ] Team mới biết cách tạo property collection bằng `scripts/create_property_resolution_collection.py`.
- [ ] Team mới biết cách sync property data bằng `scripts/sync_property_resolution_to_milvus.py`.
- [ ] Team mới biết cách sync market insight bằng `scripts/sync_market_insight_to_milvus.py`.
- [ ] Team mới biết `EMBEDDING_DIMENSION` phải khớp collection schema.
- [ ] Team mới biết Redis key có prefix `REDIS_PREFIX`.

## 8. DMN và sales logic

- [ ] Team mới biết DMN resources nằm trong `real_estate_rule/src/main/resources`.
- [ ] Team mới biết `stage_detector.dmn` ảnh hưởng `current_stage`.
- [ ] Team mới biết `segment_detector.dmn` ảnh hưởng segment state.
- [ ] Team mới biết `playbook.dmn` ảnh hưởng playbook guidance.
- [ ] Team mới biết optional DMN URLs có thể derive từ `STAGE_DETECTOR_DMN_URL`.
- [ ] Team mới biết build lại Kogito service sau khi sửa DMN.

## 9. Prompt ownership

- [ ] Team mới biết prompt nằm trong `src/agents/prompts`.
- [ ] Team mới hiểu khác biệt giữa `descriptions`, `static_instructions` và `instructions`.
- [ ] Team mới biết không hard-code prompt behavior trong Python nếu có thể sửa bằng prompt.
- [ ] Team mới biết chạy prompt guardrail tests sau khi sửa prompt.

## 10. Test và quality

- [ ] Chạy được `uv run pytest`.
- [ ] Chạy được `uv run ruff check .`.
- [ ] Chạy được `uv run ty check` nếu thay đổi type-sensitive code.
- [ ] Team mới biết test API nằm trong `tests/test_agents_api.py` và `tests/test_chatbot_qa_api.py`.
- [ ] Team mới biết test memory/state nằm trong `tests/test_conversation_memory.py` và related runtime tests.
- [ ] Team mới biết test prompt guardrail nằm trong các file `tests/test_*prompt*`.

## 11. Operations

- [ ] Team mới biết xem logs bằng `docker compose logs -f api`.
- [ ] Team mới biết health check Kogito `/q/health`.
- [ ] Team mới biết health check Milvus `:9091/healthz`.
- [ ] Team mới biết endpoint docs `/docs` và `/scalar` bị exclude khỏi AgentOps tracing.
- [ ] Team mới biết `x-request-id` được gắn vào HTTP response.
- [ ] Team mới biết không log secret hoặc payload nhạy cảm.

## 12. Known risks

- [ ] Follow-up context có thể sai nếu conversation memory reuse quá rộng.
- [ ] Thêm intent mới cần cập nhật nhiều nơi, không chỉ enum.
- [ ] RAG trả rỗng có thể do collection chưa sync/load hoặc threshold quá cao.
- [ ] WebSocket client phải xử lý cả streaming delta và completed fallback.
- [ ] Chainlit QA có thể khác FastAPI nếu config/caching/tracing khác nhau.
- [ ] Startup có thể fail sớm nếu required env vars hoặc Milvus không sẵn sàng.

## 13. Ownership notes

- [ ] Xác định owner cho prompt/routing.
- [ ] Xác định owner cho RAG data sync.
- [ ] Xác định owner cho DMN rules.
- [ ] Xác định owner cho `.env`/secret management.
- [ ] Xác định owner cho QA regression suite.
- [ ] Xác định kênh báo lỗi runtime và quy trình lấy logs.

