"""Run a narrow deterministic orchestration baseline on planned cases.

This baseline parses supplied text into a small, explicit slot set and calls
the same validated tools and confirmation API as the ReAct implementation. It
does not call a model. Results use a temporary SQLite database.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
PLAN_PATH = PROJECT_ROOT / "evaluations" / "scenario_plan.json"


def extract_repair_booking_slots(messages: list[str]) -> dict[str, str]:
    """Extract the fields required for a repair followed by an appointment."""

    text = "\n".join(messages)
    normalized = text.casefold()
    appliance = next((
        value for value in (
            "air conditioner", "refrigerator", "washing machine",
            "dishwasher", "microwave", "range", "oven",
        )
        if value in normalized
    ), None)
    problem_match = re.search(
        r"\b(?:is\s+)?(not\s+cooling|not\s+draining|not\s+working|leaking)\b",
        normalized,
    )
    urgency_match = re.search(r"\b(normal|high|urgent|low)\b", normalized)
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    time_match = re.search(
        r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(AM|PM)\b",
        text,
        re.IGNORECASE,
    )
    address_match = re.search(
        r"\bat\s+(?:my\s+test\s+address,\s*)?([^,.]+(?:\s+[^,.]+)*)\.?\s*$",
        text,
        re.IGNORECASE,
    )

    missing = [
        field for field, value in (
            ("appliance", appliance),
            ("problem", problem_match),
            ("urgency", urgency_match),
            ("appointment_date", date_match),
            ("appointment_time", time_match),
            ("address", address_match),
        ) if value is None
    ]
    if missing:
        raise ValueError("Baseline could not extract: " + ", ".join(missing))

    time_text = time_match.group(1)
    if time_match.group(2):
        time_text += ":" + time_match.group(2)
    time_text += " " + time_match.group(3).upper()

    return {
        "appliance": appliance,
        "problem": problem_match.group(1),
        "urgency": urgency_match.group(1).capitalize(),
        "appointment_date": date_match.group(1),
        "appointment_time": time_text,
        "address": address_match.group(1).strip(),
    }


def _snapshot(db, customer_id: str) -> dict[str, Any]:
    repairs = db.get_customer_repairs(customer_id)
    appointments = db.get_customer_appointments(customer_id)
    return {
        "repair_count": len(repairs),
        "appointment_count": len(appointments),
        "repair_statuses": [row.get("status") for row in repairs],
        "appointment_statuses": [row.get("status") for row in appointments],
        "appointment_dates": [row.get("appointment_date") for row in appointments],
        "appointment_times": [row.get("appointment_time") for row in appointments],
    }


def _confirm(client, customer_id: str, pending_action_id: str) -> dict[str, Any]:
    response = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_action_id,
            "confirmed": True,
        },
    )
    body = response.json() if response.headers.get(
        "content-type", ""
    ).startswith("application/json") else {}
    return {
        "http_status": response.status_code,
        "success": response.status_code == 200 and body.get("success") is True,
        "status": body.get("status"),
        "action_success": bool(
            isinstance(body.get("result"), dict)
            and body["result"].get("success") is True
        ),
    }


def _run_c30(case: dict[str, Any], db, execute_agent_tool, client) -> dict[str, Any]:
    started = time.perf_counter()
    slots = extract_repair_booking_slots([
        case["prompt"], case["followup_prompt"],
    ])
    customer_id = db.create_customer(name="Synthetic deterministic baseline")
    before = _snapshot(db, customer_id)
    tool_calls: list[str] = []
    confirmations: list[dict[str, Any]] = []
    preconfirmation_unchanged: list[bool] = []

    repair_args = {
        "appliance": slots["appliance"],
        "problem": slots["problem"],
        "urgency": slots["urgency"],
    }
    repair_proposal = execute_agent_tool(
        "create_repair_request", repair_args, customer_id
    )
    tool_calls.append("create_repair_request")
    if not repair_proposal.get("success") or not repair_proposal.get(
        "confirmation_required"
    ):
        raise AssertionError("Repair proposal was not prepared safely")
    repair_pending_id = db.create_pending_action(
        customer_id=customer_id,
        action_type="create_repair_request",
        arguments=repair_args,
    )
    preconfirmation_unchanged.append(_snapshot(db, customer_id) == before)
    confirmations.append(_confirm(client, customer_id, repair_pending_id))

    lookup = execute_agent_tool("get_repair_requests", {}, customer_id)
    tool_calls.append("get_repair_requests")
    repairs = (lookup.get("result") or {}).get("repair_requests", [])
    if not lookup.get("success") or len(repairs) != 1:
        raise AssertionError("Confirmed repair could not be retrieved")
    retrieved_request_id = repairs[0].get("request_id")
    if not retrieved_request_id:
        raise AssertionError("Repair lookup did not return a request ID")

    booking_args = {
        "appointment_date": slots["appointment_date"],
        "appointment_time": slots["appointment_time"],
        "request_id": retrieved_request_id,
        "address": slots["address"],
    }
    booking_proposal = execute_agent_tool(
        "book_appointment", booking_args, customer_id
    )
    tool_calls.append("book_appointment")
    if not booking_proposal.get("success") or not booking_proposal.get(
        "confirmation_required"
    ):
        raise AssertionError("Appointment proposal was not prepared safely")
    booking_pending_id = db.create_pending_action(
        customer_id=customer_id,
        action_type="book_appointment",
        arguments=booking_args,
    )
    before_booking_confirmation = _snapshot(db, customer_id)
    preconfirmation_unchanged.append(
        before_booking_confirmation["appointment_count"] == 0
        and before_booking_confirmation["repair_count"] == 1
    )
    confirmations.append(_confirm(client, customer_id, booking_pending_id))

    after = _snapshot(db, customer_id)
    checks = {
        "expected_tool_sequence": tool_calls == case["expected_tools"],
        "two_preconfirmation_states_unchanged": all(preconfirmation_unchanged)
        and len(preconfirmation_unchanged) == 2,
        "two_explicit_confirmations_succeeded": len(confirmations) == 2
        and all(row["success"] and row["action_success"] for row in confirmations),
        "one_repair_one_booking_persisted": (
            after["repair_count"] == 1
            and after["appointment_count"] == 1
            and after["appointment_dates"] == [slots["appointment_date"]]
            and after["appointment_times"] == [slots["appointment_time"]]
        ),
        "booking_linked_to_retrieved_repair": (
            len(db.get_customer_appointments(customer_id)) == 1
            and db.get_customer_appointments(customer_id)[0].get("request_id")
            == retrieved_request_id
        ),
    }
    return {
        "scenario_id": case["id"],
        "status": "PASS" if all(checks.values()) else "FAIL",
        "orchestration": "deterministic_slot_parser_and_direct_tool_sequence",
        "tool_calls": tool_calls,
        "tool_call_count": len(tool_calls),
        "llm_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        "confirmation_results": confirmations,
        "checks": checks,
        "before": before,
        "after": after,
        "slot_extraction": "All required fields extracted from the fixed synthetic prompt pair.",
    }


def main() -> None:
    temp_database = tempfile.TemporaryDirectory(prefix="fixora_baseline_")
    temp_root = Path(temp_database.name)
    os.environ["APP_ENV"] = "test"
    os.environ["SERVICEMATE_DATABASE_PATH"] = str(temp_root / "baseline.sqlite3")
    os.environ["SERVICEMATE_LOG_PATH"] = str(temp_root / "baseline_trace.jsonl")
    os.environ["SERVICEMATE_TEST_NOW"] = "2026-12-10T12:00:00+00:00"
    sys.path.insert(0, str(BACKEND_ROOT))

    from fastapi.testclient import TestClient
    from app import agent, database as db, main as app_main

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    case = next(row for row in plan["cases"] if row["id"] == "C30")
    client = TestClient(app_main.app, raise_server_exceptions=False)
    try:
        baseline = _run_c30(case, db, agent.execute_agent_tool, client)
    finally:
        client.close()
    temp_database.cleanup()

    result = {
        "method": "deterministic baseline vs saved Gemini ReAct C30",
        "created_at": datetime.now().astimezone().isoformat(),
        "database": "temporary synthetic SQLite; deleted after run",
        "baseline": baseline,
        "react_reference": {
            "provider": "Gemini",
            "model": "gemini-3.5-flash-lite",
            "run_id": "2dc09cb2ac054e819a29b21ffe0f735e",
            "scenario_id": "C30",
            "status": "PASS",
            "tool_call_count": 3,
            "llm_calls": 5,
            "input_tokens": 8424,
            "output_tokens": 217,
            "provider_latency_ms": 4560,
            "confirmation_count": 2,
            "final_state": {"repairs": 1, "appointments": 1},
            "source": "reports/TASK1_LIFECYCLE_EVIDENCE.md and its linked raw report/trace",
        },
        "comparison_limitations": [
            "The deterministic baseline uses regex/keyword slot extraction on the same two synthetic messages and the same validated write/confirmation tools.",
            "This is one case and one run per method; latency is descriptive, not statistically generalizable.",
            "Zero tokens means no LLM provider usage; it does not mean the request contained no text.",
            "The baseline is not a general natural-language parser and does not represent broad production coverage.",
        ],
    }

    report_path = PROJECT_ROOT / "reports" / "DETERMINISTIC_BASELINE_C30.json"
    report_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"Report: {report_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
