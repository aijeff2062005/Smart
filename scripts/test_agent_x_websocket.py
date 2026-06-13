import argparse
import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Send one test message to the AgentX websocket endpoint and print streamed events.",
    )
    parser.add_argument(
        "--url",
        default="ws://127.0.0.1:8000/api/v1/agent-x/messages/ws",
        help="Full websocket URL for the AgentX streaming endpoint.",
    )
    parser.add_argument(
        "--data",
        "--message",
        dest="data",
        required=True,
        help="User message text to send in the websocket payload `data` field.",
    )
    parser.add_argument(
        "--user-id",
        default=None,
        help="Optional user_id. A UUID will be generated when omitted.",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        help="Optional session_id. A UUID will be generated when omitted.",
    )
    parser.add_argument(
        "--customer-info",
        default=None,
        help='Optional JSON object string for customer_info. Example: \'{"segment":"vip"}\'',
    )
    parser.add_argument(
        "--header",
        action="append",
        default=[],
        help="Optional websocket header in the form 'Name: Value'. Can be passed multiple times.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=60.0,
        help="Receive timeout in seconds for each websocket event.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional path to write the captured event log as JSON.",
    )
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Print full raw event JSON instead of the compact human-readable view.",
    )
    return parser.parse_args()


def parse_customer_info(raw_value: str | None) -> dict[str, Any] | None:
    if raw_value is None:
        return None

    payload = json.loads(raw_value)
    if not isinstance(payload, dict):
        raise ValueError("--customer-info must be a JSON object")
    return payload


def parse_headers(raw_headers: list[str]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for raw_header in raw_headers:
        if ":" not in raw_header:
            raise ValueError(f"Invalid header format: {raw_header!r}. Expected 'Name: Value'.")
        name, value = raw_header.split(":", 1)
        header_name = name.strip()
        header_value = value.strip()
        if not header_name:
            raise ValueError(f"Invalid header format: {raw_header!r}. Header name must not be empty.")
        headers[header_name] = header_value
    return headers


def build_request_payload(args: argparse.Namespace) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "user_id": args.user_id or str(uuid4()),
        "session_id": args.session_id or str(uuid4()),
        "data": args.data,
    }

    customer_info = parse_customer_info(args.customer_info)
    if customer_info is not None:
        payload["customer_info"] = customer_info

    return payload


def print_request(payload: dict[str, Any], url: str) -> None:
    print("\n=== AgentX WebSocket Request ===")
    print(f"URL: {url}")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def print_event(event: dict[str, Any], *, raw: bool) -> None:
    if raw:
        print(json.dumps(event, ensure_ascii=False, indent=2))
        return

    event_name = event.get("event")
    status = event.get("status")
    created_at = event.get("created_at")
    print("\n---")
    print(f"Event: {event_name}")
    if status is not None:
        print(f"Status: {status}")
    if "event_id" in event:
        print(f"Event ID: {event['event_id']}")
    if "detail" in event:
        print(f"Detail: {event['detail']}")
    if "data" in event:
        print(f"Data: {event['data']}")
    if "code" in event:
        print(f"Code: {event['code']}")
    if created_at is not None:
        print(f"Created At: {created_at}")


def build_output_payload(
    *,
    url: str,
    request_payload: dict[str, Any],
    events: list[dict[str, Any]],
    close_code: int | None,
) -> dict[str, Any]:
    return {
        "url": url,
        "request": request_payload,
        "events": events,
        "summary": {
            "event_count": len(events),
            "close_code": close_code,
            "final_status": events[-1].get("status") if events else None,
        },
    }


async def run_client(args: argparse.Namespace) -> int:
    try:
        import websockets
        from websockets.exceptions import ConnectionClosed
    except ImportError as exc:
        raise RuntimeError(
            "The 'websockets' package is required to run this script. "
            "Install dependencies first, then retry with `uv run python scripts/test_agent_x_websocket.py ...`."
        ) from exc

    request_payload = build_request_payload(args)
    headers = parse_headers(args.header)
    print_request(request_payload, args.url)

    events: list[dict[str, Any]] = []
    close_code: int | None = None

    async with websockets.connect(args.url, additional_headers=headers or None) as websocket:
        await websocket.send(json.dumps(request_payload, ensure_ascii=False))

        try:
            while True:
                raw_message = await asyncio.wait_for(websocket.recv(), timeout=args.timeout_seconds)
                if isinstance(raw_message, bytes):
                    raise RuntimeError("Unexpected binary websocket message received from AgentX endpoint.")

                event = json.loads(raw_message)
                if not isinstance(event, dict):
                    raise RuntimeError(f"Unexpected websocket payload: {event!r}")

                events.append(event)
                print_event(event, raw=args.raw)

                if event.get("status") in {"completed", "error"}:
                    if event.get("status") == "completed":
                        print(
                            "\n=== Completed Event Received ===\n"
                            "This script sends one turn only. It will now exit and close the websocket locally.\n"
                            "If you want to verify the socket stays open across turns, keep the process alive and send another message on the same connection."
                        )
                    break
        except ConnectionClosed as exc:
            close_code = exc.code
            print("\n=== WebSocket Closed ===")
            print(f"Close code: {close_code}")
        except TimeoutError as exc:
            raise TimeoutError(
                f"Timed out after {args.timeout_seconds} seconds while waiting for the next websocket event."
            ) from exc

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(
                build_output_payload(
                    url=args.url,
                    request_payload=request_payload,
                    events=events,
                    close_code=close_code,
                ),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"JSON report written to: {output_path}")

    if events and events[-1].get("event") == "error":
        return 1
    return 0


def main() -> None:
    args = parse_args()
    raise SystemExit(asyncio.run(run_client(args)))


if __name__ == "__main__":
    main()
