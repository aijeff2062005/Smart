# AgentX Chatbot Handover

Tài liệu này dùng để bàn giao `agentx-chatbot` cho team mới. Mục tiêu là giúp người nhận hiểu hệ thống đang làm gì, chạy được project, test được API, biết nơi cần sửa khi business logic hoặc prompt thay đổi, và biết cách debug các lỗi runtime thường gặp.

## Người đọc

- Backend engineer hoặc AI engineer mới nhận bàn giao service.
- QA/BA cần hiểu luồng hội thoại, intent, API test nhanh và kết quả mong đợi.
- Engineer vận hành local hoặc Docker Compose cho môi trường dev/staging nội bộ.

## Cách đọc nhanh

1. Đọc [01-overview.md](01-overview.md) để nắm trách nhiệm service, kiến trúc multi-agent và dependency chính.
2. Làm theo [02-local-setup.md](02-local-setup.md) để chạy FastAPI, Chainlit hoặc Docker Compose.
3. Dùng [03-orchestration-workflows.md](03-orchestration-workflows.md) khi cần hiểu luồng xử lý AgentX, streaming và các domain agent.
4. Tra [04-api-reference.md](04-api-reference.md) khi cần gọi API hoặc test từng agent.
5. Đọc [05-state-memory-and-data.md](05-state-memory-and-data.md) trước khi sửa state, memory, Redis, Postgres, Milvus hoặc script sync dữ liệu.
6. Dùng [06-operations-and-troubleshooting.md](06-operations-and-troubleshooting.md) khi service lỗi startup, lỗi dependency, lỗi LLM hoặc WebSocket.
7. Dùng [07-maintenance-guide.md](07-maintenance-guide.md) khi cần sửa prompt, thêm intent, cập nhật DMN hoặc mở rộng agent.
8. Dùng [08-handover-checklist.md](08-handover-checklist.md) trong buổi bàn giao cuối.

## Project trong một câu

`agentx-chatbot` là backend orchestration cho chatbot bất động sản đa agent, gồm FastAPI API, Chainlit tester, Google ADK runtime, stateful session trong PostgreSQL, retrieval qua Milvus và Redis cache/state utilities.

## Các entrypoint chính

| File | Vai trò |
| --- | --- |
| `main.py` | Khởi tạo FastAPI, lifespan, middleware tracing, exception handler và router. |
| `chainlit_app.py` | UI nội bộ để QA hội thoại nhanh qua Chainlit. |
| `adk_agents/agent_x/agent.py` | Entry point cho ADK Web quan sát graph agent. |
| `src/agents/agent_x.py` | Root orchestrator: chạy QA + collector song song, sau đó compose response. |
| `src/agents/chatbot_qa_agent.py` | Luồng QA chính: intent routing -> domain parallel. |
| `src/agents/domain_parallel_agent.py` | Chạy các domain agents song song theo routing state. |
| `src/api/routes/agent_x.py` | API chính `/api/v1/agent-x/messages` và WebSocket streaming. |
| `src/api/routes/agents.py` | API test trực tiếp từng agent hoặc từng bước query-plan/query-result. |
| `src/configs/config.py` | Mapping biến môi trường sang settings. |
| `docker-compose.yml` | Chạy API, Chainlit, PostgreSQL ADK, Redis, Milvus, Attu và Kogito DMN. |
| `real_estate_rule/` | Kogito/DMN service cho stage, segment và playbook rules. |

## Nguyên tắc bảo trì

- Giữ contract API ổn định, đặc biệt `user_id`, `session_id`, `message`, `response`, `extra_data` và `state`.
- Khi sửa orchestration hoặc state key, đối chiếu đồng thời implementation, prompt, callback và test regression.
- Khi sửa prompt, ưu tiên sửa trong `src/agents/prompts/*` thay vì hard-code instruction trong Python.
- Khi thay đổi `.env` hoặc settings, cập nhật [02-local-setup.md](02-local-setup.md) và [06-operations-and-troubleshooting.md](06-operations-and-troubleshooting.md).
- Không commit secret thật trong `.env`, log hoặc tài liệu.
- Khi thay đổi RAG collection schema, cập nhật scripts sync, service resolver và tài liệu data dependency.

