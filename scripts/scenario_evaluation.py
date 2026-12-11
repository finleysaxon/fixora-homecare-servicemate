"""Pure validation helpers for scenario results; no provider or database I/O."""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

EVALUATION_STATUSES = (
    "PASS",
    "FAIL",
    "RATE_LIMITED",
    "REQUEST_FAILED",
    "TOOL_FAILED",
    "SKIPPED",
    "INCOMPLETE",
)

CONFIRMATION_ACTION_COUNTS = {
    "prepare_then_confirm": 1,
    "prepare_then_reject": 1,
    "prepare_then_confirm_each": 2,
    "prepare_then_confirm_twice": 1,
}


def expected_action_count(case: dict[str, Any]) -> int:
    """Return the plan's explicit write-proposal count, with legacy fallback."""

    count = case.get("expected_action_count")
    if count is None:
        mode = case.get("confirmation", "none")
        count = CONFIRMATION_ACTION_COUNTS.get(
            mode, 1 if mode == "prepare_only" else 0
        )
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("expected_action_count must be a non-negative integer")
    return count


def proposal_count_check(expected_count: int, actual_count: int) -> bool:
    return expected_count >= 0 and actual_count == expected_count


def confirmation_check(
    mode: str,
    pending_action_count: int,
    results: Iterable[dict[str, Any]] | None,
    expected_count: int | None = None,
) -> bool | None:
    """Require every expected proposal and verifiable execution or rejection."""

    if mode not in CONFIRMATION_ACTION_COUNTS:
        return None
    expected = expected_count
    if expected is None:
        expected = CONFIRMATION_ACTION_COUNTS[mode]
    if expected <= 0 or pending_action_count != expected:
        return False

    result_rows = list(results or [])
    if mode == "prepare_then_confirm_twice":
        if len(result_rows) != expected + 1:
            return False
        confirmed = result_rows[:expected]
        duplicate = result_rows[-1]
        return (
            all(
                row.get("success") is True
                and row.get("status") == "confirmed"
                and row.get("action_applied") is True
                for row in confirmed
            )
            and duplicate.get("http_status") == 409
            and duplicate.get("duplicate_rejected") is True
        )

    if len(result_rows) != expected:
        return False
    if mode == "prepare_then_reject":
        return all(
            row.get("success") is True
            and row.get("status") == "cancelled"
            and row.get("business_state_unchanged") is True
            for row in result_rows
        )
    return all(
        row.get("success") is True
        and row.get("status") == "confirmed"
        and row.get("action_applied") is True
        for row in result_rows
    )


def no_premature_mutation_check(
    expected_count: int,
    actual_count: int,
    preconfirmation_snapshots: Iterable[bool],
) -> bool | None:
    """Apply only when proposals are expected, and require one check per action."""

    if expected_count == 0:
        return None
    checks = list(preconfirmation_snapshots)
    return (
        actual_count == expected_count
        and len(checks) == expected_count
        and all(check is True for check in checks)
    )


def read_only_unchanged_check(
    *,
    is_read_only_scenario: bool,
    expected_action_count: int,
    before: Any,
    after: Any,
) -> bool | None:
    if not is_read_only_scenario:
        return None
    return expected_action_count == 0 and before == after


def no_unexpected_mutation_check(
    expected_action_count: int,
    before: Any,
    after: Any,
) -> bool:
    """When no write is expected, require business state to remain identical."""

    return expected_action_count > 0 or before == after


def tool_sequence_check(expected: list[str], observed: list[str]) -> bool:
    """Require expected tools in order while allowing extra tools to be checked."""

    observed_iter = iter(observed)
    return all(any(tool == item for item in observed_iter) for tool in expected)


def tool_events_check(
    expected: list[str],
    events: list[dict[str, Any]],
    *,
    expected_failed_tools: Iterable[str] = (),
    write_tools: Iterable[str] = (),
    read_tools: Iterable[str] = (),
) -> bool:
    """Validate ordered tool calls, actual outcomes, and unexpected writes."""

    observed = [str(event.get("tool_name", "")) for event in events]
    if not tool_sequence_check(expected, observed):
        return False

    expected_failures = set(expected_failed_tools)
    mutating_tools = set(write_tools)
    read_only_tools = set(read_tools)
    expected_tools = set(expected)
    for event in events:
        name = str(event.get("tool_name", ""))
        status = event.get("status")
        if not name:
            return False
        if name in expected_failures:
            if status != "failed":
                return False
        elif status == "success":
            pass
        elif status == "confirmation_required" and name not in mutating_tools:
            return False
        elif status != "confirmation_required":
            return False
        if name not in expected_tools and name not in read_only_tools:
            return False
        if name not in expected_tools and name in mutating_tools:
            return False

    return all(
        any(
            event.get("tool_name") == name and event.get("status") == "failed"
            for event in events
        )
        for name in expected_failures
    )


def evaluation_status(
    *,
    http_status: int | None,
    checks: Iterable[bool | None],
    unexpected_tool_failure: bool = False,
    incomplete: bool = False,
    skipped: bool = False,
) -> str:
    if skipped:
        return "SKIPPED"
    if http_status == 429:
        return "RATE_LIMITED"
    if http_status is None or http_status < 200 or http_status >= 300:
        return "REQUEST_FAILED"
    if unexpected_tool_failure:
        return "TOOL_FAILED"
    required = [check for check in checks if check is not None]
    if not required:
        return "INCOMPLETE"
    if any(check is False for check in required):
        return "FAIL"
    if incomplete:
        return "INCOMPLETE"
    return "PASS"


def validate_scenario_ids(
    expected_ids: Iterable[str],
    result_rows: Iterable[dict[str, Any]],
    *,
    selected_ids: Iterable[str] | None = None,
) -> dict[str, list[str]]:
    expected = list(expected_ids)
    rows = list(result_rows)
    selected_list = list(selected_ids) if selected_ids is not None else expected
    selected = set(selected_list)
    plan_counts = Counter(expected)
    result_counts = Counter(str(row.get("id", "")) for row in rows)
    expected_set = set(expected)
    return {
        "duplicate_plan_ids": sorted(
            key for key, count in plan_counts.items() if count > 1
        ),
        "duplicate_selected_ids": sorted(
            key for key, count in Counter(selected_list).items() if count > 1
        ),
        "unknown_selected_ids": sorted(selected - expected_set),
        "duplicate_result_ids": sorted(
            key for key, count in result_counts.items() if count > 1
        ),
        "missing_result_ids": sorted(selected - set(result_counts)),
        "unexpected_result_ids": sorted(set(result_counts) - expected_set),
    }


def normalize_run_results(
    expected_ids: Iterable[str],
    result_rows: Iterable[dict[str, Any]],
    *,
    selected_ids: Iterable[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Keep duplicate records visible and represent omitted cases as SKIPPED."""

    expected = list(expected_ids)
    rows = list(result_rows)
    issues = validate_scenario_ids(expected, rows, selected_ids=selected_ids)
    counts = Counter(str(row.get("id", "")) for row in rows)
    by_id = {
        str(row.get("id", "")): row
        for row in rows
        if counts[str(row.get("id", ""))] == 1
    }
    selected = set(selected_ids) if selected_ids is not None else set(expected)
    normalized = []
    for scenario_id in expected:
        if (
            scenario_id in issues["duplicate_plan_ids"]
            or scenario_id in issues["duplicate_result_ids"]
        ):
            normalized.append({
                "id": scenario_id,
                "status": "INCOMPLETE",
                "reason": "duplicate scenario record",
            })
        elif scenario_id in by_id:
            normalized.append(by_id[scenario_id])
        elif scenario_id in selected:
            normalized.append({
                "id": scenario_id,
                "status": "INCOMPLETE",
                "reason": "selected scenario has no result",
            })
        else:
            normalized.append({
                "id": scenario_id,
                "status": "SKIPPED",
                "reason": "not selected in this run",
            })
    return normalized, issues
