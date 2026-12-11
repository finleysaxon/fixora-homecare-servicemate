# Gemini Validation Record

**Updated:** 11 December 2026. This file separates original results, focused retests, and the current matched pilot.

## Original 37-scenario run

- Model: `gemini-3.5-flash-lite`
- Run: `reports/SCENARIO_EVALUATION_Gemini_full_20261211T010714.json`
- Recorded: 37 successful provider responses, 79 calls, 127,725 input tokens, 3,013 output tokens.
- Corrected offline review: **34 PASS, 2 FAIL, 1 INCOMPLETE**. C29 and C32 fail against the corrected expected tool paths; C30 is incomplete because its legacy record lacks a separate pre-confirmation snapshot for each action.
- The legacy `37/37` no-premature-mutation and `11/11` confirmation aggregates are invalid under the corrected evaluator. The original JSON and trace were retained without edits.

## Focused expectation retest

- Run: `reports/SCENARIO_EVALUATION_Gemini_expectation-retest_20261211T010955.json`
- IDs: C13, C22, C29, C32, C33.
- Result: 5/5 passed the retest's corrected tool and mutation checks. It remains an independent retest and is not merged into the original 37-case count.

## Current matched reference pilot

- Run: `reports/SCENARIO_EVALUATION_Gemini_phase3_gemini_reference_final_pilot_20261211T042118.json`
- Trace: `evidence/scenario_trace_Gemini_phase3_gemini_reference_final_pilot_20261211T042118.jsonl`
- IDs: C01, C07, C16, C30, C37.
- Result: **5 PASS, 0 FAIL, 0 rate-limited**; 32 other plan cases were skipped in this pilot.
- Recorded usage: 14 provider calls, 23,336 input tokens, 610 output tokens; 12.300 seconds summed provider-call latency.
- Corrected evaluator checks: tool expectations 5/5; applicable action argument checks 4/4; four explicit write confirmations across three action scenarios; no premature business write; all five expected final states match.
- C37 applies the documented inclusive boundary: exactly 24 hours incurs ₹250, and the appointment changes only after confirmation.

## Assessment

Gemini is the reference provider and remains the strongest completed result in the matched pilot. The existing full run can be reused for cases whose retained fields support the corrected evaluator; C29/C32 have focused retests and C30 has the new detailed pilot, but those independent runs do not form a corrected 37-case result. No new 37-request Gemini run was made. A matched full comparison is still pending the selected Groq full run and approval for any additional provider spend.
