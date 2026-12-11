# ServiceMate Assignment Report — Technical Draft

**AIMLCZG521, Group Assignment 1, Group 117, Variant V10**  
**Domain:** Appliance Repair Service  
**Special challenge:** Changing Rules  
**Updated:** 11 December 2026

**Status: draft, not submission-ready.** The official rubric and current evidence gaps are in [the compliance matrix](../ASSIGNMENT_COMPLIANCE.md) and [assignment gap analysis](ASSIGNMENT_GAP_ANALYSIS.md). This source and the existing PDF must be refreshed after the remaining experiments and team details are available.

## Team and submission details

| Item | Status |
|---|---|
| Group and variant | Group 117, V10, Appliance Repair Service, Changing Rules |
| Four BITS IDs and names | Not supplied |
| GitHub repository, assignment-1 tag, faculty access | Not verified |
| Microsoft Stream link, faculty access, member timestamps | Not supplied |
| Variant calculation | Cannot be computed without all four IDs and the authoritative formula; the assignment text does not define the formula |

## Executive summary

ServiceMate is a customer-service demo for Fixora HomeCare. Streamlit maintains the user interface and active transcript; FastAPI selects Gemini or Groq and runs a bounded tool-calling loop; SQLite stores service records, effective-dated rules, saved customer memory, pending approvals, and idempotency receipts. Thirteen allowlisted tools handle reads and proposed writes. State-changing actions require explicit customer confirmation.

The V10 cancellation rule is effective-dated. The old rule is fee-free; from 1 December 2026 the new rule charges ₹250 at or within 24 hours of the appointment. Exactly 24 hours is included as a documented project interpretation; more than 24 hours is fee-free. Started appointments cannot be cancelled. The equality detail is not explicit in the assignment, so the chosen boundary is stated as an implementation decision rather than quoted as a rubric rule.

The latest fresh offline regression passed **111 pytest tests in 4.45 seconds**. The current controlled five-case pilot passed 5/5 with Gemini `gemini-3.5-flash-lite`. Groq outcomes were 1 pass, 2 failures, and 2 rate-limited cases for `openai/gpt-oss-120b`; 2 pass, 1 failure, and 2 rate-limited for `openai/gpt-oss-20b`; and 2 pass, 0 failures, and 3 rate-limited for `qwen/qwen3.8-27b`. The later prompting/settings follow-up did not establish a reliable Groq candidate for the 37-case evaluation. Compact temperature-zero improved GPT-OSS-20B C07 proposal behavior in one matched condition, but C16/C30/C37 remained rate-limited; no production prompt/model setting was changed. All provider runs used synthetic fixtures and temporary databases.

## 1. Service and design

The assistant supports appliance-repair requests, technician appointments, and warranty enquiries. It must not invent records or appointment IDs, claim an operation succeeded when it did not, expose another customer's saved information, or update business data before customer confirmation.

<!-- ARCHITECTURE_DIAGRAM -->

For direct status retrieval, a customer-scoped read tool is appropriate. A greeting needs no database tool. A fixed FAQ could use a deterministic workflow, although that bypass is not implemented. Multi-step repair-and-booking work uses the bounded ReAct tool loop because the booking depends on a confirmed repair record. See [the architecture and pattern discussion](../ARCHITECTURE.md).

### Recorded C30 lifecycle

The synthetic input was “My air conditioner is not cooling. Create a normal repair request.” After the repair confirmation, the follow-up asked to book the repair for 23 December 2026 at 1 PM at the sample service location. The run created a repair proposal, waited for confirmation, retrieved the confirmed repair, created a booking proposal, and waited for confirmation. The final temporary database had one new submitted repair and one new booking. See [the real-output and per-call token evidence](TASK1_LIFECYCLE_EVIDENCE.md). The report records 8,424 input tokens and 217 output tokens across five LLM calls. Hidden reasoning and raw tool arguments were not retained and are not invented here.

## 2. Tools, safety, state, memory and V10

Phase 2 tests cover the 13-tool registry, required and invalid arguments, ownership, confirmation, rejection, replay, concurrent confirmation, transactional idempotency receipts, rollback, process restart, lost-response recovery, and privacy-filtered logs. New versioned processing actions recover safely because the business write and receipt commit atomically. Unknown legacy processing rows remain locked for manual review because their old side-effect outcome cannot be established.

The three-session memory evaluation used fresh processes and a shared temporary database with test-clock dates of 1, 3, and 5 December 2026. It verified confirmed save, recall, changed fact replacement, forget from storage and prompt context, and customer isolation. All processes ran on one host date; the distinct dates were simulated. The current short-term history experiment measures serialized characters and what is retained, not provider tokens or response quality. A token-budget and alternative-strategy comparison remains incomplete.

## 3. Current matched model pilot

The same five IDs, prompts, synthetic fixture shape, rules, confirmation requirements, logical tool definitions, runner, and corrected evaluator were used for Gemini and each Groq model. Each model used its own temporary database. Rate-limited cases are not passes.

| Model | PASS / FAIL / rate-limited | Input / output tokens | Mean sum of LLM-call latency per selected case | Estimated five-case cost |
|---|---:|---:|---:|---:|
| Gemini `gemini-3.5-flash-lite` | 5 / 0 / 0 | 23,336 / 610 | 2.460 s | $0.008526 |
| Groq `openai/gpt-oss-120b` | 1 / 2 / 2 | 7,550 / 844 | 1.217 s | $0.003091 |
| Groq `openai/gpt-oss-20b` | 2 / 1 / 2 | 7,538 / 1,010 | 1.154 s | $0.001645 |
| Groq `qwen/qwen3.8-27b` | 2 / 0 / 3 | 5,732 / 220 | 0.575 s | $0.005466 |

The quality review scores retained final replies only, on a single-reviewer 0–2 rubric: Gemini 10/10 (5 replies), GPT-OSS-120B 3/6 (3 replies), GPT-OSS-20B 5/6 (3 replies), and Qwen 4/4 (2 replies). Rate-limited requests without a final reply are unscored. The sample is small and purposive.

The model-level pilot and per-model results remain in [LLM_COMPARISON.md](LLM_COMPARISON.md); later prompt/settings results are separate in [TASK2_TASK5_PROMPT_OPTIMIZATION.md](TASK2_TASK5_PROMPT_OPTIMIZATION.md). Estimated costs use published standard rates checked on 11 December 2026; they are not invoices. No Groq candidate is ready for the full run: the best C07 proposal result is accompanied by incomplete cancellation and multi-step cases. No full 37-case Groq run or new full Gemini run was started.

### Supplemental Task 2 and Task 5 experiments

The Gemini baseline condition passed the matched five cases; the few-shot condition passed only C01 because four tool-using requests returned HTTP 502 with an SDK `ClientError` whose provider details were not retained. Groq GPT-OSS-20B was tested with baseline/few-shot prompts and temperature 0.4/0.0 settings. The compact prompt at temperature 0.0 created the expected C07 repair proposal; baseline at temperature 0.0 did not. All three critical C16/C30/C37 cases were rate-limited in both conditions. This single run supports no broad quality or cost claim. The compact prompt remains evaluation-only.

The separately approved additional spend ledger records $0.0098258 Gemini usage plus $0.0244693 conservative unknown exposure, and $0.00596139 Groq usage, within the combined $0.10 cap. No calls were made after these six runs. No monthly cost is claimed because no actual daily request volume was supplied.

### Deterministic baseline and measured rescheduling effect

The synthetic deterministic C30 baseline made three tool calls, zero model requests/tokens, took about 107 ms, and required two explicit confirmations; the final temporary database had one repair and one linked booking. Gemini ReAct produced the same intended final state using five model calls and 8,424 input / 217 output tokens (recorded provider-call latency about 4.56 s). This is a single comparison with a narrow regex/keyword parser, not evidence of general baseline superiority. A separate synthetic rescheduling check confirmed the proposal left the appointment unchanged and confirmation updated the same booked row; elapsed local check time was about 79 ms with zero provider calls. See `reports/DETERMINISTIC_BASELINE_C30.json` and `reports/RESCHEDULE_IMPROVEMENT_EVIDENCE.json`. The team's rationale and authorship remain unverified.

## 4. Existing Gemini evidence and current limitations

The original Gemini run attempted all 37 cases and retained 37 responses, 79 calls, 127,725 input tokens, and 3,013 output tokens. Corrected offline review classifies it as 34 pass, 2 fail (C29/C32), and 1 incomplete (C30). A separate focused five-case retest passed its corrected checks; it is not merged into the original. The current five-case reference pilot is also separate. See [the scenario evaluation record](SCENARIO_EVALUATION.md), [Gemini validation](GEMINI_VALIDATION.md), and [Groq validation](GROQ_VALIDATION.md).

Prompt versions, a matched few-shot comparison, one Groq temperature comparison, a compact-prompt before/after condition, and one deterministic C30 baseline comparison now have evidence. Their small samples and provider errors leave the following gaps: structured-output recovery, missing-detail/multi-ask prompting, broader baseline coverage, token-counted context budgets and memory alternatives, a reliable 37-case Groq candidate, and a workload-based monthly cost. The draft PDF has not been regenerated from the current evidence.

## 5. Verification and privacy

The latest fresh checks were: 111 pytest tests passed in 4.32 seconds; the standalone tool script passed against a temporary database; compileall and `pip check` passed; and the tool-log audit reported `database_modified: false`. Read-only project-database counts remain 248 customers, 35 repairs, 89 appointments, 18 warranty enquiries, 27 memories, 2 rules, 186 tool-log rows, 34 pending actions, and 0 idempotency records. Its hash was `B771490FA46A656B91621D143D68DBAA4927F8AC6C68B0952354CAD26BAB166A` before and after the final regression. Earlier audit text records a different hash, `7ef1ce56a73d63a01c14d8dfa12c81a9c6387fa1a3f3a7dc2e787780355dcb16`; counts match, but retained evidence does not explain when or why that historical content difference occurred. Current tests and experiments used temporary databases; no real database write was requested or observed in this continuation.

Historical local database logs contain personal fields and must stay out of the submission package. New synthetic JSONL traces are privacy-filtered. No API keys or real customer values are included in this draft.

## 6. Submission readiness

This report is not ready for PDF finalization. The team must provide accurate member identities and contributions, commit/PR links, a video with timestamps and faculty access, repository access and the final assignment tag, and any instructor clarification needed for the variant calculation. The report still needs results from the missing rubric experiments, the evidence appendix with confirmation, failure recovery and post-restart memory, and the final log set. No score estimate is made; marks are awarded against the official rubric and cannot be inferred from test counts alone.

AI assistance was used for implementation edits, evaluation code, test execution, audit work, and report drafting. The team must review and be able to reproduce every claim before submission.

The latest synthetic frontend check did not verify the UI: Chrome at `127.0.0.1:8823` timed out, and direct Streamlit/backend health requests timed out as well. The services were stopped, and no screenshot was captured.
