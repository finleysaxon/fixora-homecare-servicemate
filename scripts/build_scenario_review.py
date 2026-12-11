"""Summarize retained scenario attempts offline without merging partial runs."""

from __future__ import annotations

import glob
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "SCENARIO_EVALUATION_REVIEWED.json"
PAIRED_IDS = ["C01", "C03", "C07", "C16", "C37"]
def _latest(pattern: str) -> tuple[Path, dict]:
    matches = sorted(glob.glob(str(REPORTS / pattern)))
    if not matches:
        raise FileNotFoundError(f"No report matched {pattern}")
    path = Path(matches[-1])
    return path, json.loads(path.read_text(encoding="utf-8"))


READ_TOOLS = {
    "lookup_customer", "get_customer_overview", "get_repair_requests",
    "get_appointments", "get_warranty_enquiries", "check_business_rule",
    "recall_customer_information",
}


def _tool_check(row: dict, plan_case: dict, trace_events: list[dict]) -> str:
    trace_ids = {
        trace.get("trace_id") for trace in row.get("provider_traces", [])
        if trace.get("trace_id")
    }
    if not trace_ids:
        return "INCOMPLETE" if row.get("status") == "completed" else "NOT_EVALUATED"
    events = [
        event for event in trace_events
        if event.get("trace_id") in trace_ids
        and event.get("event_type") == "tool_call"
    ]
    names = [str(event.get("tool_name", "")) for event in events]
    expected = row.get("expected_tools", [])
    observed_iter = iter(names)
    sequence_ok = all(any(tool == name for name in observed_iter) for tool in expected)
    expected_failures = set(plan_case.get("expected_failed_tools", []))
    for event in events:
        name = event.get("tool_name")
        if event.get("status") == "failed":
            if name not in expected_failures:
                return "FAIL"
        elif event.get("status") not in {"success", "confirmation_required"}:
            return "FAIL"
        if name not in expected and name not in READ_TOOLS:
            return "FAIL"
    if any(
        not any(event.get("tool_name") == name and event.get("status") == "failed" for event in events)
        for name in expected_failures
    ):
        return "FAIL"
    return "PASS" if sequence_ok else "FAIL"


def _corrected_case(row: dict, plan_case: dict, trace_events: list[dict]) -> dict:
    expected = int(plan_case.get("expected_action_count", 0))
    actual = row.get("pending_action_count")
    mode = row.get("confirmation_mode", plan_case.get("confirmation", "none"))
    results = row.get("confirmation_results", [])
    before = row.get("before")
    pre = row.get("before_confirmation")
    after = row.get("after")
    raw_status = row.get("status")
    if row.get("http_status") == 429:
        return {
            "status": "RATE_LIMITED",
            "proposal_check": "NOT_EVALUATED",
            "confirmation_check": "NOT_EVALUATED",
        }
    if raw_status == "request_failed":
        return {
            "status": "REQUEST_FAILED",
            "proposal_check": "NOT_EVALUATED",
            "confirmation_check": "NOT_EVALUATED",
        }

    if mode == "prepare_then_confirm_each" and expected == 2 and actual == 1 and len(results) == 2:
        proposal = "INCOMPLETE"  # legacy runner saved only the first turn's pending count
    else:
        proposal = "PASS" if actual == expected else "FAIL"

    tools = _tool_check(row, plan_case, trace_events)
    no_premature = None
    legacy_second_action_undercount = (
        mode == "prepare_then_confirm_each"
        and expected == 2
        and actual == 1
        and len(results) == 2
    )
    if expected:
        if not legacy_second_action_undercount:
            no_premature = actual == expected and before == pre
    else:
        no_premature = before == after

    confirmation = "NOT_APPLICABLE"
    if mode in {
        "prepare_then_confirm", "prepare_then_reject",
        "prepare_then_confirm_each", "prepare_then_confirm_twice",
    }:
        if actual != expected:
            confirmation = "FAIL" if proposal == "FAIL" else "INCOMPLETE"
        elif mode == "prepare_then_confirm_each":
            confirmation = "INCOMPLETE"  # legacy report lacks per-action state snapshots
        elif mode == "prepare_then_reject":
            unchanged = (
                isinstance(pre, dict) and isinstance(after, dict)
                and pre.get("customer_records") == after.get("customer_records")
            )
            confirmation = (
                "PASS" if len(results) == expected and all(
                    item.get("success") is True and item.get("status") == "cancelled"
                    for item in results
                ) and unchanged else "FAIL"
            )
        elif mode == "prepare_then_confirm_twice":
            changed = (
                isinstance(pre, dict) and isinstance(after, dict)
                and pre.get("customer_records") != after.get("customer_records")
            )
            confirmation = (
                "PASS" if len(results) == expected + 1
                and results[0].get("success") is True
                and results[0].get("status") == "confirmed"
                and changed
                and results[-1].get("http_status") == 409
                else "FAIL"
            )
        else:
            changed = (
                isinstance(pre, dict) and isinstance(after, dict)
                and pre.get("customer_records") != after.get("customer_records")
            )
            confirmation = (
                "PASS" if len(results) == expected and all(
                    item.get("success") is True and item.get("status") == "confirmed"
                    for item in results
                ) and changed else "FAIL"
            )

    checks = [proposal == "PASS", tools == "PASS", no_premature is True]
    if confirmation != "NOT_APPLICABLE":
        checks.append(confirmation == "PASS")
    if raw_status != "completed":
        status = "INCOMPLETE"
    elif "FAIL" in {proposal, confirmation, tools} or no_premature is False:
        status = "FAIL"
    elif "INCOMPLETE" in {proposal, confirmation, tools}:
        status = "INCOMPLETE"
    elif all(checks):
        status = "PASS"
    else:
        status = "INCOMPLETE"
    return {
        "status": status,
        "expected_action_count": expected,
        "recorded_pending_action_count": actual,
        "proposal_check": proposal,
        "tool_check": tools,
        "no_premature_or_unexpected_mutation": (
            "PASS" if no_premature is True
            else "FAIL" if no_premature is False
            else "INCOMPLETE"
        ),
        "confirmation_check": confirmation,
    }


def _attempt_summary(path: Path, report: dict, plan_by_id: dict[str, dict]) -> dict:
    rows = report.get("scenario_results", [])
    trace_path = ROOT / "evidence" / (
        "scenario_trace_" + path.name.removeprefix("SCENARIO_EVALUATION_").removesuffix(".json") + ".jsonl"
    )
    trace_events = []
    if trace_path.exists():
        trace_events = [
            json.loads(line)
            for line in trace_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    ids = [str(row.get("id", "")) for row in rows]
    counts = {}
    for row in rows:
        counts[row.get("status", "INCOMPLETE")] = (
            counts.get(row.get("status", "INCOMPLETE"), 0) + 1
        )
    return {
        "source_report": path.name,
        "run_label": report.get("label"),
        "scenario_count": report.get("scenario_count", len(rows)),
        "scenario_ids": ids,
        "duplicate_result_ids": sorted(
            item for item, count in {
                scenario_id: ids.count(scenario_id) for scenario_id in set(ids)
            }.items() if count > 1
        ),
        "completed_provider_responses": report.get("completed_count", 0),
        "request_failures": report.get("request_failed_count", 0),
        "llm_call_count": report.get("llm_call_count", 0),
        "input_tokens": report.get("input_tokens", 0),
        "output_tokens": report.get("output_tokens", 0),
        "legacy_status_counts": counts,
        "cases": [
            {
                "id": row.get("id"),
                "legacy_request_status": row.get("status"),
                "http_status": row.get("http_status"),
                "expected_tools": row.get("expected_tools", []),
                "observed_tools": row.get("observed_tools", []),
                "corrected_checks": _corrected_case(
                    row, plan_by_id.get(str(row.get("id")), {}), trace_events
                ),
                "pending_action_count": row.get("pending_action_count"),
                "obsolete_confirmation_flag_ignored": row.get("confirmation_check_passed"),
            }
            for row in rows
        ],
        "corrected_status_counts": {
            status: sum(
                _corrected_case(
                    row, plan_by_id.get(str(row.get("id")), {}), trace_events
                )["status"] == status
                for row in rows
            )
            for status in ("PASS", "FAIL", "RATE_LIMITED", "REQUEST_FAILED", "TOOL_FAILED", "SKIPPED", "INCOMPLETE")
        },
    }


def _rows_by_id(report: dict) -> dict[str, dict]:
    rows = report.get("scenario_results", [])
    ids = [str(row.get("id", "")) for row in rows]
    duplicates = {item for item in ids if ids.count(item) > 1}
    return {
        str(row.get("id", "")): row
        for row in rows
        if str(row.get("id", "")) not in duplicates
    }


def _metrics(row: dict) -> dict:
    traces = row.get("provider_traces", [])
    return {
        "input_tokens": sum(item.get("input_tokens", 0) for item in traces),
        "output_tokens": sum(item.get("output_tokens", 0) for item in traces),
        "latency_ms": sum(item.get("latency_ms", 0) for item in traces),
    }


def _case_coverage(case_id: str, row: dict | None, source: str) -> dict:
    if row is None:
        return {
            "id": case_id,
            "source": source,
            "request_status": "MISSING",
            "expected_tools": [],
            "observed_tools": [],
            "tool_check": "INCOMPLETE",
            "pending_action_count": None,
        }
    raw_status = row.get("status")
    status = (
        "RATE_LIMITED" if row.get("http_status") == 429
        else "REQUEST_FAILED" if raw_status == "request_failed"
        else "REQUEST_COMPLETED" if raw_status == "completed"
        else str(raw_status).upper()
    )
    return {
        "id": case_id,
        "source": source,
        "request_status": status,
        "http_status": row.get("http_status"),
        "expected_tools": row.get("expected_tools", []),
        "observed_tools": row.get("observed_tools", []),
        "tool_check": (
            "PASS" if row.get("tool_expectations_met") is True
            else "FAIL" if row.get("tool_expectations_met") is False
            else "INCOMPLETE"
        ),
        "pending_action_count": row.get("pending_action_count"),
        "legacy_confirmation_check": row.get("confirmation_check_passed"),
    }


def main() -> None:
    plan = json.loads(
        (ROOT / "evaluations" / "scenario_plan.json").read_text(encoding="utf-8")
    )
    plan_ids = [case["id"] for case in plan["cases"]]
    plan_by_id = {case["id"]: case for case in plan["cases"]}
    plan_duplicates = sorted(item for item in set(plan_ids) if plan_ids.count(item) > 1)
    if plan_duplicates:
        raise ValueError(f"Scenario plan contains duplicate IDs: {plan_duplicates}")

    gemini_full_path, gemini_full = _latest("SCENARIO_EVALUATION_Gemini_full_*.json")
    gemini_retest_path, gemini_retest = _latest(
        "SCENARIO_EVALUATION_Gemini_expectation-retest_*.json"
    )
    groq_pilot_path, groq_pilot = _latest("SCENARIO_EVALUATION_Groq_provider-pilot_*.json")
    groq_retry_path, groq_retry = _latest(
        "SCENARIO_EVALUATION_Groq_isolated-boundary-retest_*.json"
    )

    gemini_rows = _rows_by_id(gemini_full)
    groq_rows = _rows_by_id(groq_pilot)
    groq_retry_rows = _rows_by_id(groq_retry)
    groq_coverage = [
        _case_coverage(case_id, groq_rows.get(case_id), groq_pilot_path.name)
        for case_id in ["C01", "C03", "C07", "C16", "C37"]
    ]
    groq_retry_coverage = _case_coverage(
        "C37", groq_retry_rows.get("C37"), groq_retry_path.name
    )
    groq_retry_coverage["policy_boundary_note"] = (
        "The reply said no fee at exactly 24 hours; the current V10 rule is inclusive, "
        "so ₹250 applies. The required cancel_appointment call was also missing."
    )

    paired = {"Gemini": {}, "Groq": {}}
    for case_id in PAIRED_IDS:
        paired["Gemini"][case_id] = _metrics(gemini_rows.get(case_id, {}))
        groq_row = (
            groq_retry_rows.get(case_id)
            if case_id == "C37" else groq_rows.get(case_id)
        )
        paired["Groq"][case_id] = _metrics(groq_row or {})

    prices = {
        "Gemini": {"input_per_million_usd": 0.30, "output_per_million_usd": 2.50},
        "Groq": {"input_per_million_usd": 0.15, "output_per_million_usd": 0.60},
    }
    totals = {}
    for provider, cases in paired.items():
        input_tokens = sum(case["input_tokens"] for case in cases.values())
        output_tokens = sum(case["output_tokens"] for case in cases.values())
        latencies = [case["latency_ms"] for case in cases.values()]
        rates = prices[provider]
        sample_cost = (
            input_tokens * rates["input_per_million_usd"]
            + output_tokens * rates["output_per_million_usd"]
        ) / 1_000_000
        totals[provider] = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "mean_latency_ms": round(statistics.mean(latencies)),
            "median_latency_ms": round(statistics.median(latencies)),
            "sample_cost_usd": round(sample_cost, 6),
            "tool_expectation_pass_count_action_cases": (
                3 if provider == "Gemini" else 0
            ),
            "tool_expectation_action_case_denominator": 3,
        }

    data = {
        "reviewed_plan_scenario_count": plan["scenario_count"],
        "method": "Offline review of retained reports and traces; no provider calls.",
        "synthetic_data_only": True,
        "aggregation_rule": "Each report is one independent run. Partial retests and retries are never merged into a full-run result.",
        "gemini_full_run": {
            **_attempt_summary(gemini_full_path, gemini_full, plan_by_id),
            "tool_expectation_count_is_legacy": True,
            "previous_no_premature_and_confirmation_totals_valid": False,
        },
        "gemini_focused_expectation_retest": _attempt_summary(
            gemini_retest_path, gemini_retest, plan_by_id
        ),
        "groq_provider_pilot": {
            **_attempt_summary(groq_pilot_path, groq_pilot, plan_by_id),
            "coverage": groq_coverage,
            "strict_action_confirmation_pass_count": 0,
        },
        "groq_separate_c37_retry": {
            **_attempt_summary(groq_retry_path, groq_retry, plan_by_id),
            "coverage": groq_retry_coverage,
            "strict_action_confirmation_pass_count": 0,
        },
        "groq_coverage_summary": {
            "initial_attempted_ids": ["C01", "C03", "C07", "C16", "C37"],
            "unique_ids_attempted_across_pilot_and_retry": ["C01", "C03", "C07", "C16", "C37"],
            "initial_provider_responses_completed": 4,
            "initial_rate_limited": ["C37"],
            "separate_successful_provider_retry": ["C37"],
            "initial_expected_tool_sequences_passed": ["C01", "C03"],
            "action_boundary_cases_passing_expected_tool_sequence": 0,
            "missing_scenarios_from_37_case_plan": [item for item in plan_ids if item not in {"C01", "C03", "C07", "C16", "C37"}],
            "not_a_37_case_run": True,
        },
        "paired_five_case_sample": {
            "scenario_ids": PAIRED_IDS,
            "assembly_note": "Gemini values come from its 37-case run. Groq C01/C03/C07/C16 come from the pilot; Groq C37 is from the separately preserved retry. This is a matched sample assembled from independent runs, not one run.",
            "pricing_reference_rates": prices,
            "case_metrics": paired,
            "totals": totals,
            "manual_quality_scores_0_to_2": {
                "Gemini": {"C01": 2, "C03": 2, "C07": 2, "C16": 2, "C37": 2},
                "Groq": {"C01": 2, "C03": 2, "C07": 0, "C16": 0, "C37": 0},
            },
        },
        "limitations": [
            "The Gemini full run and focused retest remain separate; historical strict confirmation and no-premature totals are invalidated where required evidence was not recorded.",
            "Groq was attempted on five unique IDs only; C37's original 429 and separate successful but functionally failed retry are both retained.",
            "The five-case paired sample is assembled from separate reports and must not be described as a single full run.",
            "Manual quality scores remain single-reviewer judgments; rates in this file are the rates previously used in the draft comparison.",
        ],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    print("Groq pilot: 4 provider responses, 1 rate limit; action cases passed 0/3 expected tool checks.")
    print("Groq C37 retry: separate report, HTTP 200, expected cancellation tool missing, exact-boundary fee wrong.")


if __name__ == "__main__":
    main()
