"""Versioned system prompts used by ServiceMate and controlled evaluations."""

from pathlib import Path


PROMPT_DIRECTORY = Path(__file__).resolve().parents[1] / "prompts"
PROMPT_FILES = {
    "baseline": PROMPT_DIRECTORY / "system_prompt_baseline.txt",
    "few_shot": PROMPT_DIRECTORY / "system_prompt_few_shot.txt",
    "compact": PROMPT_DIRECTORY / "system_prompt_compact.txt",
}


def load_system_prompt(variant: str = "baseline") -> str:
    """Load one known prompt version without silently falling back."""

    path = PROMPT_FILES.get(variant)
    if path is None:
        raise ValueError(f"Unknown prompt variant: {variant}")
    return path.read_text(encoding="utf-8")
