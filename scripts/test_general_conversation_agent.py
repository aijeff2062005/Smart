import argparse
import asyncio
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.agents.general_conversation_agent import GeneralConversationAgent  # noqa: E402


@dataclass
class EvalCase:
    row_number: int
    case_id: str
    user_query: str
    notes: str | None


@dataclass
class EvalResult:
    case: EvalCase
    response_message: str | None
    error: str | None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run GeneralConversationAgent on CSV test cases for human evaluation.",
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to CSV file containing evaluation cases.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional path to write a JSON report.",
    )
    parser.add_argument(
        "--delimiter",
        default=",",
        help="CSV delimiter. Defaults to ','.",
    )
    return parser.parse_args()


def load_cases(csv_path: Path, delimiter: str = ",") -> list[EvalCase]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        required_columns = {"user_query"}
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            missing_text = ", ".join(sorted(missing_columns))
            raise ValueError(f"CSV is missing required columns: {missing_text}")

        cases: list[EvalCase] = []
        for row_number, row in enumerate(reader, start=2):
            user_query = (row.get("user_query") or "").strip()
            if not user_query:
                raise ValueError(f"Row {row_number}: user_query must not be empty")

            case_id = (row.get("case_id") or f"row_{row_number}").strip()
            notes = (row.get("notes") or "").strip() or None
            cases.append(
                EvalCase(
                    row_number=row_number,
                    case_id=case_id,
                    user_query=user_query,
                    notes=notes,
                )
            )

    return cases


async def evaluate_case(agent: GeneralConversationAgent, case: EvalCase) -> EvalResult:
    try:
        response_message = await agent.process_message(message=case.user_query)
        return EvalResult(
            case=case,
            response_message=response_message,
            error=None,
        )
    except Exception as exc:
        return EvalResult(
            case=case,
            response_message=None,
            error=str(exc),
        )


def print_report(results: list[EvalResult]) -> None:
    print("\n=== General Conversation Agent Human Review Report ===")
    print(f"Total cases: {len(results)}")

    for result in results:
        print("\n---")
        print(f"Case ID: {result.case.case_id} (row {result.case.row_number})")
        print(f"User query: {result.case.user_query}")
        if result.case.notes:
            print(f"Notes: {result.case.notes}")
        if result.response_message is not None:
            print(f"Agent response: {result.response_message}")
        if result.error is not None:
            print(f"Error: {result.error}")


def build_report_payload(results: list[EvalResult]) -> dict:
    return {
        "summary": {
            "total_cases": len(results),
        },
        "results": [
            {
                "case_id": result.case.case_id,
                "row_number": result.case.row_number,
                "user_query": result.case.user_query,
                "notes": result.case.notes,
                "response_message": result.response_message,
                "error": result.error,
            }
            for result in results
        ],
    }


async def main() -> None:
    args = parse_args()
    csv_path = Path(args.input)

    if not csv_path.exists():
        raise FileNotFoundError(f"Input CSV not found: {csv_path}")

    cases = load_cases(csv_path, delimiter=args.delimiter)
    agent = GeneralConversationAgent(
        enable_exact_caching=False,
        enable_tracing=False,
    )

    results: list[EvalResult] = []
    for case in cases:
        results.append(await evaluate_case(agent, case))

    print_report(results)

    if args.output:
        payload = build_report_payload(results)
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\nJSON report written to: {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
