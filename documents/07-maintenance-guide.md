# Maintenance Guide

Tài liệu này là bộ how-to cho team mới khi cần sửa hoặc mở rộng `agentx-chatbot`.

## Sửa prompt của một agent

Prompt resources nằm trong:

```text
src/agents/prompts
```

Cấu trúc phổ biến:

| Folder | Vai trò |
| --- | --- |
| `descriptions` | Mô tả agent/tool cho runtime. |
| `static_instructions` | Instruction ổn định, ít thay đổi. |
| `instructions` | Instruction chính hoặc phần được compose runtime. |

Quy trình:

1. Xác định agent sai ở bước nào bằng endpoint agent-level.
2. Sửa file prompt đúng agent.
3. Không hard-code rule mới trong Python nếu rule đó thuộc behavior ngôn ngữ/prompt.
4. Chạy test guardrail liên quan.
5. Test một case standalone và một case follow-up nếu agent có dùng memory.

Ví dụ test:

```bash
uv run pytest tests/test_query_normalization_prompt_guardrails.py
uv run pytest tests/test_response_prompt_guardrails.py
uv run pytest tests/test_buyer_matching_prompt_guardrails.py
```

## Sửa intent routing

Files liên quan:

```text
src/agents/intent_routing_agent.py
src/agents/structured_outputs/intent_routing_agent.py
src/agents/prompts/instructions/intent_routing_agent.md
src/agents/prompts/static_instructions/intent_routing_agent.md
src/constants/intent_routing.py
```

Quy trình:

1. Reproduce bằng `/api/v1/agents/intent-routing/messages`.
2. Nếu enum thiếu intent/mode, sửa structured output trước.
3. Nếu enum đúng nhưng decision sai, sửa prompt.
4. Cập nhật tests:

```bash
uv run pytest tests/test_intent_routing_schema.py
uv run pytest tests/test_query_normalization_prompt_guardrails.py
```

5. Test lại AgentX end-to-end để đảm bảo downstream vẫn nhận state đúng.

## Thêm một domain agent mới

Checklist code:

1. Thêm enum mới trong `PrimaryIntent`.
2. Thêm constants app/model/state keys trong `src/constants`.
3. Tạo structured output model nếu agent cần output có cấu trúc.
4. Tạo agent class trong `src/agents`.
5. Tạo prompt files trong `src/agents/prompts/*`.
6. Cập nhật `DomainParallelAgent` để include agent mới.
7. Cập nhật `orchestration_state.py`:
   - response state key resolver
   - query plan/process result resolver nếu có
   - build unit responses nếu cần
8. Cập nhật streaming author resolver:
   - `AgentX._resolve_streaming_authors()`
   - `ChatbotQAAgent._resolve_streaming_authors()`
9. Cập nhật FastAPI dependency và route nếu muốn test agent riêng.
10. Cập nhật docs và tests.

Điểm cần cẩn thận:

- State key phải không đè lên domain cũ.
- Nếu agent mới dùng retrieval, cần schema/process result rõ ràng.
- Nếu agent mới có response-writing riêng, cần endpoint test riêng để QA dễ isolate lỗi.

## Sửa buyer matching

Vùng code thường sửa:

```text
src/agents/buyer_matching_agent/
src/services/property_detail_semantic_resolver.py
src/schemas/property_detail.py
src/constants/buyer_matching.py
src/agents/prompts/*/buyer_matching_*.md
```

Quy trình debug:

1. Test `/buyer-matching/query-plan`.
2. Nếu query plan sai, sửa prompt/query structured output.
3. Test `/buyer-matching/query-result`.
4. Nếu candidate rỗng, kiểm tra Milvus collection `property_resolution`, threshold và embedding.
5. Nếu candidate đúng nhưng response sai, test `/buyer-matching-response/messages`.
6. Cập nhật tests buyer matching.

Command:

```bash
uv run pytest tests/test_buyer_matching_agent.py
uv run pytest tests/test_buyer_matching_prompt_guardrails.py
```

## Sửa property detail

Vùng code thường sửa:

```text
src/agents/property_detail_agent/
src/services/property_detail_semantic_resolver.py
src/services/property_query_process_resolver.py
src/schemas/property_detail.py
src/constants/property_detail.py
src/agents/prompts/*/property_detail_*.md
```

Quy trình debug:

1. Test `/property-detail/query-plan`.
2. Test follow-up cùng `user_id`/`session_id` nếu lỗi liên quan "căn này", "căn trước".
3. Test `/property-detail/query-result`.
4. Kiểm tra attachments/selection map nếu response nhắc sai listing.
5. Test `/property-detail-response/messages` với captured process result.
6. Chạy tests:

```bash
uv run pytest tests/test_property_detail_agent.py
uv run pytest tests/test_conversation_memory.py
```

## Sửa market insight

Vùng code thường sửa:

```text
src/agents/market_insight_agent/
src/services/market_insight_semantic_resolver.py
src/schemas/market_insight.py
src/constants/market_insight.py
src/agents/prompts/*/market_insight_*.md
market-insight-data/
```

Quy trình debug:

1. Test `/market-insight/query-plan`.
2. Test `/market-insight/query-result`.
3. Nếu retrieval rỗng, sync lại market insight collection hoặc giảm threshold để test.
4. Nếu evidence đúng nhưng response sai, sửa response prompt.
5. Chạy:

```bash
uv run pytest tests/test_market_insight_semantic_resolver.py
```

## Cập nhật customer info, stage, segment hoặc playbook

Vùng code:

```text
src/agents/customer_info_collector_agent.py
src/services/customer_info_service.py
src/services/stage_detector_service.py
src/services/segment_dmn_service.py
src/services/playbook_dmn_service.py
real_estate_rule/src/main/resources/*.dmn
```

Quy trình:

1. Xác định thay đổi thuộc extraction prompt, state merge hay DMN rule.
2. Nếu thay đổi field customer info, cập nhật schema/service normalize.
3. Nếu thay đổi stage/segment/playbook rule, sửa DMN và build lại Kogito service.
4. Test Chainlit hoặc AgentX API nhiều lượt để kiểm tra state snapshot.
5. Chạy tests:

```bash
uv run pytest tests/test_customer_info_service.py
uv run pytest tests/test_stage_detector_service.py
uv run pytest tests/test_data_collector_agent.py
```

## Cập nhật RAG property data

Khi schema property resolution chưa có:

```bash
uv run python scripts/create_property_resolution_collection.py --create-db-if-missing --load
```

Khi cần sync thử một phần:

```bash
uv run python scripts/sync_property_resolution_to_milvus.py --limit 100 --load
```

Khi cần sync full:

```bash
uv run python scripts/sync_property_resolution_to_milvus.py --batch-size 200 --load
```

Khi thay đổi schema:

1. Cập nhật `create_property_resolution_collection.py`.
2. Cập nhật payload transform trong `sync_property_resolution_to_milvus.py`.
3. Cập nhật resolver đọc fields tương ứng.
4. Recreate collection nếu cần.
5. Sync lại dữ liệu.
6. Test property detail và buyer matching.

## Cập nhật market insight data

Default CSV:

```text
market-insight-data/market_insight_rag_dataset.csv
```

Sync:

```bash
uv run python scripts/sync_market_insight_to_milvus.py --truncate --load
```

Nếu đổi embedding model/dimension:

1. Cập nhật `.env`.
2. Drop/recreate collection hoặc dùng `--drop-existing`.
3. Sync lại toàn bộ CSV.
4. Test `/market-insight/query-result`.

## Thêm hoặc sửa API endpoint

Vùng code:

```text
src/api/routes
src/api/dependencies.py
src/schemas
main.py
```

Quy trình:

1. Tạo hoặc sửa Pydantic schema trước.
2. Giữ `extra="forbid"` nếu endpoint nhận request từ caller ngoài.
3. Thêm route summary/description để OpenAPI rõ.
4. Trả `WebhookErrorResponse` cho common errors nếu phù hợp.
5. Cập nhật tests API.
6. Cập nhật [04-api-reference.md](04-api-reference.md).

Test:

```bash
uv run pytest tests/test_agents_api.py
uv run pytest tests/test_chatbot_qa_api.py
```

## Thêm test regression cho hội thoại

Nên thêm test khi:

- Sửa prompt routing.
- Sửa memory/follow-up.
- Sửa state key.
- Sửa response composer.
- Sửa retrieval threshold hoặc schema.

Vùng test hiện có:

```text
tests/test_agent_x.py
tests/test_conversation_memory.py
tests/test_base_runtime_session_namespace.py
tests/test_agents_api.py
tests/test_streaming_utils.py
```

Nguyên tắc:

- Test một case đơn giản để khóa behavior mới.
- Test một case nhiều lượt nếu thay đổi memory.
- Mock external services nếu test không cần integration thật.
- Với prompt guardrail, kiểm tra instruction text không mất rule quan trọng.

## Quy trình kiểm tra trước khi bàn giao thay đổi

Chạy tối thiểu:

```bash
uv run ruff check .
uv run pytest
```

Nếu thay đổi type-sensitive code:

```bash
uv run ty check
```

Smoke test:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/agent-x/messages \
  -H 'Content-Type: application/json' \
  -d '{
    "user_id": "smoke-user",
    "session_id": "smoke-session",
    "message": "Tôi muốn tìm căn hộ 2 phòng ngủ ở Quận 7",
    "customer_info": {},
    "sale_profile": {}
  }'
```

Nếu sửa streaming, chạy thêm script WebSocket hoặc client tương đương.
