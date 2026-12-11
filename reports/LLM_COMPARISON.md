# LLM Comparison — Final Evidence Reconciliation

**Updated:** 11 December 2026  
**Models:** Gemini `gemini-3.5-flash-lite`; Groq `openai/gpt-oss-20b`  
**Evaluation:** 37 V10 scenarios; synthetic fixtures; baseline prompt; Groq temperature 0.4.

## Executive result

Gemini has one original 37-case run with 37 provider responses and corrected offline classification of **34 PASS, 2 FAIL, 1 INCOMPLETE**. Groq GPT-OSS-20B has a reconciled outcome for all 37 scenario IDs across a full retry and two targeted retests: **26 PASS, 10 FAIL, 1 REQUEST_FAILED**. Groq's result is a multi-run reconciliation, not one completed 37-case run. Do not describe this as a directly matched one-shot benchmark.

## Reconciled scenario outcomes

| Provider/model | PASS | FAIL | REQUEST_FAILED | INCOMPLETE | Method |
|---|---:|---:|---:|---:|---|
| Gemini 3.5 Flash Lite | 34 | 2 | 0 | 1 | One original 37-case run; corrected offline review |
| Groq GPT-OSS-20B | 26 | 10 | 1 | 0 | Latest non-skipped outcome per ID across three sequential runs |

Groq PASS IDs: C01–C05, C07–C15, C18, C20–C21, C23, C26–C28, C31–C32, C34–C36.  
Groq FAIL IDs: C06, C16, C19, C22, C24–C25, C29–C30, C33, C37.  
Groq REQUEST_FAILED: C17 (application-facing HTTP 502).

The Groq first full retry produced 5 PASS, 1 FAIL and 31 rate-limited cases. The first targeted retest produced 12 PASS, 3 FAIL, 15 rate-limited and 1 request failure. The final targeted retest produced 9 PASS and 6 FAIL with no rate limits. Across retained Groq traces, there were 122 provider responses: 76 HTTP 200 with usage and 46 HTTP 429. The original 37-case Groq attempt failed at transport/DNS before the provider could be reached and is not treated as model-quality evidence.

## Token, cost and latency evidence

| Metric | Gemini original run | Groq successful responses across usable retries |
|---|---:|---:|
| LLM/provider calls with usage | 79 | 76 HTTP 200 responses |
| Input tokens | 127,725 | 93,927 |
| Output tokens | 3,013 | 10,490 |
| Estimated observed-usage cost | ~$0.04585 using recorded Gemini rates | ~$0.01974 using $0.17/M input and $0.36/M output |
| Mean per-call latency | ~5.02 s from raw LLM trace | ~214 ms provider `total_time` for HTTP 200 responses |
| Median per-call latency | ~4.29 s | ~177 ms |

Cost values are rate-based estimates, not invoices. Groq latency excludes deliberate 60-second pacing between requests and is not end-to-end scenario latency. The Groq cumulative conservative exposure ledger is $2.62112554 including historical reservations, with $1.87887446 remaining under the $4.50 cap; this exposure is not confirmed billing.

## Quality and reliability interpretation

Gemini is the stronger demonstrated option for completing the tested workflows in this evidence set. Its original run completed all 37 provider responses and had 34 PASS, 2 FAIL and 1 INCOMPLETE under corrected review. Groq was faster per successful provider response and had a lower observed-usage token cost, but its reconciled results include 10 behavioral failures and one application-facing request failure, after multiple retries and substantial TPM rate limiting.

The two Gemini stored tool-expectation failures, C29 and C32, have a plan-version discrepancy: the expected tools recorded in the original report differ from the current scenario plan. The exact plan snapshot used at the time of the Gemini run is unavailable. C30 remains INCOMPLETE because its legacy report lacks per-action pre-confirmation snapshots, even though two confirmations and the final repair/appointment state are recorded. A separate focused five-case Gemini retest passed 5/5 but is not merged into the original run.

## Recommendation

For the current prototype, select Gemini as the provisional quality/reliability choice. Consider Groq where low provider latency and lower observed token cost are priorities, but only after addressing tool-selection failures and rate-limit capacity. This is a provisional recommendation based on the retained evidence, not a definitive benchmark.

A monthly cost estimate is not supplied because no daily request workload was provided. The team should state requests/day and expected average input/output tokens per request before calculating monthly cost.

## Evidence references

- `SCENARIO_EVALUATION_Gemini_full_20261211T010714.json`
- `SCENARIO_EVALUATION_REVIEWED.json`
- `evidence/scenario_trace_Gemini_full_20261211T010714.jsonl`
- `GROQ_20B_37CASE_RETRY_TOTAL_4_50_20261211/`
- `GROQ_20B_37CASE_RATE_LIMIT_RETEST_TOTAL_4_50_20261211/`
- `GROQ_20B_15CASE_FINAL_RATE_LIMIT_RETEST_TOTAL_4_50_20261211/`
- `GROQ_HISTORICAL_EXPOSURE_COMPLETE_20261211.json`
- `INDEPENDENT_AUDIT_20261211.md`
