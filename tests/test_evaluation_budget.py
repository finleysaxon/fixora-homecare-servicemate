import json

import pytest

from scripts.evaluation_budget import (
    GroqSpendLedger,
    SpendLimitExceeded,
    install_requests_guard,
)


MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body or {}
        self.text = json.dumps(self._body)
        self.content = self.text.encode("utf-8")

    def json(self):
        return self._body


class FakeRequests:
    def __init__(self, response=None, exception=None):
        self.response = response or FakeResponse(200, {
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
        })
        self.exception = exception
        self.calls = []

    def post(self, url, *args, **kwargs):
        self.calls.append((url, args, kwargs))
        if self.exception:
            raise self.exception
        return self.response


def call_args(model=MODEL):
    return {"json": {"model": model, "max_completion_tokens": 768}}


def test_cap_is_hard_limited_to_authorized_amount(tmp_path):
    with pytest.raises(ValueError, match=r"no more than \$4.50"):
        GroqSpendLedger(4.5001, tmp_path / "ledger.json", MODEL)


def test_authorized_groq_cap_can_be_used_without_raising_gemini_cap(tmp_path):
    groq = GroqSpendLedger(4.50, tmp_path / "groq.json", MODEL)
    assert groq.summary()["cap_usd"] == pytest.approx(4.50)

    with pytest.raises(ValueError, match=r"no more than \$0.05"):
        GroqSpendLedger(
            0.0501,
            tmp_path / "gemini.json",
            "gemini-3.5-flash-lite",
        )


def test_reservation_blocks_before_network_if_max_exposure_exceeds_cap(tmp_path):
    ledger = GroqSpendLedger(0.0001, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        with pytest.raises(SpendLimitExceeded):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert requests.calls == []
    saved = json.loads((tmp_path / "ledger.json").read_text(encoding="utf-8"))
    assert saved["calls"][-1]["status"] == "blocked_before_request"
    assert saved["in_flight"] is None


def test_successful_usage_is_priced_at_current_published_rate(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        response = requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert response.status_code == 200
    summary = ledger.summary()
    assert summary["reported_spend_usd"] == pytest.approx(0.000035)
    assert summary["unknown_exposure_usd"] == 0
    saved = json.loads((tmp_path / "ledger.json").read_text(encoding="utf-8"))
    assert "prompt" not in json.dumps(saved).lower()
    assert "arguments" not in json.dumps(saved).lower()


def test_429_without_usage_retains_full_reservation(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(429))
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["reported_spend_usd"] == 0
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    saved = json.loads((tmp_path / "ledger.json").read_text(encoding="utf-8"))
    assert saved["calls"][-1]["usage_source"] == "rate_limited_full_reservation"
    assert saved["calls"][-1]["reserved_usd"] == pytest.approx(0.02255872)
    assert saved["in_flight"] is None


def test_missing_usage_retains_full_reservation_even_on_http_200(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(200, {"choices": [{"message": {"content": "ok"}}]}))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["reported_spend_usd"] == 0
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert ledger.data["calls"][-1]["usage_source"] == "unknown_usage_max_reservation"


def test_http_429_retains_reservation_even_if_response_contains_usage(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(429, {
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["reported_spend_usd"] == 0
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert ledger.data["calls"][-1]["usage_source"] == "rate_limited_full_reservation"


def test_ambiguous_usage_retains_full_reservation(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(200, {
        "usage": {"prompt_tokens": "100", "completion_tokens": None},
    }))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert ledger.data["calls"][-1]["usage_source"] == "unknown_usage_max_reservation"


def test_inconsistent_total_usage_retains_full_reservation(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(200, {
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 151,
        },
    }))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert ledger.data["calls"][-1]["usage_source"] == "unknown_usage_max_reservation"


def test_transport_failure_accounts_full_reservation_conservatively(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(exception=TimeoutError("synthetic timeout"))
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        with pytest.raises(TimeoutError):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["reported_spend_usd"] == 0
    reserved = ledger.data["calls"][-1]["reserved_usd"]
    assert reserved == pytest.approx(0.02255872)
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(reserved)
    assert ledger.data["in_flight"] is None


def test_groq_guard_reserves_full_verified_context_and_output_limit(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    payload = {
        "model": MODEL,
        "max_completion_tokens": 768,
        "messages": [{"role": "user", "content": "synthetic question"}],
        "tools": [{"type": "function", "function": {"name": "lookup"}}],
    }
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        requests.post(ENDPOINT, json=payload)
    finally:
        restore()

    assert ledger.data["calls"][-1]["reserved_usd"] == pytest.approx(
        ledger.worst_case_call_usd(768)
    )
    assert ledger.data["calls"][-1]["max_input_tokens"] == 131_072
    assert ledger.data["calls"][-1]["max_completion_tokens"] == 768
    assert ledger.data["calls"][-1]["input_tokens"] == 100


def test_guard_reserves_maximum_output_token_exposure(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    args = {"json": {"model": MODEL, "max_completion_tokens": 65_536}}
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **args)
    finally:
        restore()

    expected = (131_072 * 0.17 + 65_536 * 0.36) / 1_000_000
    assert ledger.data["calls"][-1]["reserved_usd"] == pytest.approx(expected)
    assert ledger.data["calls"][-1]["max_completion_tokens"] == 65_536


@pytest.mark.parametrize("maximum", [None, 0, -1, 65_537, "768", True])
def test_missing_or_unverified_output_bound_fails_closed_before_network(tmp_path, maximum):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    payload = {"model": MODEL}
    if maximum is not None:
        payload["max_completion_tokens"] = maximum
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        with pytest.raises(SpendLimitExceeded, match="output-token bound"):
            requests.post(ENDPOINT, json=payload)
    finally:
        restore()
    assert requests.calls == []
    assert ledger.data["in_flight"] is None


def test_two_unknown_rate_limits_exhaust_conservative_budget_before_third_send(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(429))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
        requests.post(ENDPOINT, **call_args())
        with pytest.raises(SpendLimitExceeded):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert len(requests.calls) == 2
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.04511744)
    assert ledger.summary()["accounted_usd"] <= 0.05
    assert ledger.summary()["remaining_usd"] == pytest.approx(0.00488256)
    assert ledger.data["calls"][-1]["status"] == "blocked_before_request"


def test_invalid_input_bound_cannot_reduce_groq_reservation(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    with pytest.raises(SpendLimitExceeded, match="full verified context"):
        ledger.reserve(768, max_input_tokens=2_000)


def test_multiple_completions_fail_closed_before_network(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        with pytest.raises(SpendLimitExceeded, match="one completion"):
            requests.post(ENDPOINT, json={
                "model": MODEL,
                "max_completion_tokens": 768,
                "n": 2,
            })
    finally:
        restore()
    assert requests.calls == []


def test_unwritable_required_raw_trace_blocks_provider_request(tmp_path):
    class BrokenTrace:
        def write_event(self, event):
            raise OSError("synthetic trace disk failure")

    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(
        requests,
        endpoint=ENDPOINT,
        ledger=ledger,
        trace_writer=BrokenTrace(),
    )
    try:
        with pytest.raises(RuntimeError, match="request blocked"):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert requests.calls == []
    assert ledger.stop_reason == "Raw provider request trace could not be written."
    assert ledger.summary()["in_flight_reserved_usd"] == pytest.approx(0.02255872)


@pytest.mark.parametrize(
    ("reported_input", "reported_output"),
    [(131_073, 0), (0, 769)],
)
def test_provider_usage_beyond_reserved_bounds_halts_later_requests(
    tmp_path, reported_input, reported_output
):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(200, {
        "usage": {
            "prompt_tokens": reported_input,
            "completion_tokens": reported_output,
        },
    }))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
        with pytest.raises(SpendLimitExceeded, match="halted"):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert len(requests.calls) == 1
    assert ledger.data["calls"][-1]["usage_source"] == "provider_usage_exceeded_reservation"
    assert ledger.stop_reason is not None


def test_restart_conservatively_accounts_interrupted_inflight_reservation(tmp_path):
    path = tmp_path / "ledger.json"
    first = GroqSpendLedger(0.05, path, MODEL)
    first.reserve(768)

    restarted = GroqSpendLedger(0.05, path, MODEL)

    assert restarted.data["in_flight"] is None
    assert restarted.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert restarted.data["calls"][-1]["status"] == "interrupted_unknown_usage"


def test_inflight_reservation_is_counted_in_available_budget(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    ledger.reserve(768)

    summary = ledger.summary()
    assert summary["in_flight_reserved_usd"] == pytest.approx(0.02255872)
    assert summary["accounted_usd"] == pytest.approx(0.02255872)
    assert summary["remaining_usd"] == pytest.approx(0.02744128)


def test_historical_exposure_is_counted_before_any_request(tmp_path):
    ledger = GroqSpendLedger(
        0.05,
        tmp_path / "ledger.json",
        MODEL,
        historical_exposure_usd=0.03,
        historical_manifest_sha256="a" * 64,
    )
    requests = FakeRequests()
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        with pytest.raises(SpendLimitExceeded):
            requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert requests.calls == []
    assert ledger.summary()["historical_exposure_usd"] == pytest.approx(0.03)
    assert ledger.summary()["accounted_usd"] == pytest.approx(0.03)
    assert ledger.summary()["remaining_usd"] == pytest.approx(0.02)


def test_historical_exposure_is_included_with_later_unknown_usage(tmp_path):
    ledger = GroqSpendLedger(
        0.10,
        tmp_path / "ledger.json",
        MODEL,
        historical_exposure_usd=0.03,
        historical_manifest_sha256="b" * 64,
    )
    requests = FakeRequests(FakeResponse(429))
    restore = install_requests_guard(requests, endpoint=ENDPOINT, ledger=ledger)
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert ledger.summary()["historical_exposure_usd"] == pytest.approx(0.03)
    assert ledger.summary()["unknown_exposure_usd"] == pytest.approx(0.02255872)
    assert ledger.summary()["accounted_usd"] == pytest.approx(0.05255872)


def test_ledger_reopen_requires_same_historical_carry_in(tmp_path):
    path = tmp_path / "ledger.json"
    GroqSpendLedger(
        4.50,
        path,
        MODEL,
        historical_exposure_usd=0.72900779,
        historical_manifest_sha256="c" * 64,
    )

    with pytest.raises(ValueError, match="historical exposure does not match"):
        GroqSpendLedger(
            4.50,
            path,
            MODEL,
            historical_exposure_usd=0.70,
            historical_manifest_sha256="c" * 64,
        )


def test_ledger_cannot_be_reused_with_a_different_cap(tmp_path):
    path = tmp_path / "ledger.json"
    GroqSpendLedger(0.05, path, MODEL)

    with pytest.raises(ValueError, match="cap does not match"):
        GroqSpendLedger(0.04, path, MODEL)


def test_guard_rejects_model_mismatch_before_network(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        with pytest.raises(ValueError, match="does not match the spend ledger"):
            requests.post(ENDPOINT, **call_args("another/model"))
    finally:
        restore()

    assert requests.calls == []


def test_other_http_endpoints_are_not_intercepted(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        requests.post("https://example.invalid/other", json={})
    finally:
        restore()

    assert ledger.summary()["calls_recorded"] == 0
    assert len(requests.calls) == 1


def test_guard_enforces_minimum_request_spacing_and_records_wait(tmp_path, monkeypatch):
    import scripts.evaluation_budget as budget_module

    class FakeClock:
        now = 100.0
        sleeps = []

        @classmethod
        def monotonic(cls):
            return cls.now

        @classmethod
        def sleep(cls, seconds):
            cls.sleeps.append(seconds)
            cls.now += seconds

    class Trace:
        def __init__(self):
            self.events = []

        def write_event(self, event):
            self.events.append(event)

    monkeypatch.setattr(budget_module.time, "monotonic", FakeClock.monotonic)
    monkeypatch.setattr(budget_module.time, "sleep", FakeClock.sleep)
    ledger = GroqSpendLedger(0.10, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    trace = Trace()
    restore = install_requests_guard(
        requests,
        endpoint=ENDPOINT,
        ledger=ledger,
        trace_writer=trace,
        minimum_interval_seconds=60,
    )
    try:
        requests.post(ENDPOINT, **call_args())
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    assert FakeClock.sleeps == [60]
    assert len(requests.calls) == 2
    assert [event["event_type"] for event in trace.events].count(
        "provider_request_spacing_wait"
    ) == 1
    wait_event = next(
        event for event in trace.events
        if event["event_type"] == "provider_request_spacing_wait"
    )
    assert wait_event["wait_seconds"] == 60


def test_guard_rejects_invalid_minimum_request_spacing(tmp_path):
    ledger = GroqSpendLedger(0.10, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests()
    with pytest.raises(ValueError, match="between 0 and 120"):
        install_requests_guard(
            requests,
            endpoint=ENDPOINT,
            ledger=ledger,
            minimum_interval_seconds=121,
        )
    assert requests.calls == []


def test_gemini_estimated_request_bound_is_priced_with_official_rates(tmp_path):
    ledger = GroqSpendLedger(
        0.05,
        tmp_path / "gemini-ledger.json",
        "gemini-3.5-flash-lite",
    )

    reservation = ledger.reserve(1024, max_input_tokens=12_000)

    assert ledger.data["in_flight"]["max_input_tokens"] == 12_000
    assert ledger.data["in_flight"]["reserved_usd"] == pytest.approx(0.00616)
    ledger.settle(
        reservation,
        status_code=200,
        usage={"prompt_tokens": 1000, "completion_tokens": 200},
    )
    assert ledger.summary()["reported_spend_usd"] == pytest.approx(0.0008)


def test_input_token_reservation_is_clamped_to_verified_context_window(tmp_path):
    ledger = GroqSpendLedger(
        0.05,
        tmp_path / "gemini-ledger.json",
        "gemini-3.5-flash-lite",
    )

    assert ledger.worst_case_call_usd(
        0, max_input_tokens=2_000_000
    ) == pytest.approx(0.3145728)


def test_http_error_metadata_is_retained_with_personal_fields_masked(tmp_path):
    ledger = GroqSpendLedger(0.05, tmp_path / "ledger.json", MODEL)
    requests = FakeRequests(FakeResponse(400, {
        "error": {
            "type": "invalid_request_error",
            "code": "tool_use_failed",
            "param": "messages[3]",
            "message": "Invalid tool call for CUS_abc123; contact test@example.com or 555-123-4567.",
        },
    }))
    restore = install_requests_guard(
        requests, endpoint=ENDPOINT, ledger=ledger
    )
    try:
        requests.post(ENDPOINT, **call_args())
    finally:
        restore()

    saved = json.loads((tmp_path / "ledger.json").read_text(encoding="utf-8"))
    error = saved["calls"][-1]["provider_error"]
    assert error["type"] == "invalid_request_error"
    assert error["code"] == "tool_use_failed"
    assert "[ID]" in error["message"]
    assert "[EMAIL]" in error["message"]
    assert "[PHONE]" in error["message"]
    assert "test@example.com" not in json.dumps(saved)
