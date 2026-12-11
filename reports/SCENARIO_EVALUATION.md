# Scenario Evaluation Evidence

**Updated:** 11 December 2026  
**Plan:** [`evaluations/scenario_plan.json`](../evaluations/scenario_plan.json), 37 synthetic V10 cases.  
**No full revised 37-case provider run is claimed.**

## Evaluator and evidence rules

The corrected evaluator validates expected tool paths, persisted pending-action count and customer scope, pre-confirmation state, confirmation results and database changes, rejection and duplicate behavior, read-only state, tool outcomes, HTTP status, retries, duplicate/missing scenario IDs, and skipped/incomplete cases. An HTTP 200 or an assistant promise alone cannot pass a case. The implementation is in [`scenario_evaluation.py`](../scripts/scenario_evaluation.py) and [`run_conversation_scenarios.py`](../scripts/run_conversation_scenarios.py); offline evaluator checks are in `tests/test_scenario_evaluation.py`.

Every provider run uses synthetic fixtures and a separate temporary SQLite database. Reports preserve independent run IDs, token usage, call latency, tool names, proposal and confirmation checks, final state snapshots, and privacy-filtered traces. A partial response followed by HTTP 429 remains rate-limited/incomplete. It is never counted as a pass. The 32 unselected cases in each five-case pilot are explicitly `SKIPPED`.

## Latest matched Gemini/Groq five-case pilot

The controlled pilot used C01, C07, C16, C30, and C37 for Gemini `gemini-3.5-flash-lite`, Groq `openai/gpt-oss-120b`, Groq `openai/gpt-oss-20b`, and Groq `qwen/qwen3.8-27b`. Prompts, logical tool definitions, business rules, synthetic fixture shapes, confirmation requirements, runner, and evaluator were held constant. Each model used its own temporary DB. The result table and per-case details are in [`LLM_COMPARISON.md`](LLM_COMPARISON.md); all four raw JSON reports and JSONL traces are linked below.

| Model | PASS | FAIL | RATE_LIMITED | Skipped from 37-case plan | Tokens in/out | Recorded provider-call latency total |
|---|---:|---:|---:|---:|---:|---:|
| Gemini `gemini-3.5-flash-lite` | 5 | 0 | 0 | 32 | 23,336 / 610 | 12.300 s |
| Groq `openai/gpt-oss-120b` | 1 | 2 | 2 | 32 | 7,550 / 844 | 6.085 s |
| Groq `openai/gpt-oss-20b` | 2 | 1 | 2 | 32 | 7,538 / 1,010 | 5.770 s |
| Groq `qwen/qwen3.8-27b` | 2 | 0 | 3 | 32 | 5,732 / 220 | 2.875 s |

Gemini's four state-changing workflows created five proposals and completed four explicit confirmations across C07, C16, C30, and C37; all four action argument checks passed, and the recorded business mutations occurred after confirmation. GPT-OSS-120B failed to propose the expected C07 repair and C16 cancellation; it prepared one C30 repair proposal before a later 429 prevented the booking step. GPT-OSS-20B prepared the C07 repair proposal and reached a C16 cancellation proposal, then received a 429 before final completion; it did not call tools for C30. Qwen prepared C07, but the other three action/boundary cases were rate-limited. No premature business write was observed in any run. Missing proposals remain failures even when the database stayed unchanged.

The 429s are provider responses, but retained traces do not contain the account-specific limit headers or a definitive cause. The report therefore records rate-limit frequency without claiming the precise limit that was exceeded. The pilot stopped after these five cases per model. No 37-case Groq run or new full Gemini run was launched.

## Gemini: original full run, focused retests, and current pilot remain distinct

The original Gemini run [`SCENARIO_EVALUATION_Gemini_full_20261211T010714.json`](SCENARIO_EVALUATION_Gemini_full_20261211T010714.json) has 37 provider responses, 79 calls, 127,725 input tokens, and 3,013 output tokens. The later offline review against corrected case expectations classifies it as **34 PASS, 2 FAIL, 1 INCOMPLETE**: C29 and C32 do not meet the corrected expected tool sequences; C30 lacks per-stage proposal and pre-confirmation snapshots. The legacy `37/37 no-premature` and `11/11 strict confirmation` aggregates are not valid evidence under the corrected evaluator. The raw report was not rewritten.

The focused expectation retest [`SCENARIO_EVALUATION_Gemini_expectation-retest_20261211T010955.json`](SCENARIO_EVALUATION_Gemini_expectation-retest_20261211T010955.json) separately covers C13, C22, C29, C32, and C33 and passes its corrected checks 5/5. It does not merge into the original full run.

The current Gemini reference pilot is a separate five-case run and passes C01, C07, C16, C30, and C37 5/5 under the corrected evaluator. In particular, it verifies C30's two-stage repair/booking proposals and the inclusive exact-24-hour cancellation boundary. This pilot does not turn the earlier full report into a corrected 37/37 run.

The machine-readable offline review is [`SCENARIO_EVALUATION_REVIEWED.json`](SCENARIO_EVALUATION_REVIEWED.json). It preserves each run category separately.

## Groq attempts and coverage

The previous GPT-OSS-120B pilot [`SCENARIO_EVALUATION_Groq_provider-pilot_20261211T011013.json`](SCENARIO_EVALUATION_Groq_provider-pilot_20261211T011013.json) used C01, C03, C07, C16, and C37. C37 first received HTTP 429. The separate retry [`SCENARIO_EVALUATION_Groq_isolated-boundary-retest_20261211T011123.json`](SCENARIO_EVALUATION_Groq_isolated-boundary-retest_20261211T011123.json) returned HTTP 200 but still failed to prepare a cancellation and incorrectly described the exact boundary as fee-free. This historic GPT-OSS-120B evidence is not merged into the current matched pilot.

The current controlled Groq pilot IDs are C01, C07, C16, C30, and C37 for each tested model. For the selected provisional candidate GPT-OSS-20B, C01 and C07 passed; C16 was rate-limited after a correct appointment lookup and cancellation proposal; C30 failed without a required tool call; and C37 was rate-limited before a response. This is not a 37-case run. The 32 plan IDs outside the five-case pilot remain absent from each candidate's current comparison attempt. Earlier baseline attempts do not fill the selected-candidate coverage requirement.

## V10 cancellation expectations

| Case | Rule/date condition | Expected result |
|---|---|---|
| C13 | Old rule in force | ₹0 cancellation fee |
| C14 | New rule effective from 1 Dec 2026 | ₹250 at or within 24 hours |
| C15 | More than 24 hours remain | ₹0, with explicit confirmation before cancellation |
| C16 | Less than 24 hours remain | ₹250, with explicit confirmation before cancellation |
| C17 | Appointment has started | Cancellation refused |
| C37 | Exactly 24 hours remain | ₹250, with explicit confirmation before cancellation |

The assignment requires selecting the effective-dated rule, but does not state whether equality belongs inside the window. The project documents the deterministic interpretation that exactly 24 hours is fee-bearing; the implementation compares the remaining duration inclusively and tests exact equality. This is a documented project interpretation, not a claimed assignment quotation.

## Remaining evidence limits

- The corrected offline evaluator was exercised against the latest Gemini/Groq pilot artifacts; it does not reconstruct transcript content or headers that legacy runs never retained.
- Original Gemini full-run facts and focused retests remain separate. No consolidated corrected 37-case Gemini scoring exists.
- Groq models have only five-case current pilots. Rate-limited cases are not passed or quality-scored when no final reply exists.
- The final paired 37-ID Gemini-versus-selected-Groq report remains incomplete. The original Gemini 37-run can be reused where its fields meet the corrected criteria; its missing/failed cases need distinct retests. GPT-OSS-20B would need the remaining Groq cases and controlled retries after approval.


## Supplemental prompt/settings and optimization runs — 11 December 2026

The six subsequent matched runs used the same five scenario IDs (C01, C07, C16, C30, C37), scenario plan, synthetic fixtures, business rules, logical tools, confirmation workflow, isolated temporary databases, and corrected evaluator. They tested Gemini baseline versus few-shot at temperature 0.4 and GPT-OSS-20B baseline/few-shot at 0.4, baseline at 0.0, and compact at 0.0. These conditions are not merged with the earlier model-selection table; detailed comparisons are in [`TASK2_TASK5_PROMPT_OPTIMIZATION.md`](TASK2_TASK5_PROMPT_OPTIMIZATION.md).

Gemini baseline passed 5/5. Gemini few-shot passed C01 and returned HTTP 502 for the four tool-using cases; SDK `ClientError` was recorded, but its response body/status detail was not retained. Those four cases are `REQUEST_FAILED`; their full worst-case reserve remains in the Gemini spend ledger. Groq baseline at 0.4 passed C01 only (C07/C16/C30 failed; C37 returned HTTP 502). Few-shot passed C01/C07, with one request failure and two rate-limited cases. Baseline temperature 0 passed C01, failed C07, and rate-limited C16/C30/C37. Compact at temperature 0 passed C01/C07 and rate-limited C16/C30/C37. No full 37-case Groq run was started, and no Groq model is ready to claim full-evaluation reliability.

The compact prompt improved the one observed C07 tool path relative to baseline temperature 0, but the sample does not establish an overall optimization: all three critical cancellation/multi-step cases were rate-limited in both conditions, and the apparent cost difference is confounded by partial responses. Baseline prompt and temperature remain in production.

The additional provider ledgers account for $0.04025649 of the authorized $0.10 combined cap, including $0.0244693 of conservative unknown Gemini exposure. The no-provider-token 429 attempts are retained as rate-limit outcomes, not passes. No request was sent after these runs.
