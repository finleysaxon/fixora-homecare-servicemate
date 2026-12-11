import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend")
)

from app.main import (
    SYSTEM_PROMPT,
    _build_system_instruction,
)


def test_saved_memory_is_added_to_system_instruction():
    memories = [
        {
            "memory_key": "preferred_appliance",
            "memory_value": "Samsung washing machine",
            "memory_type": "preference",
        }
    ]

    prompt = _build_system_instruction(memories)

    assert SYSTEM_PROMPT in prompt
    assert "preferred_appliance" in prompt
    assert "Samsung washing machine" in prompt
    assert "preference" in prompt


def test_empty_memories_keep_original_system_prompt():
    prompt = _build_system_instruction([])

    assert prompt == SYSTEM_PROMPT


def test_multiple_memories_are_included():
    memories = [
        {
            "memory_key": "preferred_time",
            "memory_value": "Morning appointments",
            "memory_type": "preference",
        },
        {
            "memory_key": "appliance_brand",
            "memory_value": "LG",
            "memory_type": "fact",
        },
    ]

    prompt = _build_system_instruction(memories)

    assert "Morning appointments" in prompt
    assert "LG" in prompt
