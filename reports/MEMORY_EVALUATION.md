# Three-Session Customer Memory Evaluation

## Method

Run with `python scripts/evaluate_customer_memory.py`. The runner creates a disposable SQLite database, then starts a new Python process for each session. It uses the actual agent memory tools, pending-action store, `/api/confirm` endpoint, and system-memory context builder. No LLM API is called, and no project customer database is opened for writes.

The three scenario dates are 1, 3, and 5 December 2026. Each fresh process uses the test-only `SERVICEMATE_TEST_NOW` clock to timestamp its memory write on that scenario date. All three operating-system processes ran on the same actual host date; the distinct dates are simulated rather than claims of three separate calendar-day executions.

## Results

| Session | Expected | Observed |
|---|---|---|
| 1 — 1 Dec | Ask consent, then save `preferred_contact = SMS`; another customer cannot see it | Memory was empty before confirmation; confirmation returned `confirmed`; one value was saved; the second synthetic customer had zero memories |
| 2 — 3 Dec | Fresh process recalls `SMS`; confirmed change replaces it with `Phone` | `SMS` was in the recalled context before the change; exactly one row remained after confirmation; `SMS` disappeared from the prompt and `Phone` appeared |
| 3 — 5 Dec | Fresh process recalls `Phone`; confirmed forget removes it from storage and context | `Phone` was recalled before the action; confirmation returned `confirmed`; memory storage was empty afterward and `Phone` was absent from the prompt |

Three distinct process IDs were recorded. The evaluation emitted six JSONL events (one prepared-tool execution and one confirmation decision per session). The trace is copied byte-for-byte to [memory_sessions_tool_trace.jsonl](../evidence/memory_sessions_tool_trace.jsonl); it contains pseudonymous customer references and redacted values. Machine-readable results are in [MEMORY_EVALUATION.json](MEMORY_EVALUATION.json).

## Conclusion and limits

SQLite preserves the approved memory through fresh process starts. Updating the same key replaces its old value instead of adding a duplicate, and confirmed forgetting removes the value from both storage and the next generated system context. A separate synthetic customer sees no saved value. Each save, update, and forget passes through an explicit confirmation.

This is a deterministic tool/API evaluation, not a natural-language LLM quality test. It does not measure semantic retrieval ranking or token use. The provider-specific short-term history windows currently differ (Gemini keeps up to 12 messages; Groq keeps up to 6); their actual token and quality effects will be measured in the controlled provider/scenario phase. The assignment also asks for sessions on different dates. The scenario dates differ, but the three fresh-process runs were executed on the same host date; this distinction is recorded rather than presented as a multi-day live run.
