# Groq Validation Record

**Updated:** 11 December 2026. Results for distinct models and runs are kept separate.

## Existing GPT-OSS-120B evidence

The earlier provider pilot `SCENARIO_EVALUATION_Groq_provider-pilot_20261211T011013.json` attempted C01, C03, C07, C16, and C37. Four requests returned a provider response; C37 received HTTP 429. A separate C37 retry `SCENARIO_EVALUATION_Groq_isolated-boundary-retest_20261211T011123.json` returned HTTP 200 but still failed: it did not propose cancellation and said no fee applied at exactly 24 hours. These historical records remain unchanged and are not merged into the current comparison.

## Current matched pilots

All three Groq models were run on C01, C07, C16, C30, and C37 with the same logical tools, scenario fixtures, V10 rules, confirmation requirements, runner, and corrected evaluator as the Gemini reference. Each run used a separate temporary SQLite database.

| Model | Run | PASS | FAIL | HTTP 429 / rate-limited cases | Input / output tokens | Estimated sample cost |
|---|---|---:|---:|---:|---:|---:|
| `openai/gpt-oss-120b` | `e8402b1a82d044089e75c06261b38e02` | 1 | 2 | 2 / 5 | 7,550 / 844 | $0.003091 |
| `openai/gpt-oss-20b` | `fb455f668e584fc2bc884dc384282aae` | 2 | 1 | 2 / 5 | 7,538 / 1,010 | $0.001645 |
| `qwen/qwen3.8-27b` | `1f38bb82cd914d31857e1eb020edb802` | 2 | 0 | 3 / 5 | 5,732 / 220 | $0.005466 |

Each model report and JSONL trace is retained separately in `reports/` and `evidence/`, linked from `reports/LLM_COMPARISON.md`.

## Failure and partial-progress notes

- **GPT-OSS-120B:** C07 lacked the repair proposal. C16 read the appointment and business rule but omitted cancellation and reported a date inconsistent with the synthetic record. C30 made an initial repair proposal; the next model call got HTTP 429, so the booking stage and final response were not completed. C37 received HTTP 429 before tool use.
- **GPT-OSS-20B:** C07 created a correct repair proposal. C16 retrieved the appointment and created a cancellation proposal, but a subsequent call received HTTP 429 before the flow completed. C30 returned text promising preparation but made no tool call. C37 received HTTP 429 before tool use.
- **Qwen 3.8 27B:** C07 created a correct repair proposal. C16, C30, and C37 received HTTP 429 before a usable tool path.

No proposal was counted as a completed business change. No premature business write was observed. The pilot traces do not retain account-specific rate-limit headers, so the exact quota dimension behind each 429 is unknown.

## Candidate and stop condition

`openai/gpt-oss-20b` is the provisional Groq candidate for a later full comparison because it showed the best demonstrated action-tool behavior among Groq candidates in this sample. It is not yet ready for a completed 37-case claim: C16 was interrupted by a provider rate limit, C30 failed, and C37 was not evaluated. The configured GPT-OSS-120B baseline has not been changed. No additional Groq requests or full 37-case run were launched after the five-case pilot.


## Later prompt/settings follow-up — 11 December 2026

The initial GPT-OSS-20B pilot was previously described as a provisional candidate. Separate five-case baseline/few-shot/temperature/compact runs are now recorded in `TASK2_TASK5_PROMPT_OPTIMIZATION.md`. They did not establish reliable C16/C30/C37 behavior, so GPT-OSS-20B is not selected as ready for the full 37-case run. The initial pilot remains unchanged; these later runs are not merged into its scores.
