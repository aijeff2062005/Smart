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

from src.agents.intent_routing_agent import IntentRoutingAgent  # noqa: E402
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingUnit  # noqa: E402


@dataclass
class EvalCase:
    row_number: int
    case_id: str
    user_query: str
    expected_routing_units: list[IntentRoutingUnit]
    conversation_context: str | None


@dataclass
class EvalResult:
    case: EvalCase
    predicted_routing_units: list[dict] | None
    unit_count_match: bool
    primary_intent_match: bool
    interaction_mode_match: bool
    routing_structure_match: bool
    exact_text_match: bool
    error: str | None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate IntentRoutingAgent against CSV test cases.",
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


def _parse_expected_units(raw_value: str, row_number: int) -> list[IntentRoutingUnit]:
    if not raw_value.strip():
        raise ValueError(f"Row {row_number}: expected_routing_units must not be empty")

    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Row {row_number}: expected_routing_units must be valid JSON") from exc

    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Row {row_number}: expected_routing_units must be a non-empty JSON array")

    return [IntentRoutingUnit.model_validate(item) for item in payload]


def load_cases(csv_path: Path, delimiter: str = ",") -> list[EvalCase]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        required_columns = {"user_query", "expected_routing_units"}
        missing_columns = required_columns - set(reader.fieldnames or [])
        if missing_columns:
            missing_text = ", ".join(sorted(missing_columns))
            raise ValueError(f"CSV is missing required columns: {missing_text}")

        cases: list[EvalCase] = []
        for row_number, row in enumerate(reader, start=2):
            user_query = (row.get("user_query") or "").strip()
            raw_expected_units = (row.get("expected_routing_units") or "").strip()

            if not user_query:
                raise ValueError(f"Row {row_number}: user_query must not be empty")

            case_id = (row.get("case_id") or f"row_{row_number}").strip()
            conversation_context = (row.get("conversation_context") or "").strip() or None
            expected_routing_units = _parse_expected_units(raw_expected_units, row_number)

            cases.append(
                EvalCase(
                    row_number=row_number,
                    case_id=case_id,
                    user_query=user_query,
                    expected_routing_units=expected_routing_units,
                    conversation_context=conversation_context,
                )
            )

    return cases


async def evaluate_case(agent: IntentRoutingAgent, case: EvalCase) -> EvalResult:
    try:
        output = await agent.process_message(
            message=case.user_query,
            conversation_context=case.conversation_context,
        )

        if output is None:
            return EvalResult(
                case=case,
                predicted_routing_units=None,
                unit_count_match=False,
                primary_intent_match=False,
                interaction_mode_match=False,
                routing_structure_match=False,
                exact_text_match=False,
                error="Agent returned None",
            )

        predicted_units = [unit.model_dump(mode="json") for unit in output.routing_units]
        expected_units = [unit.model_dump(mode="json") for unit in case.expected_routing_units]
        unit_count_match = len(predicted_units) == len(expected_units)
        comparable_pairs = zip(predicted_units, expected_units, strict=False)
        primary_intent_match = unit_count_match and all(
            predicted["primary_intent"] == expected["primary_intent"] for predicted, expected in comparable_pairs
        )
        comparable_pairs = zip(predicted_units, expected_units, strict=False)
        interaction_mode_match = unit_count_match and all(
            predicted["interaction_mode"] == expected["interaction_mode"] for predicted, expected in comparable_pairs
        )
        routing_structure_match = unit_count_match and primary_intent_match and interaction_mode_match
        exact_text_match = predicted_units == expected_units

        return EvalResult(
            case=case,
            predicted_routing_units=predicted_units,
            unit_count_match=unit_count_match,
            primary_intent_match=primary_intent_match,
            interaction_mode_match=interaction_mode_match,
            routing_structure_match=routing_structure_match,
            exact_text_match=exact_text_match,
            error=None,
        )
    except Exception as exc:
        return EvalResult(
            case=case,
            predicted_routing_units=None,
            unit_count_match=False,
            primary_intent_match=False,
            interaction_mode_match=False,
            routing_structure_match=False,
            exact_text_match=False,
            error=str(exc),
        )


def print_report(results: list[EvalResult]) -> None:
    total_cases = len(results)
    unit_count_match_total = sum(result.unit_count_match for result in results)
    primary_intent_match_total = sum(result.primary_intent_match for result in results)
    interaction_mode_match_total = sum(result.interaction_mode_match for result in results)
    routing_structure_match_total = sum(result.routing_structure_match for result in results)
    exact_text_match_total = sum(result.exact_text_match for result in results)

    print("\n=== Intent Routing Evaluation Report ===")
    print(f"Total cases: {total_cases}")
    print(f"Unit count match rate: {unit_count_match_total}/{total_cases} ({unit_count_match_total / total_cases:.2%})")
    print(
        "Primary intent match rate: "
        f"{primary_intent_match_total}/{total_cases} ({primary_intent_match_total / total_cases:.2%})"
    )
    print(
        "Interaction mode match rate: "
        f"{interaction_mode_match_total}/{total_cases} ({interaction_mode_match_total / total_cases:.2%})"
    )
    print(
        "Routing structure match rate: "
        f"{routing_structure_match_total}/{total_cases} ({routing_structure_match_total / total_cases:.2%})"
    )
    print(f"Exact text match rate: {exact_text_match_total}/{total_cases} ({exact_text_match_total / total_cases:.2%})")

    failures = [result for result in results if not result.routing_structure_match or result.error is not None]

    if not failures:
        print("\nAll cases passed.")
        return

    print(f"\nFailures: {len(failures)}")
    for result in failures:
        print("\n---")
        print(f"Case ID: {result.case.case_id} (row {result.case.row_number})")
        print(f"User query: {result.case.user_query}")
        if result.case.conversation_context:
            print(f"Conversation context: {result.case.conversation_context}")
        print(
            "Expected routing_units: "
            f"{json.dumps([unit.model_dump(mode='json') for unit in result.case.expected_routing_units], ensure_ascii=False)}"
        )
        print(f"Predicted routing_units: {json.dumps(result.predicted_routing_units, ensure_ascii=False)}")
        print(f"Unit count match: {result.unit_count_match}")
        print(f"Primary intent match: {result.primary_intent_match}")
        print(f"Interaction mode match: {result.interaction_mode_match}")
        print(f"Routing structure match: {result.routing_structure_match}")
        print(f"Exact text match: {result.exact_text_match}")
        if result.error:
            print(f"Error: {result.error}")


def build_report_payload(results: list[EvalResult]) -> dict:
    total_cases = len(results)
    unit_count_match_total = sum(result.unit_count_match for result in results)
    primary_intent_match_total = sum(result.primary_intent_match for result in results)
    interaction_mode_match_total = sum(result.interaction_mode_match for result in results)
    routing_structure_match_total = sum(result.routing_structure_match for result in results)
    exact_text_match_total = sum(result.exact_text_match for result in results)

    return {
        "summary": {
            "total_cases": total_cases,
            "unit_count_match_total": unit_count_match_total,
            "unit_count_match_rate": unit_count_match_total / total_cases if total_cases else 0.0,
            "primary_intent_match_total": primary_intent_match_total,
            "primary_intent_match_rate": (primary_intent_match_total / total_cases if total_cases else 0.0),
            "interaction_mode_match_total": interaction_mode_match_total,
            "interaction_mode_match_rate": (interaction_mode_match_total / total_cases if total_cases else 0.0),
            "routing_structure_match_total": routing_structure_match_total,
            "routing_structure_match_rate": (routing_structure_match_total / total_cases if total_cases else 0.0),
            "exact_text_match_total": exact_text_match_total,
            "exact_text_match_rate": exact_text_match_total / total_cases if total_cases else 0.0,
        },
        "results": [
            {
                "case_id": result.case.case_id,
                "row_number": result.case.row_number,
                "user_query": result.case.user_query,
                "conversation_context": result.case.conversation_context,
                "expected_routing_units": [unit.model_dump(mode="json") for unit in result.case.expected_routing_units],
                "predicted_routing_units": result.predicted_routing_units,
                "unit_count_match": result.unit_count_match,
                "primary_intent_match": result.primary_intent_match,
                "interaction_mode_match": result.interaction_mode_match,
                "routing_structure_match": result.routing_structure_match,
                "exact_text_match": result.exact_text_match,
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
    agent = IntentRoutingAgent(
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
