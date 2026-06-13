# Orchestration Workflows

Tài liệu này mô tả các luồng xử lý chính của AgentX. Dùng tài liệu này khi cần debug response sai, sửa prompt/agent, thêm intent mới hoặc hiểu vì sao một câu hỏi được route sang nhiều domain.

## Workflow 1: AgentX synchronous turn

Entrypoint:

```text
POST /api/v1/agent-x/messages
```

Luồng xử lý:

1. `src/api/routes/agent_x.py` validate `ChatbotQATriggerRequest`.
2. Route gọi `AgentX.process_message()`.
3. `AgentX` chạy sequential runtime gồm:
   - `AgentXParallelFanoutAgent`
   - `ResponseComposerAgent`
4. `AgentXParallelFanoutAgent` chạy song song:
   - `ChatbotQAAgent`
   - `CustomerInfoCollectorAgent`
5. `ChatbotQAAgent` chạy tuần tự:
   - `IntentRoutingAgent`
   - `DomainParallelAgent`
6. `DomainParallelAgent` chạy song song các domain agents.
7. `ResponseComposerAgent` đọc state/unit responses để tạo final response nếu cần.
8. API load response state bằng `AgentX.get_response_state()`.
9. API trả `ChatbotQATriggerResponse`.

Điểm cần nhớ:

- `AgentX.process_message()` trả `None` khi có exception và API chuyển thành `503`.
- Nếu `final_response` rỗng nhưng có `unit_responses`, API join các unit response bằng dòng trống.
- Sau khi có agent response, `AgentX` persist conversation unit memory qua `ChatbotQAAgent._persist_conversation_unit_memory()`.

## Workflow 2: Intent routing

Entrypoint nội bộ:

```text
IntentRoutingAgent
```

Entrypoint test:

```text
POST /api/v1/agents/intent-routing/messages
```

Output chính:

```json
{
  "routing_units": [
    {
      "primary_intent": "buyer_matching",
      "interaction_mode": "standalone_query",
      "normalized_user_query": "Tìm căn hộ 2 phòng ngủ ở Quận 7 dưới 8 tỷ.",
      "reasoning_brief": "Người dùng muốn được gợi ý bất động sản theo tiêu chí."
    }
  ]
}
```

`IntentRoutingAgent` quyết định:

- Có bao nhiêu routing unit trong một user turn.
- Unit nào thuộc domain nào.
- Query downstream nên dùng dạng normalized nào.
- Câu hỏi là standalone, follow-up, clarification hay direct answer.

Khi response sai domain, debug theo thứ tự:

1. Gọi endpoint `/intent-routing/messages` với cùng `user_id`/`session_id`.
2. Kiểm tra `primary_intent`.
3. Kiểm tra `interaction_mode`.
4. Kiểm tra `normalized_user_query` có làm mất chi tiết quan trọng không.
5. Nếu routing sai, sửa prompt ở `src/agents/prompts/*/intent_routing_agent.md` và test regression.

## Workflow 3: Domain parallel

Entrypoint nội bộ:

```text
DomainParallelAgent
```

`DomainParallelAgent` nhận routing output từ state key `intent_routing_output`, chạy tất cả domain agents song song, nhưng mỗi domain agent tự quyết định có xử lý hay không dựa trên routing unit phù hợp.

Các domain agents:

| Agent | Khi chạy |
| --- | --- |
| `BuyerMatchingAgent` | Có routing unit `buyer_matching`. |
| `PropertyDetailAgent` | Có routing unit `property_detail`. |
| `MarketInsightAgent` | Có routing unit `market_insight`. |
| `GeneralConversationAgent` | Có routing unit `general_conversation`. |
| `OutOfScopeAgent` | Có routing unit `out_of_scope`. |

Output được gom lại thành unit responses dựa trên callback/state helpers trong `src/agents/callbacks/orchestration_state.py`.

Điểm cần nhớ:

- Nếu routing có duplicate intent, `DomainParallelAgent` giữ unit đầu tiên và log warning.
- Response cuối cùng theo unit index, không chỉ theo thứ tự agent hoàn thành.
- Khi có nhiều routing unit, streaming thường chỉ stream từ `ResponseComposerAgent` để tránh lẫn output.

## Workflow 4: Buyer matching

Entrypoints test:

```text
POST /api/v1/agents/buyer-matching/query-plan
POST /api/v1/agents/buyer-matching/query-result
POST /api/v1/agents/buyer-matching/messages
POST /api/v1/agents/buyer-matching-response/messages
```

Luồng logic:

1. Query agent hiểu nhu cầu tìm bất động sản và tạo query plan.
2. Service semantic resolver truy xuất candidates từ Milvus collection `property_resolution`.
3. Candidate có thể được enrich bằng dữ liệu PostgreSQL property.
4. Reranker sắp xếp/lọc candidates nếu flow cần.
5. Response agent viết câu trả lời tự nhiên cho người dùng.

Khi cần debug:

- Dùng `/buyer-matching/query-plan` để kiểm tra agent hiểu đúng tiêu chí chưa.
- Dùng `/buyer-matching/query-result` để kiểm tra retrieval có candidate không.
- Dùng `/buyer-matching-response/messages` để test riêng response-writing với `process_result` đã capture.

## Workflow 5: Property detail

Entrypoints test:

```text
POST /api/v1/agents/property-detail/query-plan
POST /api/v1/agents/property-detail/query-result
POST /api/v1/agents/property-detail/messages
POST /api/v1/agents/property-detail-response/messages
```

Luồng logic:

1. Query agent hiểu user hỏi chi tiết property nào.
2. Với follow-up, agent có thể dùng conversation memory/snapshot để resolve cụm như "căn này", "listing trước", "căn số 2".
3. Semantic resolver truy xuất candidate từ Milvus.
4. Property data được enrich từ PostgreSQL hoặc thông tin đã có trong candidate.
5. Response agent viết câu trả lời dựa trên `process_result`.

Điểm rủi ro:

- Follow-up cross-intent cần state/memory đúng. Ví dụ user hỏi buyer matching trước, sau đó hỏi "căn thứ 2 có pháp lý gì?".
- Attachment/selection map trong state có thể ảnh hưởng response composer.
- Nếu retrieval trả rỗng, response agent nên hỏi lại hoặc nêu rõ thiếu dữ liệu, không bịa listing.

## Workflow 6: Market insight

Entrypoints test:

```text
POST /api/v1/agents/market-insight/query-plan
POST /api/v1/agents/market-insight/query-result
POST /api/v1/agents/market-insight/messages
POST /api/v1/agents/market-insight-response/messages
```

Luồng logic:

1. Query agent chuẩn hóa câu hỏi thị trường.
2. `MarketInsightSemanticResolverService` truy xuất semantic candidates từ collection `market_insight`.
3. Có thể tạo alternate queries/fallback candidates tùy resolver.
4. Response agent viết insight dựa trên snippets có trong `process_result`.

Khi insight sai hoặc chung chung:

- Kiểm tra `query_plan` trước.
- Kiểm tra collection `market_insight` đã sync đúng CSV chưa.
- Kiểm tra `RAG_MARKET_INSIGHT_CANDIDATE_LIMIT`, threshold và fallback candidate count.
- Kiểm tra prompt response agent có ép agent chỉ dùng evidence không.

## Workflow 7: Customer info collector

`CustomerInfoCollectorAgent` chạy song song với `ChatbotQAAgent` trong `AgentXParallelFanoutAgent`.

Nhiệm vụ:

- Trích xuất/cập nhật `customer_info`.
- Cập nhật tín hiệu:
  - `has_product_inquiry`
  - `has_scheduled`
  - `has_commit_signal`
- Gọi stage detector để cập nhật `current_stage`.
- Quản lý segment/playbook state nếu có DMN output.

State liên quan nằm trong `CustomerInfoService`, ví dụ:

| State key | Ý nghĩa |
| --- | --- |
| `customer_info` | Hồ sơ khách đã normalize/merge. |
| `current_stage` | Stage hội thoại hiện tại. |
| `current_status` | Status derived từ stage/tín hiệu. |
| `segment_main`, `segment_sub`, `segment_status` | Segment output hiện tại. |
| `segment_answers` | Câu trả lời cho flow segment/questionnaire. |
| `playbook_output` | Output playbook guidance. |
| `playbook_last_question_code` | Question code gần nhất của playbook. |

API chính trả state snapshot đã lọc qua `AgentX._build_response_state()`, không trả toàn bộ ADK session state.

## Workflow 8: Response composer

`ResponseComposerAgent` chạy sau parallel fanout của `AgentX`.

Khi cần compose:

- Có nhiều routing units.
- Có playbook guidance cần lồng vào response.
- Cần chọn final answer từ nhiều unit responses.

Nếu chỉ có một domain response đơn giản, final response có thể chính là unit response.

Khi debug response cuối bị mất ý:

1. Gọi endpoint agent-level để lấy response từng domain.
2. Kiểm tra `unit_responses` trong log/session state.
3. Kiểm tra `response_composer_final_response`.
4. Kiểm tra prompt của `response_composer_agent`.

## Workflow 9: WebSocket streaming

Entrypoint:

```text
WS /api/v1/agent-x/messages/ws
```

Request:

```json
{
  "event": "message",
  "user_id": "user-123",
  "session_id": "session-456",
  "data": "Cho tôi xem căn hộ 2 phòng ngủ ở Quận 7",
  "customer_info": {}
}
```

Events:

1. `message` with `status=streaming`
   - Chứa incremental text chunk trong `data`.
   - Có cùng `event_id` trong một assistant turn.

2. `message` with `status=completed`
   - Báo lượt trả lời đã kết thúc.
   - `data` chứa full response cuối cùng, kể cả khi trước đó đã stream delta.
   - Có `extra_data` và `state`.

3. `error`
   - Gửi khi payload invalid hoặc runtime lỗi.
   - Sau đó server đóng socket với close code tương ứng.

Lưu ý:

- WebSocket schema không nhận `sale_profile`.
- Invalid JSON hoặc validation error sẽ close với code `1008`.
- Agent unavailable close với `1013`.
- Internal error close với `1011`.
