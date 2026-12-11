"""Verify immutable prior Groq records used as budget carry-in."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


def _resolve_artifact(root: Path, relative_path: str) -> Path:
    candidate = (root / relative_path).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError("Historical exposure artifact escapes the project root.")
    if not candidate.is_file():
        raise ValueError(f"Historical exposure artifact is missing: {relative_path}")
    return candidate


def _verify_artifacts(root: Path, artifacts: Any) -> None:
    if not isinstance(artifacts, list) or not artifacts:
        raise ValueError("Each historical exposure source must list its evidence artifacts.")
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            raise ValueError("Historical exposure artifact entries must be objects.")
        relative_path = artifact.get("path")
        expected_hash = artifact.get("sha256")
        if not isinstance(relative_path, str) or not isinstance(expected_hash, str):
            raise ValueError("Historical exposure artifacts require a path and SHA-256.")
        if len(expected_hash) != 64 or any(ch not in "0123456789abcdef" for ch in expected_hash):
            raise ValueError("Historical exposure artifact SHA-256 is invalid.")
        actual_hash = hashlib.sha256(
            _resolve_artifact(root, relative_path).read_bytes()
        ).hexdigest()
        if actual_hash != expected_hash:
            raise ValueError(f"Historical exposure artifact changed: {relative_path}")


def load_historical_exposure_manifest(
    manifest_path: str | Path,
    project_root: str | Path,
) -> tuple[Decimal, dict[str, Any], str]:
    """Return a verified USD carry-in, manifest content, and manifest SHA-256."""

    root = Path(project_root).resolve()
    manifest_file = Path(manifest_path).resolve()
    if manifest_file != root and root not in manifest_file.parents:
        raise ValueError("Historical exposure manifest must be inside the project.")
    if not manifest_file.is_file():
        raise ValueError("Historical exposure manifest does not exist.")

    raw = manifest_file.read_bytes()
    manifest = json.loads(raw.decode("utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported historical exposure manifest format.")
    if manifest.get("currency") != "USD":
        raise ValueError("Historical exposure manifest currency must be USD.")

    sources = manifest.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("Historical exposure manifest has no source records.")
    total = Decimal("0")
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Historical exposure source entries must be objects.")
        _verify_artifacts(root, source.get("artifacts"))
        components = source.get("components_usd")
        if not isinstance(components, dict) or not components:
            raise ValueError("Historical exposure sources require cost components.")
        try:
            source_total = sum((Decimal(str(value)) for value in components.values()), Decimal("0"))
            stated_source_total = Decimal(str(source.get("exposure_usd")))
        except (InvalidOperation, TypeError) as error:
            raise ValueError("Historical exposure amount is invalid.") from error
        if source_total < 0 or source_total != stated_source_total:
            raise ValueError("Historical exposure source total does not match its components.")
        total += source_total

    try:
        stated_total = Decimal(str(manifest.get("total_historical_exposure_usd")))
    except InvalidOperation as error:
        raise ValueError("Historical exposure total is invalid.") from error
    if total != stated_total:
        raise ValueError("Historical exposure total does not match the source records.")

    for duplicate in manifest.get("excluded_duplicate_sources", []):
        if not isinstance(duplicate, dict):
            raise ValueError("Excluded duplicate entries must be objects.")
        _verify_artifacts(root, duplicate.get("artifacts"))

    return total, manifest, hashlib.sha256(raw).hexdigest()
