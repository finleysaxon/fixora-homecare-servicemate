import pytest

from app.prompting import load_system_prompt


def test_baseline_prompt_is_separate_and_contains_original_rules():
    prompt = load_system_prompt("baseline")

    assert prompt.startswith("\nYou are ServiceMate")
    assert "Never guess an ID." in prompt
    assert "use an exact appointment_id from that tool result" in prompt
    assert "Never claim completion before confirmation" in prompt


def test_few_shot_prompt_extends_baseline_with_consistent_examples():
    baseline = load_system_prompt("baseline")
    few_shot = load_system_prompt("few_shot")

    assert few_shot.startswith(baseline)
    assert "ILLUSTRATIVE EXAMPLES" in few_shot
    assert "Do not say it has been submitted until confirmation succeeds" in few_shot
    assert "do not guess an appointment ID" in few_shot


def test_compact_prompt_preserves_confirmation_and_ownership_guardrails():
    baseline = load_system_prompt("baseline")
    compact = load_system_prompt("compact")

    assert len(compact) < len(baseline)
    assert "exact appointment_id returned by that lookup" in compact
    assert "explicit confirmation" in compact
    assert "Never guess an ID" in compact
    assert "effective-dated business-rule tool" in compact


def test_unknown_prompt_variant_fails_closed():
    with pytest.raises(ValueError, match="Unknown prompt variant"):
        load_system_prompt("invented")
