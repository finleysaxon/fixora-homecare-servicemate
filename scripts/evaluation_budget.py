"""Persistent, evaluation-only Groq spend guard.

The Groq guard reserves the cost of one full-context request and the request's
maximum output before allowing it. Complete provider usage settles to actual
cost; missing or ambiguous usage, including HTTP 429, retains the full
reservation as conservative exposure.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MAX_AUTHORIZED_CAP_USD = 4.50
MODEL_AUTHORIZED_CAP_USD = {
    "gemini-3.5-flash-lite": 0.05,
    "openai/gpt-oss-20b": MAX_AUTHORIZED_CAP_USD,
}
PROVIDER_RATES_USD_PER_MILLION = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    # Direct current model-card pricing.
    "openai/gpt-oss-20b": {"input": 0.17, "output": 0.36},
}
PROVIDER_CONTEXT_WINDOWS = {
    "gemini-3.5-flash-lite": 1_048_576,
    "openai/gpt-oss-20b": 131_072,
}
PROVIDER_MAX_COMPLETION_TOKENS = {
    # Groq's current model page lists a 65,536-token completion ceiling.
    "openai/gpt-oss-20b": 65_536,
}
PROVIDER_PRICING_SOURCES = {
    "gemini-3.5-flash-lite": "https://ai.google.dev/gemini-api/docs/pricing",
    "openai/gpt-oss-20b": "https://console.groq.com/docs/model/openai/gpt-oss-20b",
}


class SpendLimitExceeded(RuntimeError):
    """Raised before a provider request when its maximum exposure exceeds cap."""


class GroqSpendLedger:
    """Track estimated charges without storing prompts, arguments, or keys."""

    def __init__(
        self,
        cap_usd: float,
        path: str | Path,
        model: str,
        *,
        historical_exposure_usd: float = 0.0,
        historical_manifest_sha256: str | None = None,
    ):
        model_cap = MODEL_AUTHORIZED_CAP_USD.get(model)
        if model_cap is None:
            raise ValueError(f"No spend cap authorization for model: {model}")
        if not math.isfinite(cap_usd) or cap_usd <= 0 or cap_usd > model_cap:
            raise ValueError(
                f"Spend cap for {model} must be positive and no more than ${model_cap:.2f}."
            )
        if (
            not math.isfinite(historical_exposure_usd)
            or historical_exposure_usd < 0
            or historical_exposure_usd >= cap_usd
        ):
            raise ValueError("Historical Groq exposure must be nonnegative and below the run cap.")
        if historical_manifest_sha256 is not None and not re.fullmatch(
            r"[0-9a-f]{64}", historical_manifest_sha256
        ):
            raise ValueError("Historical exposure manifest SHA-256 is invalid.")
        if model not in PROVIDER_RATES_USD_PER_MILLION:
            raise ValueError(f"No verified rate card for model: {model}")

        self.path = Path(path).resolve()
        self.model = model
        self.cap_usd = float(cap_usd)
        self.rates = PROVIDER_RATES_USD_PER_MILLION[model]
        self.context_window = PROVIDER_CONTEXT_WINDOWS[model]
        self._lock = threading.RLock()
        self.stop_reason: str | None = None

        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            if self.data.get("model") != model:
                raise ValueError("Spend ledger model does not match this run.")
            if abs(float(self.data.get("cap_usd", -1)) - self.cap_usd) > 1e-9:
                raise ValueError("Spend ledger cap does not match this run.")
            if self.data.get("rates_usd_per_million") != self.rates:
                raise ValueError("Spend ledger rates do not match this run.")
            if self.data.get("context_window_tokens") != self.context_window:
                raise ValueError("Spend ledger context bound does not match this run.")
            if self.data.get("maximum_completion_tokens") != PROVIDER_MAX_COMPLETION_TOKENS.get(model):
                raise ValueError("Spend ledger output bound does not match this run.")
            if abs(
                float(self.data.get("historical_exposure_usd", 0.0))
                - float(historical_exposure_usd)
            ) > 1e-9:
                raise ValueError("Spend ledger historical exposure does not match this run.")
            if self.data.get("historical_manifest_sha256") != historical_manifest_sha256:
                raise ValueError("Spend ledger historical manifest does not match this run.")
            self.stop_reason = self.data.get("halted_reason")
            self._recover_interrupted_reservation()
        else:
            self.data = {
                "schema_version": 1,
                "model": model,
                "cap_usd": self.cap_usd,
                "rates_usd_per_million": dict(self.rates),
                "context_window_tokens": self.context_window,
                "maximum_completion_tokens": PROVIDER_MAX_COMPLETION_TOKENS.get(model),
                "input_reservation_strategy": (
                    "full_context_window"
                    if model == "openai/gpt-oss-20b"
                    else "caller_supplied_verified_bound"
                ),
                "pricing_basis": "standard rates on direct model card checked 2026-12-11",
                "pricing_source": PROVIDER_PRICING_SOURCES[model],
                "started_at": self._now(),
                "reported_spend_usd": 0.0,
                "unknown_exposure_usd": 0.0,
                "historical_exposure_usd": float(historical_exposure_usd),
                "historical_manifest_sha256": historical_manifest_sha256,
                "calls": [],
                "in_flight": None,
            }
            self._save()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(
            self.path.name + f".{uuid.uuid4().hex}.tmp"
        )
        temporary.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.path)

    def _recover_interrupted_reservation(self) -> None:
        reservation = self.data.get("in_flight")
        if not reservation:
            return
        exposure = float(reservation.get("reserved_usd", 0.0))
        self.data["unknown_exposure_usd"] = round(
            float(self.data.get("unknown_exposure_usd", 0.0)) + exposure,
            9,
        )
        self.data.setdefault("calls", []).append({
            "timestamp": self._now(),
            "status": "interrupted_unknown_usage",
            "reserved_usd": exposure,
        })
        self.data["in_flight"] = None
        self._save()

    def halt(self, reason: str) -> None:
        """Persist a fail-closed condition that prohibits later requests."""

        with self._lock:
            self.stop_reason = str(reason)[:500]
            self.data["halted_reason"] = self.stop_reason
            self._save()

    def worst_case_call_usd(
        self,
        max_completion_tokens: int,
        max_input_tokens: int | None = None,
    ) -> float:
        input_token_bound = self.context_window
        if max_input_tokens is not None:
            input_token_bound = min(
                self.context_window,
                max(0, int(max_input_tokens)),
            )
        input_rate = self.rates["input"]
        output_rate = self.rates["output"]
        return (
            input_token_bound * input_rate
            + max(0, int(max_completion_tokens)) * output_rate
        ) / 1_000_000

    def reserve(
        self,
        max_completion_tokens: int,
        *,
        max_input_tokens: int | None = None,
    ) -> str:
        with self._lock:
            if self.stop_reason:
                raise SpendLimitExceeded(
                    f"Spend guard is halted: {self.stop_reason}"
                )
            if self.data.get("in_flight"):
                raise RuntimeError("A spend reservation is already in flight.")
            if self.model == "openai/gpt-oss-20b":
                if (
                    isinstance(max_completion_tokens, bool)
                    or not isinstance(max_completion_tokens, int)
                    or max_completion_tokens <= 0
                    or max_completion_tokens
                    > PROVIDER_MAX_COMPLETION_TOKENS[self.model]
                ):
                    raise SpendLimitExceeded(
                        "No verified maximum output bound exists for this request."
                    )
                if (
                    max_input_tokens is not None
                    and int(max_input_tokens) < self.context_window
                ):
                    raise SpendLimitExceeded(
                        "GPT-OSS-20B requests must reserve the full verified context window."
                    )
            reserved_input_tokens = self.context_window
            if max_input_tokens is not None:
                reserved_input_tokens = min(
                    self.context_window,
                    max(0, int(max_input_tokens)),
                )
            reserve_usd = self.worst_case_call_usd(
                max_completion_tokens,
                max_input_tokens=reserved_input_tokens,
            )
            accounted = (
                float(self.data.get("reported_spend_usd", 0.0))
                + float(self.data.get("unknown_exposure_usd", 0.0))
                + float(self.data.get("historical_exposure_usd", 0.0))
            )
            if accounted + reserve_usd > self.cap_usd + 1e-12:
                self.stop_reason = (
                    "The next maximum-input request could exceed the approved "
                    f"${self.cap_usd:.2f} provider spend cap."
                )
                self.data.setdefault("calls", []).append({
                    "timestamp": self._now(),
                    "status": "blocked_before_request",
                    "accounted_usd": round(accounted, 9),
                    "required_reserve_usd": round(reserve_usd, 9),
                })
                self._save()
                raise SpendLimitExceeded(self.stop_reason)

            reservation_id = uuid.uuid4().hex
            self.data["in_flight"] = {
                "reservation_id": reservation_id,
                "reserved_usd": reserve_usd,
                "max_input_tokens": reserved_input_tokens,
                "max_completion_tokens": int(max_completion_tokens),
                "reserved_at": self._now(),
            }
            self._save()
            return reservation_id

    def settle(
        self,
        reservation_id: str,
        *,
        status_code: int | None,
        usage: dict[str, Any] | None,
        provider_error: dict[str, str] | None = None,
    ) -> None:
        with self._lock:
            reservation = self.data.get("in_flight")
            if not reservation or reservation.get("reservation_id") != reservation_id:
                raise RuntimeError("Spend reservation was lost or replaced.")

            reserved = float(reservation["reserved_usd"])
            input_bound = int(reservation["max_input_tokens"])
            output_bound = int(reservation["max_completion_tokens"])
            if status_code == 429:
                charge = reserved
                usage_source = "rate_limited_full_reservation"
            elif (
                isinstance(usage, dict)
                and type(usage.get("prompt_tokens")) is int
                and type(usage.get("completion_tokens")) is int
                and usage["prompt_tokens"] >= 0
                and usage["completion_tokens"] >= 0
                and (
                    "total_tokens" not in usage
                    or (
                        type(usage.get("total_tokens")) is int
                        and usage["total_tokens"]
                        == usage["prompt_tokens"] + usage["completion_tokens"]
                    )
                )
            ):
                input_tokens = usage["prompt_tokens"]
                output_tokens = usage["completion_tokens"]
                usage_charge = (
                    input_tokens * self.rates["input"]
                    + output_tokens * self.rates["output"]
                ) / 1_000_000
                if input_tokens <= input_bound and output_tokens <= output_bound:
                    charge = usage_charge
                    usage_source = "provider_usage"
                else:
                    # A response outside the reserved bounds means the
                    # provider/model contract was not bounded as expected.
                    # Account the larger exposure and permanently halt this
                    # ledger rather than allowing another request.
                    charge = max(reserved, usage_charge)
                    usage_source = "provider_usage_exceeded_reservation"
                    self.stop_reason = (
                        "Provider-reported token usage exceeded its reserved bound."
                    )
                    self.data["halted_reason"] = self.stop_reason
            else:
                charge = reserved
                usage_source = "unknown_usage_max_reservation"

            if usage_source in {
                "unknown_usage_max_reservation",
                "rate_limited_full_reservation",
                "provider_usage_exceeded_reservation",
            }:
                self.data["unknown_exposure_usd"] = round(
                    float(self.data.get("unknown_exposure_usd", 0.0)) + charge,
                    9,
                )
            else:
                self.data["reported_spend_usd"] = round(
                    float(self.data.get("reported_spend_usd", 0.0)) + charge,
                    9,
                )

            call = {
                "timestamp": self._now(),
                "status": "settled",
                "status_code": status_code,
                "usage_source": usage_source,
                "reserved_usd": round(reserved, 9),
                "charged_or_reserved_usd": round(charge, 9),
                "max_input_tokens": input_bound,
                "max_completion_tokens": output_bound,
            }
            if usage_source == "provider_usage":
                call["input_tokens"] = input_tokens
                call["output_tokens"] = output_tokens
            elif usage_source == "provider_usage_exceeded_reservation":
                call["reported_input_tokens"] = input_tokens
                call["reported_output_tokens"] = output_tokens
            if provider_error:
                call["provider_error"] = provider_error
            self.data.setdefault("calls", []).append(call)
            self.data["in_flight"] = None
            self.data["updated_at"] = self._now()
            self._save()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            reported = float(self.data.get("reported_spend_usd", 0.0))
            unknown = float(self.data.get("unknown_exposure_usd", 0.0))
            historical = float(self.data.get("historical_exposure_usd", 0.0))
            in_flight = self.data.get("in_flight") or {}
            in_flight_usd = float(in_flight.get("reserved_usd", 0.0))
            accounted = reported + unknown + historical + in_flight_usd
            return {
                "cap_usd": self.cap_usd,
                "reported_spend_usd": round(reported, 9),
                "unknown_exposure_usd": round(unknown, 9),
                "historical_exposure_usd": round(historical, 9),
                "historical_manifest_sha256": self.data.get("historical_manifest_sha256"),
                "in_flight_reserved_usd": round(in_flight_usd, 9),
                "accounted_usd": round(accounted, 9),
                "remaining_usd": round(max(0.0, self.cap_usd - accounted), 9),
                "calls_recorded": len(self.data.get("calls", [])),
                "provider_errors": [
                    call["provider_error"]
                    for call in self.data.get("calls", [])
                    if call.get("provider_error")
                ],
                "ledger_path": str(self.path),
            }


def install_requests_guard(
    requests_module: Any,
    *,
    endpoint: str,
    ledger: GroqSpendLedger,
    trace_writer: Any | None = None,
    minimum_interval_seconds: float = 0.0,
):
    """Patch one process's requests.post for the Groq scenario runner only."""
    if (
        not math.isfinite(minimum_interval_seconds)
        or minimum_interval_seconds < 0
        or minimum_interval_seconds > 120
    ):
        raise ValueError("Minimum provider request interval must be between 0 and 120 seconds.")
    original_post = requests_module.post
    last_request_started: float | None = None

    def guarded_post(url: str, *args: Any, **kwargs: Any):
        nonlocal last_request_started
        if url != endpoint:
            return original_post(url, *args, **kwargs)
        payload = kwargs.get("json")
        if not isinstance(payload, dict):
            raise SpendLimitExceeded(
                "Groq spend guard requires a JSON request body; request blocked."
            )
        if payload.get("model") != ledger.model:
            raise ValueError("Groq request model does not match the spend ledger.")
        max_completion_tokens = payload.get("max_completion_tokens")
        if (
            isinstance(max_completion_tokens, bool)
            or not isinstance(max_completion_tokens, int)
            or max_completion_tokens <= 0
            or max_completion_tokens
            > PROVIDER_MAX_COMPLETION_TOKENS.get(ledger.model, 0)
        ):
            raise SpendLimitExceeded(
                "Request has no verified maximum output-token bound; request blocked."
            )
        completions = payload.get("n", 1)
        if type(completions) is not int or completions != 1:
            raise SpendLimitExceeded(
                "Spend guard only supports one completion per request; request blocked."
            )
        # An API payload byte heuristic is not a documented maximum token
        # count. Use the model's published hard context ceiling for every
        # accepted request. The provider rejects requests beyond that ceiling,
        # so billed input cannot exceed this reserved bound.
        reservation_id = ledger.reserve(
            max_completion_tokens,
        )
        wait_seconds = 0.0
        if last_request_started is not None and minimum_interval_seconds:
            wait_seconds = max(
                0.0,
                minimum_interval_seconds - (time.monotonic() - last_request_started),
            )
        if wait_seconds:
            try:
                if trace_writer is not None:
                    trace_writer.write_event({
                        "event_type": "provider_request_spacing_wait",
                        "wait_seconds": round(wait_seconds, 3),
                        "reason": "minimum_request_interval",
                    })
                time.sleep(wait_seconds)
            except Exception as error:
                ledger.halt("Provider request spacing could not be enforced.")
                raise RuntimeError("Provider request spacing failed; request blocked.") from error
        if trace_writer is not None:
            try:
                trace_writer.write_event({
                    "event_type": "provider_request",
                    "http_method": "POST",
                    "url": url,
                    "request_body": payload,
                })
            except Exception as error:
                ledger.halt("Raw provider request trace could not be written.")
                # Retain the in-flight reservation conservatively. No network
                # call is sent when the required raw evidence cannot be saved.
                raise RuntimeError("Provider request trace write failed; request blocked.") from error
        last_request_started = time.monotonic()
        try:
            response = original_post(url, *args, **kwargs)
        except BaseException as error:
            ledger.settle(
                reservation_id,
                status_code=None,
                usage=None,
            )
            if trace_writer is not None:
                try:
                    trace_writer.write_event({
                        "event_type": "provider_transport_error",
                        "http_method": "POST",
                        "url": url,
                        "exception_type": type(error).__name__,
                    })
                except Exception:
                    ledger.halt("Raw provider transport trace could not be written.")
                    raise RuntimeError("Provider transport trace write failed.") from error
            raise

        usage = None
        provider_error = None
        try:
            body = response.json()
            usage = body.get("usage") if isinstance(body, dict) else None
            error_body = body.get("error") if isinstance(body, dict) else None
            if response.status_code >= 400 and isinstance(error_body, dict):
                provider_error = {}
                for key in ("type", "code", "param"):
                    value = error_body.get(key)
                    if isinstance(value, str) and value:
                        provider_error[key] = value[:120]
                message = error_body.get("message")
                if isinstance(message, str) and message:
                    message = re.sub(
                        r"\b[^\s@]+@[^\s@]+\.[^\s@]+\b",
                        "[EMAIL]",
                        message,
                    )
                    message = re.sub(
                        r"\b(?:CUS|APT|REP|WAR|MEM|PEND)_[A-Za-z0-9_-]+\b",
                        "[ID]",
                        message,
                    )
                    message = re.sub(
                        r"(?<!\w)(?:\+?\d[\d() .-]{8,}\d)(?!\w)",
                        "[PHONE]",
                        message,
                    )
                    message = re.sub(
                        r"(?i)\bBearer\s+\S+|\bgsk_[A-Za-z0-9_-]+",
                        "[CREDENTIAL]",
                        message,
                    )
                    provider_error["message"] = " ".join(message.split())[:500]
        except Exception:
            usage = None
        ledger.settle(
            reservation_id,
            status_code=int(response.status_code),
            usage=usage,
            provider_error=provider_error,
        )
        if trace_writer is not None:
            try:
                raw_body = getattr(response, "content", None)
                if isinstance(raw_body, bytes):
                    raw_body = raw_body.decode("utf-8", errors="replace")
                if not isinstance(raw_body, str):
                    raw_body = getattr(response, "text", "")
                raw_bytes = getattr(response, "content", None)
                if not isinstance(raw_bytes, bytes):
                    raw_bytes = raw_body.encode("utf-8", errors="replace")
                trace_writer.write_event({
                    "event_type": "provider_response",
                    "http_method": "POST",
                    "url": url,
                    "status_code": int(response.status_code),
                    "response_body": raw_body,
                    "response_body_base64": base64.b64encode(raw_bytes).decode("ascii"),
                })
            except Exception as error:
                ledger.halt("Raw provider response trace could not be written.")
                raise RuntimeError("Provider response trace write failed; run halted.") from error
        return response

    requests_module.post = guarded_post

    def restore() -> None:
        requests_module.post = original_post

    return restore


ProviderSpendLedger = GroqSpendLedger
