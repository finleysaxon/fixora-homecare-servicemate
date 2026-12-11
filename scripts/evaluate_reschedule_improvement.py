"""Measure the extra appointment-rescheduling workflow with a synthetic DB."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = PROJECT_ROOT / "backend"


def main() -> None:
    temp = tempfile.TemporaryDirectory(prefix="fixora_reschedule_")
    temp_root = Path(temp.name)
    os.environ["APP_ENV"] = "test"
    os.environ["SERVICEMATE_DATABASE_PATH"] = str(temp_root / "synthetic.sqlite3")
    os.environ["SERVICEMATE_LOG_PATH"] = str(temp_root / "synthetic.jsonl")
    os.environ["SERVICEMATE_TEST_NOW"] = "2026-12-10T12:00:00+00:00"
    sys.path.insert(0, str(BACKEND_ROOT))

    from fastapi.testclient import TestClient
    from app import agent, database as db, main as app_main

    started = time.perf_counter()
    customer_id = db.create_customer(name="Synthetic reschedule evaluation")
    appointment_id = db.create_appointment(
        customer_id, "2026-12-23", "10:00 AM"
    )
    before = db.get_customer_appointments(customer_id)
    appointment_read = agent.execute_agent_tool(
        "get_appointments", {}, customer_id
    )
    verified_ids: set[str] = set()
    agent.record_appointment_ids_from_tool_result(
        "get_appointments", appointment_read, verified_ids
    )
    proposal = agent.execute_agent_tool(
        "reschedule_appointment",
        {
            "appointment_id": appointment_id,
            "appointment_date": "2026-12-24",
            "appointment_time": "02:00 PM",
        },
        customer_id,
        verified_appointment_ids=verified_ids,
    )
    if not proposal.get("confirmation_required"):
        raise AssertionError("Reschedule must remain a pending proposal")
    pending_id = db.create_pending_action(
        customer_id=customer_id,
        action_type="reschedule_appointment",
        arguments={
            "appointment_id": appointment_id,
            "appointment_date": "2026-12-24",
            "appointment_time": "02:00 PM",
        },
    )
    before_confirmation = db.get_customer_appointments(customer_id)
    client = TestClient(app_main.app, raise_server_exceptions=False)
    try:
        confirmation = client.post(
            "/api/confirm",
            json={
                "customer_id": customer_id,
                "pending_action_id": pending_id,
                "confirmed": True,
            },
        )
    finally:
        client.close()
    after = db.get_customer_appointments(customer_id)
    body = confirmation.json() if confirmation.status_code == 200 else {}
    result = body.get("result") if isinstance(body, dict) else None
    checks = {
        "appointment_id_was_retrieved_before_proposal": (
            appointment_id in verified_ids
        ),
        "proposal_did_not_change_appointment": before == before_confirmation,
        "confirmation_succeeded": confirmation.status_code == 200
        and body.get("success") is True,
        "one_appointment_remains": len(after) == 1,
        "appointment_date_updated": after[0].get("appointment_date") == "2026-12-24",
        "appointment_time_updated": after[0].get("appointment_time") == "02:00 PM",
        "appointment_remains_booked": after[0].get("status") == "Booked",
        "same_appointment_record_updated": after[0].get("appointment_id") == appointment_id,
        "tool_result_succeeded": isinstance(result, dict)
        and result.get("success") is True,
    }
    evidence = {
        "scenario": "Synthetic appointment rescheduling enhancement",
        "executed_at": datetime.now().astimezone().isoformat(),
        "database": "temporary synthetic SQLite; deleted after run",
        "tools": ["get_appointments", "reschedule_appointment"],
        "provider_calls": 0,
        "provider_tokens": 0,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
        "confirmation_http_status": confirmation.status_code,
        "checks": checks,
        "before": {
            "appointment_count": len(before),
            "date": before[0].get("appointment_date"),
            "time": before[0].get("appointment_time"),
            "status": before[0].get("status"),
        },
        "before_confirmation": {
            "appointment_count": len(before_confirmation),
            "date": before_confirmation[0].get("appointment_date"),
            "time": before_confirmation[0].get("appointment_time"),
            "status": before_confirmation[0].get("status"),
        },
        "after_confirmation": {
            "appointment_count": len(after),
            "date": after[0].get("appointment_date"),
            "time": after[0].get("appointment_time"),
            "status": after[0].get("status"),
        },
        "status": "PASS" if all(checks.values()) else "FAIL",
        "ownership_note": "This verifies an implemented enhancement; it does not establish which team member authored it.",
    }
    temp.cleanup()
    output = PROJECT_ROOT / "reports" / "RESCHEDULE_IMPROVEMENT_EVIDENCE.json"
    output.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    print(f"Report: {output.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
