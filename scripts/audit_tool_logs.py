"""Read-only, value-free audit of local tool logs and retained JSONL evidence."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SENSITIVE_FIELDS = {
    "address",
    "customer_id",
    "customer_name",
    "description",
    "email",
    "memory_value",
    "name",
    "phone",
    "problem",
}
SCHEDULE_FIELDS = {"appointment_date", "appointment_time"}
REDACTED_VALUES = {None, "", "[REDACTED]"}


def count_fields(
    value: Any,
    field_names: set[str],
    counts: Counter[str],
) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in field_names and child not in REDACTED_VALUES:
                counts[str(key).lower()] += 1
            count_fields(child, field_names, counts)
    elif isinstance(value, list):
        for child in value:
            count_fields(child, field_names, counts)


def count_unredacted_fields(value: Any, counts: Counter[str]) -> None:
    count_fields(value, SENSITIVE_FIELDS, counts)


def audit_database(database_path: Path) -> dict[str, Any]:
    if not database_path.exists():
        return {"available": False}

    uri = f"file:{database_path.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT customer_id, tool_name, status, input_data, output_data "
            "FROM tool_logs"
        ).fetchall()
    finally:
        connection.close()

    status_counts = Counter(str(row["status"]) for row in rows)
    tool_counts = Counter(str(row["tool_name"]) for row in rows)
    raw_customer_id_rows = sum(
        bool(row["customer_id"])
        and not str(row["customer_id"]).startswith("customer_")
        for row in rows
    )
    sensitive_counts: Counter[str] = Counter()
    schedule_counts: Counter[str] = Counter()
    for row in rows:
        for column in ("input_data", "output_data"):
            try:
                payload = json.loads(row[column] or "{}")
            except (TypeError, json.JSONDecodeError):
                continue
            count_unredacted_fields(payload, sensitive_counts)
            count_fields(payload, SCHEDULE_FIELDS, schedule_counts)

    return {
        "available": True,
        "rows": len(rows),
        "statuses": dict(sorted(status_counts.items())),
        "tool_names": dict(sorted(tool_counts.items())),
        "rows_with_non_pseudonymous_customer_id": raw_customer_id_rows,
        "unredacted_sensitive_payload_fields": dict(sorted(sensitive_counts.items())),
        "unredacted_schedule_fields": dict(sorted(schedule_counts.items())),
    }


def audit_traces(evidence_directory: Path) -> dict[str, Any]:
    files = sorted(evidence_directory.glob("*.jsonl"))
    event_counts: Counter[str] = Counter()
    sensitive_counts: Counter[str] = Counter()
    schedule_counts: Counter[str] = Counter()
    malformed_lines = 0
    total_events = 0
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue
            if not isinstance(event, dict):
                malformed_lines += 1
                continue
            total_events += 1
            event_counts[str(event.get("event_type", "unknown"))] += 1
            count_unredacted_fields(event, sensitive_counts)
            count_fields(event, SCHEDULE_FIELDS, schedule_counts)

    return {
        "files": len(files),
        "events": total_events,
        "event_types": dict(sorted(event_counts.items())),
        "malformed_lines": malformed_lines,
        "unredacted_sensitive_fields": dict(sorted(sensitive_counts.items())),
        "synthetic_schedule_fields": dict(sorted(schedule_counts.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=PROJECT_ROOT / "data" / "fixora.db",
        help="SQLite database to inspect in read-only mode",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=PROJECT_ROOT / "evidence",
        help="Directory containing retained JSONL evidence",
    )
    args = parser.parse_args()
    print(json.dumps({
        "database": audit_database(args.database),
        "jsonl_evidence": audit_traces(args.evidence_dir),
        "values_printed": False,
        "database_modified": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
