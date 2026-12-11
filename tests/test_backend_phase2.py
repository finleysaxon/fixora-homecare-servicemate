"""Offline confirmation recovery, tool dispatch, and isolation checks."""

import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app import agent_tools, audit_log, database as db, main
from app.agent import TOOL_REGISTRY, execute_agent_tool

client = TestClient(main.app)


def make_customer(name="Phase 2 synthetic customer"):
    return db.create_customer(name=name)


def make_pending(customer_id, action_type="create_repair_request", arguments=None):
    return db.create_pending_action(
        customer_id,
        action_type,
        arguments or {
            "appliance": "Refrigerator",
            "problem": "Not cooling",
            "urgency": "Normal",
        },
    )


def test_confirmation_and_receipt_commit_together_and_replay_returns_result():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)
    first = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert first.status_code == 200
    result = first.json()["result"]

    with db.get_connection() as connection:
        pending = connection.execute(
            "SELECT status, result_json FROM pending_actions WHERE pending_action_id = ?",
            (pending_id,),
        ).fetchone()
        receipt = connection.execute(
            "SELECT * FROM idempotency_records WHERE idempotency_key = ?",
            (f"pending-action:{pending_id}",),
        ).fetchone()
    assert pending["status"] == "confirmed"
    assert json.loads(pending["result_json"]) == result
    assert receipt is not None
    assert json.loads(receipt["result_json"]) == result
    assert len(db.get_customer_repairs(customer_id)) == 1

    replay = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert replay.status_code == 409
    assert replay.json()["detail"]["status"] == "confirmed"
    assert replay.json()["detail"]["result"] == result
    assert len(db.get_customer_repairs(customer_id)) == 1


def test_lost_confirmation_response_can_be_retrieved_without_reexecution():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)
    # Ignore the successful response to model a client disconnect after commit.
    client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })

    recovered = client.get(
        f"/api/customers/{customer_id}/pending-actions/{pending_id}"
    )
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "confirmed"
    assert recovered.json()["result"]["request_id"].startswith("REP_")
    assert "arguments" not in recovered.json()

    retry = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert retry.status_code == 409
    assert retry.json()["detail"]["result"] == recovered.json()["result"]
    assert len(db.get_customer_repairs(customer_id)) == 1


def test_receipt_reconciles_processing_state_without_repeating_write():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)
    assert db.claim_pending_action(pending_id, customer_id, "reconcile-worker")
    result = {
        "success": True,
        "request_id": "REP_SYNTHETIC_RECEIPT",
        "status": "Submitted",
        "message": "Repair request successfully created.",
    }

    with db.get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        result["request_id"] = db.create_repair_request(
            customer_id,
            "Oven",
            "No heat",
            connection=connection,
        )
        connection.execute(
            """
            INSERT INTO idempotency_records (
                idempotency_key, customer_id, operation,
                result_record_id, created_at, result_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                f"pending-action:{pending_id}", customer_id,
                "create_repair_request", result["request_id"],
                db.current_timestamp(), json.dumps(result),
            ),
        )

    recovered = db.recover_processing_pending_action(pending_id, customer_id)
    assert recovered == {"status": "confirmed", "result": result}
    assert db.get_pending_action(pending_id, customer_id)["status"] == "confirmed"
    assert len(db.get_customer_repairs(customer_id)) == 1


def test_legacy_processing_action_is_not_retried_automatically():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)
    with db.get_connection() as connection:
        connection.execute(
            "UPDATE pending_actions SET status = 'processing' WHERE pending_action_id = ?",
            (pending_id,),
        )

    response = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert response.status_code == 409
    assert response.json()["detail"]["status"] == "manual_review"
    assert db.get_customer_repairs(customer_id) == []
    status = client.get(
        f"/api/customers/{customer_id}/pending-actions/{pending_id}"
    )
    assert status.json()["status"] == "manual_review"


def test_application_restart_recovers_stale_atomic_claim_from_temp_database(tmp_path):
    isolated_db = tmp_path / "restart-only.db"
    isolated_log = tmp_path / "restart-only.jsonl"
    state_file = tmp_path / "restart-state.json"
    environment = os.environ.copy()
    environment["SERVICEMATE_DATABASE_PATH"] = str(isolated_db)
    environment["SERVICEMATE_LOG_PATH"] = str(isolated_log)
    environment["PYTHONPATH"] = (
        str(PROJECT_ROOT / "backend")
        + os.pathsep
        + environment.get("PYTHONPATH", "")
    )

    before_restart = (
        "import json, os; from pathlib import Path; "
        "from app import database as db; "
        "customer_id=db.create_customer(name='Restart synthetic'); "
        "pending_id=db.create_pending_action(customer_id, "
        "'create_repair_request', {'appliance':'Oven','problem':'No heat','urgency':'Normal'}); "
        "assert db.claim_pending_action(pending_id, customer_id, 'stopped-process'); "
        "connection=db.get_connection(); "
        "connection.execute('UPDATE pending_actions SET processing_started_at = ? WHERE pending_action_id = ?', "
        "('2000-01-01T00:00:00+00:00', pending_id)); connection.commit(); connection.close(); "
        f"Path({str(state_file)!r}).write_text(json.dumps({{'customer_id': customer_id, 'pending_id': pending_id}})); "
        "interrupted=db.get_connection(); interrupted.execute('BEGIN IMMEDIATE'); "
        "db.create_repair_request(customer_id, 'Oven', 'No heat', connection=interrupted); "
        "os._exit(0)"
    )
    subprocess.run(
        [sys.executable, "-c", before_restart],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        timeout=45,
        capture_output=True,
        text=True,
    )
    state = json.loads(state_file.read_text(encoding="utf-8"))

    after_restart = (
        "import json; from fastapi.testclient import TestClient; "
        "from app import database as db, main; client=TestClient(main.app); "
        f"customer_id={state['customer_id']!r}; pending_id={state['pending_id']!r}; "
        "queue=client.get(f'/api/customers/{customer_id}/pending-actions').json(); "
        "response=client.post('/api/confirm', json={'customer_id':customer_id, "
        "'pending_action_id':pending_id, 'confirmed':True}); "
        "connection=db.get_connection(); "
        "repair_count=connection.execute('SELECT COUNT(*) FROM repair_requests WHERE customer_id = ?', (customer_id,)).fetchone()[0]; "
        "receipt_count=connection.execute('SELECT COUNT(*) FROM idempotency_records WHERE idempotency_key = ?', (f'pending-action:{pending_id}',)).fetchone()[0]; "
        "connection.close(); "
        "print(json.dumps({'queue_status':queue['pending_actions'][0]['status'], "
        "'confirmation_status':response.json().get('status'), 'repair_count':repair_count, "
        "'receipt_count':receipt_count}))"
    )
    restarted = subprocess.run(
        [sys.executable, "-c", after_restart],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        timeout=45,
        capture_output=True,
        text=True,
    )
    outcome = json.loads(restarted.stdout.strip().splitlines()[-1])
    assert outcome == {
        "queue_status": "pending",
        "confirmation_status": "confirmed",
        "repair_count": 1,
        "receipt_count": 1,
    }


def test_concurrent_confirmations_cannot_duplicate_a_write():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)

    def confirm_once(_):
        return client.post("/api/confirm", json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        })

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(confirm_once, range(2)))

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert len(db.get_customer_repairs(customer_id)) == 1
    with db.get_connection() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM idempotency_records WHERE idempotency_key = ?",
            (f"pending-action:{pending_id}",),
        ).fetchone()[0] == 1


def test_all_confirmable_operations_commit_once_with_receipts():
    customer_id = make_customer()
    cancel_id = db.create_appointment(
        customer_id,
        (date.today() + timedelta(days=5)).isoformat(),
        "10:00 AM",
    )
    reschedule_id = db.create_appointment(
        customer_id,
        (date.today() + timedelta(days=6)).isoformat(),
        "11:00 AM",
    )
    db.save_customer_memory(customer_id, "old_preference", "Morning")
    cases = [
        ("create_repair_request", {
            "appliance": "Washer", "problem": "No drain", "urgency": "Normal",
        }),
        ("book_appointment", {
            "appointment_date": (date.today() + timedelta(days=9)).isoformat(),
            "appointment_time": "01:00 PM",
        }),
        ("reschedule_appointment", {
            "appointment_id": reschedule_id,
            "appointment_date": (date.today() + timedelta(days=10)).isoformat(),
            "appointment_time": "02:00 PM",
        }),
        ("cancel_appointment", {"appointment_id": cancel_id}),
        ("submit_warranty_enquiry", {"appliance": "Dishwasher"}),
        ("save_customer_memory", {
            "memory_key": "preferred_contact", "memory_value": "SMS",
        }),
        ("forget_customer_memory", {"memory_key": "old_preference"}),
    ]

    for action_type, arguments in cases:
        pending_id = make_pending(customer_id, action_type, arguments)
        response = client.post("/api/confirm", json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        })
        assert response.status_code == 200, (action_type, response.text)
        assert response.json()["status"] == "confirmed"
        assert response.json()["result"]["success"] is True
        replay = client.post("/api/confirm", json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        })
        assert replay.status_code == 409
        assert db.get_pending_action(pending_id, customer_id)["status"] == "confirmed"

    with db.get_connection() as connection:
        receipt_count = connection.execute(
            "SELECT COUNT(*) FROM idempotency_records WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()[0]
    assert receipt_count == len(cases)
    assert len(db.get_customer_repairs(customer_id)) == 1
    assert len(db.get_customer_appointments(customer_id)) == 3
    assert len(db.get_customer_warranty_enquiries(customer_id)) == 1
    memories = {
        item["memory_key"]: item["memory_value"]
        for item in db.get_customer_memory(customer_id)
    }
    assert memories == {"preferred_contact": "SMS"}


def test_all_13_tool_schemas_reject_missing_and_invalid_arguments():
    customer_id = make_customer()
    appointment_id = db.create_appointment(
        customer_id,
        (date.today() + timedelta(days=5)).isoformat(),
        "10:00 AM",
    )
    valid_arguments = {
        "get_customer_overview": {},
        "get_repair_requests": {},
        "get_appointments": {},
        "get_warranty_enquiries": {},
        "check_business_rule": {
            "rule_name": "appointment_cancellation",
            "session_date": date.today().isoformat(),
        },
        "create_repair_request": {
            "appliance": "Washer", "problem": "No drain", "urgency": "Normal",
        },
        "book_appointment": {
            "appointment_date": (date.today() + timedelta(days=8)).isoformat(),
            "appointment_time": "02:00 PM",
        },
        "submit_warranty_enquiry": {"appliance": "Oven"},
        "remember_customer_information": {
            "memory_key": "preferred_contact", "memory_value": "Email",
        },
        "cancel_appointment": {"appointment_id": appointment_id},
        "reschedule_appointment": {
            "appointment_id": appointment_id,
            "appointment_date": (date.today() + timedelta(days=9)).isoformat(),
            "appointment_time": "03:00 PM",
        },
        "forget_customer_information": {"memory_key": "preferred_contact"},
        "recall_customer_information": {},
    }
    assert set(valid_arguments) == set(TOOL_REGISTRY)

    for tool_name, definition in TOOL_REGISTRY.items():
        properties = definition["parameters"].get("properties", {})
        required = definition["parameters"].get("required", [])
        if required:
            missing = dict(valid_arguments[tool_name])
            missing.pop(required[0])
        else:
            missing = {"unexpected_nested": {"private": "ARGUMENT_SENTINEL_994a"}}
        missing_result = execute_agent_tool(
            tool_name, missing, customer_id, {appointment_id}
        )
        assert missing_result["success"] is False, (tool_name, missing_result)

        invalid = dict(valid_arguments[tool_name])
        enum_field = next(
            (key for key, schema in properties.items() if schema.get("enum")),
            None,
        )
        if enum_field:
            invalid[enum_field] = "invalid-enum-value"
        elif required:
            invalid[required[0]] = None
        else:
            invalid["unexpected_nested"] = {"private": "ARGUMENT_SENTINEL_994a"}
        invalid_result = execute_agent_tool(
            tool_name, invalid, customer_id, {appointment_id}
        )
        assert invalid_result["success"] is False, (tool_name, invalid_result)
        assert "ARGUMENT_SENTINEL_994a" not in json.dumps(invalid_result)

    assert db.get_customer_repairs(customer_id) == []
    assert len(db.get_customer_appointments(customer_id)) == 1
    assert db.get_customer_warranty_enquiries(customer_id) == []
    assert db.get_customer_memory(customer_id) == []


def test_customer_records_and_pending_actions_are_isolated():
    owner_id = make_customer("Synthetic isolation owner")
    other_id = make_customer("Synthetic isolation other")
    private_value = "ISOLATION_SENTINEL_B_1c9e"
    db.create_repair_request(
        other_id, "Washer", private_value, description=private_value,
    )
    other_appointment = db.create_appointment(
        other_id,
        (date.today() + timedelta(days=4)).isoformat(),
        "10:00 AM",
        address=private_value,
    )
    db.create_warranty_enquiry(
        other_id, "Washer", serial_number=private_value,
    )
    db.save_customer_memory(other_id, "private_note", private_value)
    other_pending = make_pending(
        other_id,
        arguments={
            "appliance": "Washer", "problem": private_value, "urgency": "Normal",
        },
    )
    owner_pending = make_pending(owner_id)

    endpoints = (
        "repairs", "appointments", "warranties", "pending-actions",
    )
    for endpoint in endpoints:
        response = client.get(f"/api/customers/{owner_id}/{endpoint}")
        assert response.status_code == 200
        assert private_value not in response.text
        assert other_appointment not in response.text
        assert other_pending not in response.text

    queue = client.get(
        f"/api/customers/{owner_id}/pending-actions"
    ).json()["pending_actions"]
    assert [action["pending_action_id"] for action in queue] == [owner_pending]
    tool_results = [
        execute_agent_tool("get_repair_requests", {}, owner_id),
        execute_agent_tool("get_appointments", {}, owner_id),
        execute_agent_tool("get_warranty_enquiries", {}, owner_id),
        execute_agent_tool("recall_customer_information", {}, owner_id),
        execute_agent_tool("get_customer_overview", {}, owner_id),
    ]
    assert all(private_value not in json.dumps(item) for item in tool_results)
    assert all(other_appointment not in json.dumps(item) for item in tool_results)

    cross_customer = client.post("/api/confirm", json={
        "customer_id": owner_id,
        "pending_action_id": other_pending,
        "confirmed": True,
    })
    assert cross_customer.status_code == 404
    assert db.get_pending_action(other_pending, other_id)["status"] == "pending"


def test_database_exception_values_are_not_returned_or_written_to_logs(monkeypatch):
    customer_id = make_customer()
    secret = "NESTED_EXCEPTION_SENTINEL_2ad9"

    def fail_lookup(_customer_id):
        raise sqlite3.DatabaseError(secret)

    monkeypatch.setattr(db, "get_customer_repairs", fail_lookup)
    result = execute_agent_tool("get_repair_requests", {}, customer_id)
    assert result["success"] is False
    assert secret not in json.dumps(result)
    audit_log.record_tool_call(
        trace_id="phase2-nested-error",
        tool_name="get_repair_requests",
        customer_id=customer_id,
        arguments={"filters": {"contact": secret}},
        result=result,
    )
    log_contents = Path(os.environ["SERVICEMATE_LOG_PATH"]).read_text(
        encoding="utf-8"
    )
    assert secret not in log_contents


def test_receipt_database_error_rolls_back_business_write(monkeypatch):
    customer_id = make_customer()
    pending_id = make_pending(customer_id)

    def fail_receipt(*_args, **_kwargs):
        raise sqlite3.OperationalError("DB_FAILURE_SENTINEL_5b21")

    monkeypatch.setattr(db, "finalize_confirmed_pending_action", fail_receipt)
    response = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert response.status_code == 500
    assert "DB_FAILURE_SENTINEL_5b21" not in response.text
    assert db.get_customer_repairs(customer_id) == []
    assert db.get_pending_action(pending_id, customer_id)["status"] == "failed"
    with db.get_connection() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM idempotency_records WHERE idempotency_key = ?",
            (f"pending-action:{pending_id}",),
        ).fetchone()[0] == 0


def test_agent_tool_database_failure_becomes_safe_failed_outcome(monkeypatch):
    customer_id = make_customer()
    pending_id = make_pending(customer_id)

    def fail_write(*_args, **_kwargs):
        raise sqlite3.OperationalError("TOOL_FAILURE_SENTINEL_8d44")

    monkeypatch.setattr(agent_tools.db, "create_repair_request", fail_write)
    response = client.post("/api/confirm", json={
        "customer_id": customer_id,
        "pending_action_id": pending_id,
        "confirmed": True,
    })
    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert "TOOL_FAILURE_SENTINEL_8d44" not in response.text
    assert db.get_customer_repairs(customer_id) == []
    assert db.get_pending_action(pending_id, customer_id)["status"] == "failed"


def test_foreign_key_rollback_and_connection_cleanup():
    customer_id = make_customer()
    connection = db.get_connection()
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    connection.execute("BEGIN IMMEDIATE")
    db.create_repair_request(
        customer_id,
        "Dryer",
        "Synthetic rollback case",
        connection=connection,
    )
    connection.rollback()
    connection.close()
    try:
        connection.execute("SELECT 1")
        assert False, "Explicitly closed connection remained usable."
    except sqlite3.ProgrammingError:
        pass
    assert db.get_customer_repairs(customer_id) == []

    with db.get_connection() as managed_connection:
        managed_connection.execute("SELECT 1").fetchone()
    try:
        managed_connection.execute("SELECT 1")
        assert False, "Context-managed connection remained open."
    except sqlite3.ProgrammingError:
        pass


def test_additive_schema_migration_adds_recovery_and_receipt_fields(tmp_path, monkeypatch):
    legacy_path = tmp_path / "legacy-schema.db"
    connection = sqlite3.connect(legacy_path)
    connection.executescript(
        """
        CREATE TABLE customers (
            customer_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE idempotency_records (
            idempotency_key TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            operation TEXT NOT NULL,
            result_record_id TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE pending_actions (
            pending_action_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            action_type TEXT NOT NULL,
            arguments_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            result_json TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );
        """
    )
    connection.close()
    monkeypatch.setattr(db, "DATABASE_PATH", legacy_path)

    db.initialize_database()

    with db.get_connection() as migrated:
        receipt_columns = {
            row["name"] for row in migrated.execute(
                "PRAGMA table_info(idempotency_records)"
            )
        }
        pending_columns = {
            row["name"] for row in migrated.execute(
                "PRAGMA table_info(pending_actions)"
            )
        }
        assert "result_json" in receipt_columns
        assert {
            "processing_started_at", "processing_owner", "execution_version"
        } <= pending_columns
        assert migrated.execute("PRAGMA foreign_key_check").fetchall() == []

