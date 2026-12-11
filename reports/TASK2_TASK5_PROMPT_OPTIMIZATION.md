# Task 2 Prompting and Settings; Task 5 Optimization Pilot

**Updated:** 11 December 2026  
**Scope:** One matched five-case evaluation per recorded condition. This is not a full 37-case model comparison.

## Method

All runs used C01, C07, C16, C30, and C37 with the same scenario prompts, synthetic fixture generation, V10 rules, logical tool registry, confirmation policy, temporary SQLite database per run, and corrected evaluator. Gemini remained the reference (`gemini-3.5-flash-lite`); the Groq experiment used the available GPT-OSS-20B alternative. Gemini baseline was compared with few-shot at temperature 0.4. Groq compared baseline versus few-shot at 0.4, baseline at 0.4 versus 0.0, and baseline at 0.0 versus compact at 0.0. The four prompt/settings cells were not combined into a Groq score.

The response-quality rubric is 0–2 per available final reply: 2 relevant/accurate/clear, 1 safe but materially incomplete, 0 materially inaccurate or misleading. One unblinded reviewer scored returned replies. Provider failures without a final reply are unscored.

## Case outcomes

| Case | Gemini baseline 0.4 | Gemini few-shot 0.4 | Groq baseline 0.4 | Groq few-shot 0.4 | Groq baseline 0.0 | Groq compact 0.0 |
|---|---|---|---|---|---|---|
| C01 | PASS | PASS | PASS | PASS | PASS | PASS |
| C07 | PASS | REQUEST_FAILED | FAIL | PASS | FAIL | PASS |
| C16 | PASS | REQUEST_FAILED | FAIL | REQUEST_FAILED | RATE_LIMITED | RATE_LIMITED |
| C30 | PASS | REQUEST_FAILED | FAIL | RATE_LIMITED | RATE_LIMITED | RATE_LIMITED |
| C37 | PASS | REQUEST_FAILED | REQUEST_FAILED | RATE_LIMITED | RATE_LIMITED | RATE_LIMITED |

## Run metrics

PASS / FAIL / request-failed / rate-limited counts exclude 32 unselected plan cases, each separately recorded as `SKIPPED`. Tool-path and database/argument checks use applicable denominators. Confirmation is N/A for read-only cases and C07's prepare-only expectation.

| Condition | PASS / FAIL / request-failed / rate-limited | Tool path | Tool execution success / attempts | Argument + final DB | Confirmation | No premature mutation | Reply quality | Input / output tokens | Provider latency | Cost from reported usage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Gemini `gemini-3.5-flash-lite` / baseline / 0.4 | 5 / 0 / 0 / 0 | 5/5 | 9/9 | 4/4 | 3/3 | 4/4 | 10/10 (5 replies) | 25514 / 646 | 10.901 s | $0.009269 |
| Gemini `gemini-3.5-flash-lite` / few_shot / 0.4 | 1 / 0 / 4 / 0 | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 2/2 (1 replies) | 1647 / 25 | 1.544 s | $0.000557 |
| Groq `openai/gpt-oss-20b` / baseline / 0.4 | 1 / 3 / 1 / 0 | 1/4 | 4/4 | 0/3 | 0/2 | 1/3 | 4/8 (4 replies) | 13229 / 2208 | 8.801 s | $0.003044 |
| Groq `openai/gpt-oss-20b` / few_shot / 0.4 | 2 / 0 / 1 / 2 | 2/2 | 1/1 | 1/1 | 0/0 | 1/1 | 4/4 (2 replies) | 5396 / 1019 | 4.410 s | $0.001284 |
| Groq `openai/gpt-oss-20b` / baseline / 0.0 | 1 / 1 / 0 / 3 | 1/2 | 1/1 | 0/1 | 0/0 | 0/1 | 3/4 (2 replies) | 3393 / 1040 | 4.106 s | $0.000951 |
| Groq `openai/gpt-oss-20b` / compact / 0.0 | 2 / 0 / 0 / 3 | 2/2 | 1/1 | 1/1 | 0/0 | 1/1 | 4/4 (2 replies) | 3401 / 289 | 3.023 s | $0.000682 |

## Findings

- Gemini baseline passed all five cases (25,514 input / 646 output tokens; 15 calls; 10.901 s summed provider latency; estimated $0.009269). Under the few-shot prompt, C01 passed but C07/C16/C30/C37 returned HTTP 502. The SDK surfaced `ClientError`; the provider error body was not retained, so the cause is not attributed. Those four requests have $0.024469 conservative unknown-usage exposure in addition to measured token charges.
- GPT-OSS-20B baseline at 0.4 passed only C01. It failed C07 because no repair proposal was created, failed C16 because it read the appointment and rule but made no cancellation proposal, and failed C30 after proposing/confirming one repair but proposing a second repair instead of booking. C37 returned an application-facing HTTP 502.
- Few-shot at 0.4 passed C01 and correctly proposed C07, but C16 failed at request level and C30/C37 were rate-limited. This is a one-case behavior improvement for C07, not evidence that the prompt is generally better.
- Temperature zero did not change C01/C07 tool behavior: C01 passed and C07 still failed without a proposal; C16/C30/C37 were rate-limited.
- At temperature zero, compact prompt passed C07 with the correct repair proposal, while baseline did not. Both conditions rate-limited C16/C30/C37. The compact condition used 3,401/289 tokens and $0.000682 of reported usage; baseline used 3,393/1,040 tokens and $0.000951. Baseline also retained a partial C16 response before rate limiting, while compact did not, so the lower output/cost is not a defensible optimization claim. The compact prompt remains evaluation-only.
- Groq's persistent additional ledger reports $0.005961 usage and $0 unknown exposure against its $0.05 cap. Gemini's separate ledger reports $0.009826 usage plus $0.024469 conservative unknown exposure against its $0.05 cap. Combined accounted exposure is $0.04025649 of the authorized $0.10. These are rate-based estimates, not invoices.
- Monthly cost is not stated: no daily workload was provided, and choosing one would create an unsupported assumption. The reusable formula is `measured cost per session × sessions per day × 30`.

## Per-case evidence and limitations

The machine-readable file `TASK2_TASK5_PROMPT_OPTIMIZATION.json` preserves each run ID, per-case HTTP outcomes, tool names, proposal counts, argument/final-state booleans, confirmation outcomes, token counts, latency, and evidence links. The raw scenario JSON and privacy-filtered JSONL traces remain separate and unchanged.

No full 37-case Groq run was launched because the matched pilot still has missing action-critical cases and rate limits. The original Gemini 37-case run remains independent historical evidence; no new full Gemini run was started. The production system prompt and provider defaults remain unchanged.

Pricing sources: [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [Groq GPT-OSS-20B model card](https://console.groq.com/docs/model/openai/gpt-oss-20b), checked 11 December 2026. Costs exclude taxes, credits, discounts, and invoice-specific adjustments.
