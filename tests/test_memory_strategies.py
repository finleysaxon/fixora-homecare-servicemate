from app.context_budget import (
    allocate_context_budget,
    history_under_budget,
    recent_message_window,
    serialize_text_upper_bound,
    summary_plus_recent_window,
)
from app.memory_retrieval import rank_memory_rows


def test_summary_strategy_preserves_explicit_fact_lost_by_recency_window():
    messages = [
        {"role": "user", "content": "My preferred contact method is SMS."},
        *[
            {"role": "user", "content": f"Synthetic turn {index}."}
            for index in range(8)
        ],
        {"role": "user", "content": "How should you contact me?"},
    ]

    baseline = recent_message_window(messages, 6)
    summary, recent = summary_plus_recent_window(messages, recent_limit=5)

    assert not any("preferred contact method is SMS" in row["content"] for row in baseline)
    assert "preferred_contact=SMS" in summary
    assert any("How should you contact me" in row["content"] for row in recent)


def test_context_allocation_and_history_selection_stay_within_budget():
    allocations = allocate_context_budget(
        total_budget_bytes=1100,
        system_bytes=250,
        tool_bytes=300,
        current_user_bytes=100,
        memory_bytes=50,
        output_reserve_bytes=200,
    )
    history = [
        {"role": "user", "content": f"message {index} " + ("x" * 100)}
        for index in range(5)
    ]
    selected = history_under_budget(history, allocations["history"])

    assert allocations["history"] == 200
    assert allocations["allocated_bytes"] == 1100
    assert serialize_text_upper_bound(selected) <= allocations["history"]
    assert selected == history[-1:]


def test_keyword_memory_alternative_ranks_matching_key_and_returns_none_on_miss():
    memories = [
        {"memory_key": "preferred_contact", "memory_value": "SMS"},
        {"memory_key": "preferred_time", "memory_value": "Morning"},
        {"memory_key": "appliance_brand", "memory_value": "LG"},
    ]

    assert rank_memory_rows(memories, "Which contact method?", limit=1)[0][
        "memory_key"
    ] == "preferred_contact"
    assert rank_memory_rows(memories, "What color do I like?", limit=1) == []
