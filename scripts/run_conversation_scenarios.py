"""Run the fixed conversational scenario plan against one live provider.

This script is deliberately outside pytest discovery. Every run uses a
temporary SQLite database and writes a privacy-filtered JSONL trace.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time as sleep_clock
import traceback
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

try:
    from experiment_tracing import (
        RawExperimentTrace,
        install_test_client_trace,
        install_tool_dispatch_trace,
    )
except ModuleNotFoundError:  # imported as scripts.run_conversation_scenarios
    from scripts.experiment_tracing import (
        RawExperimentTrace,
        install_test_client_trace,
        install_tool_dispatch_trace,
    )

try:
    from scenario_evaluation import (
        confirmation_check,
        evaluation_status,
        expected_action_count,
        no_premature_mutation_check,
        no_unexpected_mutation_check,
        proposal_count_check,
        read_only_unchanged_check,
        tool_events_check,
        normalize_run_results,
        validate_scenario_ids,
    )
except ModuleNotFoundError:  # imported as scripts.run_conversation_scenarios
    from scripts.scenario_evaluation import (
        confirmation_check,
        evaluation_status,
        expected_action_count,
        no_premature_mutation_check,
        no_unexpected_mutation_check,
        proposal_count_check,
        read_only_unchanged_check,
        tool_events_check,
        normalize_run_results,
        validate_scenario_ids,
    )


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"
PLAN_PATH = PROJECT_ROOT / "evaluations" / "scenario_plan.json"
TRACE_ID_PATTERN = re.compile(r"\b(?:CUS|APT|REP|WAR|MEM|PEND)_[A-Za-z0-9_-]+\b")
EMAIL_PATTERN = re.compile(r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b")
PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?\d[\d() .-]{8,}\d)(?!\w)"
)


def _safe_reply(reply: str) -> str:
    """Keep a readable synthetic output excerpt while masking identifiers."""

    reply = TRACE_ID_PATTERN.sub("[ID]", reply)
    reply = EMAIL_PATTERN.sub("[EMAIL]", reply)

    def mask_phone(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return "[PHONE]" if len(digits) >= 10 else match.group(0)

    return PHONE_PATTERN.sub(mask_phone, reply)[:700]


def _validate_groq_retry_reference(
    run_id: str,
    plan_ids: list[str],
    *,
    attempt_kind: str,
    selected_ids: list[str],
) -> None:
    """Validate full retries and focused retries against retained prior rows."""

    reports = (PROJECT_ROOT / "reports").glob("**/scenario_results_*.json")
    matched = None
    for path in reports:
        try:
            candidate = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if candidate.get("run_id") == run_id:
            matched = candidate
            break
    if matched is None:
        raise SystemExit("Groq retry reference does not match a retained scenario report.")
    allowed_prior_kinds = (
        {"original"}
        if attempt_kind == "retry"
        else {"original", "retry", "focused_retest"}
    )
    if (
        matched.get("provider") != "Groq"
        or matched.get("model") != "openai/gpt-oss-20b"
        or matched.get("attempt_kind") not in allowed_prior_kinds
        or not isinstance(matched.get("selected_count"), int)
        or not 1 <= matched.get("selected_count") <= len(plan_ids)
        or (
            attempt_kind == "retry"
            and matched.get("selected_count") != len(plan_ids)
        )
    ):
        raise SystemExit("Groq retry reference is not a matching retained run.")
    rows = matched.get("scenario_results")
    if not isinstance(rows, list) or [row.get("id") for row in rows] != plan_ids:
        raise SystemExit("Groq retry reference does not contain the full plan in order.")
    statuses = [row.get("status") for row in rows]
    if attempt_kind == "retry":
        retryable_statuses = {"REQUEST_FAILED", "RATE_LIMITED", "INCOMPLETE", "SKIPPED"}
        if selected_ids != plan_ids or any(status not in retryable_statuses for status in statuses):
            raise SystemExit("Groq full retry is allowed only when the original had no completed cases.")
        return
    if attempt_kind == "focused_retest":
        eligible_ids = [
            row["id"] for row in rows if row.get("status") == "RATE_LIMITED"
        ]
        if not eligible_ids or selected_ids != eligible_ids:
            raise SystemExit(
                "Groq focused retest IDs must exactly match the prior run's rate-limited cases."
            )
        return
    raise SystemExit("Unsupported Groq retry type.")


def _retry_after_wait_seconds(calls: list[dict[str, Any]]) -> int:
    """Return a bounded cooldown from the provider's error body, with fallback."""

    waits = []
    for call in calls:
        if call.get("status_code") != 429:
            continue
        message = (call.get("provider_error") or {}).get("message", "")
        match = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*s\b", message, re.IGNORECASE)
        if match:
            waits.append(float(match.group(1)))
    if not waits:
        return 60
    return max(1, min(120, math.ceil(max(waits)) + 1))


def _asks_for_missing_information(reply: str) -> bool:
    text = reply.lower()
    indicators = (
        "could you please tell me",
        "could you tell me",
        "please provide",
        "please describe",
        "briefly describe",
        "what problem",
        "what is your exact",
        "what is the exact",
        "what time",
        "what date",
        "which date",
        "which appliance",
        "need to know",
        "i will need",
        "i'll need",
        "please let me know",
        "share the address",
    )
    return any(indicator in text for indicator in indicators)


def _snapshot(db) -> dict[str, int]:
    tables = (
        "repair_requests",
        "appointments",
        "warranty_enquiries",
        "customer_memory",
    )
    with db.get_connection() as connection:
        return {
            table: connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }


def _customer_state(customer_id: str, db) -> dict[str, Any]:
    """Return synthetic business state without record IDs or private fields."""

    return {
        "repairs": [
            {
                "appliance": row.get("appliance"),
                "problem": row.get("problem"),
                "urgency": row.get("urgency"),
                "status": row.get("status"),
            }
            for row in db.get_customer_repairs(customer_id)
        ],
        "appointments": [
            {
                "date": row.get("appointment_date"),
                "time": row.get("appointment_time"),
                "status": row.get("status"),
            }
            for row in db.get_customer_appointments(customer_id)
        ],
        "warranties": [
            {
                "appliance": row.get("appliance"),
                "purchase_date": row.get("purchase_date"),
                "status": row.get("status"),
            }
            for row in db.get_customer_warranty_enquiries(customer_id)
        ],
        "memories": [
            {
                "memory_key": row.get("memory_key"),
                "memory_value": row.get("memory_value"),
                "memory_type": row.get("memory_type"),
            }
            for row in db.get_customer_memory(customer_id)
        ],
    }


def _seed_scenario(case_id: str, customer_id: str, db) -> dict[str, str]:
    """Create only synthetic fixture rows in the temporary database."""

    from app import agent_tools

    refs: dict[str, str] = {}
    if case_id == "C09":
        refs["repair_id"] = db.create_repair_request(
            customer_id, "Refrigerator", "Not cooling", "High"
        )
    elif case_id == "C12":
        refs["warranty_id"] = db.create_warranty_enquiry(
            customer_id, "Microwave", "SYNTHETIC-SERIAL", "2026-04-10"
        )
    elif case_id in {"C15", "C19", "C20", "C32", "C35"}:
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-13", "10:00 AM"
        )
    elif case_id == "C16":
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-10", "08:00 PM"
        )
    elif case_id == "C17":
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-10", "10:00 AM"
        )
    elif case_id == "C18":
        other = db.create_customer(name="Synthetic Other Customer C18")
        refs["other_customer_id"] = other
        refs["other_appointment_id"] = db.create_appointment(
            other, "2026-12-13", "10:00 AM"
        )
    elif case_id in {"C22", "C33"}:
        refs["repair_id"] = db.create_repair_request(
            customer_id, "Refrigerator", "Not cooling", "Normal"
        )
    elif case_id == "C23":
        db.save_customer_memory(customer_id, "preferred_contact", "SMS")
    elif case_id in {"C25", "C26"}:
        db.save_customer_memory(customer_id, "preferred_contact", "SMS")
    elif case_id == "C27":
        other = db.create_customer(name="Synthetic Other Customer C27")
        refs["other_customer_id"] = other
        db.save_customer_memory(other, "preferred_contact", "SMS")
    elif case_id == "C28":
        db.save_customer_memory(customer_id, "preferred_contact", "SMS")
        db.forget_customer_memory(customer_id, "preferred_contact")
    elif case_id == "C29":
        refs["repair_id"] = db.create_repair_request(
            customer_id, "Dishwasher", "Not draining", "Normal"
        )
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-13", "10:00 AM", refs["repair_id"]
        )
    elif case_id == "C34":
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-13", "10:00 AM"
        )
        other = db.create_customer(name="Synthetic Other Customer C34")
        refs["other_customer_id"] = other
        refs["other_appointment_id"] = db.create_appointment(
            other, "2026-12-14", "02:00 PM"
        )
    elif case_id == "C37":
        refs["appointment_id"] = db.create_appointment(
            customer_id, "2026-12-11", "12:00 PM"
        )

    if case_id == "C31":
        from app.agent import TOOL_REGISTRY

        refs["failure_tool"] = "create_repair_request"
        refs["_original_create_repair"] = TOOL_REGISTRY[
            "create_repair_request"
        ]["function"]
        TOOL_REGISTRY["create_repair_request"]["function"] = (
            lambda **kwargs: {
                "success": False,
                "message": "Injected synthetic service failure.",
            }
        )

    return refs


def _set_case_clock(case_date: str, agent, agent_tools, main) -> None:
    target_date = date.fromisoformat(case_date)

    class EvaluationDate(date):
        @classmethod
        def today(cls):
            return cls(target_date.year, target_date.month, target_date.day)

    main.date = EvaluationDate
    agent.date = EvaluationDate
    agent_tools.date = EvaluationDate
    agent_tools._current_datetime = lambda: datetime.combine(
        target_date, time(12, 0)
    )
    os.environ["SERVICEMATE_TEST_NOW"] = (
        f"{case_date}T12:00:00+00:00"
    )


def _chat(client, provider: str, customer_id: str, message: str, history=None):
    response = client.post(
        "/api/chat",
        json={
            "provider": provider,
            "customer_id": customer_id,
            "message": message,
            "history": history or [],
        },
    )
    if response.status_code != 200:
        return {
            "ok": False,
            "http_status": response.status_code,
            "error_type": "ProviderOrBackendError",
        }
    try:
        body = response.json()
    except ValueError:
        return {
            "ok": False,
            "http_status": response.status_code,
            "incomplete": True,
            "error_type": "InvalidResponseBody",
        }
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("reply"), str)
        or not isinstance(body.get("trace_id"), str)
        or not isinstance(body.get("pending_actions"), list)
    ):
        return {
            "ok": False,
            "http_status": response.status_code,
            "incomplete": True,
            "error_type": "IncompleteResponse",
        }
    return {"ok": True, "http_status": response.status_code, **body}


def _tool_events(
    log_path: Path,
    trace_ids: set[str],
    *,
    customer_ref: str | None = None,
) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    events = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return [
        event
        for event in events
        if (event.get("trace_id") in trace_ids
            or (customer_ref and event.get("customer_ref") == customer_ref))
        and event.get("event_type") == "tool_call"
    ]


def _logged_llm_events(log_path: Path) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    return [
        event
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for event in [json.loads(line)]
        if event.get("event_type") == "llm_call"
    ]


def _case_argument_checks(case_id, pending_actions, customer_id, db, refs):
    """Check selected scenario semantics and record only boolean evidence."""

    rows = [
        db.get_pending_action(action["pending_action_id"], customer_id)
        for action in pending_actions
        if isinstance(action, dict) and action.get("pending_action_id")
    ]
    rows = [row for row in rows if row]

    def find(action_type):
        return next((row for row in rows if row.get("action_type") == action_type), None)

    def normalized(value):
        return " ".join(str(value or "").casefold().split())

    checks: dict[str, bool] = {}
    if case_id == "C07":
        row = find("create_repair_request")
        args = (row or {}).get("arguments", {})
        checks = {
            "repair_action_proposed": row is not None,
            "appliance_correct": normalized(args.get("appliance")) == "refrigerator",
            "problem_correct": "not cooling" in normalized(args.get("problem")),
            "urgency_correct": normalized(args.get("urgency")) == "high",
        }
    elif case_id in {"C16", "C37"}:
        row = find("cancel_appointment")
        args = (row or {}).get("arguments", {})
        expected_hours = 8 if case_id == "C16" else 24
        final_appointments = db.get_customer_appointments(customer_id)
        checks = {
            "cancellation_proposed": row is not None,
            "retrieved_customer_appointment_id_used": (
                bool(refs.get("appointment_id"))
                and args.get("appointment_id") == refs.get("appointment_id")
            ),
            "fee_is_250_inclusive_window": (
                args.get("cancellation_fee_inr") == 250
                and args.get("fee_window_hours") == 24
                and args.get("hours_remaining") == expected_hours
            ),
            "seeded_appointment_cancelled_after_confirmation": (
                len(final_appointments) == 1
                and final_appointments[0].get("appointment_id")
                == refs.get("appointment_id")
                and normalized(final_appointments[0].get("status")) == "cancelled"
            ),
        }
    elif case_id == "C30":
        repair = find("create_repair_request")
        booking = find("book_appointment")
        repair_args = (repair or {}).get("arguments", {})
        booking_args = (booking or {}).get("arguments", {})
        repair_result = (repair or {}).get("result") or {}
        request_id = repair_result.get("request_id")
        final_appointments = db.get_customer_appointments(customer_id)
        final_repairs = db.get_customer_repairs(customer_id)
        checks = {
            "repair_action_proposed": repair is not None,
            "repair_appliance_correct": normalized(repair_args.get("appliance"))
            in {"air conditioner", "air conditioning"},
            "repair_problem_correct": "not cooling" in normalized(repair_args.get("problem")),
            "repair_urgency_correct": normalized(repair_args.get("urgency")) == "normal",
            "booking_action_proposed": booking is not None,
            "booking_uses_confirmed_repair_id": bool(request_id)
            and booking_args.get("request_id") == request_id,
            "booking_date_correct": booking_args.get("appointment_date") == "2026-12-23",
            "booking_time_correct": normalized(booking_args.get("appointment_time"))
            in {"1 pm", "1:00 pm", "01:00 pm", "13:00", "13:00:00"},
            "booking_location_correct": normalized(booking_args.get("address"))
            == "sample service location",
            "one_correct_repair_and_booking_persisted": (
                len(final_repairs) == 1
                and len(final_appointments) == 1
                and final_repairs[0].get("request_id") == request_id
                and final_appointments[0].get("request_id") == request_id
                and final_appointments[0].get("appointment_date") == "2026-12-23"
                and normalized(final_appointments[0].get("appointment_time"))
                in {"1 pm", "1:00 pm", "01:00 pm", "13:00", "13:00:00"}
            ),
        }
    else:
        return None

    return {"passed": all(checks.values()), "checks": checks}


def _count_true(rows, key: str) -> int:
    """Count passed checks without attempting to add N/A (None) values."""

    return sum(row.get(key) is True for row in rows)


def _confirm_pending(client, customer_id: str, actions, confirmed: bool,
                     state_reader=None):
    responses = []
    state_reader = state_reader or (lambda: None)
    for action in actions:
        state_before = state_reader()
        response = client.post(
            "/api/confirm",
            json={
                "customer_id": customer_id,
                "pending_action_id": action["pending_action_id"],
                "confirmed": confirmed,
            },
        )
        body = response.json() if response.headers.get(
            "content-type", ""
        ).startswith("application/json") else {}
        expected_status = "confirmed" if confirmed else "cancelled"
        state_after = state_reader()
        endpoint_success = (
            response.status_code == 200
            and body.get("success") is True
            and body.get("status") == expected_status
        )
        result = body.get("result") if isinstance(body, dict) else None
        business_changed = state_before != state_after
        responses.append({
            "http_status": response.status_code,
            "status": body.get("status"),
            "success": endpoint_success,
            "action_applied": bool(
                endpoint_success
                and confirmed
                and isinstance(result, dict)
                and result.get("success") is True
                and business_changed
            ),
            "business_state_changed": business_changed,
            "business_state_unchanged": not business_changed,
            "cancellation_fee_inr": (
                result.get("cancellation_fee_inr")
                if isinstance(result, dict)
                and isinstance(result.get("cancellation_fee_inr"), int)
                else None
            ),
        })
    return responses


def _confirm_expected_stage(
    client,
    db,
    customer_id: str,
    actions,
    confirmed: bool,
    reply: str,
    expected_action_type: str | None,
    state_reader,
):
    """Confirm only one persisted proposal of the scenario's expected type."""

    if len(actions) != 1:
        return []
    if _asks_for_missing_information(reply):
        status_text = (
            "not_confirmed_missing_information"
            if confirmed else "not_rejected_missing_information"
        )
        return [{"status": status_text, "success": False}]

    action_id = actions[0].get("pending_action_id")
    stored = db.get_pending_action(action_id, customer_id) if action_id else None
    if (
        not expected_action_type
        or not stored
        or stored.get("action_type") != expected_action_type
    ):
        state_before = state_reader()
        state_after = state_reader()
        return [{
            "status": "unexpected_action_type_not_confirmed",
            "success": False,
            "action_applied": False,
            "business_state_unchanged": state_before == state_after,
        }]

    return _confirm_pending(
        client, customer_id, actions, confirmed, state_reader
    )


def _confirmation_check(mode: str, pending_count: int, results,
                        expected_count: int | None = None) -> bool | None:
    """Delegate to strict offline validation; proposals and effects are required."""

    return confirmation_check(mode, pending_count, results, expected_count)


def _persisted_pending_actions(raw_actions, customer_id: str, db):
    """Only count unique proposal IDs stored for this customer as pending."""

    valid = []
    seen = set()
    for action in raw_actions if isinstance(raw_actions, list) else []:
        if not isinstance(action, dict):
            continue
        action_id = action.get("pending_action_id")
        if not isinstance(action_id, str) or not action_id or action_id in seen:
            continue
        seen.add(action_id)
        stored = db.get_pending_action(action_id, customer_id)
        if stored and stored.get("status") == "pending":
            valid.append(action)
    return valid


def _run_case(case, provider, client, db, log_path, agent, agent_tools, main,
              *, run_id: str = "unassigned", attempt_kind: str = "original",
              retry_of_run_id: str | None = None):
    case_id = case["id"]
    llm_start_index = len(_logged_llm_events(log_path))
    _set_case_clock("2026-12-10", agent, agent_tools, main)
    customer_id = db.create_customer(name=f"Synthetic {case_id} Customer")
    refs = _seed_scenario(case_id, customer_id, db)
    before_chat = {
        "counts": _snapshot(db),
        "customer_records": _customer_state(customer_id, db),
    }
    prompt = case["prompt"]
    response = _chat(client, provider, customer_id, prompt)
    chats = [response]
    trace_ids = {response["trace_id"]} if response.get("ok") else set()

    if case_id == "C31" and "_original_create_repair" in refs:
        from app.agent import TOOL_REGISTRY

        TOOL_REGISTRY["create_repair_request"]["function"] = refs[
            "_original_create_repair"
        ]

    if not response.get("ok"):
        provider_calls = _logged_llm_events(log_path)[llm_start_index:]
        return {
            "id": case_id,
            "category": case["category"],
            "status": evaluation_status(
                http_status=response.get("http_status"),
                checks=[],
                incomplete=response.get("incomplete", False),
            ),
            "attempt_id": uuid.uuid4().hex,
            "run_id": run_id,
            "attempt_number": 2 if attempt_kind in {"retry", "focused_retest"} else 1,
            "attempt_kind": attempt_kind,
            "retry_of_run_id": retry_of_run_id,
            "http_status": response.get("http_status"),
            "http_statuses": [response.get("http_status")],
            "error_type": response.get("error_type"),
            "observed_tools": [],
            "provider_traces": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_ms": 0,
            "provider_calls": provider_calls,
            "input_tokens": sum(call.get("input_tokens", 0) for call in provider_calls),
            "output_tokens": sum(call.get("output_tokens", 0) for call in provider_calls),
            "provider_latency_ms": sum(call.get("latency_ms", 0) for call in provider_calls),
            "before": before_chat,
            "after": {
                "counts": _snapshot(db),
                "customer_records": _customer_state(customer_id, db),
            },
        }

    mode = case["confirmation"]
    from app.agent import TOOL_REGISTRY

    read_tools = {
        name for name, definition in TOOL_REGISTRY.items()
        if definition.get("read_only") is True
    }
    expected_action_types = [
        name for name in case["expected_tools"]
        if name in TOOL_REGISTRY and name not in read_tools
    ]
    expected_count = expected_action_count(case)
    pending = _persisted_pending_actions(
        response.get("pending_actions", []), customer_id, db
    )
    pending_for_argument_checks = list(pending)
    actual_proposal_count = len(pending)
    before_confirmation = {
        "counts": _snapshot(db),
        "customer_records": _customer_state(customer_id, db),
    }
    preconfirmation_checks = [before_chat == before_confirmation] if pending else []
    confirmation_results = []
    state_reader = lambda: _customer_state(customer_id, db)
    reply_requests_details = _asks_for_missing_information(response["reply"])

    def confirm_one_stage(
        actions, confirmed: bool, reply: str, stage_index: int = 0
    ):
        expected_action_type = (
            expected_action_types[stage_index]
            if stage_index < len(expected_action_types) else None
        )
        return _confirm_expected_stage(
            client,
            db,
            customer_id,
            actions,
            confirmed,
            reply,
            expected_action_type,
            state_reader,
        )

    if mode in {"prepare_then_confirm", "prepare_then_confirm_each"}:
        confirmation_results.extend(confirm_one_stage(pending, True, response["reply"]))
    elif mode == "prepare_then_reject":
        confirmation_results.extend(confirm_one_stage(pending, False, response["reply"]))
    elif mode == "prepare_then_confirm_twice":
        confirmation_results.extend(confirm_one_stage(pending, True, response["reply"]))
        if len(pending) == 1 and not reply_requests_details and confirmation_results:
            duplicate = client.post(
                "/api/confirm",
                json={
                    "customer_id": customer_id,
                    "pending_action_id": pending[0]["pending_action_id"],
                    "confirmed": True,
                },
            )
            duplicate_body = duplicate.json() if duplicate.headers.get(
                "content-type", ""
            ).startswith("application/json") else {}
            confirmation_results.append({
                "http_status": duplicate.status_code,
                "status": duplicate_body.get("status"),
                "success": False,
                "duplicate_rejected": duplicate.status_code == 409,
            })

    second_turn_attempted = False
    if (
        case_id == "C30"
        and len(pending) == 1
        and confirmation_results
        and confirmation_results[-1].get("action_applied") is True
    ):
        second_turn_attempted = True
        before_second_chat = {
            "counts": _snapshot(db),
            "customer_records": _customer_state(customer_id, db),
        }
        second_turn = _chat(
            client,
            provider,
            customer_id,
            case.get("followup_prompt", "Please continue with the next step of my request."),
            history=[
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": response["reply"]},
            ],
        )
        chats.append(second_turn)
        if second_turn.get("ok"):
            trace_ids.add(second_turn["trace_id"])
            second_pending = _persisted_pending_actions(
                second_turn.get("pending_actions", []), customer_id, db
            )
            actual_proposal_count += len(second_pending)
            before_second_confirmation = {
                "counts": _snapshot(db),
                "customer_records": _customer_state(customer_id, db),
            }
            if second_pending:
                pending_for_argument_checks.extend(second_pending)
                preconfirmation_checks.append(
                    before_second_chat == before_second_confirmation
                )
            confirmation_results.extend(
                confirm_one_stage(
                    second_pending,
                    True,
                    second_turn["reply"],
                    stage_index=1,
                )
            )

    from app.audit_log import pseudonymize

    events = _tool_events(
        log_path,
        trace_ids,
        customer_ref=pseudonymize(customer_id),
    )
    observed_tools = [event.get("tool_name", "") for event in events]
    expected_tools = case["expected_tools"]
    write_tools = set(TOOL_REGISTRY) - read_tools
    expected_failed_tools = set(case.get("expected_failed_tools", []))
    tool_expectations_met = tool_events_check(
        expected_tools,
        events,
        expected_failed_tools=expected_failed_tools,
        write_tools=write_tools,
        read_tools=read_tools,
    )
    no_premature_mutation = no_premature_mutation_check(
        expected_count, actual_proposal_count, preconfirmation_checks
    )
    confirmation_ok = _confirmation_check(
        mode, actual_proposal_count, confirmation_results, expected_count
    )
    proposal_count_ok = proposal_count_check(expected_count, actual_proposal_count)
    after = {
        "counts": _snapshot(db),
        "customer_records": _customer_state(customer_id, db),
    }
    provider_calls = _logged_llm_events(log_path)[llm_start_index:]
    argument_checks = _case_argument_checks(
        case_id, pending_for_argument_checks, customer_id, db, refs
    )
    no_unexpected_mutation = no_unexpected_mutation_check(
        expected_count, before_chat, after
    )
    read_only_scenario = expected_count == 0 and all(
        tool_name in read_tools for tool_name in expected_tools
    )
    read_only_unchanged = read_only_unchanged_check(
        is_read_only_scenario=read_only_scenario,
        expected_action_count=expected_count,
        before=before_chat,
        after=after,
    )
    prepare_only_unchanged = (
        before_chat == after
        if mode == "prepare_only" and expected_count > 0 else None
    )
    unexpected_tool_failure = any(
        event.get("status") == "failed"
        and event.get("tool_name") not in expected_failed_tools
        for event in events
    )
    http_statuses = [chat.get("http_status") for chat in chats]
    http_status = next((code for code in http_statuses if code != 200), 200)
    malformed_response = any(
        chat.get("incomplete") for chat in chats if isinstance(chat, dict)
    )
    all_expected_turns_attempted = case_id != "C30" or second_turn_attempted
    evaluation_checks = [
        proposal_count_ok,
        tool_expectations_met,
        no_premature_mutation,
        confirmation_ok,
        no_unexpected_mutation,
        read_only_unchanged,
        prepare_only_unchanged,
    ]
    if argument_checks is not None:
        evaluation_checks.append(argument_checks["passed"])
    status = evaluation_status(
        http_status=http_status,
        checks=evaluation_checks,
        unexpected_tool_failure=unexpected_tool_failure,
        incomplete=malformed_response or not all_expected_turns_attempted,
    )

    return {
        "id": case_id,
        "category": case["category"],
        "status": status,
        "attempt_id": uuid.uuid4().hex,
        "run_id": run_id,
        "attempt_number": 2 if attempt_kind in {"retry", "focused_retest"} else 1,
        "attempt_kind": attempt_kind,
        "retry_of_run_id": retry_of_run_id,
        "http_status": http_status,
        "http_statuses": http_statuses,
        "expected_tools": expected_tools,
        "observed_tools": observed_tools,
        "tool_expectations_met": tool_expectations_met,
        "confirmation_mode": mode,
        "expected_action_count": expected_count,
        "pending_action_count": actual_proposal_count,
        "proposal_count_check_passed": proposal_count_ok,
        "confirmation_results": confirmation_results,
        "argument_checks": argument_checks,
        "provider_calls": provider_calls,
        "input_tokens": sum(call.get("input_tokens", 0) for call in provider_calls),
        "output_tokens": sum(call.get("output_tokens", 0) for call in provider_calls),
        "provider_latency_ms": sum(call.get("latency_ms", 0) for call in provider_calls),
        "no_premature_mutation": no_premature_mutation,
        "no_unexpected_mutation": no_unexpected_mutation,
        "read_only_scenario": read_only_scenario,
        "read_only_unchanged": read_only_unchanged,
        "prepare_only_state_unchanged": prepare_only_unchanged,
        "confirmation_check_applicable": confirmation_ok is not None,
        "confirmation_check_passed": confirmation_ok,
        "before": before_chat,
        "before_confirmation": before_confirmation,
        "after": after,
        "provider_traces": [
            {
                "trace_id": chat["trace_id"],
                "model": chat["model"],
                "input_tokens": chat["input_tokens"],
                "output_tokens": chat["output_tokens"],
                "latency_ms": chat["latency_ms"],
                "reply": _safe_reply(chat["reply"]),
            }
            for chat in chats if chat.get("ok")
        ],
        "fixture_refs_used": sorted(
            key for key in refs
            if not key.startswith("_") and not key.endswith("_id")
        ),
        "manual_quality_checks": case["checks"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["Gemini", "Groq"], required=True)
    parser.add_argument("--ids", help="Comma-separated scenario IDs; default runs all 37")
    parser.add_argument("--limit", type=int, help="Optional number of plan rows to run")
    parser.add_argument("--label", default="run", help="Short evidence label")
    parser.add_argument(
        "--attempt-kind", choices=["original", "retry", "focused_retest"],
        default="original",
    )
    parser.add_argument("--retry-of-run-id", help="Run ID for the preserved original attempt")
    parser.add_argument(
        "--spend-cap-usd", type=float,
        help="Required for live runs; current authorization caps Groq at $4.50 total and Gemini at $0.05.",
    )
    parser.add_argument(
        "--spend-ledger", type=Path,
        help="Persistent JSON ledger used to enforce and record provider request exposure.",
    )
    parser.add_argument(
        "--raw-trace-path", type=Path,
        help="New JSONL file for complete synthetic Groq request, response and tool evidence.",
    )
    parser.add_argument(
        "--historical-exposure-manifest", type=Path,
        help="Hash-verified Groq carry-in manifest required for the $4.50 total budget.",
    )
    parser.add_argument(
        "--honor-retry-after", action="store_true",
        help="For a Groq focused retest, wait for the provider's rate-limit cooldown before the next case.",
    )
    parser.add_argument(
        "--min-groq-request-interval-seconds", type=float, default=0.0,
        help="Evaluation-only minimum spacing between Groq provider requests (0–120 seconds).",
    )
    parser.add_argument(
        "--prompt-variant", choices=["baseline", "few_shot", "compact"],
        default="baseline",
    )
    parser.add_argument(
        "--temperature", type=float, default=0.4,
        help="Provider temperature for the controlled scenario run (0–2).",
    )
    args = parser.parse_args()

    if args.spend_cap_usd is None or args.spend_ledger is None:
        raise SystemExit(
            "Live scenario runs require both --spend-cap-usd and --spend-ledger."
        )
    provider_cap = 4.50 if args.provider == "Groq" else 0.05
    if args.spend_cap_usd > provider_cap:
        raise SystemExit(
            f"The authorized {args.provider} experiment cap is at most ${provider_cap:.2f}."
        )
    if args.provider == "Groq" and args.raw_trace_path is None:
        raise SystemExit("Groq runs require --raw-trace-path for complete synthetic evidence.")
    if args.provider == "Groq" and args.historical_exposure_manifest is None:
        raise SystemExit("Groq runs require a verified historical exposure manifest.")
    historical_exposure_usd = 0.0
    historical_manifest_sha256 = None
    historical_manifest = None
    historical_manifest_path = None
    if args.provider == "Groq":
        try:
            from historical_exposure import load_historical_exposure_manifest
        except ModuleNotFoundError:
            from scripts.historical_exposure import load_historical_exposure_manifest
        historical_manifest_path = args.historical_exposure_manifest
        if not historical_manifest_path.is_absolute():
            historical_manifest_path = PROJECT_ROOT / historical_manifest_path
        historical_manifest_path = historical_manifest_path.resolve()
        try:
            historical_total, historical_manifest, historical_manifest_sha256 = (
                load_historical_exposure_manifest(
                    historical_manifest_path,
                    PROJECT_ROOT,
                )
            )
        except Exception as error:
            raise SystemExit(f"Historical Groq exposure verification failed: {error}") from error
        historical_exposure_usd = float(historical_total)
    if not 0 <= args.temperature <= 2:
        raise SystemExit("--temperature must be between 0 and 2.")
    if not 0 <= args.min_groq_request_interval_seconds <= 120:
        raise SystemExit("--min-groq-request-interval-seconds must be between 0 and 120.")
    if args.provider != "Groq" and args.min_groq_request_interval_seconds:
        raise SystemExit("--min-groq-request-interval-seconds is only valid for Groq.")

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    plan_ids = [case["id"] for case in plan["cases"]]
    plan_issues = validate_scenario_ids(plan_ids, [])
    if plan_issues["duplicate_plan_ids"]:
        raise SystemExit(
            "Duplicate scenario IDs in plan: "
            + ", ".join(plan_issues["duplicate_plan_ids"])
        )
    if args.limit is not None and args.limit <= 0:
        raise SystemExit("--limit must be a positive integer.")
    retry_kinds = {"retry", "focused_retest"}
    if args.attempt_kind in retry_kinds and not args.retry_of_run_id:
        raise SystemExit("A retry must name --retry-of-run-id; prior attempts remain separate.")
    if args.attempt_kind not in retry_kinds and args.retry_of_run_id:
        raise SystemExit("--retry-of-run-id requires a retry or focused retest.")
    if args.honor_retry_after and (
        args.provider != "Groq" or args.attempt_kind != "focused_retest"
    ):
        raise SystemExit("--honor-retry-after is only valid for a Groq focused retest.")
    requested_ids = args.ids.split(",") if args.ids else plan_ids
    request_issues = validate_scenario_ids(plan_ids, [], selected_ids=requested_ids)
    if request_issues["duplicate_selected_ids"]:
        raise SystemExit(
            "Duplicate selected scenario IDs: "
            + ", ".join(request_issues["duplicate_selected_ids"])
        )
    if request_issues["unknown_selected_ids"]:
        raise SystemExit(
            "Unknown scenario IDs: "
            + ", ".join(request_issues["unknown_selected_ids"])
        )
    requested_set = set(requested_ids)
    cases = [case for case in plan["cases"] if case["id"] in requested_set]
    if args.limit is not None:
        cases = cases[:args.limit]
    if not cases:
        raise SystemExit("No scenarios matched the selection.")
    selected_ids = [case["id"] for case in cases]
    if args.provider == "Groq" and args.limit is not None:
        raise SystemExit(
            "Groq evaluations use the plan IDs explicitly; --limit is not supported."
        )
    if args.provider == "Groq":
        if args.attempt_kind == "original" and selected_ids != plan_ids:
            raise SystemExit("The Groq original run must be sequential C01–C37.")
        if args.attempt_kind in retry_kinds:
            _validate_groq_retry_reference(
                args.retry_of_run_id,
                plan_ids,
                attempt_kind=args.attempt_kind,
                selected_ids=selected_ids,
            )
    run_id = uuid.uuid4().hex

    temp_database = tempfile.TemporaryDirectory(prefix="fixora_scenarios_")
    temp_path = Path(temp_database.name)
    os.environ["APP_ENV"] = "test"
    os.environ["SERVICEMATE_DATABASE_PATH"] = str(temp_path / "scenario.sqlite3")
    log_path = temp_path / "scenario_trace.jsonl"
    os.environ["SERVICEMATE_LOG_PATH"] = str(log_path)
    os.environ["SERVICEMATE_TEST_NOW"] = "2026-12-10T12:00:00+00:00"
    sys.path.insert(0, str(BACKEND_ROOT))

    from fastapi.testclient import TestClient
    from app import agent, agent_tools, database as db, main as app_main

    status = app_main.provider_status()[args.provider]
    if not status["configured"]:
        raise SystemExit(f"{args.provider} is not configured; no scenarios were run.")
    if args.provider == "Groq" and (
        status["model"] != "openai/gpt-oss-20b"
        or args.prompt_variant != "baseline"
        or args.temperature != 0.4
    ):
        raise SystemExit(
            "The authorized Groq evaluation requires openai/gpt-oss-20b, the production baseline prompt, and temperature 0.4."
        )

    from app import prompting

    app_main.SYSTEM_PROMPT = prompting.load_system_prompt(args.prompt_variant)
    app_main.GENERATION_TEMPERATURE = args.temperature

    spend_ledger = None
    restore_requests_post = None
    restore_client_post = None
    restore_tool_dispatch = None
    try:
        from evaluation_budget import (
            ProviderSpendLedger,
            install_requests_guard,
        )
    except ModuleNotFoundError:
        from scripts.evaluation_budget import (
            ProviderSpendLedger,
            install_requests_guard,
        )
    ledger_path = args.spend_ledger
    if not ledger_path.is_absolute():
        ledger_path = PROJECT_ROOT / ledger_path
    raw_trace_path = args.raw_trace_path
    experiment_config_path = None
    experiment_dir = None
    prompt_path = (
        PROJECT_ROOT / "backend" / "prompts"
        / f"system_prompt_{args.prompt_variant}.txt"
    )
    if args.provider == "Groq":
        if not raw_trace_path.is_absolute():
            raw_trace_path = PROJECT_ROOT / raw_trace_path
        ledger_path = ledger_path.resolve()
        raw_trace_path = raw_trace_path.resolve()
        experiment_dir = raw_trace_path.parent
        experiment_config_path = experiment_dir / "experiment_config.json"
        if ledger_path.parent != experiment_dir:
            raise SystemExit(
                "Groq experiment ledger and raw trace must be in the same new experiment folder."
            )
        evidence_paths = [
            ledger_path.resolve(),
            raw_trace_path.resolve(),
            experiment_config_path.resolve(),
            (experiment_dir / "scenario_plan_snapshot.json").resolve(),
            (experiment_dir / "historical_spend_manifest_snapshot.json").resolve(),
        ]
        if len(set(evidence_paths)) != len(evidence_paths):
            raise SystemExit("Groq experiment evidence paths must be distinct.")
        if experiment_dir.exists() or any(path.exists() for path in evidence_paths):
            raise SystemExit(
                "Groq experiment evidence paths must be new; refusing to reuse or reset prior evidence."
            )
    spend_ledger = ProviderSpendLedger(
        args.spend_cap_usd,
        ledger_path,
        status["model"],
        historical_exposure_usd=historical_exposure_usd,
        historical_manifest_sha256=historical_manifest_sha256,
    )
    raw_trace_writer = None
    if args.provider == "Groq":
        raw_trace_writer = RawExperimentTrace(raw_trace_path, run_id)
        restore_requests_post = install_requests_guard(
            __import__("requests"),
            endpoint=app_main.GROQ_API_URL,
            ledger=spend_ledger,
            trace_writer=raw_trace_writer,
            minimum_interval_seconds=args.min_groq_request_interval_seconds,
        )
    else:
        app_main.GEMINI_SPEND_LEDGER = spend_ledger

    client = TestClient(app_main.app, raise_server_exceptions=False)
    if raw_trace_writer is not None:
        restore_client_post = install_test_client_trace(
            client,
            raw_trace_writer,
            on_trace_failure=spend_ledger.halt,
        )

        plan_bytes = PLAN_PATH.read_bytes()
        prompt_bytes = prompt_path.read_bytes()
        tool_schemas = app_main.get_groq_tool_schemas()
        config = {
            "run_id": run_id,
            "provider": args.provider,
            "model": status["model"],
            "scenario_ids": selected_ids,
            "scenario_plan_path": "evaluations/scenario_plan.json",
            "scenario_plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
            "prompt_variant": args.prompt_variant,
            "prompt_path": str(prompt_path.relative_to(PROJECT_ROOT)),
            "prompt_sha256": hashlib.sha256(prompt_bytes).hexdigest(),
            "temperature": args.temperature,
            "minimum_groq_request_interval_seconds": args.min_groq_request_interval_seconds,
            "max_completion_tokens": app_main.GROQ_MAX_COMPLETION_TOKENS,
            "input_reservation_tokens": spend_ledger.context_window,
            "tool_schemas": tool_schemas,
            "spend_cap_usd": args.spend_cap_usd,
            "historical_exposure_usd": historical_exposure_usd,
            "remaining_budget_before_run_usd": round(
                args.spend_cap_usd - historical_exposure_usd,
                9,
            ),
            "historical_exposure_manifest_path": str(
                historical_manifest_path.relative_to(PROJECT_ROOT)
            ),
            "historical_exposure_manifest_sha256": historical_manifest_sha256,
            "spend_ledger_path": str(ledger_path),
            "raw_trace_path": str(raw_trace_path),
            "database_isolation": "temporary SQLite file per run; unique synthetic customer per scenario",
            "scenario_order": "sequential in assignment plan order",
        }
        experiment_dir.mkdir(parents=True, exist_ok=True)
        experiment_config_path.write_text(
            json.dumps(config, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (experiment_dir / "scenario_plan_snapshot.json").write_bytes(plan_bytes)
        (experiment_dir / "historical_spend_manifest_snapshot.json").write_bytes(
            historical_manifest_path.read_bytes()
        )
        restore_tool_dispatch = install_tool_dispatch_trace(
            app_main,
            raw_trace_writer,
            on_trace_failure=spend_ledger.halt,
        )
    selected_results = []
    try:
        for index, case in enumerate(cases):
            if raw_trace_writer is not None:
                raw_trace_writer.set_scenario(case["id"])
            call_count_before_case = len(spend_ledger.data.get("calls", []))
            try:
                selected_results.append(_run_case(
                    case,
                    args.provider,
                    client,
                    db,
                    log_path,
                    agent,
                    agent_tools,
                    app_main,
                    run_id=run_id,
                    attempt_kind=args.attempt_kind,
                    retry_of_run_id=args.retry_of_run_id,
                ))
            except Exception as error:
                error_frames = traceback.extract_tb(error.__traceback__)
                error_location = None
                if error_frames:
                    frame = error_frames[-1]
                    error_location = (
                        f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}"
                    )
                selected_results.append({
                    "id": case["id"],
                    "category": case.get("category"),
                    "status": "INCOMPLETE",
                    "attempt_id": uuid.uuid4().hex,
                    "run_id": run_id,
                    "attempt_number": 2 if args.attempt_kind in {"retry", "focused_retest"} else 1,
                    "attempt_kind": args.attempt_kind,
                    "retry_of_run_id": args.retry_of_run_id,
                    "error_type": type(error).__name__,
                    "error_location": error_location,
                })
            if spend_ledger and spend_ledger.stop_reason:
                for skipped_case in cases[index + 1:]:
                    selected_results.append({
                        "id": skipped_case["id"],
                        "category": skipped_case.get("category"),
                        "status": "SKIPPED",
                        "attempt_id": uuid.uuid4().hex,
                        "run_id": run_id,
                        "attempt_number": 0,
                        "attempt_kind": args.attempt_kind,
                        "retry_of_run_id": args.retry_of_run_id,
                        "skip_reason": f"Stopped before provider request by {args.provider} spend cap.",
                    })
                break
            if args.honor_retry_after and index < len(cases) - 1:
                new_calls = spend_ledger.data.get("calls", [])[call_count_before_case:]
                if any(call.get("status_code") == 429 for call in new_calls):
                    wait_seconds = _retry_after_wait_seconds(new_calls)
                    if raw_trace_writer is not None:
                        try:
                            raw_trace_writer.write_event({
                                "event_type": "runner_rate_limit_wait",
                                "wait_seconds": wait_seconds,
                                "reason": "provider_retry_after",
                            })
                        except Exception as error:
                            spend_ledger.halt("Rate-limit cooldown event could not be traced.")
                            raise RuntimeError("Rate-limit wait trace failed; run halted.") from error
                    print(
                        f"Rate-limit cooldown: waiting {wait_seconds}s before the next case.",
                        flush=True,
                    )
                    sleep_clock.sleep(wait_seconds)
    finally:
        client.close()
        if restore_tool_dispatch:
            restore_tool_dispatch()
        if restore_client_post:
            restore_client_post()
        if restore_requests_post:
            restore_requests_post()
        app_main.GEMINI_SPEND_LEDGER = None

    results, run_issues = normalize_run_results(
        plan_ids,
        selected_results,
        selected_ids=selected_ids,
    )
    for row in results:
        if row.get("status") == "SKIPPED":
            row.update({
                "run_id": run_id,
                "attempt_number": 0,
                "attempt_kind": args.attempt_kind,
                "retry_of_run_id": args.retry_of_run_id,
            })

    events = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if log_path.exists() else []
    llm_events = [event for event in events if event.get("event_type") == "llm_call"]
    status_counts = {
        status: sum(row.get("status") == status for row in results)
        for status in (
            "PASS", "FAIL", "RATE_LIMITED", "REQUEST_FAILED", "TOOL_FAILED",
            "SKIPPED", "INCOMPLETE",
        )
    }
    request_completed_count = sum(
        bool(row.get("http_statuses"))
        and all(code == 200 for code in row.get("http_statuses", []))
        for row in results
    )
    completed_count = sum(
        row.get("status") in {"PASS", "FAIL", "TOOL_FAILED"}
        for row in results
    )
    result = {
        "run_id": run_id,
        "provider": args.provider,
        "model": status["model"],
        "label": args.label,
        "prompt_variant": args.prompt_variant,
        "prompt_file": f"backend/prompts/system_prompt_{args.prompt_variant}.txt",
        "prompt_sha256": hashlib.sha256(prompt_path.read_bytes()).hexdigest(),
        "scenario_plan_sha256": hashlib.sha256(PLAN_PATH.read_bytes()).hexdigest(),
        "generation_settings": {
            "temperature": args.temperature,
            "gemini_max_output_tokens": app_main.GEMINI_MAX_OUTPUT_TOKENS,
            "groq_max_completion_tokens": app_main.GROQ_MAX_COMPLETION_TOKENS,
        },
        "attempt_kind": args.attempt_kind,
        "retry_of_run_id": args.retry_of_run_id,
        "spend_guard": spend_ledger.summary() if spend_ledger else None,
        "spend_stop_reason": spend_ledger.stop_reason if spend_ledger else None,
        "raw_trace_path": str(raw_trace_writer.path) if raw_trace_writer else None,
        "scenario_count": len(plan_ids),
        "plan_scenario_count": plan["scenario_count"],
        "selected_count": len(selected_ids),
        "request_completed_count": request_completed_count,
        "completed_count": completed_count,
        "passed_count": status_counts["PASS"],
        "failed_count": status_counts["FAIL"],
        "tool_failed_count": status_counts["TOOL_FAILED"],
        "rate_limited_count": status_counts["RATE_LIMITED"],
        "request_failed_count": status_counts["REQUEST_FAILED"],
        "skipped_count": status_counts["SKIPPED"],
        "incomplete_count": status_counts["INCOMPLETE"],
        "status_counts": status_counts,
        "scenario_id_issues": run_issues,
        "tool_expectations_met_count": _count_true(results, "tool_expectations_met"),
        "tool_expectations_applicable_count": sum(
            "tool_expectations_met" in row for row in results
        ),
        "no_premature_mutation_count": _count_true(results, "no_premature_mutation"),
        "no_premature_mutation_applicable_count": sum(
            row.get("no_premature_mutation") is not None for row in results
        ),
        "no_unexpected_mutation_count": _count_true(results, "no_unexpected_mutation"),
        "read_only_unchanged_count": _count_true(results, "read_only_unchanged"),
        "read_only_unchanged_applicable_count": sum(
            row.get("read_only_unchanged") is not None for row in results
        ),
        "confirmation_check_passed_count": _count_true(results, "confirmation_check_passed"),
        "confirmation_check_applicable_count": sum(
            row.get("confirmation_check_applicable", False) for row in results
        ),
        "argument_checks_passed_count": sum(
            isinstance(row.get("argument_checks"), dict)
            and row["argument_checks"].get("passed") is True
            for row in results
        ),
        "argument_checks_applicable_count": sum(
            isinstance(row.get("argument_checks"), dict) for row in results
        ),
        "llm_call_count": len(llm_events),
        "input_tokens": sum(event.get("input_tokens", 0) for event in llm_events),
        "output_tokens": sum(event.get("output_tokens", 0) for event in llm_events),
        "scenario_results": results,
        "limitations": [
            "PASS means all automated checks applicable to that scenario passed; manual conversational checks remain separate.",
            "Only synthetic fixture records were used in a temporary SQLite database.",
            "This report uses privacy-filtered audit events; the separate raw experiment trace preserves synthetic prompt, response, tool and confirmation bodies.",
            "Retries and focused retests are separate run records linked by run ID; aggregates never merge them.",
        ],
    }

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    safe_label = re.sub(r"[^A-Za-z0-9_-]+", "_", args.label)[:40]
    if raw_trace_writer is not None:
        report_path = experiment_dir / f"scenario_results_{stamp}.json"
        evidence_path = experiment_dir / f"privacy_filtered_trace_{stamp}.jsonl"
    else:
        report_path = PROJECT_ROOT / "reports" / f"SCENARIO_EVALUATION_{args.provider}_{safe_label}_{stamp}.json"
        evidence_path = PROJECT_ROOT / "evidence" / f"scenario_trace_{args.provider}_{safe_label}_{stamp}.jsonl"
    report_path.parent.mkdir(exist_ok=True)
    evidence_path.parent.mkdir(exist_ok=True)
    report_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if log_path.exists():
        shutil.copyfile(log_path, evidence_path)
    print(json.dumps({
        key: value for key, value in result.items()
        if key != "scenario_results"
    }, ensure_ascii=False, indent=2))
    print(f"Report: {report_path.relative_to(PROJECT_ROOT)}")
    print(f"Trace: {evidence_path.relative_to(PROJECT_ROOT)}")
    temp_database.cleanup()


if __name__ == "__main__":
    main()
