"""Raw, credential-excluding traces for isolated synthetic evaluations."""

from __future__ import annotations

import base64
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


_FORBIDDEN_KEYS = {
    "authorization",
    "proxyauthorization",
    "xapikey",
    "apikey",
    "clientsecret",
    "password",
    "passphrase",
    "secret",
    "secretkey",
    "accesstoken",
    "refreshtoken",
    "bearertoken",
    "credential",
    "credentials",
    "headers",
    "cookies",
}


class RawExperimentTrace:
    """Append complete synthetic request/response events without HTTP headers.

    A new file is required for every experiment so prior evidence cannot be
    overwritten or silently mixed into a later run. Values are serialized
    without redaction; credential-bearing field names are rejected.
    """

    def __init__(self, path: str | Path, run_id: str):
        self.path = Path(path).resolve()
        if self.path.exists():
            raise FileExistsError(f"Refusing to overwrite raw trace: {self.path}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.scenario_id: str | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _reject_credential_fields(value: Any, location: str = "event") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                normalized = str(key).lower().replace("_", "").replace("-", "")
                if normalized in _FORBIDDEN_KEYS:
                    raise ValueError(
                        f"Raw trace refuses credential-bearing field at {location}.{key}."
                    )
                RawExperimentTrace._reject_credential_fields(
                    item, f"{location}.{key}"
                )
        elif isinstance(value, list):
            for index, item in enumerate(value):
                RawExperimentTrace._reject_credential_fields(
                    item, f"{location}[{index}]"
                )

    def set_scenario(self, scenario_id: str) -> None:
        self.scenario_id = scenario_id

    def write_event(self, event: dict[str, Any]) -> None:
        if not isinstance(event, dict) or not isinstance(event.get("event_type"), str):
            raise ValueError("Raw trace events require an event_type.")
        self._reject_credential_fields(event)
        record = {
            **event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "scenario_id": self.scenario_id,
        }
        serialized = json.dumps(
            record,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        with self._lock:
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(serialized + "\n")


def _write_or_halt(
    writer: RawExperimentTrace,
    event: dict[str, Any],
    on_trace_failure: Callable[[str], None] | None,
) -> None:
    try:
        writer.write_event(event)
    except Exception:
        if on_trace_failure:
            on_trace_failure("Required raw synthetic trace could not be written.")
        raise


def _response_body(response: Any) -> str:
    content = getattr(response, "content", None)
    if isinstance(content, bytes):
        return content.decode("utf-8", errors="replace")
    text = getattr(response, "text", "")
    return text if isinstance(text, str) else ""


def _response_body_base64(response: Any) -> str:
    content = getattr(response, "content", None)
    if not isinstance(content, bytes):
        content = _response_body(response).encode("utf-8", errors="replace")
    return base64.b64encode(content).decode("ascii")


def install_test_client_trace(
    client: Any,
    writer: RawExperimentTrace,
    *,
    on_trace_failure: Callable[[str], None] | None = None,
):
    """Capture synthetic chat and confirmation HTTP bodies, never headers."""

    original_post = client.post

    def traced_post(url: str, *args: Any, **kwargs: Any):
        request_body = kwargs.get("json")
        _write_or_halt(
            writer,
            {
                "event_type": "application_request",
                "http_method": "POST",
                "path": str(url),
                "request_body": request_body,
            },
            on_trace_failure,
        )
        try:
            response = original_post(url, *args, **kwargs)
        except BaseException as error:
            _write_or_halt(
                writer,
                {
                    "event_type": "application_transport_error",
                    "http_method": "POST",
                    "path": str(url),
                    "exception_type": type(error).__name__,
                },
                on_trace_failure,
            )
            raise
        _write_or_halt(
            writer,
            {
                "event_type": "application_response",
                "http_method": "POST",
                "path": str(url),
                "status_code": int(response.status_code),
                "response_body": _response_body(response),
                "response_body_base64": _response_body_base64(response),
            },
            on_trace_failure,
        )
        return response

    client.post = traced_post

    def restore() -> None:
        client.post = original_post

    return restore


def install_tool_dispatch_trace(
    app_module: Any,
    writer: RawExperimentTrace,
    *,
    on_trace_failure: Callable[[str], None] | None = None,
):
    """Capture complete local tool arguments and results in the test process."""

    original_dispatch = app_module.execute_agent_tool

    def traced_dispatch(tool_name: str, arguments: dict[str, Any], *args, **kwargs):
        try:
            result = original_dispatch(tool_name, arguments, *args, **kwargs)
        except BaseException as error:
            _write_or_halt(
                writer,
                {
                    "event_type": "tool_execution",
                    "tool_name": tool_name,
                    "arguments": arguments,
                    "status": "exception",
                    "exception_type": type(error).__name__,
                },
                on_trace_failure,
            )
            raise
        _write_or_halt(
            writer,
            {
                "event_type": "tool_execution",
                "tool_name": tool_name,
                "arguments": arguments,
                "result": result,
                "status": "returned",
            },
            on_trace_failure,
        )
        return result

    app_module.execute_agent_tool = traced_dispatch

    def restore() -> None:
        app_module.execute_agent_tool = original_dispatch

    return restore

