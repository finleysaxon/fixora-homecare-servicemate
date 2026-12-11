import json

import pytest

from scripts import run_conversation_scenarios as runner
from scripts.run_conversation_scenarios import _retry_after_wait_seconds


def _write_reference(tmp_path, statuses):
    report_dir = tmp_path / "reports" / "run"
    report_dir.mkdir(parents=True)
    report = {
        "run_id": "original-run-123",
        "provider": "Groq",
        "model": "openai/gpt-oss-20b",
        "attempt_kind": "original",
        "selected_count": len(statuses),
        "scenario_results": [
            {"id": f"C{index:02d}", "status": status}
            for index, status in enumerate(statuses, start=1)
        ],
    }
    (report_dir / "scenario_results_original.json").write_text(
        json.dumps(report),
        encoding="utf-8",
    )


def test_groq_retry_requires_full_retained_failed_original(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)
    _write_reference(tmp_path, ["REQUEST_FAILED", "REQUEST_FAILED"])

    runner._validate_groq_retry_reference(
        "original-run-123",
        ["C01", "C02"],
        attempt_kind="retry",
        selected_ids=["C01", "C02"],
    )


@pytest.mark.parametrize(
    "statuses",
    [
        ["PASS", "REQUEST_FAILED"],
        ["FAIL", "REQUEST_FAILED"],
    ],
)
def test_groq_retry_rejects_an_original_with_completed_scenarios(
    tmp_path,
    monkeypatch,
    statuses,
):
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)
    _write_reference(tmp_path, statuses)

    with pytest.raises(SystemExit, match="no completed cases"):
        runner._validate_groq_retry_reference(
            "original-run-123",
            ["C01", "C02"],
            attempt_kind="retry",
            selected_ids=["C01", "C02"],
        )


def test_groq_focused_retest_selects_only_prior_rate_limited_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)
    _write_reference(tmp_path, ["PASS", "FAIL", "RATE_LIMITED"])

    runner._validate_groq_retry_reference(
        "original-run-123",
        ["C01", "C02", "C03"],
        attempt_kind="focused_retest",
        selected_ids=["C03"],
    )

    with pytest.raises(SystemExit, match="exactly match"):
        runner._validate_groq_retry_reference(
            "original-run-123",
            ["C01", "C02", "C03"],
            attempt_kind="focused_retest",
            selected_ids=["C02", "C03"],
        )


def test_rate_limit_cooldown_uses_provider_delay_or_conservative_fallback():
    assert _retry_after_wait_seconds([{
        "status_code": 429,
        "provider_error": {"message": "Please try again in 5.385s."},
    }]) == 7
    assert _retry_after_wait_seconds([{"status_code": 429}]) == 60
