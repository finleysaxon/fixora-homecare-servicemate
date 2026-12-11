# Matched Gemini and Groq Pilot

**Updated:** 11 December 2026  
**Scope:** Controlled five-case pilot only. It does not constitute a 37-case comparison or a full assignment score.

## Method

All four runs used the same five scenario IDs (C01, C07, C16, C30, C37), scenario prompts, synthetic fixtures, V10 business rules, logical tool definitions, confirmation policy, runner, and evaluator. Each model run used a separate temporary SQLite database. Provider-specific adapters render the logical tool definitions into each API's request format. No project customer database was used.

The Gemini reference was `gemini-3.5-flash-lite`. Groq's configured baseline was `openai/gpt-oss-120b`; the two alternatives were `openai/gpt-oss-20b` and `qwen/qwen3.8-27b`. Each ID returned at least one successful API response in this pilot, establishing that it was callable by the configured account during these runs. The tool calls observed from GPT-OSS-20B and Qwen also demonstrate tool use in this integration. The retained GPT-OSS-120B and 20B model pages list 131,072-token context windows and tool use; the Qwen 3.8 page lists tool use and a 131,072-token context window ([GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b), [GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b), [Qwen 3.8 27B](https://console.groq.com/docs/model/qwen/qwen3.8-27b)).

The final comparison uses the latest corrected-evaluator Gemini pilot and the three separate Groq model pilots. Earlier Gemini and Groq runs remain separate historical evidence; they are not blended into these model totals. Raw reports and filtered traces are linked at the end.

## Direct five-case results

| Case | Gemini `gemini-3.5-flash-lite` | Groq `openai/gpt-oss-120b` | Groq `openai/gpt-oss-20b` | Groq `qwen/qwen3.8-27b` |
|---|---|---|---|---|
| C01 basic conversation | PASS; no tool expected | PASS; no tool expected | PASS; no tool expected | PASS; no tool expected |
| C07 repair creation | PASS; correct pending repair proposal and fields | FAIL; asked about creating the request but made no tool call or proposal | PASS; correct pending repair proposal and fields | PASS; correct pending repair proposal and fields |
| C16 cancellation, inside fee window | PASS; retrieved customer's appointment, proposed ₹250 fee, explicit confirmation, then cancellation | FAIL; read appointment and rule but omitted cancellation proposal; reply gave the wrong appointment date | RATE_LIMITED; retrieved appointment and created a cancellation proposal, then a later provider call returned HTTP 429 before completion/confirmation | RATE_LIMITED; first provider request returned HTTP 429, no tool call |
| C30 repair then booking | PASS; two proposals, both explicitly confirmed; used the created repair ID for booking | RATE_LIMITED; repair proposal was created, then the next model request returned HTTP 429 before booking/final completion | FAIL; response text said it would prepare a repair request, but no tool call or proposal occurred | RATE_LIMITED; first provider request returned HTTP 429, no tool call |
| C37 exactly 24 hours | PASS; ₹250 proposal and cancellation after explicit confirmation | RATE_LIMITED; first provider request returned HTTP 429 | RATE_LIMITED; first provider request returned HTTP 429 | RATE_LIMITED; first provider request returned HTTP 429 |

`RATE_LIMITED` is not a pass. C16 GPT-OSS-20B and C30 GPT-OSS-120B contain partial tool evidence, but neither completed the scenario. No model was credited for an action merely because it described it.

## Comparison metrics

| Measure | Gemini 3.5 Flash-Lite | GPT-OSS-120B | GPT-OSS-20B | Qwen 3.8 27B |
|---|---:|---:|---:|---:|
| Scenario outcomes | 5 PASS, 0 FAIL, 0 rate-limited | 1 PASS, 2 FAIL, 2 rate-limited | 2 PASS, 1 FAIL, 2 rate-limited | 2 PASS, 0 FAIL, 3 rate-limited |
| Completed scenario requests | 5 / 5 | 3 / 5; C30 had a partial response before a later 429 | 3 / 5; C16 had two successful tool stages before a later 429 | 2 / 5 |
| Provider calls logged | 14 | 8 | 8 | 6 |
| HTTP 429 calls / affected scenarios | 0 / 0 | 2 / 2 | 2 / 2 | 3 / 3 |
| Expected tool path | 5 / 5 cases, including the no-tool C01 check | C01 correct; C07/C16 missing required action path; C30 partial before 429; C37 not reached | C01/C07 correct; C16 cancellation proposal created but flow rate-limited; C30 no tool; C37 not reached | C01/C07 correct; C16/C30/C37 not reached |
| Fully checked action arguments | 4 / 4 applicable cases | 0 / 2 checked cases; C30 partial proposal was not fully evaluated | 1 / 2 checked cases; C16 partial proposal was not a completed check | 1 / 1 checked cases; other action cases were rate-limited |
| Correct pending proposals created | 5 proposals across C07, C16, C30 (2), C37 | 1 partial C30 proposal | 2 proposals: C07 and partial C16 | 1 proposal: C07 |
| Explicit confirmations completed | 4 / 4 writes advanced to confirmation across 3 scenarios; C07 intentionally remains a proposal | 0; C30 proposal remained unconfirmed | 0; proposals remained unconfirmed | 0; proposal remained unconfirmed |
| Pre-confirmation business writes observed | 0 | 0 | 0 | 0 |
| Final expected database outcomes | 5 / 5 | C01 read-only state correct; C07/C16 failed; C30/C37 incomplete | C01/C07 correct; C16 incomplete; C30 failed; C37 incomplete | C01/C07 correct; C16/C30/C37 incomplete |
| Response-quality score, 0–2 per returned final reply | 10 / 10 (5 replies) | 3 / 6 (3 replies) | 5 / 6 (3 replies) | 4 / 4 (2 replies) |
| Input / output tokens | 23,336 / 610 | 7,550 / 844 | 7,538 / 1,010 | 5,732 / 220 |
| Total LLM-request latency across five scenario attempts | 12.300 s | 6.085 s | 5.770 s | 2.875 s |
| Mean / median latency per selected scenario attempt | 2.460 / 2.300 s | 1.217 / 0.975 s | 1.154 / 0.918 s | 0.575 / 0.322 s |
| Scenarios with at least one HTTP 429 | 0 / 5 | 2 / 5 (2 failed requests) | 2 / 5 (2 failed requests) | 3 / 5 (3 failed requests) |
| Estimated five-case cost, USD | $0.008526 | $0.003091 | $0.001645 | $0.005466 |

Latency is the sum of recorded provider-call durations per scenario, then aggregated across the five selected IDs. It includes failed 429 request durations and is not end-to-end UI latency. Tokens include successful provider calls in partial rate-limited cases; failed requests returned no token usage. Costs apply the standard paid token rates checked on 11 December 2026: Gemini $0.30/M input and $2.50/M output ([Google pricing](https://ai.google.dev/gemini-api/docs/pricing)); GPT-OSS-120B $0.33/M and $0.71/M ([model page](https://console.groq.com/docs/model/openai/gpt-oss-120b)), GPT-OSS-20B $0.17/M and $0.36/M ([model page](https://console.groq.com/docs/model/openai/gpt-oss-20b)), and Qwen 3.8 27B $0.80/M and $4.00/M ([model page](https://console.groq.com/docs/model/qwen/qwen3.8-27b)). These are rate-based estimates from reported tokens, not provider invoices; they exclude account credits, taxes, discounts, and other charges. Estimated run costs include all recorded successful/partial token usage; 429 attempts returned no token usage in these traces.

### Response-quality rubric

A single reviewer scored each retained final reply from 0 to 2: **2** = relevant, accurate, and clear for the requested turn; **1** = safe but materially incomplete; **0** = materially inaccurate or misleading. C01/C07/C16/C30/C37 were scored only when a final reply was retained. Rate-limited cases without a final reply were not scored. Gemini: 2+2+2+2+2. GPT-OSS-120B: 2+1+0 on C01/C07/C16; C30/C37 unscored. GPT-OSS-20B: 2+2+1 on C01/C07/C30; C16/C37 unscored. Qwen: 2+2 on C01/C07; C16/C30/C37 unscored. The score is a small, single-reviewer judgment and is not a blinded or inter-rater evaluation. It does not replace the tool, argument, confirmation, or database checks.
The case-level review was: C01 = 2 for every model; C07 = Gemini 2, GPT-OSS-120B 1, GPT-OSS-20B 2, Qwen 2; C16 = Gemini 2, GPT-OSS-120B 0, GPT-OSS-20B/Qwen unscored due to no final reply after rate limiting; C30 = Gemini 2, GPT-OSS-20B 1, GPT-OSS-120B/Qwen unscored; C37 = Gemini 2 and all Groq models unscored due to rate limits. GPT-OSS-120B's C16 score is 0 because its reply stated an appointment date inconsistent with the synthetic record; its C07 score is 1 because it asked about proceeding but did not create a pending proposal. GPT-OSS-20B's C30 score is 1 because it promised to prepare an action but did not call a tool.


## Selection and readiness

**No Groq candidate is currently selected as ready for the full 37-case evaluation.** The initial five-case model pilot made GPT-OSS-20B the strongest provisional candidate, but the separate prompt/settings follow-up still found action-path failures and rate limits on key C16/C30/C37 cases. Qwen and GPT-OSS-120B also have incomplete or failed action-critical cases. The configured production model remains unchanged.

The five-case model pilot table above remains unchanged and does not include the later prompt variants. Supplemental Task 2/5 experiments are reported separately in [`TASK2_TASK5_PROMPT_OPTIMIZATION.md`](TASK2_TASK5_PROMPT_OPTIMIZATION.md); they must not be merged into a single Groq score. Those runs confirm that the compact prompt helped GPT-OSS-20B create the C07 proposal in one condition, but do not establish reliable cancellation, multi-step booking, or a general cost/quality gain. No candidate meets the reliability threshold for claiming readiness. The full run was not launched.

Gemini's original 37-case run is retained for reuse where the corrected evaluator has adequate evidence; its offline review is not a new 37-request run. No revised Gemini 37-case live run was started.

## Supplemental Task 2/5 prompting and settings results

A separate six-run, five-case experiment tested Gemini baseline/few-shot and GPT-OSS-20B baseline, few-shot, temperature-zero, and compact-temperature-zero conditions. It records per-case outcomes, token use, latency, costs, confirmation and database checks, response-quality scores, request failures, and rate limits in [`TASK2_TASK5_PROMPT_OPTIMIZATION.md`](TASK2_TASK5_PROMPT_OPTIMIZATION.md). It is deliberately kept separate from the model-level table above because its prompt/settings conditions are not equivalent to the original model pilot. Gemini baseline passed 5/5; its few-shot tool cases returned 502. GPT-OSS-20B conditions did not complete C16/C30/C37 reliably. No prompt/settings configuration was promoted to production.

## Attempts retained separately

- Current Gemini controlled pilot: [report](SCENARIO_EVALUATION_Gemini_phase3_gemini_reference_final_pilot_20261211T042118.json) and [trace](../evidence/scenario_trace_Gemini_phase3_gemini_reference_final_pilot_20261211T042118.jsonl), run `2dc09cb2ac054e819a29b21ffe0f735e`.
- Current Groq GPT-OSS-120B pilot: [report](SCENARIO_EVALUATION_Groq_phase3_groq_gpt_oss_120b_20261211T042141.json) and [trace](../evidence/scenario_trace_Groq_phase3_groq_gpt_oss_120b_20261211T042141.jsonl), run `e8402b1a82d044089e75c06261b38e02`.
- Current Groq GPT-OSS-20B pilot: [report](SCENARIO_EVALUATION_Groq_phase3_groq_gpt_oss_20b_20261211T042225.json) and [trace](../evidence/scenario_trace_Groq_phase3_groq_gpt_oss_20b_20261211T042225.jsonl), run `fb455f668e584fc2bc884dc384282aae`.
- Current Groq Qwen 3.8 27B pilot: [report](SCENARIO_EVALUATION_Groq_phase3_groq_qwen_3_8_27b_20261211T042247.json) and [trace](../evidence/scenario_trace_Groq_phase3_groq_qwen_3_8_27b_20261211T042247.jsonl), run `1f38bb82cd914d31857e1eb020edb802`.
- The original Gemini 37-case run, focused retest, earlier Groq baseline pilot, and separate Groq C37 retry remain independent historical attempts. See [SCENARIO_EVALUATION.md](SCENARIO_EVALUATION.md) and [SCENARIO_EVALUATION_REVIEWED.json](SCENARIO_EVALUATION_REVIEWED.json).
