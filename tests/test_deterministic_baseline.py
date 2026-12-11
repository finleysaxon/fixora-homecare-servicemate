import pytest

from scripts.run_deterministic_baseline import extract_repair_booking_slots


def test_deterministic_parser_extracts_all_c30_slots_from_prompt_pair():
    slots = extract_repair_booking_slots([
        "My air conditioner is not cooling. Create a normal repair request.",
        "Now book that air conditioner repair for 2026-12-23 at 1 PM at my test address, Sample Service Location.",
    ])

    assert slots == {
        "appliance": "air conditioner",
        "problem": "not cooling",
        "urgency": "Normal",
        "appointment_date": "2026-12-23",
        "appointment_time": "1 PM",
        "address": "Sample Service Location",
    }


def test_deterministic_parser_refuses_to_guess_missing_booking_details():
    with pytest.raises(ValueError, match="appointment_date"):
        extract_repair_booking_slots([
            "My air conditioner is not cooling. Create a normal repair request.",
            "Book it at 1 PM at Sample Service Location.",
        ])
