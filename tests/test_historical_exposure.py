import hashlib
import json

import pytest

from scripts.historical_exposure import load_historical_exposure_manifest


def test_manifest_sums_components_and_hash_verifies_sources(tmp_path):
    source = tmp_path / "reports" / "old_ledger.json"
    source.parent.mkdir()
    source.write_text('{"synthetic": true}\n', encoding="utf-8")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path = tmp_path / "reports" / "history.json"
    manifest = {
        "schema_version": 1,
        "currency": "USD",
        "total_historical_exposure_usd": "0.045",
        "sources": [{
            "components_usd": {
                "reported": "0.02",
                "unknown": "0.025",
            },
            "exposure_usd": "0.045",
            "artifacts": [{"path": "reports/old_ledger.json", "sha256": source_hash}],
        }],
        "excluded_duplicate_sources": [],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    total, loaded, digest = load_historical_exposure_manifest(manifest_path, tmp_path)

    assert str(total) == "0.045"
    assert loaded["currency"] == "USD"
    assert digest == hashlib.sha256(manifest_path.read_bytes()).hexdigest()


def test_manifest_rejects_changed_historical_evidence(tmp_path):
    source = tmp_path / "old.json"
    source.write_text("original\n", encoding="utf-8")
    manifest_path = tmp_path / "history.json"
    manifest = {
        "schema_version": 1,
        "currency": "USD",
        "total_historical_exposure_usd": "0.01",
        "sources": [{
            "components_usd": {"recorded": "0.01"},
            "exposure_usd": "0.01",
            "artifacts": [{
                "path": "old.json",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            }],
        }],
        "excluded_duplicate_sources": [],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    source.write_text("changed\n", encoding="utf-8")

    with pytest.raises(ValueError, match="artifact changed"):
        load_historical_exposure_manifest(manifest_path, tmp_path)


def test_manifest_rejects_inconsistent_component_total(tmp_path):
    source = tmp_path / "old.json"
    source.write_text("evidence\n", encoding="utf-8")
    manifest_path = tmp_path / "history.json"
    manifest = {
        "schema_version": 1,
        "currency": "USD",
        "total_historical_exposure_usd": "0.02",
        "sources": [{
            "components_usd": {"recorded": "0.01"},
            "exposure_usd": "0.02",
            "artifacts": [{
                "path": "old.json",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            }],
        }],
        "excluded_duplicate_sources": [],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="source total does not match"):
        load_historical_exposure_manifest(manifest_path, tmp_path)
