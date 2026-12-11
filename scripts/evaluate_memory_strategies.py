"""Offline comparison of short-term context and long-term memory retrieval."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.context_budget import (
    allocate_context_budget,
    history_under_budget,
    recent_message_window,
    serialize_text_upper_bound,
    summary_plus_recent_window,
)
from app.memory_retrieval import rank_memory_rows


def _messages() -> list[dict[str, str]]:
    rows = [{
        "role": "user",
        "content": "My preferred contact method is SMS. Please remember it.",
    }]
    for index in range(1, 11):
        role = "assistant" if index % 2 else "user"
        rows.append({
            "role": role,
            "content": (
                f"Synthetic conversation turn {index}: "
                "we discussed a general home-service question and acknowledged it."
            ),
        })
    rows.append({
        "role": "user",
        "content": "Which contact method did I ask you to use?",
    })
    return rows


def _short_term_results() -> dict:
    messages = _messages()
    baseline = recent_message_window(messages, 6)
    summary, recent = summary_plus_recent_window(messages, recent_limit=5)

    system_bytes = len((BACKEND_ROOT / "prompts" / "system_prompt_baseline.txt").read_bytes())
    from app.agent import get_groq_tool_schemas

    tool_bytes = serialize_text_upper_bound(get_groq_tool_schemas())
    current_user_bytes = serialize_text_upper_bound(messages[-1])
    memory_bytes = 256
    output_reserve_bytes = 4096
    allocations = allocate_context_budget(
        total_budget_bytes=13_000,
        system_bytes=system_bytes,
        tool_bytes=tool_bytes,
        current_user_bytes=current_user_bytes,
        memory_bytes=memory_bytes,
        output_reserve_bytes=output_reserve_bytes,
    )
    summary_bytes = len(summary.encode("utf-8"))
    budgeted_recent = history_under_budget(
        recent,
        max(0, allocations["history"] - summary_bytes),
    )
    baseline_bytes = serialize_text_upper_bound(baseline)
    budgeted_bytes = summary_bytes + serialize_text_upper_bound(budgeted_recent)
    old_fact = "preferred contact method is SMS"
    recent_fact = "Which contact method did I ask you to use?"

    return {
        "method": "UTF-8 byte upper-bound budget; no provider tokenizer was used",
        "message_count": len(messages),
        "budget_allocations": allocations,
        "strategies": [
            {
                "name": "current six-message recency window",
                "message_count": len(baseline),
                "serialized_bytes_upper_bound": baseline_bytes,
                "old_explicit_fact_retained": any(old_fact in row["content"] for row in baseline),
                "latest_question_retained": any(recent_fact in row["content"] for row in baseline),
            },
            {
                "name": "explicit-fact summary plus recent messages under allocated history budget",
                "summary": summary,
                "message_count": len(budgeted_recent),
                "serialized_bytes_upper_bound": budgeted_bytes,
                "allocated_history_budget_bytes": allocations["history"],
                "old_explicit_fact_retained": "preferred_contact=SMS" in summary,
                "latest_question_retained": any(recent_fact in row["content"] for row in budgeted_recent),
                "fits_budget": budgeted_bytes <= allocations["history"],
            },
        ],
        "provider_token_counts": None,
        "limitations": [
            "The compact fact extractor recognizes only one explicit test pattern and is not production NLP.",
            "UTF-8 bytes bound text size but are not model-token counts; provider usage comparison remains open.",
            "No application history window was changed by this experiment.",
        ],
    }


def _long_term_results() -> dict:
    memories = [
        {"memory_key": "preferred_contact", "memory_value": "SMS", "memory_type": "preference"},
        {"memory_key": "preferred_time", "memory_value": "Morning", "memory_type": "preference"},
        {"memory_key": "appliance_brand", "memory_value": "LG", "memory_type": "fact"},
        {"memory_key": "service_address", "memory_value": "Sample Service Location", "memory_type": "fact"},
    ]
    queries = [
        {"query": "Which contact method did I choose?", "expected_key": "preferred_contact"},
        {"query": "When do I prefer appointments?", "expected_key": "preferred_time"},
        {"query": "What is my appliance brand?", "expected_key": "appliance_brand"},
        {"query": "What is my service address?", "expected_key": "service_address"},
        {"query": "What is my favorite color?", "expected_key": None},
    ]
    rows = []
    all_memory_hits = 0
    ranked_hits = 0
    all_memory_exposures = 0
    ranked_exposures = 0
    for item in queries:
        expected = item["expected_key"]
        ranked = rank_memory_rows(memories, item["query"], limit=1)
        if expected is None:
            all_match = len(memories) == 0
        else:
            all_match = any(
                row["memory_key"] == expected for row in memories
            )
        ranked_match = (
            bool(ranked) and ranked[0]["memory_key"] == expected
            if expected is not None else not ranked
        )
        all_memory_hits += int(all_match)
        ranked_hits += int(ranked_match)
        all_memory_exposures += len(memories)
        ranked_exposures += len(ranked)
        rows.append({
            "query": item["query"],
            "expected_memory_key": expected,
            "all_active_memories_strategy_hit": all_match,
            "keyword_ranked_top1_key": ranked[0]["memory_key"] if ranked else None,
            "keyword_ranked_top1_hit": ranked_match,
            "all_active_memories_returned": len(memories),
            "keyword_ranked_rows_returned": len(ranked),
        })
    return {
        "method": "same synthetic active-memory rows; one lexical ranking pass, no model call",
        "query_count": len(queries),
        "all_active_memories_strategy": {
            "hit_count": all_memory_hits,
            "accuracy": all_memory_hits / len(queries),
            "rows_returned_total": all_memory_exposures,
        },
        "keyword_ranked_top1_alternative": {
            "hit_count": ranked_hits,
            "accuracy": ranked_hits / len(queries),
            "rows_returned_total": ranked_exposures,
        },
        "cases": rows,
        "limitations": [
            "Five synthetic queries are too small to establish general retrieval quality.",
            "Lexical overlap is an experimental alternative, not a semantic embedding search.",
            "Row counts describe context supplied, not token usage or user-visible answer quality.",
        ],
    }


def main() -> None:
    result = {
        "evaluation": "short-term context and long-term customer memory strategies",
        "executed_without_provider_calls": True,
        "short_term_context": _short_term_results(),
        "long_term_retrieval": _long_term_results(),
        "existing_three_fresh_process_memory_run": {
            "source": "reports/MEMORY_EVALUATION.json",
            "distinct_processes": 3,
            "scenario_clock_dates": ["2026-12-01", "2026-12-03", "2026-12-05"],
            "real_elapsed_days": 0,
            "update_and_forget_summary": "Confirmed SMS save, SMS-to-Phone replacement without duplicate key, and confirmed forget with no value in DB or later context.",
        },
    }
    json_path = PROJECT_ROOT / "reports" / "MEMORY_STRATEGY_COMPARISON.json"
    json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path = PROJECT_ROOT / "reports" / "MEMORY_STRATEGY_COMPARISON.md"
    short = result["short_term_context"]["strategies"]
    long = result["long_term_retrieval"]
    md_path.write_text(
        "# Memory Strategy Comparison\n\n"
        "This offline evaluation uses synthetic fixtures and makes no provider requests. UTF-8 bytes are reported as a text-size upper bound, not as model tokens.\n\n"
        "## Short-term context\n\n"
        "| Strategy | Messages | Serialized bytes upper bound | Old fact retained | Latest question retained |\n"
        "|---|---:|---:|---|---|\n"
        + "\n".join(
            f"| {row['name']} | {row['message_count']} | {row['serialized_bytes_upper_bound']} | {row['old_explicit_fact_retained']} | {row['latest_question_retained']} |"
            for row in short
        )
        + "\n\nThe budgeted alternative reserves space for system text, tool schemas, current user text, memory, and output before allocating history. It keeps a narrow explicit-fact summary and then the newest complete messages. Provider-reported token comparisons remain pending; current application behavior was not changed.\n\n"
        "## Long-term retrieval\n\n"
        "| Strategy | Queries correct | Accuracy | Rows returned |\n"
        "|---|---:|---:|---:|\n"
        f"| Current all-active-memory context | {long['all_active_memories_strategy']['hit_count']}/{long['query_count']} | {long['all_active_memories_strategy']['accuracy']:.0%} | {long['all_active_memories_strategy']['rows_returned_total']} |\n"
        f"| Keyword-ranked top 1 | {long['keyword_ranked_top1_alternative']['hit_count']}/{long['query_count']} | {long['keyword_ranked_top1_alternative']['accuracy']:.0%} | {long['keyword_ranked_top1_alternative']['rows_returned_total']} |\n\n"
        "The alternative returned fewer unrelated memory rows on this small synthetic query set. It is not a semantic retriever and needs a broader privacy and quality evaluation before production use. The existing fresh-process update/forget evidence remains in [MEMORY_EVALUATION.json](MEMORY_EVALUATION.json).\n",
        encoding="utf-8",
    )
    print(f"JSON: {json_path.relative_to(PROJECT_ROOT)}")
    print(f"Markdown: {md_path.relative_to(PROJECT_ROOT)}")
    print(json.dumps({
        "short_term": short,
        "long_term": long,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
