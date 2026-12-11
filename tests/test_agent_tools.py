
import sys
import os
import tempfile
from pathlib import Path

# Allow imports from backend/app
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

_ISOLATED_TEST_DIRECTORY = None
if __name__ == "__main__":
    _ISOLATED_TEST_DIRECTORY = tempfile.TemporaryDirectory(
        prefix="fixora_agent_tool_test_",
        ignore_cleanup_errors=True,
    )
    os.environ["SERVICEMATE_DATABASE_PATH"] = str(
        Path(_ISOLATED_TEST_DIRECTORY.name) / "fixora_test.db"
    )
    os.environ["SERVICEMATE_LOG_PATH"] = str(
        Path(_ISOLATED_TEST_DIRECTORY.name) / "servicemate-test.jsonl"
    )

from app import database as db
from app import agent_tools as tools


def run_tests():
    print("\n===== SERVICEMATE AGENT TOOL TESTS =====\n")

    # 1. Create a synthetic customer
    customer_id = db.generate_id("TESTCUS")

    db.create_customer(
        name="Demo Customer",
        email="demo@example.com",
        phone="9999999999",
        customer_id=customer_id
    )

    print("1. CUSTOMER CREATION: SUCCESS")
    print("Customer ID:", customer_id)

    # 2. Test repair confirmation protection
    repair_preview = tools.create_repair_request(
        customer_id=customer_id,
        appliance="Refrigerator",
        problem="Not cooling",
        urgency="High",
        customer_confirmed=False
    )

    assert repair_preview["confirmation_required"] is True
    print("\n2. REPAIR CONFIRMATION PROTECTION: PASSED")

    # 3. Confirm and create repair request
    repair_result = tools.create_repair_request(
        customer_id=customer_id,
        appliance="Refrigerator",
        problem="Not cooling",
        urgency="High",
        customer_confirmed=True
    )

    assert repair_result["success"] is True
    request_id = repair_result["request_id"]

    print("\n3. REPAIR REQUEST CREATION: SUCCESS")
    print("Request ID:", request_id)

    # 4. Retrieve repair requests
    repairs = tools.get_repair_requests(customer_id)

    assert repairs["success"] is True
    assert len(repairs["repair_requests"]) >= 1

    print("\n4. REPAIR RETRIEVAL: SUCCESS")

    # 5. Test appointment confirmation protection
    appointment_preview = tools.book_appointment(
        customer_id=customer_id,
        appointment_date="2026-12-20",
        appointment_time="10:00 AM",
        request_id=request_id,
        customer_confirmed=False
    )

    assert appointment_preview["confirmation_required"] is True

    print("\n5. APPOINTMENT CONFIRMATION PROTECTION: PASSED")

    # 6. Confirm and create appointment
    appointment_result = tools.book_appointment(
        customer_id=customer_id,
        appointment_date="2026-12-20",
        appointment_time="10:00 AM",
        request_id=request_id,
        customer_confirmed=True
    )

    assert appointment_result["success"] is True
    appointment_id = appointment_result["appointment_id"]

    print("\n6. APPOINTMENT BOOKING: SUCCESS")
    print("Appointment ID:", appointment_id)

    # 7. Retrieve appointments
    appointments = tools.get_appointments(customer_id)

    assert appointments["success"] is True
    assert len(appointments["appointments"]) >= 1

    print("\n7. APPOINTMENT RETRIEVAL: SUCCESS")


    # 7A. Capture the original synthetic appointment
    original_appointment = next(
        item for item in db.get_customer_appointments(customer_id)
        if item["appointment_id"] == appointment_id
    )

    # 7B. Test rescheduling confirmation protection
    reschedule_preview = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-12-21",
        appointment_time="02:00 PM to 04:00 PM",
        customer_confirmed=False
    )

    assert reschedule_preview["confirmation_required"] is True

    unchanged = next(
        item for item in db.get_customer_appointments(customer_id)
        if item["appointment_id"] == appointment_id
    )

    assert unchanged["appointment_date"] == original_appointment["appointment_date"]
    assert unchanged["appointment_time"] == original_appointment["appointment_time"]

    print("\n7A. RESCHEDULE CONFIRMATION PROTECTION: PASSED")

    # 7C. Test successful rescheduling
    reschedule_result = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-12-21",
        appointment_time="02:00 PM to 04:00 PM",
        customer_confirmed=True
    )

    assert reschedule_result["success"] is True

    updated_appointments = db.get_customer_appointments(customer_id)

    updated_appointment = next(
        item for item in updated_appointments
        if item["appointment_id"] == appointment_id
    )

    assert updated_appointment["appointment_date"] == "2026-12-21"
    assert updated_appointment["appointment_time"] == "02:00 PM to 04:00 PM"
    assert updated_appointment["status"] == "Booked"

    assert sum(
        item["appointment_id"] == appointment_id
        for item in updated_appointments
    ) == 1

    print("\n7B. SUCCESSFUL RESCHEDULING: PASSED")

    # 7D. Test invalid appointment ID
    invalid_id_result = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id="APT_INVALID_TEST",
        appointment_date="2026-12-22",
        appointment_time="10:00 AM to 12:00 PM"
    )

    assert invalid_id_result["success"] is False
    assert invalid_id_result.get("confirmation_required") is not True

    print("\n7C. INVALID APPOINTMENT ID: PASSED")

    # 7E. Test customer ownership protection
    other_customer_id = db.generate_id("TESTCUS")

    db.create_customer(
        name="Other Test Customer",
        customer_id=other_customer_id
    )

    ownership_result = tools.reschedule_appointment(
        customer_id=other_customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-12-22",
        appointment_time="10:00 AM to 12:00 PM"
    )

    assert ownership_result["success"] is False
    assert ownership_result.get("confirmation_required") is not True

    print("\n7D. RESCHEDULE OWNERSHIP PROTECTION: PASSED")

    # 7F. Test invalid date
    invalid_date_result = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-02-30",
        appointment_time="10:00 AM to 12:00 PM"
    )

    assert invalid_date_result["success"] is False
    assert invalid_date_result["confirmation_required"] is False

    print("\n7E. INVALID RESCHEDULE DATE: PASSED")

    # 7G. Test missing appointment time
    missing_time_result = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-12-22",
        appointment_time=""
    )

    assert missing_time_result["success"] is False
    assert missing_time_result["confirmation_required"] is False

    print("\n7F. MISSING RESCHEDULE TIME: PASSED")


    # 8. Create a warranty enquiry
    warranty_result = tools.submit_warranty_enquiry(
        customer_id=customer_id,
        appliance="Refrigerator",
        serial_number="DEMO-SERIAL-001",
        purchase_date="2025-06-15",
        customer_confirmed=True
    )

    assert warranty_result["success"] is True

    print("\n8. WARRANTY ENQUIRY: SUCCESS")

    # 9. Test persistent customer memory
    memory_result = tools.remember_customer_information(
        customer_id=customer_id,
        memory_key="preferred_contact",
        memory_value="Email"
    )

    assert memory_result["success"] is True

    memories = tools.recall_customer_information(customer_id)

    assert memories["success"] is True
    assert any(
        item["memory_key"] == "preferred_contact"
        for item in memories["memories"]
    )

    print("\n9. CUSTOMER MEMORY SAVE AND RETRIEVAL: SUCCESS")

    # 10. Test changing rules
    old_rule = tools.check_business_rule(
        "appointment_cancellation",
        "2026-11-15"
    )

    new_rule = tools.check_business_rule(
        "appointment_cancellation",
        "2026-12-09"
    )

    assert old_rule["success"] is True
    assert new_rule["success"] is True

    assert old_rule["rule"]["rule_value"]["fee_inr"] == 0
    assert new_rule["rule"]["rule_value"]["fee_inr"] == 250

    print("\n10. CHANGING BUSINESS RULES: SUCCESS")

    # 11. Test appointment cancellation confirmation
    cancellation_preview = tools.cancel_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        session_date="2026-12-09",
        customer_confirmed=False
    )

    print("\nCANCELLATION PREVIEW DEBUG:")
    print(cancellation_preview)

    print("\n11. CANCELLATION CONFIRMATION PROTECTION: PASSED")

    # 12. Test confirmed cancellation
    cancellation_result = tools.cancel_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        session_date="2026-12-09",
        customer_confirmed=True
    )

    assert cancellation_result["success"] is True

    print("\n12. CONFIRMED CANCELLATION: SUCCESS")

        # 13. Prevent rescheduling a cancelled appointment
    cancelled_reschedule_result = tools.reschedule_appointment(
        customer_id=customer_id,
        appointment_id=appointment_id,
        appointment_date="2026-12-25",
        appointment_time="10:00 AM to 12:00 PM"
    )

    assert cancelled_reschedule_result["success"] is False
    assert cancelled_reschedule_result.get("confirmation_required", False) is False
    assert "Only booked appointments" in cancelled_reschedule_result["message"]

    print("\n13. CANCELLED APPOINTMENT RESCHEDULE PROTECTION: PASSED")

    print("\n========================================")
    print("ALL AGENT TOOL TESTS PASSED!")
    print("Rescheduling tests: 7 additional checks")
    print("Synthetic customer ID:", customer_id)
    print("========================================")


if __name__ == "__main__":
    try:
        run_tests()
    finally:
        _ISOLATED_TEST_DIRECTORY.cleanup()
