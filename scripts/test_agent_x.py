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

from src.agents.agent_x import AgentX  # noqa: E402


@dataclass
class EvalCase:
    row_number: int
    case_id: str
    user_query: str
    expected_unit_count: int | None
    expected_agent_names: list[str] | None
    notes: str | None


@dataclass
class EvalResult:
    case: EvalCase
    unit_responses: list[dict] | None
    unit_count_match: bool | None
    agent_names_match: bool | None
    error: str | None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run AgentX end-to-end on CSV test cases for human evaluation.",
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
            expected_unit_count_raw = (row.get("expected_unit_count") or "").strip()
            expected_agent_names_raw = (row.get("expected_agent_names") or "").strip()
            notes = (row.get("notes") or "").strip() or None

            expected_unit_count = int(expected_unit_count_raw) if expected_unit_count_raw else None
            expected_agent_names = None
            if expected_agent_names_raw:
                payload = json.loads(expected_agent_names_raw)
                if not isinstance(payload, list) or not all(isinstance(item, str) for item in payload):
                    raise ValueError(f"Row {row_number}: expected_agent_names must be a JSON array of strings")
                expected_agent_names = payload

            cases.append(
                EvalCase(
                    row_number=row_number,
                    case_id=case_id,
                    user_query=user_query,
                    expected_unit_count=expected_unit_count,
                    expected_agent_names=expected_agent_names,
                    notes=notes,
                )
            )

    return cases


async def evaluate_case(agent: AgentX, case: EvalCase) -> EvalResult:
    try:
        output = await agent.process_message(
            message=case.user_query,
        )
        if output is None:
            return EvalResult(
                case=case,
                unit_responses=None,
                unit_count_match=False if case.expected_unit_count is not None else None,
                agent_names_match=False if case.expected_agent_names is not None else None,
                error="AgentX returned None",
            )

        unit_responses = [unit.model_dump(mode="json") for unit in output.unit_responses]
        actual_agent_names = [unit["agent_name"] for unit in unit_responses]

        return EvalResult(
            case=case,
            unit_responses=unit_responses,
            unit_count_match=(
                len(unit_responses) == case.expected_unit_count if case.expected_unit_count is not None else None
            ),
            agent_names_match=(
                actual_agent_names == case.expected_agent_names if case.expected_agent_names is not None else None
            ),
            error=None,
        )
    except Exception as exc:
        return EvalResult(
            case=case,
            unit_responses=None,
            unit_count_match=False if case.expected_unit_count is not None else None,
            agent_names_match=False if case.expected_agent_names is not None else None,
            error=str(exc),
        )


def print_report(results: list[EvalResult]) -> None:
    print("\n=== AgentX Human Review Report ===")
    print(f"Total cases: {len(results)}")
    unit_count_evaluated = [result for result in results if result.unit_count_match is not None]
    agent_names_evaluated = [result for result in results if result.agent_names_match is not None]

    if unit_count_evaluated:
        unit_count_correct = sum(bool(result.unit_count_match) for result in unit_count_evaluated)
        print(
            f"Unit count match rate: {unit_count_correct}/{len(unit_count_evaluated)} "
            f"({unit_count_correct / len(unit_count_evaluated):.2%})"
        )
    if agent_names_evaluated:
        agent_names_correct = sum(bool(result.agent_names_match) for result in agent_names_evaluated)
        print(
            f"Agent names match rate: {agent_names_correct}/{len(agent_names_evaluated)} "
            f"({agent_names_correct / len(agent_names_evaluated):.2%})"
        )

    for result in results:
        print("\n---")
        print(f"Case ID: {result.case.case_id} (row {result.case.row_number})")
        print(f"User query: {result.case.user_query}")
        if result.case.expected_unit_count is not None:
            print(f"Expected unit count: {result.case.expected_unit_count}")
        if result.case.expected_agent_names is not None:
            print(f"Expected agent names: {result.case.expected_agent_names}")
        if result.case.notes:
            print(f"Notes: {result.case.notes}")
        if result.unit_responses:
            print(f"Unit responses: {json.dumps(result.unit_responses, ensure_ascii=False, indent=2)}")
        if result.unit_count_match is not None:
            print(f"Unit count match: {result.unit_count_match}")
        if result.agent_names_match is not None:
            print(f"Agent names match: {result.agent_names_match}")
        if result.error:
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
                "unit_responses": result.unit_responses,
                "unit_count_match": result.unit_count_match,
                "agent_names_match": result.agent_names_match,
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
    agent = AgentX(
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
