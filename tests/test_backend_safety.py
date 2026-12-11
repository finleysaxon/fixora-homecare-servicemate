import json
import os
import sys
import types
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app import agent_tools, audit_log, database as db, main
from app.agent import TOOL_REGISTRY, execute_agent_tool


client = TestClient(main.app)


def make_customer(name="Safety Test Customer"):
    return db.create_customer(name=name)


def test_pytest_database_and_trace_are_disposable():
    real_database = PROJECT_ROOT / "data" / "fixora.db"
    test_database = Path(db.DATABASE_PATH).resolve()
    assert test_database != real_database.resolve()
    assert test_database.exists()
    assert Path(os.environ["SERVICEMATE_LOG_PATH"]).parent == test_database.parent


def make_pending(customer_id, action_type="create_repair_request", arguments=None):
    return db.create_pending_action(
        customer_id=customer_id,
        action_type=action_type,
        arguments=arguments or {
            "appliance": "Refrigerator",
            "problem": "Not cooling",
            "urgency": "Normal",
        },
    )


def test_pending_approval_is_restored_and_expired_actions_are_hidden():
    customer_id = make_customer()
    active_id = make_pending(customer_id)
    expired_id = make_pending(customer_id)
    with db.get_connection() as connection:
        connection.execute(
            "UPDATE pending_actions SET expires_at = ? WHERE pending_action_id = ?",
            ("2000-01-01T00:00:00+00:00", expired_id),
        )

    response = client.get(
        f"/api/customers/{customer_id}/pending-actions"
    )

    assert response.status_code == 200
    actions = response.json()["pending_actions"]
    assert [action["pending_action_id"] for action in actions] == [active_id]
    assert actions[0]["status"] == "pending"
    assert actions[0]["arguments"]["appliance"] == "Refrigerator"


def test_rejected_action_does_not_change_records_and_cannot_be_replayed():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)

    response = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert db.get_customer_repairs(customer_id) == []
    replay = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert replay.status_code == 409
    assert db.get_customer_repairs(customer_id) == []


def test_confirmed_action_executes_once_and_replay_is_rejected():
    customer_id = make_customer()
    pending_id = make_pending(customer_id)

    response = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"
    assert len(db.get_customer_repairs(customer_id)) == 1

    replay = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert replay.status_code == 409
    assert len(db.get_customer_repairs(customer_id)) == 1
    events = [
        json.loads(line)
        for line in Path(os.environ["SERVICEMATE_LOG_PATH"]).read_text(
            encoding="utf-8"
        ).splitlines()
    ]
    assert any(
        event.get("event_type") == "confirmation"
        and event.get("status") == "not_pending"
        for event in events
    )


def test_confirmation_is_customer_scoped_and_expiry_is_enforced():
    owner_id = make_customer("Owner Customer")
    other_id = make_customer("Other Customer")
    pending_id = make_pending(owner_id)

    cross_customer = client.post(
        "/api/confirm",
        json={
            "customer_id": other_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert cross_customer.status_code == 404
    assert db.get_customer_repairs(owner_id) == []

    with db.get_connection() as connection:
        connection.execute(
            "UPDATE pending_actions SET expires_at = ? WHERE pending_action_id = ?",
            ("2000-01-01T00:00:00+00:00", pending_id),
        )
    expired = client.post(
        "/api/confirm",
        json={
            "customer_id": owner_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert expired.status_code == 409
    assert db.get_customer_repairs(owner_id) == []
    events = [
        json.loads(line)
        for line in Path(os.environ["SERVICEMATE_LOG_PATH"]).read_text(
            encoding="utf-8"
        ).splitlines()
    ]
    assert any(
        event.get("event_type") == "confirmation"
        and event.get("status") == "claim_failed"
        for event in events
    )


def test_confirmed_cancellation_updates_appointment_only_once():
    customer_id = make_customer()
    appointment_id = db.create_appointment(
        customer_id=customer_id,
        appointment_date=(date.today() + timedelta(days=3)).isoformat(),
        appointment_time="10:00 AM",
        address="Private address for test",
    )
    pending_id = make_pending(
        customer_id,
        action_type="cancel_appointment",
        arguments={
            "appointment_id": appointment_id,
            "session_date": date.today().isoformat(),
        },
    )

    response = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert response.status_code == 200
    appointments = db.get_customer_appointments(customer_id)
    assert [item for item in appointments if item["appointment_id"] == appointment_id][0]["status"] == "Cancelled"

    replay = client.post(
        "/api/confirm",
        json={
            "customer_id": customer_id,
            "pending_action_id": pending_id,
            "confirmed": True,
        },
    )
    assert replay.status_code == 409
    appointments = db.get_customer_appointments(customer_id)
    assert len([item for item in appointments if item["status"] == "Cancelled"]) == 1


def test_read_only_tool_propagates_inner_failure():
    result = execute_agent_tool(
        "get_repair_requests",
        {},
        "UNKNOWN_TEST_CUSTOMER",
    )
    assert result["success"] is False
    assert result["result"]["success"] is False


def test_every_registered_tool_routes_with_expected_read_or_confirm_behavior():
    customer_id = make_customer()
    appointment_id = db.create_appointment(
        customer_id=customer_id,
        appointment_date=(date.today() + timedelta(days=5)).isoformat(),
        appointment_time="11:00 AM",
    )
    expected_tools = {
        "get_customer_overview",
        "get_repair_requests",
        "get_appointments",
        "get_warranty_enquiries",
        "check_business_rule",
        "create_repair_request",
        "book_appointment",
        "submit_warranty_enquiry",
        "remember_customer_information",
        "cancel_appointment",
        "reschedule_appointment",
        "forget_customer_information",
        "recall_customer_information",
    }
    assert set(TOOL_REGISTRY) == expected_tools

    listed = execute_agent_tool("get_appointments", {}, customer_id)
    verified_ids = {appointment["appointment_id"] for appointment in listed["result"]["appointments"]}
    assert appointment_id in verified_ids

    cases = {
        "get_customer_overview": {},
        "get_repair_requests": {},
        "get_appointments": {},
        "get_warranty_enquiries": {},
        "check_business_rule": {
            "rule_name": "appointment_cancellation",
            "session_date": date.today().isoformat(),
        },
        "create_repair_request": {
            "appliance": "Washing machine",
            "problem": "Not draining",
            "urgency": "Normal",
        },
        "book_appointment": {
            "appointment_date": (date.today() + timedelta(days=7)).isoformat(),
            "appointment_time": "02:00 PM",
        },
        "submit_warranty_enquiry": {"appliance": "Microwave"},
        "remember_customer_information": {
            "memory_key": "preferred_contact",
            "memory_value": "Email",
        },
        "cancel_appointment": {"appointment_id": appointment_id},
        "reschedule_appointment": {
            "appointment_id": appointment_id,
            "appointment_date": (date.today() + timedelta(days=8)).isoformat(),
            "appointment_time": "03:00 PM",
        },
        "forget_customer_information": {"memory_key": "preferred_contact"},
        "recall_customer_information": {},
    }

    for tool_name, arguments in cases.items():
        result = execute_agent_tool(
            tool_name,
            arguments,
            customer_id,
            verified_appointment_ids=verified_ids,
        )
        assert result["success"] is True, (tool_name, result)
        if TOOL_REGISTRY[tool_name]["read_only"]:
            assert result["read_only"] is True
            assert result.get("confirmation_required") is not True
        else:
            assert result["confirmation_required"] is True

    assert db.get_customer_repairs(customer_id) == []
    assert len(db.get_customer_appointments(customer_id)) == 1
    assert db.get_customer_warranty_enquiries(customer_id) == []
    assert db.get_customer_memory(customer_id) == []


def test_jsonl_and_database_tool_logs_redact_customer_values():
    customer_id = make_customer()
    private_values = [
        "private@example.invalid",
        "555-010-9876",
        "221 Hidden Street",
        "personal note about a medical condition",
        "2027-01-01",
        "02:15 PM",
    ]
    event_id = audit_log.record_tool_call(
        trace_id="trace-safety-01",
        tool_name="book_appointment",
        customer_id=customer_id,
        arguments={
            "email": private_values[0],
            "phone": private_values[1],
            "address": private_values[2],
            "description": private_values[3],
            "appointment_date": private_values[4],
            "appointment_time": private_values[5],
        },
        result={"success": True, "message": "Private completion detail"},
    )
    assert event_id

    log_path = Path(os.environ["SERVICEMATE_LOG_PATH"])
    event_text = log_path.read_text(encoding="utf-8")
    event = json.loads(event_text.splitlines()[-1])
    assert event["event_type"] == "tool_call"
    assert event["tool_name"] == "book_appointment"
    assert event["customer_ref"] == audit_log.pseudonymize(customer_id)
    assert event["argument_names"] == [
        "address", "appointment_date", "appointment_time", "description", "email", "phone"
    ]
    assert all(value not in event_text for value in private_values)
    assert "Private completion detail" not in event_text

    database_log_id = db.log_tool_call(
        tool_name="book_appointment",
        customer_id=customer_id,
        status="failed",
        input_data={
            "address": private_values[2],
            "email": private_values[0],
            "appointment_date": private_values[4],
            "appointment_time": private_values[5],
        },
        error_message=private_values[3],
    )
    with db.get_connection() as connection:
        database_log = connection.execute(
            "SELECT * FROM tool_logs WHERE log_id = ?", (database_log_id,)
        ).fetchone()
    serialized = " ".join(str(database_log[column]) for column in database_log.keys())
    assert database_log["customer_id"] == audit_log.pseudonymize(customer_id)
    assert "Operation failed" == database_log["error_message"]
    assert all(value not in serialized for value in private_values)


def test_groq_provider_call_is_traced_without_prompt_or_response_text(monkeypatch):
    customer_id = make_customer()
    monkeypatch.setattr(main, "GROQ_API_KEY", "test-only-key")

    class FakeResponse:
        status_code = 200
        headers = {}

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": "PRIVATE_MODEL_REPLY"}}],
                "usage": {"prompt_tokens": 15, "completion_tokens": 4},
            }

    monkeypatch.setattr(main.requests, "post", lambda *args, **kwargs: FakeResponse())
    result = main._ask_groq(
        main.ChatRequest(
            provider="Groq",
            customer_id=customer_id,
            message="PRIVATE_MODEL_PROMPT",
        ),
        trace_id="groq-trace-test",
    )

    assert result["reply"] == "PRIVATE_MODEL_REPLY"
    assert result["input_tokens"] == 15
    assert result["output_tokens"] == 4
    log_path = Path(os.environ["SERVICEMATE_LOG_PATH"])
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    llm_event = next(event for event in events if event.get("trace_id") == "groq-trace-test")
    assert llm_event["event_type"] == "llm_call"
    assert llm_event["provider"] == "Groq"
    assert llm_event["status"] == "success"
    assert "PRIVATE_MODEL_PROMPT" not in json.dumps(events)
    assert "PRIVATE_MODEL_REPLY" not in json.dumps(events)


def test_gemini_provider_call_is_traced_with_mocked_client(monkeypatch):
    customer_id = make_customer()
    monkeypatch.setattr(main, "GEMINI_API_KEY", "test-only-key")

    class FakeTypes:
        class Type:
            OBJECT = "object"
            STRING = "string"
            INTEGER = "integer"
            NUMBER = "number"
            BOOLEAN = "boolean"
            ARRAY = "array"

        class Part:
            @staticmethod
            def from_text(text):
                return {"text": text}

            @staticmethod
            def from_function_response(name, response):
                return {"name": name, "response": response}

        @staticmethod
        def Schema(**kwargs):
            return kwargs

        @staticmethod
        def FunctionDeclaration(**kwargs):
            return kwargs

        @staticmethod
        def Tool(**kwargs):
            return kwargs

        @staticmethod
        def GenerateContentConfig(**kwargs):
            return kwargs

        @staticmethod
        def Content(**kwargs):
            return types.SimpleNamespace(**kwargs)

    class FakeClient:
        def __init__(self, api_key):
            self.models = self

        def generate_content(self, **kwargs):
            return types.SimpleNamespace(
                text="PRIVATE_GEMINI_REPLY",
                usage_metadata=types.SimpleNamespace(
                    prompt_token_count=18,
                    candidates_token_count=5,
                ),
                candidates=[
                    types.SimpleNamespace(
                        content=types.SimpleNamespace(parts=[])
                    )
                ],
            )

    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_genai.types = FakeTypes
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    result = main._ask_gemini(
        main.ChatRequest(
            provider="Gemini",
            customer_id=customer_id,
            message="PRIVATE_GEMINI_PROMPT",
        ),
        trace_id="gemini-trace-test",
    )

    assert result["reply"] == "PRIVATE_GEMINI_REPLY"
    assert result["input_tokens"] == 18
    assert result["output_tokens"] == 5
    log_path = Path(os.environ["SERVICEMATE_LOG_PATH"])
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    llm_event = next(event for event in events if event.get("trace_id") == "gemini-trace-test")
    assert llm_event["event_type"] == "llm_call"
    assert llm_event["provider"] == "Gemini"
    assert llm_event["input_tokens"] == 18
    assert "PRIVATE_GEMINI_PROMPT" not in json.dumps(events)
    assert "PRIVATE_GEMINI_REPLY" not in json.dumps(events)
