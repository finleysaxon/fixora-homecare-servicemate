"""Experimental lexical ranking alternative to the current all-memory read."""

from __future__ import annotations

import re
from typing import Any


WORD = re.compile(r"[a-z0-9]+", re.IGNORECASE)
STOP_WORDS = {
    "a", "about", "and", "do", "for", "how", "i", "is", "me", "my",
    "of", "please", "the", "to", "what", "when", "where", "which",
}


def rank_memory_rows(
    memory_rows: list[dict[str, Any]],
    query: str,
    *,
    limit: int = 1,
) -> list[dict[str, Any]]:
    """Return active rows ranked by query/key/value token overlap."""

    if limit <= 0:
        return []
    query_terms = {
        term for term in WORD.findall(query.casefold())
        if term not in STOP_WORDS
    }
    scored = []
    for row in memory_rows:
        key_terms = set(WORD.findall(str(row.get("memory_key", "")).casefold()))
        value_terms = set(WORD.findall(str(row.get("memory_value", "")).casefold()))
        score = len(query_terms & key_terms) + 0.25 * len(query_terms & value_terms)
        if score > 0:
            scored.append((score, row))
    scored.sort(
        key=lambda item: (
            -item[0],
            str(item[1].get("memory_key", "")),
        )
    )
    return [row for _, row in scored[:limit]]
