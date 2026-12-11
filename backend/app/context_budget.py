"""Offline helpers for comparing short-term history and context policies."""

from __future__ import annotations

import json
import re
from typing import Any


_PREFERRED_CONTACT = re.compile(
    r"\bmy preferred contact(?: method)? is\s+([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)


def recent_message_window(messages: list[dict[str, str]], limit: int = 6):
    if limit < 0:
        raise ValueError("Message limit cannot be negative.")
    return list(messages[-limit:]) if limit else []


def summarize_explicit_facts(messages: list[dict[str, str]]) -> str:
    """Extract only a narrow, explicit test fact; this is not general NLP."""

    facts: dict[str, str] = {}
    for message in messages:
        if message.get("role") != "user":
            continue
        match = _PREFERRED_CONTACT.search(message.get("content", ""))
        if match:
            facts["preferred_contact"] = match.group(1)
    if not facts:
        return ""
    return "Known explicit customer facts: " + "; ".join(
        f"{key}={value}" for key, value in sorted(facts.items())
    )


def summary_plus_recent_window(
    messages: list[dict[str, str]],
    *,
    recent_limit: int = 5,
) -> tuple[str, list[dict[str, str]]]:
    return summarize_explicit_facts(messages), recent_message_window(
        messages, recent_limit
    )


def serialize_text_upper_bound(value: Any) -> int:
    """Count UTF-8 bytes as a conservative, non-model-specific text bound."""

    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def allocate_context_budget(
    *,
    total_budget_bytes: int,
    system_bytes: int,
    tool_bytes: int,
    current_user_bytes: int,
    memory_bytes: int,
    output_reserve_bytes: int,
) -> dict[str, int]:
    allocations = {
        "system": max(0, system_bytes),
        "tools": max(0, tool_bytes),
        "current_user": max(0, current_user_bytes),
        "memory": max(0, memory_bytes),
        "output_reserve": max(0, output_reserve_bytes),
    }
    history = max(0, total_budget_bytes - sum(allocations.values()))
    return {
        "total_budget_bytes": total_budget_bytes,
        **allocations,
        "history": history,
        "allocated_bytes": sum(allocations.values()) + history,
    }


def history_under_budget(
    messages: list[dict[str, str]], budget_bytes: int
) -> list[dict[str, str]]:
    """Keep the newest complete messages that fit, preserving their order."""

    if budget_bytes < 0:
        raise ValueError("History budget cannot be negative.")
    selected: list[dict[str, str]] = []
    used = 0
    for message in reversed(messages):
        size = serialize_text_upper_bound(message)
        if used + size > budget_bytes:
            break
        selected.append(message)
        used += size
    return list(reversed(selected))
