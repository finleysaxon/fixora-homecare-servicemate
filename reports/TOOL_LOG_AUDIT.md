# Tool-Log Evidence Audit

**Audit date:** 11 December 2026 (Asia/Calcutta)  
**Method:** `scripts/audit_tool_logs.py`, SQLite opened with `mode=ro`; JSONL parsed without printing event values.

## Results

| Source | Result |
|---|---|
| Local database `data/fixora.db` | 186 historical `tool_logs` rows: 181 success and 5 failed. Tool counts: 89 appointment bookings, 38 cancellations, 35 repair requests, 18 warranty enquiries, and 6 reschedules. |
| Historical database identifiers and payloads | All 186 rows contain a non-pseudonymous `customer_id`. Five payload values are under `address` fields and 35 are under `problem` fields without a redaction marker. Appointment dates and times are also present in 95 rows each. This report intentionally omits those values. |
| Retained synthetic JSONL traces under `evidence/` | 11 files, 324 valid events: 166 LLM calls, 121 tool calls, and 37 confirmation events. There were no malformed lines or unredacted values under the audited personal-field names. The scenario traces contain 69 synthetic appointment dates and 69 synthetic appointment times. |
| Default runtime log directory | Contains only `.gitkeep`; the retained evaluation traces are stored under `evidence/`. |

The local database is historical application data and was not changed. Exclude `data/fixora.db` and its historical tool logs from the assignment package. Use the synthetic evaluation traces for the evidence appendix. The retained JSONL set includes pilots and retries as well as completed runs; their labels and reports distinguish exploratory attempts from final evaluations.

## Logging behavior verified in source and tests

`backend/app/audit_log.py` allowlists event metadata, hashes customer references, records tool argument names, and redacts free-text values, appointment dates/times, prompts, and model replies. New SQLite tool-log writes pass their input/output through the same redaction function. Tests in `tests/test_backend_safety.py` verify that synthetic email, phone, address, medical-note, appointment-date/time, prompt, and model-response sentinels do not appear in new logs. The three-process memory evidence also uses synthetic data and a pseudonymous reference.

The local database audit uses SQLite read-only mode and emits only aggregate counts and field names. The audit script does not print row IDs or payload values and does not write to the database.

## Reproduction

From the project root:

```powershell
python scripts/audit_tool_logs.py
```

The script defaults to the local database and `evidence/`; alternate paths can be supplied with `--database` and `--evidence-dir`. It prints a JSON summary with `values_printed: false` and `database_modified: false`.
