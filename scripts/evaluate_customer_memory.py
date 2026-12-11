"""Run a three-session memory evaluation in fresh processes and a temp DB."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SESSION_DATES = {
    "session_1": "2026-12-01",
    "session_2": "2026-12-03",
    "session_3": "2026-12-05",
}


def _confirm_memory_action(
    *,
    customer_id: str,
    tool_name: str,
    arguments: dict[str, str],
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from app import database as db
    from app.agent import execute_agent_tool
    from app.main import app

    prepared = execute_agent_tool(tool_name, arguments, customer_id)
    if not prepared.get("confirmation_required"):
        raise AssertionError(f"{tool_name} did not require confirmation")

    action_type = prepared["action_type"]
    pending_id = db.create_pending_action(
        customer_id=customer_id,
        action_type=action_type,
        arguments=prepared["proposed_arguments"],
    )
    response = TestClient(app).post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    if response.status_code != 200:
        raise AssertionError(
            f"Confirmation failed: HTTP {response.status_code}"
        )
    return response.json()


def _run_session(session: str, customer_id: str | None) -> dict[str, Any]:
    from app import database as db
    from app.agent_tools import recall_customer_information
    from app.audit_log import pseudonymize
    from app.main import _build_system_instruction

    session_date = SESSION_DATES[session]
    process_id = os.getpid()

    if session == "session_1":
        customer_id = db.create_customer(
            name="Synthetic Memory Evaluation Customer"
        )
        second_customer = db.create_customer(
            name="Synthetic Memory Separation Check"
        )
        before = recall_customer_information(customer_id)["memories"]
        if before:
            raise AssertionError("A new evaluation customer already had memories")

        confirmation = _confirm_memory_action(
            customer_id=customer_id,
            tool_name="remember_customer_information",
            arguments={
                "memory_key": "preferred_contact",
                "memory_value": "SMS",
            },
        )
        after = recall_customer_information(customer_id)["memories"]
        other_customer_memories = recall_customer_information(second_customer)["memories"]
        if len(after) != 1 or after[0]["memory_value"] != "SMS":
            raise AssertionError("Confirmed memory was not saved")
        if not after[0]["updated_at"].startswith(session_date):
            raise AssertionError("Session 1 did not store its scenario date")
        if other_customer_memories:
            raise AssertionError("Memory leaked into another customer record")
        return {
            "session": session,
            "scenario_date": session_date,
            "process_id": process_id,
            "customer_ref": pseudonymize(customer_id),
            "confirmation_status": confirmation["status"],
            "memory_before_confirmation": before,
            "memory_after_confirmation": after,
            "other_customer_memory_count": len(other_customer_memories),
            "customer_id_for_next_session": customer_id,
        }

    if not customer_id:
        raise AssertionError("Later sessions require the prior synthetic customer")

    recalled = recall_customer_information(customer_id)["memories"]
    prompt_before_action = _build_system_instruction(recalled)

    if session == "session_2":
        if not any(
            item["memory_key"] == "preferred_contact"
            and item["memory_value"] == "SMS"
            for item in recalled
        ):
            raise AssertionError("Session 2 did not recall session 1's value")

        confirmation = _confirm_memory_action(
            customer_id=customer_id,
            tool_name="remember_customer_information",
            arguments={
                "memory_key": "preferred_contact",
                "memory_value": "Phone",
            },
        )
        after = recall_customer_information(customer_id)["memories"]
        matching = [
            item for item in after
            if item["memory_key"] == "preferred_contact"
        ]
        prompt_after_action = _build_system_instruction(after)
        if len(matching) != 1 or matching[0]["memory_value"] != "Phone":
            raise AssertionError("Changed preference did not replace old value")
        if not matching[0]["updated_at"].startswith(session_date):
            raise AssertionError("Session 2 did not store its scenario date")
        if "SMS" in prompt_after_action or "Phone" not in prompt_after_action:
            raise AssertionError("Updated memory prompt has stale or missing value")
        return {
            "session": session,
            "scenario_date": session_date,
            "process_id": process_id,
            "customer_ref": pseudonymize(customer_id),
            "recalled_before_action": recalled,
            "old_value_present_in_context": "SMS" in prompt_before_action,
            "confirmation_status": confirmation["status"],
            "memory_after_confirmation": after,
            "old_value_present_after_update": "SMS" in prompt_after_action,
            "new_value_present_after_update": "Phone" in prompt_after_action,
        }

    if session == "session_3":
        if not any(
            item["memory_key"] == "preferred_contact"
            and item["memory_value"] == "Phone"
            for item in recalled
        ):
            raise AssertionError("Session 3 did not recall the updated value")

        confirmation = _confirm_memory_action(
            customer_id=customer_id,
            tool_name="forget_customer_information",
            arguments={"memory_key": "preferred_contact"},
        )
        after = recall_customer_information(customer_id)["memories"]
        prompt_after_action = _build_system_instruction(after)
        if any(item["memory_key"] == "preferred_contact" for item in after):
            raise AssertionError("Forgotten preference remains stored")
        if "Phone" in prompt_after_action:
            raise AssertionError("Forgotten preference remains in prompt context")
        return {
            "session": session,
            "scenario_date": session_date,
            "process_id": process_id,
            "customer_ref": pseudonymize(customer_id),
            "recalled_before_action": recalled,
            "old_value_present_before_forget": "Phone" in prompt_before_action,
            "confirmation_status": confirmation["status"],
            "memory_after_confirmation": after,
            "forgotten_value_present_after_confirmation": "Phone" in prompt_after_action,
        }

    raise AssertionError(f"Unknown session {session}")


def _child_main(args: argparse.Namespace) -> None:
    if not os.getenv("SERVICEMATE_DATABASE_PATH"):
        raise SystemExit("Child session requires an isolated database path")
    result = _run_session(args.session, args.customer_id)
    print(json.dumps(result, ensure_ascii=False))


def _run_child(
    session: str,
    customer_id: str | None,
    env: dict[str, str],
) -> dict[str, Any]:
    session_env = env.copy()
    session_env["APP_ENV"] = "test"
    session_env["SERVICEMATE_TEST_NOW"] = (
        f"{SESSION_DATES[session]}T12:00:00+00:00"
    )
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--session",
        session,
    ]
    if customer_id:
        command.extend(["--customer-id", customer_id])
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        env=session_env,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    return json.loads(completed.stdout.strip().splitlines()[-1])


def _orchestrate() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="fixora_memory_eval_") as tmp:
        temp_path = Path(tmp)
        database_path = temp_path / "memory_eval.sqlite3"
        log_path = temp_path / "memory_eval.jsonl"
        env = os.environ.copy()
        env["SERVICEMATE_DATABASE_PATH"] = str(database_path)
        env["SERVICEMATE_LOG_PATH"] = str(log_path)

        session_1 = _run_child("session_1", None, env)
        customer_id = session_1.pop("customer_id_for_next_session")
        session_2 = _run_child("session_2", customer_id, env)
        session_3 = _run_child("session_3", customer_id, env)

        process_ids = {
            session["process_id"]
            for session in (session_1, session_2, session_3)
        }
        if len(process_ids) != 3:
            raise AssertionError("Each memory session must use a fresh process")

        evaluation = {
            "evaluation": "three-session customer memory",
            "executed_at_utc": datetime.now(timezone.utc).isoformat(),
            "session_dates_are_simulated_scenario_dates": True,
            "isolated_database": True,
            "customer_ref": session_1["customer_ref"],
            "distinct_process_count": len(process_ids),
            "sessions": [session_1, session_2, session_3],
            "summary": {
                "initial_value_saved_after_confirmation": True,
                "same_key_updated_without_duplicate": True,
                "cross_customer_memory_isolation": True,
                "forget_confirmation_removed_value_from_database_and_context": True,
            },
            "trace_event_count": len(log_path.read_text(encoding="utf-8").splitlines()),
        }
        # Keep a byte-for-byte copy of the synthetic, privacy-filtered trace.
        evidence_dir = PROJECT_ROOT / "evidence"
        evidence_dir.mkdir(exist_ok=True)
        (evidence_dir / "memory_sessions_tool_trace.jsonl").write_bytes(
            log_path.read_bytes()
        )
        return evaluation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", choices=sorted(SESSION_DATES))
    parser.add_argument("--customer-id")
    args = parser.parse_args()

    if args.session:
        _child_main(args)
        return

    evaluation = _orchestrate()
    report_path = PROJECT_ROOT / "reports" / "MEMORY_EVALUATION.json"
    report_path.parent.mkdir(exist_ok=True)
    report_path.write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(evaluation, ensure_ascii=False, indent=2))
    print(f"Wrote {report_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))
    main()
