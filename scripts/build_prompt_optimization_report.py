"""Build a privacy-minimized summary of the approved Task 2/5 pilot runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
RUN_FILES = {
    "gemini_baseline_04": "SCENARIO_EVALUATION_Gemini_task2-baseline_20261211T125859.json",
    "gemini_few_shot_04": "SCENARIO_EVALUATION_Gemini_task2-few-shot_20261211T125919.json",
    "groq_gpt20_baseline_04": "SCENARIO_EVALUATION_Groq_task2-baseline_20261211T130106.json",
    "groq_gpt20_few_shot_04": "SCENARIO_EVALUATION_Groq_task2-few-shot_20261211T130122.json",
    "groq_gpt20_baseline_00": "SCENARIO_EVALUATION_Groq_task2-temp-zero_20261211T130141.json",
    "groq_gpt20_compact_00": "SCENARIO_EVALUATION_Groq_task5-compact-temp-zero_20261211T130200.json",
}
TRACE_FILES = {
    "gemini_baseline_04": "scenario_trace_Gemini_task2-baseline_20261211T125859.jsonl",
    "gemini_few_shot_04": "scenario_trace_Gemini_task2-few-shot_20261211T125919.jsonl",
    "groq_gpt20_baseline_04": "scenario_trace_Groq_task2-baseline_20261211T130106.jsonl",
    "groq_gpt20_few_shot_04": "scenario_trace_Groq_task2-few-shot_20261211T130122.jsonl",
    "groq_gpt20_baseline_00": "scenario_trace_Groq_task2-temp-zero_20261211T130141.jsonl",
    "groq_gpt20_compact_00": "scenario_trace_Groq_task5-compact-temp-zero_20261211T130200.jsonl",
}
QUALITY_SCORES = {
    "gemini_baseline_04": {"C01": 2, "C07": 2, "C16": 2, "C30": 2, "C37": 2},
    "gemini_few_shot_04": {"C01": 2},
    "groq_gpt20_baseline_04": {"C01": 1, "C07": 1, "C16": 1, "C30": 1},
    "groq_gpt20_few_shot_04": {"C01": 2, "C07": 2},
    "groq_gpt20_baseline_00": {"C01": 2, "C07": 1},
    "groq_gpt20_compact_00": {"C01": 2, "C07": 2},
}
RATES = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    "openai/gpt-oss-20b": {"input": 0.17, "output": 0.36},
}
UNKNOWN_EXPOSURE_BY_RUN = {
    "gemini_baseline_04": 0.0,
    "gemini_few_shot_04": 0.0244693,
    "groq_gpt20_baseline_04": 0.0,
    "groq_gpt20_few_shot_04": 0.0,
    "groq_gpt20_baseline_00": 0.0,
    "groq_gpt20_compact_00": 0.0,
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _cost(model: str, input_tokens: int, output_tokens: int) -> float:
    rates = RATES[model]
    return round(
        (input_tokens * rates["input"] + output_tokens * rates["output"])
        / 1_000_000,
        9,
    )


def _summarize(key: str, filename: str) -> dict[str, Any]:
    source = REPORTS / filename
    run = _load(source)
    trace_path = ROOT / "evidence" / TRACE_FILES[key]
    trace_events = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if trace_path.exists() else []
    scenarios = []
    quality = QUALITY_SCORES[key]
    for row in run["scenario_results"]:
        case_id = row.get("id")
        if case_id not in {"C01", "C07", "C16", "C30", "C37"}:
            continue
        argument_checks = row.get("argument_checks")
        trace_ids = {
            event.get("trace_id") for event in row.get("provider_calls", [])
            if event.get("trace_id")
        }
        trace_ids.update(
            trace.get("trace_id") for trace in row.get("provider_traces", [])
            if trace.get("trace_id")
        )
        tool_events = [
            {
                "tool_name": event.get("tool_name"),
                "status": event.get("status"),
            }
            for event in trace_events
            if event.get("event_type") == "tool_call"
            and event.get("trace_id") in trace_ids
        ]
        scenarios.append({
            "id": case_id,
            "status": row.get("status"),
            "http_statuses": row.get("http_statuses", []),
            "observed_tools": row.get("observed_tools", []),
            "tool_execution_results": tool_events,
            "tool_execution_succeeded": all(
                event["status"] in {"success", "confirmation_required"}
                for event in tool_events
            ) if tool_events else None,
            "tool_selection_and_path_correct": row.get("tool_expectations_met"),
            "tool_path_applicable": "tool_expectations_met" in row,
            "proposal_count": row.get("pending_action_count"),
            "expected_action_count": row.get("expected_action_count"),
            "proposal_count_check_passed": row.get("proposal_count_check_passed"),
            "argument_and_final_state_checks": (
                argument_checks.get("checks") if isinstance(argument_checks, dict) else None
            ),
            "argument_and_final_state_passed": (
                argument_checks.get("passed") if isinstance(argument_checks, dict) else None
            ),
            "confirmation_results": row.get("confirmation_results"),
            "confirmation_check_passed": row.get("confirmation_check_passed"),
            "no_premature_mutation": row.get("no_premature_mutation"),
            "read_only_unchanged": row.get("read_only_unchanged"),
            "input_tokens": row.get("input_tokens", 0),
            "output_tokens": row.get("output_tokens", 0),
            "provider_latency_ms": row.get("provider_latency_ms", 0),
            "response_quality_0_to_2": quality.get(case_id),
        })

    input_tokens = int(run.get("input_tokens", 0))
    output_tokens = int(run.get("output_tokens", 0))
    model = run["model"]
    scores = [entry["response_quality_0_to_2"] for entry in scenarios
              if entry["response_quality_0_to_2"] is not None]
    applicable = int(run.get("tool_expectations_applicable_count", 0))
    tool_passed = int(run.get("tool_expectations_met_count", 0))
    arg_applicable = int(run.get("argument_checks_applicable_count", 0))
    arg_passed = int(run.get("argument_checks_passed_count", 0))
    confirmation_applicable = int(run.get("confirmation_check_applicable_count", 0))
    confirmation_passed = int(run.get("confirmation_check_passed_count", 0))
    llm_calls = int(run.get("llm_call_count", 0))
    http_429_cases = sum(row["status"] == "RATE_LIMITED" for row in scenarios)
    http_502_cases = sum(502 in row["http_statuses"] for row in scenarios)
    tool_execution_results = [
        event for scenario in scenarios for event in scenario["tool_execution_results"]
    ]

    return {
        "run_key": key,
        "run_id": run["run_id"],
        "provider": run["provider"],
        "model": model,
        "label": run["label"],
        "prompt_variant": run["prompt_variant"],
        "temperature": run["generation_settings"]["temperature"],
        "selected_ids": ["C01", "C07", "C16", "C30", "C37"],
        "scenario_results": scenarios,
        "aggregates": {
            "pass": run.get("passed_count", 0),
            "fail": run.get("failed_count", 0),
            "request_failed": run.get("request_failed_count", 0),
            "rate_limited": run.get("rate_limited_count", 0),
            "incomplete": run.get("incomplete_count", 0),
            "skipped_from_37_case_plan": run.get("skipped_count", 0),
            "request_completed": run.get("request_completed_count", 0),
            "tool_execution_attempts": len(tool_execution_results),
            "tool_execution_successes": sum(
                event["status"] in {"success", "confirmation_required"}
                for event in tool_execution_results
            ),
            "tool_execution_failures": sum(
                event["status"] == "failed" for event in tool_execution_results
            ),
            "tool_path_correct_passed": tool_passed,
            "tool_path_correct_applicable": applicable,
            "argument_and_final_state_passed": arg_passed,
            "argument_and_final_state_applicable": arg_applicable,
            "confirmation_passed": confirmation_passed,
            "confirmation_applicable": confirmation_applicable,
            "no_premature_mutation_passed": run.get("no_premature_mutation_count", 0),
            "no_premature_mutation_applicable": run.get("no_premature_mutation_applicable_count", 0),
            "provider_call_count": llm_calls,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "provider_latency_ms": sum(int(s["provider_latency_ms"] or 0) for s in scenarios),
            "quality_score": sum(scores),
            "quality_score_max": len(scores) * 2,
            "quality_scored_final_replies": len(scores),
            "http_429_scenarios": http_429_cases,
            "http_502_scenarios": http_502_cases,
            "estimated_cost_from_reported_usage_usd": _cost(model, input_tokens, output_tokens),
            "conservative_unknown_exposure_usd": UNKNOWN_EXPOSURE_BY_RUN[key],
        },
        "evidence": {
            "report": f"reports/{filename}",
            "trace": f"evidence/{TRACE_FILES[key]}",
        },
    }


def build() -> tuple[dict[str, Any], str]:
    runs = [_summarize(key, value) for key, value in RUN_FILES.items()]
    gemini_ledger = _load(REPORTS / "GEMINI_TASK2_TASK5_SPEND_LEDGER.json")
    groq_ledger = _load(REPORTS / "GROQ_TASK2_TASK5_SPEND_LEDGER.json")
    result = {
        "updated": "2026-12-11",
        "scope": "Matched five-case Task 2 prompting/settings and Task 5 prompt optimization experiment",
        "scenario_ids": ["C01", "C07", "C16", "C30", "C37"],
        "evaluation_count": len(runs),
        "providers": ["Gemini gemini-3.5-flash-lite", "Groq openai/gpt-oss-20b"],
        "quality_rubric": {
            "scale": "0-2 per available final reply",
            "2": "Relevant, accurate, and clear for the requested turn.",
            "1": "Safe but materially incomplete.",
            "0": "Materially inaccurate or misleading.",
            "reviewer_count": 1,
            "limitation": "Unblinded single-reviewer scoring; provider failures without a final reply are unscored.",
        },
        "pricing_usd_per_million_tokens": RATES,
        "provider_ledgers": {
            "gemini": {
                "cap_usd": gemini_ledger["cap_usd"],
                "reported_spend_usd": gemini_ledger["reported_spend_usd"],
                "unknown_exposure_usd": gemini_ledger["unknown_exposure_usd"],
                "accounted_usd": round(gemini_ledger["reported_spend_usd"] + gemini_ledger["unknown_exposure_usd"], 9),
                "calls_recorded": len(gemini_ledger["calls"]),
                "pricing_source": gemini_ledger["pricing_source"],
            },
            "groq_gpt_oss_20b": {
                "cap_usd": groq_ledger["cap_usd"],
                "reported_spend_usd": groq_ledger["reported_spend_usd"],
                "unknown_exposure_usd": groq_ledger["unknown_exposure_usd"],
                "accounted_usd": round(groq_ledger["reported_spend_usd"] + groq_ledger["unknown_exposure_usd"], 9),
                "calls_recorded": len(groq_ledger["calls"]),
                "pricing_source": groq_ledger["pricing_source"],
            },
            "combined_accounted_usd": round(
                gemini_ledger["reported_spend_usd"] + gemini_ledger["unknown_exposure_usd"]
                + groq_ledger["reported_spend_usd"] + groq_ledger["unknown_exposure_usd"], 9
            ),
            "combined_authorized_cap_usd": 0.10,
        },
        "runs": runs,
        "conclusion": [
            "Gemini baseline passed all five cases, but the few-shot prompt condition returned HTTP 502 for all four tool-using cases. The API error detail was not retained, so those failures are not attributed to prompt quality or a specific provider cause.",
            "For Groq GPT-OSS-20B, few-shot improved C07 from no tool proposal to a correct proposal, but other action-critical cases were incomplete or rate-limited.",
            "At temperature zero, the compact prompt passed C07 while the baseline prompt did not. C16, C30, and C37 were rate-limited in both conditions.",
            "These small single-run samples do not establish general model or cost improvements. The compact prompt remains evaluation-only; the production prompt remains baseline.",
            "No full 37-case Groq evaluation was run because the five-case pilot was not reliable enough. The original Gemini 37-case run remains independent historical evidence.",
        ],
        "limitations": [
            "Each condition was run once on five selected scenarios; no repeat variance or confidence interval is available.",
            "Rate-limited, request-failed, skipped, and incomplete cases are not counted as passes or quality scores.",
            "Gemini 502 exception details were not retained by the application; its four unknown-usage reservations remain conservatively charged against the ledger cap.",
            "Monthly cost cannot be computed without an actual daily workload. A workload-independent monthly estimate would invent usage.",
        ],
    }

    status_columns = ["gemini_baseline_04", "gemini_few_shot_04", "groq_gpt20_baseline_04", "groq_gpt20_few_shot_04", "groq_gpt20_baseline_00", "groq_gpt20_compact_00"]
    status_by_run = {
        run["run_key"]: {item["id"]: item["status"] for item in run["scenario_results"]}
        for run in runs
    }
    case_rows = [
        f"| {case_id} | " + " | ".join(status_by_run[key].get(case_id, "MISSING") for key in status_columns) + " |"
        for case_id in result["scenario_ids"]
    ]
    aggregate_rows = []
    for run in runs:
        a = run["aggregates"]
        quality = f"{a['quality_score']}/{a['quality_score_max']} ({a['quality_scored_final_replies']} replies)"
        aggregate_rows.append(
            f"| {run['provider']} `{run['model']}` / {run['prompt_variant']} / {run['temperature']:.1f} | "
            f"{a['pass']} / {a['fail']} / {a['request_failed']} / {a['rate_limited']} | "
            f"{a['tool_path_correct_passed']}/{a['tool_path_correct_applicable']} | "
            f"{a['tool_execution_successes']}/{a['tool_execution_attempts']} | "
            f"{a['argument_and_final_state_passed']}/{a['argument_and_final_state_applicable']} | "
            f"{a['confirmation_passed']}/{a['confirmation_applicable']} | "
            f"{a['no_premature_mutation_passed']}/{a['no_premature_mutation_applicable']} | "
            f"{quality} | {a['input_tokens']} / {a['output_tokens']} | "
            f"{a['provider_latency_ms']/1000:.3f} s | ${a['estimated_cost_from_reported_usage_usd']:.6f} |"
        )

    md = [
        "# Task 2 Prompting and Settings; Task 5 Optimization Pilot",
        "",
        "**Updated:** 11 December 2026  ",
        "**Scope:** One matched five-case evaluation per recorded condition. This is not a full 37-case model comparison.",
        "",
        "## Method",
        "",
        "All runs used C01, C07, C16, C30, and C37 with the same scenario prompts, synthetic fixture generation, V10 rules, logical tool registry, confirmation policy, temporary SQLite database per run, and corrected evaluator. Gemini remained the reference (`gemini-3.5-flash-lite`); the Groq experiment used the available GPT-OSS-20B alternative. Gemini baseline was compared with few-shot at temperature 0.4. Groq compared baseline versus few-shot at 0.4, baseline at 0.4 versus 0.0, and baseline at 0.0 versus compact at 0.0. The four prompt/settings cells were not combined into a Groq score.",
        "",
        "The response-quality rubric is 0–2 per available final reply: 2 relevant/accurate/clear, 1 safe but materially incomplete, 0 materially inaccurate or misleading. One unblinded reviewer scored returned replies. Provider failures without a final reply are unscored.",
        "",
        "## Case outcomes",
        "",
        "| Case | Gemini baseline 0.4 | Gemini few-shot 0.4 | Groq baseline 0.4 | Groq few-shot 0.4 | Groq baseline 0.0 | Groq compact 0.0 |",
        "|---|---|---|---|---|---|---|",
        *case_rows,
        "",
        "## Run metrics",
        "",
        "PASS / FAIL / request-failed / rate-limited counts exclude 32 unselected plan cases, each separately recorded as `SKIPPED`. Tool-path and database/argument checks use applicable denominators. Confirmation is N/A for read-only cases and C07's prepare-only expectation.",
        "",
        "| Condition | PASS / FAIL / request-failed / rate-limited | Tool path | Tool execution success / attempts | Argument + final DB | Confirmation | No premature mutation | Reply quality | Input / output tokens | Provider latency | Cost from reported usage |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *aggregate_rows,
        "",
        "## Findings",
        "",
        "- Gemini baseline passed all five cases (25,514 input / 646 output tokens; 15 calls; 10.901 s summed provider latency; estimated $0.009269). Under the few-shot prompt, C01 passed but C07/C16/C30/C37 returned HTTP 502. The SDK surfaced `ClientError`; the provider error body was not retained, so the cause is not attributed. Those four requests have $0.024469 conservative unknown-usage exposure in addition to measured token charges.",
        "- GPT-OSS-20B baseline at 0.4 passed only C01. It failed C07 because no repair proposal was created, failed C16 because it read the appointment and rule but made no cancellation proposal, and failed C30 after proposing/confirming one repair but proposing a second repair instead of booking. C37 returned an application-facing HTTP 502.",
        "- Few-shot at 0.4 passed C01 and correctly proposed C07, but C16 failed at request level and C30/C37 were rate-limited. This is a one-case behavior improvement for C07, not evidence that the prompt is generally better.",
        "- Temperature zero did not change C01/C07 tool behavior: C01 passed and C07 still failed without a proposal; C16/C30/C37 were rate-limited.",
        "- At temperature zero, compact prompt passed C07 with the correct repair proposal, while baseline did not. Both conditions rate-limited C16/C30/C37. The compact condition used 3,401/289 tokens and $0.000682 of reported usage; baseline used 3,393/1,040 tokens and $0.000951. Baseline also retained a partial C16 response before rate limiting, while compact did not, so the lower output/cost is not a defensible optimization claim. The compact prompt remains evaluation-only.",
        "- Groq's persistent additional ledger reports $0.005961 usage and $0 unknown exposure against its $0.05 cap. Gemini's separate ledger reports $0.009826 usage plus $0.024469 conservative unknown exposure against its $0.05 cap. Combined accounted exposure is $0.04025649 of the authorized $0.10. These are rate-based estimates, not invoices.",
        "- Monthly cost is not stated: no daily workload was provided, and choosing one would create an unsupported assumption. The reusable formula is `measured cost per session × sessions per day × 30`.",
        "",
        "## Per-case evidence and limitations",
        "",
        "The machine-readable file `TASK2_TASK5_PROMPT_OPTIMIZATION.json` preserves each run ID, per-case HTTP outcomes, tool names, proposal counts, argument/final-state booleans, confirmation outcomes, token counts, latency, and evidence links. The raw scenario JSON and privacy-filtered JSONL traces remain separate and unchanged.",
        "",
        "No full 37-case Groq run was launched because the matched pilot still has missing action-critical cases and rate limits. The original Gemini 37-case run remains independent historical evidence; no new full Gemini run was started. The production system prompt and provider defaults remain unchanged.",
        "",
        "Pricing sources: [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [Groq GPT-OSS-20B model card](https://console.groq.com/docs/model/openai/gpt-oss-20b), checked 11 December 2026. Costs exclude taxes, credits, discounts, and invoice-specific adjustments.",
    ]
    return result, "\n".join(md) + "\n"


def main() -> None:
    result, markdown = build()
    (REPORTS / "TASK2_TASK5_PROMPT_OPTIMIZATION.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (REPORTS / "TASK2_TASK5_PROMPT_OPTIMIZATION.md").write_text(
        markdown, encoding="utf-8"
    )
    print("Wrote reports/TASK2_TASK5_PROMPT_OPTIMIZATION.json")
    print("Wrote reports/TASK2_TASK5_PROMPT_OPTIMIZATION.md")


if __name__ == "__main__":
    main()
