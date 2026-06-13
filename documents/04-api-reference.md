# API Reference

Tài liệu này mô tả API surface hiện có của `agentx-chatbot`. OpenAPI runtime có tại `/docs`, Scalar có tại `/scalar`.

Base URL local mặc định:

```text
http://127.0.0.1:8000
```

## Common request schema

Hầu hết HTTP endpoint dùng `BaseApiRequest` hoặc subclass tương đương:

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "Cho tôi xem căn hộ Midtown khoảng 8 tỷ",
  "customer_info": {},
  "sale_profile": {}
}
```

| Field | Type | Required | Ghi chú |
| --- | --- | --- | --- |
| `user_id` | string | Có | Stable user identifier từ caller. |
| `session_id` | string | Có | Conversation session identifier. Cùng session sẽ reuse ADK state/memory. |
| `message` | string | Có | User message mới nhất. |
| `customer_info` | object/null | Không | Metadata/hồ sơ khách do caller cung cấp. |
| `sale_profile` | object/null | Không | Metadata sales profile. Không hỗ trợ trên WebSocket. |

Request models cấu hình `extra="forbid"`, nên field lạ sẽ bị reject.

## Common response schema

Các response kế thừa `BaseApiResponse` có:

| Field | Type | Ghi chú |
| --- | --- | --- |
| `extra_data` | object | Metadata bổ sung từ orchestration/callback. |
| `state` | object | State snapshot trả về cho caller. Agent-level endpoints thường để `{}`. |

Các endpoint trả text thường có thêm:

| Field | Type | Ghi chú |
| --- | --- | --- |
| `user_id` | string | Echo từ request. |
| `session_id` | string | Echo từ request. |
| `response` | string | Câu trả lời plain text. |

## POST `/api/v1/agent-x/messages`

Trigger AgentX cho một lượt hội thoại đồng bộ.

Request:

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "Tôi muốn tìm căn hộ 2 phòng ngủ ở Quận 7 dưới 8 tỷ",
  "customer_info": {
    "name": "Nguyen Van A"
  },
  "sale_profile": {
    "sale_id": "sale-123"
  }
}
```

Response:

```json
{
  "extra_data": {},
  "state": {
    "customer_info": {},
    "current_stage": "..."
  },
  "user_id": "user-123",
  "session_id": "session-456",
  "response": "..."
}
```

Behavior:

- Route gọi `AgentX.process_message()`.
- Nếu agent trả `None`, API trả `503`.
- Nếu `final_response` rỗng nhưng có `unit_responses`, API join unit responses.
- Response `state` là snapshot đã lọc, không phải toàn bộ ADK session state.

## WS `/api/v1/agent-x/messages/ws`

Streaming AgentX qua WebSocket.

Request payload gửi qua socket:

```json
{
  "event": "message",
  "user_id": "user-123",
  "session_id": "session-456",
  "data": "Cho tôi xem căn hộ 2 phòng ngủ ở Quận 7",
  "customer_info": {
    "qna_mode": false
  }
}
```

| Field | Type | Required | Ghi chú |
| --- | --- | --- | --- |
| `event` | `"message"` | Không | Default là `message`. |
| `user_id` | string | Có | Stable user identifier. |
| `session_id` | string | Có | Conversation session identifier. |
| `data` | string | Có | User message. WebSocket dùng `data`, không dùng `message`. |
| `customer_info` | object/null | Không | Optional customer info. Nếu cần bật QnA mode thì gửi `customer_info.qna_mode=true`. |

Không gửi `sale_profile` hay `qna_mode` top-level qua WebSocket. Schema forbid extra fields và sẽ close với code `1008`.

Streaming event:

```json
{
  "event": "message",
  "event_id": "0f49af60-d72c-40c0-87ab-efe31eb10c62",
  "data": "Xin chào",
  "session_id": "session-456",
  "user_id": "user-123",
  "status": "streaming",
  "author": "AgentX",
  "created_at": "2026-03-31T08:15:30.123456+00:00"
}
```

Completed event:

```json
{
  "event": "message",
  "event_id": "0f49af60-d72c-40c0-87ab-efe31eb10c62",
  "data": "Xin chào bạn.",
  "session_id": "session-456",
  "user_id": "user-123",
  "status": "completed",
  "author": "AgentX",
  "created_at": "2026-03-31T08:15:31.654321+00:00",
  "extra_data": {},
  "state": {}
}
```

Error event:

```json
{
  "event": "error",
  "detail": "Invalid request payload.",
  "code": 1008,
  "status": "error",
  "session_id": "session-456",
  "user_id": "user-123",
  "created_at": "2026-03-31T08:15:30.123456+00:00"
}
```

## Agent-level endpoints

Prefix:

```text
/api/v1/agents
```

Các endpoint này dùng để test trực tiếp agent hoặc từng bước của domain flow.

| Method | Path | Response chính | Mục đích |
| --- | --- | --- | --- |
| POST | `/intent-routing/messages` | `routing` | Kiểm tra routing decision. |
| POST | `/general-conversation/messages` | `response` | Test greeting/small talk. |
| POST | `/out-of-scope/messages` | `response` | Test fallback ngoài domain. |
| POST | `/buyer-matching/query-plan` | `query_plan` | Test bước hiểu nhu cầu buyer matching. |
| POST | `/buyer-matching/query-result` | `process_result` | Test retrieval/enrichment buyer matching. |
| POST | `/buyer-matching/messages` | `response` | Test full buyer matching flow. |
| POST | `/buyer-matching-response/messages` | `response` | Test riêng response-writing từ process result. |
| POST | `/market-insight/query-plan` | `query_plan` | Test bước hiểu câu hỏi thị trường. |
| POST | `/market-insight/query-result` | `process_result` | Test semantic retrieval market insight. |
| POST | `/market-insight/messages` | `response` | Test full market insight flow. |
| POST | `/market-insight-response/messages` | `response` | Test riêng response-writing market insight. |
| POST | `/property-detail/query-plan` | `query_plan` | Test bước hiểu câu hỏi property detail. |
| POST | `/property-detail/query-result` | `process_result` | Test retrieval/enrichment property detail. |
| POST | `/property-detail/messages` | `response` | Test full property detail flow. |
| POST | `/property-detail-response/messages` | `response` | Test riêng response-writing property detail. |

## Intent routing response

Endpoint:

```text
POST /api/v1/agents/intent-routing/messages
```

Response shape:

```json
{
  "extra_data": {},
  "state": {},
  "user_id": "user-123",
  "session_id": "session-456",
  "routing": {
    "routing_units": [
      {
        "primary_intent": "buyer_matching",
        "interaction_mode": "standalone_query",
        "normalized_user_query": "Tìm căn hộ 2 phòng ngủ ở Quận 7 dưới 8 tỷ.",
        "reasoning_brief": "Người dùng muốn được gợi ý bất động sản theo tiêu chí."
      }
    ]
  }
}
```

Allowed `primary_intent`:

- `property_detail`
- `market_insight`
- `buyer_matching`
- `general_conversation`
- `out_of_scope`

Allowed `interaction_mode`:

- `standalone_query`
- `contextual_followup`
- `clarification_needed`
- `direct_answer`

## Query-plan endpoints

Các endpoint query-plan trả output có cấu trúc từ bước understanding:

```text
POST /api/v1/agents/buyer-matching/query-plan
POST /api/v1/agents/property-detail/query-plan
POST /api/v1/agents/market-insight/query-plan
```

Dùng khi:

- Muốn biết agent normalize query thế nào.
- Muốn debug prompt understanding mà chưa chạy retrieval.
- Muốn tạo test regression cho intent/domain parsing.

## Query-result endpoints

Các endpoint query-result trả `process_result`:

```text
POST /api/v1/agents/buyer-matching/query-result
POST /api/v1/agents/property-detail/query-result
POST /api/v1/agents/market-insight/query-result
```

Dùng khi:

- Muốn kiểm tra Milvus/Postgres retrieval.
- Muốn xem candidate facts trước khi response agent viết câu trả lời.
- Muốn capture `process_result` để test response agent riêng.

## Response-agent endpoints

Các endpoint response-agent nhận `process_result` thay vì tự retrieval:

```text
POST /api/v1/agents/buyer-matching-response/messages
POST /api/v1/agents/property-detail-response/messages
POST /api/v1/agents/market-insight-response/messages
```

Property/buyer request:

```json
{
  "user_id": "user-123",
  "session_id": "session-456",
  "message": "Căn này có mấy phòng ngủ?",
  "customer_info": {},
  "sale_profile": {},
  "process_result": {}
}
```

Market insight request tương tự nhưng dùng schema `MarketInsightResponseAgentRequest`.

## Error behavior

HTTP exception handlers trong `main.py` trả `WebhookErrorResponse`:

```json
{
  "extra_data": {},
  "state": {},
  "detail": "Invalid request payload."
}
```

| Status | Khi nào |
| --- | --- |
| `400` | Request validation error. |
| `500` | Unhandled exception. |
| `503` | Agent tạm unavailable hoặc không trả response. |

Lưu ý:

- Validation error được map thành `400`, không phải FastAPI default `422`.
- `HTTPException.detail` chỉ giữ nếu là string; nếu detail object thì trả `"Request failed."`.
- Unhandled exception log stack trace và trả `"Internal server error."`.

## OpenAPI và Scalar

Khi app chạy:

```text
http://127.0.0.1:8000/docs
http://127.0.0.1:8000/scalar
```

Các route `/docs`, `/redoc`, `/openapi.json`, `/scalar`, `/favicon.ico` được exclude khỏi AgentOps request tracing middleware.
