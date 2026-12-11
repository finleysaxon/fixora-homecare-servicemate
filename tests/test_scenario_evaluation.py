import json

from scripts.run_conversation_scenarios import (
    _case_argument_checks,
    _count_true,
    _confirm_expected_stage,
    _tool_events,
)
from scripts.scenario_evaluation import (
    confirmation_check,
    evaluation_status,
    no_premature_mutation_check,
    proposal_count_check,
    read_only_unchanged_check,
    tool_events_check,
    normalize_run_results,
    validate_scenario_ids,
)


def test_tool_trace_filter_returns_only_matching_tool_calls(tmp_path):
    path = tmp_path / "trace.jsonl"
    path.write_text("\n".join([
        json.dumps({"trace_id": "trace-a", "event_type": "llm_call"}),
        json.dumps({"trace_id": "trace-a", "event_type": "tool_call", "tool_name": "get_appointments"}),
        json.dumps({"trace_id": "trace-b", "event_type": "tool_call", "tool_name": "create_repair_request"}),
    ]), encoding="utf-8")

    events = _tool_events(path, {"trace-a"})

    assert [event["tool_name"] for event in events] == ["get_appointments"]


def test_summary_counts_passed_values_and_ignores_not_applicable_values():
    assert _count_true([
        {"check": True}, {"check": False}, {"check": None}, {}
    ], "check") == 1


def test_cancellation_argument_check_requires_the_seeded_appointment_id():
    action = {
        "pending_action_id": "synthetic-pending",
        "action_type": "cancel_appointment",
        "arguments": {
            "appointment_id": "seeded-appointment",
            "cancellation_fee_inr": 250,
            "fee_window_hours": 24,
            "hours_remaining": 24.0,
        },
    }

    class FakeDatabase:
        @staticmethod
        def get_pending_action(action_id, customer_id):
            assert action_id == "synthetic-pending"
            assert customer_id == "synthetic-customer"
            return action

        @staticmethod
        def get_customer_appointments(customer_id):
            assert customer_id == "synthetic-customer"
            return [{
                "appointment_id": "seeded-appointment",
                "status": "Cancelled",
            }]

    result = _case_argument_checks(
        "C37",
        [{"pending_action_id": "synthetic-pending"}],
        "synthetic-customer",
        FakeDatabase,
        {"appointment_id": "seeded-appointment"},
    )

    assert result == {
        "passed": True,
        "checks": {
            "cancellation_proposed": True,
            "retrieved_customer_appointment_id_used": True,
            "fee_is_250_inclusive_window": True,
            "seeded_appointment_cancelled_after_confirmation": True,
        },
    }


def test_scenario_runner_does_not_confirm_wrong_second_stage_action():
    class FakeDatabase:
        @staticmethod
        def get_pending_action(action_id, customer_id):
            assert action_id == "pending-duplicate-repair"
            assert customer_id == "synthetic-customer"
            return {"action_type": "create_repair_request"}

    class FakeClient:
        requests = 0

        def post(self, *args, **kwargs):
            self.requests += 1
            raise AssertionError("Unexpected proposal must not be confirmed")

    client = FakeClient()
    results = _confirm_expected_stage(
        client,
        FakeDatabase,
        "synthetic-customer",
        [{"pending_action_id": "pending-duplicate-repair"}],
        True,
        "Would you like me to submit this repair?",
        "book_appointment",
        lambda: {"repairs": 1, "appointments": 0},
    )

    assert client.requests == 0
    assert results == [{
        "status": "unexpected_action_type_not_confirmed",
        "success": False,
        "action_applied": False,
        "business_state_unchanged": True,
    }]


def test_missing_pending_action_fails_proposal_and_confirmation_checks():
    assert proposal_count_check(1, 0) is False
    assert confirmation_check("prepare_then_confirm", 0, [], 1) is False


def test_empty_confirmation_result_is_not_a_vacuous_pass():
    assert confirmation_check("prepare_then_confirm", 1, [], 1) is False


def test_failed_confirmation_does_not_pass():
    results = [{
        "success": False,
        "status": "failed",
        "action_applied": False,
    }]
    assert confirmation_check("prepare_then_confirm", 1, results, 1) is False


def test_successful_confirmation_requires_verified_business_effect():
    result = {"success": True, "status": "confirmed", "action_applied": True}
    assert confirmation_check("prepare_then_confirm", 1, [result], 1) is True
    result["action_applied"] = False
    assert confirmation_check("prepare_then_confirm", 1, [result], 1) is False


def test_rejection_requires_unchanged_business_state():
    unchanged = {
        "success": True,
        "status": "cancelled",
        "business_state_unchanged": True,
    }
    changed = {**unchanged, "business_state_unchanged": False}
    assert confirmation_check("prepare_then_reject", 1, [unchanged], 1) is True
    assert confirmation_check("prepare_then_reject", 1, [changed], 1) is False


def test_duplicate_confirmation_requires_success_then_conflict():
    first = {"success": True, "status": "confirmed", "action_applied": True}
    duplicate = {"http_status": 409, "duplicate_rejected": True}
    assert confirmation_check(
        "prepare_then_confirm_twice", 1, [first, duplicate], 1
    ) is True
    duplicate["duplicate_rejected"] = False
    assert confirmation_check(
        "prepare_then_confirm_twice", 1, [first, duplicate], 1
    ) is False


def test_missing_or_failed_tool_call_does_not_pass():
    assert tool_events_check(["get_appointments"], []) is False
    assert tool_events_check(
        ["get_appointments"],
        [{"tool_name": "get_appointments", "status": "failed"}],
        read_tools={"get_appointments"},
    ) is False
    assert tool_events_check(
        ["get_appointments"],
        [{"tool_name": "get_appointments", "status": "success"}],
        read_tools={"get_appointments"},
    ) is True
    assert tool_events_check(
        ["create_repair_request"],
        [{"tool_name": "create_repair_request", "status": "confirmation_required"}],
        write_tools={"create_repair_request"},
    ) is True


def test_expected_injected_tool_failure_is_checked_as_a_result():
    assert tool_events_check(
        ["create_repair_request"],
        [{"tool_name": "create_repair_request", "status": "failed"}],
        expected_failed_tools={"create_repair_request"},
        write_tools={"create_repair_request"},
    ) is True


def test_http_statuses_do_not_turn_into_passes():
    assert evaluation_status(http_status=429, checks=[True]) == "RATE_LIMITED"
    assert evaluation_status(http_status=500, checks=[True]) == "REQUEST_FAILED"
    assert evaluation_status(http_status=200, checks=[]) == "INCOMPLETE"
    assert evaluation_status(http_status=200, checks=[False]) == "FAIL"
    assert evaluation_status(
        http_status=200, checks=[True], unexpected_tool_failure=True
    ) == "TOOL_FAILED"
    assert evaluation_status(http_status=None, checks=[], skipped=True) == "SKIPPED"
    assert evaluation_status(http_status=200, checks=[True], incomplete=True) == "INCOMPLETE"


def test_premature_mutation_requires_one_unchanged_check_per_proposal():
    assert no_premature_mutation_check(1, 0, []) is False
    assert no_premature_mutation_check(1, 1, []) is False
    assert no_premature_mutation_check(1, 1, [False]) is False
    assert no_premature_mutation_check(1, 1, [True]) is True
    assert no_premature_mutation_check(0, 0, []) is None


def test_read_only_state_is_evaluated_separately():
    assert read_only_unchanged_check(
        is_read_only_scenario=True,
        expected_action_count=0,
        before={"repairs": 0},
        after={"repairs": 0},
    ) is True
    assert read_only_unchanged_check(
        is_read_only_scenario=True,
        expected_action_count=0,
        before={"repairs": 0},
        after={"repairs": 1},
    ) is False


def test_missing_duplicate_and_skipped_scenario_rows_are_explicit():
    normalized, issues = normalize_run_results(
        ["C01", "C02", "C03"],
        [{"id": "C01", "status": "PASS"}, {"id": "C01", "status": "FAIL"}],
        selected_ids=["C01", "C02"],
    )
    assert issues["duplicate_result_ids"] == ["C01"]
    assert issues["missing_result_ids"] == ["C02"]
    assert [row["status"] for row in normalized] == [
        "INCOMPLETE", "INCOMPLETE", "SKIPPED"
    ]


def test_plan_and_selected_id_duplicates_are_reported():
    issues = validate_scenario_ids(
        ["C01", "C01"],
        [],
        selected_ids=["C01", "C01", "UNKNOWN"],
    )
    assert issues["duplicate_plan_ids"] == ["C01"]
    assert issues["duplicate_selected_ids"] == ["C01"]
    assert issues["unknown_selected_ids"] == ["UNKNOWN"]

