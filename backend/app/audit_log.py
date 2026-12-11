"""Privacy-aware JSONL telemetry for local evaluation evidence."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "servicemate.jsonl"

_WRITE_LOCK = threading.Lock()
_SAFE_STRING_FIELDS = {
    "event_type",
    "trace_id",
    "provider",
    "model",
    "tool_name",
    "status",
    "action_type",
    "error_type",
    "rule_id",
    "session_date",
    "customer_ref",
}
_SAFE_NUMBER_FIELDS = {
    "round_number",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "latency_ms",
    "status_code",
    "cancellation_fee_inr",
    "fee_window_hours",
    "hours_remaining",
}
_SAFE_BOOLEAN_FIELDS = {
    "success",
    "confirmation_required",
    "read_only",
}
_SAFE_STRING_LIST_FIELDS = {"tool_names", "argument_names"}
_REDACTED = "[REDACTED]"


def pseudonymize(value: str | None) -> str | None:
    """Return a stable non-reversible reference for an internal customer ID."""

    if not value:
        return None
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"customer_{digest}"


def redact_payload(value: Any, key: str | None = None) -> Any:
    """Keep evaluation metadata while removing free text and identifiers."""

    key_name = (key or "").lower()
    if key_name in _SAFE_STRING_FIELDS:
        return value if isinstance(value, str) else _REDACTED
    if key_name in _SAFE_NUMBER_FIELDS:
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else _REDACTED
    if key_name in _SAFE_BOOLEAN_FIELDS:
        return value if isinstance(value, bool) else _REDACTED

    if key_name in _SAFE_STRING_LIST_FIELDS and isinstance(value, list):
        return [
            item if isinstance(item, str) and item.replace("_", "").isalnum()
            else _REDACTED
            for item in value
        ]

    if isinstance(value, dict):
        return {
            str(item_key): redact_payload(item_value, str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, list):
        return [redact_payload(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _REDACTED


def write_event(event: dict[str, Any]) -> str | None:
    """Append a sanitized event; never let logging break a customer action."""

    event_id = uuid.uuid4().hex
    payload = {
        "event_id": event_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **redact_payload(event),
    }
    log_path = Path(os.getenv("SERVICEMATE_LOG_PATH", str(DEFAULT_LOG_PATH)))

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with _WRITE_LOCK:
            with log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except OSError:
        return None
    return event_id


def record_llm_call(
    *,
    trace_id: str,
    provider: str,
    model: str,
    status: str,
    latency_ms: int,
    input_tokens: int = 0,
    output_tokens: int = 0,
    round_number: int = 0,
    tool_names: list[str] | None = None,
    status_code: int | None = None,
    error_type: str | None = None,
) -> str | None:
    """Record one provider request without storing prompt or response text."""

    return write_event({
        "event_type": "llm_call",
        "trace_id": trace_id,
        "provider": provider,
        "model": model,
        "status": status,
        "latency_ms": latency_ms,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "round_number": round_number,
        "tool_names": tool_names or [],
        "status_code": status_code,
        "error_type": error_type,
    })


def record_tool_call(
    *,
    trace_id: str,
    tool_name: str,
    customer_id: str | None,
    arguments: dict[str, Any] | None,
    result: dict[str, Any] | None,
    status: str | None = None,
) -> str | None:
    """Record one tool attempt with private values and IDs redacted."""

    inner_result = result.get("result") if isinstance(result, dict) else None
    if status:
        call_status = status
    elif result and result.get("confirmation_required"):
        call_status = "confirmation_required"
    elif result and result.get("success") is False:
        call_status = "failed"
    elif isinstance(inner_result, dict) and inner_result.get("success") is False:
        call_status = "failed"
    else:
        call_status = "success"

    return write_event({
        "event_type": "tool_call",
        "trace_id": trace_id,
        "customer_ref": pseudonymize(customer_id),
        "tool_name": tool_name,
        "status": call_status,
        "argument_names": sorted((arguments or {}).keys()),
        "arguments": arguments or {},
        "result": result or {},
    })


def record_confirmation(
    *,
    trace_id: str,
    customer_id: str,
    action_type: str,
    status: str,
    success: bool,
) -> str | None:
    """Record a consent decision without copying action arguments."""

    return write_event({
        "event_type": "confirmation",
        "trace_id": trace_id,
        "customer_ref": pseudonymize(customer_id),
        "action_type": action_type,
        "status": status,
        "success": success,
    })
