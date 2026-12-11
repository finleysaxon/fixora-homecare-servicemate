
import sys
from pathlib import Path

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend")
)

from app.agent import (
    TOOL_REGISTRY,
    execute_agent_tool,
    record_appointment_ids_from_tool_result,
)

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app import database as db
from app import agent_tools as tools


@pytest.fixture
def customer_id():
    return db.create_customer(name="Agent Test Customer")


def test_customer_lookup(customer_id):
    result = tools.lookup_customer(customer_id)
    assert result["success"] is True


def test_customer_overview(customer_id):
    result = tools.get_customer_overview(customer_id)
    assert result["success"] is True
    assert result["appointments"] == []
    assert result["repair_requests"] == []


def test_repair_requires_confirmation(customer_id):
    result = tools.create_repair_request(
        customer_id, "Refrigerator", "Not cooling",
        customer_confirmed=False
    )
    assert result["confirmation_required"] is True


def test_repair_creation(customer_id):
    result = tools.create_repair_request(
        customer_id, "Refrigerator", "Not cooling",
        customer_confirmed=True
    )
    assert result["success"] is True
    assert result["request_id"]


def test_repair_retrieval(customer_id):
    tools.create_repair_request(
        customer_id, "Washing Machine", "Unusual noise",
        customer_confirmed=True
    )
    result = tools.get_repair_requests(customer_id)
    assert len(result["repair_requests"]) == 1


def test_appointment_requires_confirmation(customer_id):
    result = tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=False
    )
    assert result["confirmation_required"] is True


def test_appointment_booking(customer_id):
    result = tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=True
    )
    assert result["success"] is True
    assert result["appointment_id"]


def test_appointment_retrieval(customer_id):
    tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=True
    )
    result = tools.get_appointments(customer_id)
    assert len(result["appointments"]) == 1


def test_warranty_requires_confirmation(customer_id):
    result = tools.submit_warranty_enquiry(
        customer_id, "Refrigerator",
        serial_number="TEST-001",
        customer_confirmed=False
    )
    assert result["confirmation_required"] is True


def test_warranty_submission(customer_id):
    result = tools.submit_warranty_enquiry(
        customer_id, "Refrigerator",
        serial_number="TEST-001",
        customer_confirmed=True
    )
    assert result["success"] is True


def test_memory_save_and_recall(customer_id):
    tools.remember_customer_information(
        customer_id, "contact", "Email"
    )
    result = tools.recall_customer_information(customer_id)
    assert result["success"] is True
    assert any(
        item["memory_key"] == "contact"
        for item in result["memories"]
    )


def test_old_cancellation_rule():
    result = tools.check_business_rule(
        "appointment_cancellation", "2026-11-15"
    )
    assert result["success"] is True
    assert result["rule"]["rule_value"]["fee_inr"] == 0


def test_new_cancellation_rule():
    result = tools.check_business_rule(
        "appointment_cancellation", "2026-12-09"
    )
    assert result["success"] is True
    assert result["rule"]["rule_value"]["fee_inr"] == 250


def test_cancellation_requires_confirmation(customer_id):
    appointment = tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=True
    )
    result = tools.cancel_appointment(
        customer_id,
        appointment["appointment_id"],
        "2026-12-09",
        customer_confirmed=False
    )
    assert result["confirmation_required"] is True


def test_confirmed_cancellation(customer_id):
    appointment = tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=True
    )
    appointment_id = appointment["appointment_id"]

    preview = tools.cancel_appointment(
        customer_id,
        appointment_id,
        "2026-12-09",
        customer_confirmed=False
    )
    assert preview["confirmation_required"] is True
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Booked"

    result = tools.cancel_appointment(
        customer_id,
        appointment_id,
        "2026-12-09",
        customer_confirmed=True
    )
    assert result["success"] is True
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Cancelled"


def test_cancellation_old_rule_has_no_notice_restriction(customer_id, monkeypatch):
    appointment = tools.book_appointment(
        customer_id, "2026-12-20", "10:00 AM",
        customer_confirmed=True
    )

    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 20, 9, 30)
    )

    result = tools.cancel_appointment(
        customer_id,
        appointment["appointment_id"],
        "2026-11-15",
        customer_confirmed=True
    )

    assert result["success"] is True
    assert result["cancellation_fee_inr"] == 0


def test_new_rule_more_than_24_hours_has_no_fee(customer_id, monkeypatch):
    appointment = tools.book_appointment(
        customer_id, "2026-12-23", "11 AM - 01 PM",
        customer_confirmed=True
    )

    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 22, 10, 0)
    )

    result = tools.cancel_appointment(
        customer_id,
        appointment["appointment_id"],
        "2026-12-10",
        customer_confirmed=True
    )

    assert result["success"] is True
    assert result["cancellation_fee_inr"] == 0
    assert result["hours_remaining"] == 25


def test_new_rule_inside_24_hours_charges_fee_but_allows_confirmed_cancel(
    customer_id, monkeypatch
):
    appointment = tools.book_appointment(
        customer_id, "2026-12-23", "11 AM - 01 PM",
        customer_confirmed=True
    )

    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 22, 12, 0)
    )

    appointment_id = appointment["appointment_id"]
    preview = tools.cancel_appointment(
        customer_id,
        appointment_id,
        "2026-12-10",
        customer_confirmed=False
    )

    assert preview["confirmation_required"] is True
    proposal = preview["proposed_action"]
    assert proposal["cancellation_fee_inr"] == 250
    assert proposal["hours_remaining"] == 23
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Booked"

    result = tools.cancel_appointment(
        customer_id,
        appointment_id,
        "2026-12-10",
        customer_confirmed=True
    )
    assert result["success"] is True
    assert result["cancellation_fee_inr"] == 250
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Cancelled"


def test_new_rule_exactly_24_hours_is_inside_fee_window(customer_id, monkeypatch):
    appointment = tools.book_appointment(
        customer_id, "2026-12-23", "11 AM - 01 PM",
        customer_confirmed=True
    )
    appointment_id = appointment["appointment_id"]
    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 22, 11, 0)
    )

    preview = tools.cancel_appointment(
        customer_id, appointment_id, "2026-12-10",
        customer_confirmed=False
    )
    assert preview["confirmation_required"] is True
    assert preview["proposed_action"]["hours_remaining"] == 24
    assert preview["proposed_action"]["cancellation_fee_inr"] == 250
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Booked"

    confirmed = tools.cancel_appointment(
        customer_id, appointment_id, "2026-12-10",
        customer_confirmed=True
    )
    assert confirmed["success"] is True
    assert confirmed["cancellation_fee_inr"] == 250


def test_started_appointment_cannot_be_cancelled(customer_id, monkeypatch):
    appointment = tools.book_appointment(
        customer_id, "2026-12-23", "11 AM - 01 PM",
        customer_confirmed=True
    )
    appointment_id = appointment["appointment_id"]
    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 23, 11, 0)
    )

    result = tools.cancel_appointment(
        customer_id, appointment_id, "2026-12-10",
        customer_confirmed=True
    )

    assert result["success"] is False
    assert "already started or passed" in result["message"]
    assert next(
        row for row in db.get_customer_appointments(customer_id)
        if row["appointment_id"] == appointment_id
    )["status"] == "Booked"


def test_appointment_mutation_id_must_be_retrieved_for_customer(
    customer_id, monkeypatch
):
    appointment_id = db.create_appointment(
        customer_id, "2026-12-23", "11 AM - 01 PM"
    )
    monkeypatch.setattr(
        tools, "_current_datetime",
        lambda: tools.datetime(2026, 12, 22, 10, 0)
    )

    lookup = execute_agent_tool("get_appointments", {}, customer_id)
    verified_ids: set[str] = set()
    record_appointment_ids_from_tool_result(
        "get_appointments", lookup, verified_ids
    )
    assert appointment_id in verified_ids

    result = execute_agent_tool(
        "cancel_appointment",
        {"appointment_id": appointment_id},
        customer_id,
        verified_appointment_ids=verified_ids,
    )
    assert result["confirmation_required"] is True
    assert (
        result["result"]["proposed_action"]["appointment_id"]
        == appointment_id
    )


@pytest.mark.parametrize("tool_name", ["cancel_appointment", "reschedule_appointment"])
def test_appointment_mutation_rejects_unretrieved_or_invented_id(
    customer_id, tool_name
):
    arguments = {"appointment_id": "APT_NOT_IN_CUSTOMER_RECORDS"}
    if tool_name == "reschedule_appointment":
        arguments.update({
            "appointment_date": "2026-12-24",
            "appointment_time": "11 AM - 01 PM",
        })

    result = execute_agent_tool(
        tool_name,
        arguments,
        customer_id,
        verified_appointment_ids={"APT_NOT_IN_CUSTOMER_RECORDS"},
    )

    assert result["success"] is False
    assert result["confirmation_required"] is False
    assert "not found in this customer's records" in result["message"]


def test_cancellation_supports_hour_only_time_format(customer_id):
    appointment = tools.book_appointment(
        customer_id, "2026-12-23", "11 AM",
        customer_confirmed=True
    )

    # The helper should accept "11 AM"; this verifies the single-time format.
    parsed = tools._get_appointment_start_datetime(
        "2026-12-23", "11 AM"
    )

    assert parsed == tools.datetime(2026, 12, 23, 11, 0)


def test_cancellation_rule_before_effective_date():
    result = tools.check_business_rule(
        "appointment_cancellation", "2026-11-30"
    )

    assert result["success"] is True
    assert result["rule"]["rule_value"]["fee_inr"] == 0


def test_cancellation_rule_on_effective_date():
    result = tools.check_business_rule(
        "appointment_cancellation", "2026-12-01"
    )

    assert result["success"] is True
    assert result["rule"]["rule_value"]["fee_inr"] == 250


def test_customer_memory_persists_across_sessions(customer_id):
    # Session 1: Save customer preference.
    tools.remember_customer_information(
        customer_id,
        "preferred_contact",
        "Email"
    )

    # Session 2: Retrieve the same customer's stored information.
    result = tools.recall_customer_information(customer_id)

    assert result["success"] is True
    assert any(
        memory["memory_key"] == "preferred_contact"
        and memory["memory_value"] == "Email"
        for memory in result["memories"]
    )


def test_customer_memory_updates_existing_information(customer_id):
    tools.remember_customer_information(
        customer_id,
        "preferred_contact",
        "Email"
    )

    # Customer changes preference in a later session.
    tools.remember_customer_information(
        customer_id,
        "preferred_contact",
        "Phone"
    )

    result = tools.recall_customer_information(customer_id)

    matching_memories = [
        memory for memory in result["memories"]
        if memory["memory_key"] == "preferred_contact"
    ]

    assert len(matching_memories) == 1
    assert matching_memories[0]["memory_value"] == "Phone"


def test_customer_can_forget_saved_information(customer_id):
    tools.remember_customer_information(
        customer_id,
        "preferred_contact",
        "Email"
    )

    result = tools.forget_customer_information(
        customer_id,
        "preferred_contact"
    )

    assert result["success"] is True
    assert result["deleted"] is True

    memories = tools.recall_customer_information(customer_id)

    assert not any(
        memory["memory_key"] == "preferred_contact"
        for memory in memories["memories"]
    )


def test_forget_memory_tool_is_registered():
    assert "forget_customer_information" in TOOL_REGISTRY
    assert TOOL_REGISTRY["forget_customer_information"]["read_only"] is False


def test_forget_memory_requires_confirmation():
    result = execute_agent_tool(
        tool_name="forget_customer_information",
        arguments={"memory_key": "preferred_appointment_time"},
        customer_id="CUS_TEST",
    )

    assert result["success"] is True
    assert result["confirmation_required"] is True
    assert result["action_type"] == "forget_customer_memory"
    assert result["proposed_arguments"]["memory_key"] == "preferred_appointment_time"
    assert "Nothing has been deleted" in result["message"]


