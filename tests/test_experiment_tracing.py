import json
import base64
from types import SimpleNamespace

import pytest

from scripts.evaluation_budget import GroqSpendLedger, install_requests_guard
from scripts.experiment_tracing import (
    RawExperimentTrace,
    install_test_client_trace,
    install_tool_dispatch_trace,
)


MODEL = "openai/gpt-oss-20b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class Response:
    def __init__(self, status_code, raw_body):
        self.status_code = status_code
        self.content = raw_body.encode("utf-8")
        self.text = raw_body

    def json(self):
        return json.loads(self.text)


class FakeRequests:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, *args, **kwargs):
        self.calls.append((url, args, kwargs))
        return self.response


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, *args, **kwargs):
        self.calls.append((url, args, kwargs))
        return self.response


def _read_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_raw_trace_preserves_prompts_tool_args_results_and_provider_response(tmp_path):
    trace_path = tmp_path / "raw.jsonl"
    writer = RawExperimentTrace(trace_path, "synthetic-run")
    writer.set_scenario("C07")

    prompt = "Synthetic customer asks for a refrigerator repair."
    app_reply = Response(200, '{"reply":"I prepared a proposal.","pending_actions":[]}')
    client = FakeClient(app_reply)
    restore_client = install_test_client_trace(client, writer)
    try:
        client.post("/api/chat", json={
            "provider": "Groq",
            "customer_id": "CUS_SYNTHETIC_07",
            "message": prompt,
            "history": [],
        })
        client.post("/api/confirm", json={
            "customer_id": "CUS_SYNTHETIC_07",
            "pending_action_id": "PEND_SYNTHETIC_07",
            "confirmed": True,
        })
    finally:
        restore_client()

    raw_model_body = json.dumps({
        "choices": [{
            "message": {
                "content": None,
                "tool_calls": [{
                    "function": {
                        "name": "create_repair_request",
                        "arguments": '{"appliance":"Refrigerator","problem":"Not cooling"}',
                    },
                }],
            },
        }],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }, separators=(",", ":"))
    provider_request = {
        "model": MODEL,
        "max_completion_tokens": 768,
        "messages": [
            {"role": "system", "content": "Exact baseline system prompt."},
            {"role": "user", "content": prompt},
        ],
        "tools": [{"type": "function", "function": {"name": "create_repair_request"}}],
    }
    provider_requests = FakeRequests(Response(200, raw_model_body))
    ledger = GroqSpendLedger(0.05, tmp_path / "spend.json", MODEL)
    restore_guard = install_requests_guard(
        provider_requests,
        endpoint=ENDPOINT,
        ledger=ledger,
        trace_writer=writer,
    )
    try:
        provider_requests.post(
            ENDPOINT,
            headers={"Authorization": "Bearer test-secret-must-never-be-recorded"},
            json=provider_request,
        )
    finally:
        restore_guard()

    args = {"appliance": "Refrigerator", "problem": "Not cooling", "urgency": "High"}
    result = {"success": True, "confirmation_required": True, "proposed_action": args}
    app_module = SimpleNamespace(
        execute_agent_tool=lambda tool_name, arguments, customer_id: result
    )
    restore_tool = install_tool_dispatch_trace(app_module, writer)
    try:
        app_module.execute_agent_tool("create_repair_request", args, "CUS_SYNTHETIC_07")
    finally:
        restore_tool()

    events = _read_events(trace_path)
    app_request = next(event for event in events if event["event_type"] == "application_request")
    confirm_request = next(
        event for event in events
        if event["event_type"] == "application_request" and event["path"] == "/api/confirm"
    )
    provider_request_event = next(event for event in events if event["event_type"] == "provider_request")
    provider_response_event = next(event for event in events if event["event_type"] == "provider_response")
    tool_event = next(event for event in events if event["event_type"] == "tool_execution")

    assert app_request["request_body"]["message"] == prompt
    assert confirm_request["request_body"]["confirmed"] is True
    assert provider_request_event["request_body"] == provider_request
    assert provider_response_event["response_body"] == raw_model_body
    assert provider_response_event["response_body_base64"] == base64.b64encode(
        raw_model_body.encode("utf-8")
    ).decode("ascii")
    assert tool_event["arguments"] == args
    assert tool_event["result"] == result
    assert {event["scenario_id"] for event in events} == {"C07"}
    trace_text = trace_path.read_text(encoding="utf-8")
    assert "test-secret-must-never-be-recorded" not in trace_text
    assert "Authorization" not in trace_text


def test_raw_trace_rejects_credential_fields_and_does_not_write_them(tmp_path):
    trace_path = tmp_path / "raw.jsonl"
    writer = RawExperimentTrace(trace_path, "synthetic-run")

    with pytest.raises(ValueError, match="credential-bearing field"):
        writer.write_event({
            "event_type": "unsafe",
            "headers": {"Authorization": "Bearer secret"},
        })

    assert not trace_path.exists()


def test_raw_trace_refuses_to_overwrite_existing_evidence(tmp_path):
    trace_path = tmp_path / "raw.jsonl"
    trace_path.write_text("preserved evidence\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        RawExperimentTrace(trace_path, "new-run")

    assert trace_path.read_text(encoding="utf-8") == "preserved evidence\n"

