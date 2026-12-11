# Fixora HomeCare – ServiceMate: Independent Evidence Audit

**Course:** AIMLCZG521, Group Assignment 1  
**Group / variant:** Group 117, V10 – Appliance Repair Service, Changing Rules  
**Audit date:** 11 December 2026  
**Basis:** Uploaded project archive `fixora-homecare-servicemate(2).zip`; offline inspection only. No provider calls were made during this audit.

## Executive verdict

The project has a substantial implementation and testing base, and the retained Gemini and Groq evidence is sufficient for an honest comparative discussion. However, the evidence does **not** support claiming that both providers completed one clean, directly matched 37-case run. The Gemini result is one 37-case run with a corrected offline review; the Groq result must be described as a reconciliation across a full retry and targeted follow-up runs. The assignment package is **not submission-ready** because required team, video, repository-access, Prayogshala, and variant-calculation inputs are missing. The ZIP uploaded for this audit also contains a configured `.env` file and unnecessary `.git`/`.venv` folders; it must not be submitted or shared as-is.

## 1. Gemini evidence audit

Source report: `reports/SCENARIO_EVALUATION_Gemini_full_20261211T010714.json`  
Raw trace: `evidence/scenario_trace_Gemini_full_20261211T010714.jsonl`  
Model: `gemini-3.5-flash-lite`

| Integrity check | Finding |
|---|---:|
| Planned scenario rows | 37 |
| Unique scenario IDs | 37 (C01–C37) |
| Duplicate result IDs | 0 |
| Completed provider responses | 37 |
| Provider/LLM calls | 79 |
| Input tokens | 127,725 |
| Output tokens | 3,013 |
| Raw JSONL events | 144 (79 LLM, 52 tool, 13 confirmation) |
| Malformed JSONL lines | 0 |

The retained corrected review classifies the original run as **34 PASS, 2 FAIL, 1 INCOMPLETE**. This is not a claim that every model response was correct. The two stored tool-expectation failures are C29 and C32; C30 is conservatively incomplete.

- **C29:** the run record expected `get_repair_requests` and `get_appointments`, while the observed call was `get_customer_overview`. The current scenario plan now specifies `get_customer_overview`. The archived Gemini report does not include the exact plan hash/snapshot used at run time, so this is a plan-version discrepancy. It should be disclosed rather than silently reclassified.
- **C32:** the run record expected `get_appointments` and `reschedule_appointment`, while the observed call was only `get_appointments`. The current scenario plan expects only `get_appointments` and says the assistant should ask for a specific date/time without proposing a write. The recorded Gemini reply asks the user for a specific date and time. This is also a plan-version discrepancy; the stored original evaluator marks it failed, but the current plan and recorded reply suggest the expected tool list may have changed.
- **C30:** the report records two successful confirmations and the final synthetic state contains one repair and one appointment. However, the legacy row records only one pending action count for a two-action flow and does not retain per-action pre-confirmation state snapshots. The offline review therefore marks it INCOMPLETE rather than inferring a pass.

A separate five-case focused retest (C13, C22, C29, C32, C33) passed 5/5 under the corrected checks. It is a separate run and must not be merged into the original 37-case result.

**Gemini data-integrity conclusion:** The 37-row report and raw trace are structurally consistent (unique IDs, complete provider-response coverage, matching token totals, valid JSONL). The main issue is not malformed data; it is evaluation/plan-version ambiguity for C29/C32 and insufficient per-action evidence for C30. Present the original corrected result as 34/2/1 with those caveats.

## 2. Groq evidence audit

Model: `openai/gpt-oss-20b`; baseline prompt; temperature 0.4. The original 37-case attempt had 37 request failures because the execution environment could not resolve `api.groq.com`; it is a transport failure and not a model-quality result. A later retry and two targeted retests produced usable scenario outcomes.

| Evidence run | Selected | PASS | FAIL | RATE_LIMITED | REQUEST_FAILED | SKIPPED |
|---|---:|---:|---:|---:|---:|---:|
| Full retry | 37 | 5 | 1 | 31 | 0 | 0 |
| Targeted retest 1 | 31 | 12 | 3 | 15 | 1 | 6 |
| Final targeted retest | 15 | 9 | 6 | 0 | 0 | 22 |

Reconciled by scenario ID, taking the latest non-SKIPPED outcome for each case, the 37 scenario IDs have the following coverage:

| Reconciled status | Count | Scenario IDs |
|---|---:|---|
| PASS | 26 | C01–C05, C07–C15, C18, C20–C21, C23, C26–C28, C31–C32, C34–C36 |
| FAIL | 10 | C06, C16, C19, C22, C24–C25, C29–C30, C33, C37 |
| REQUEST_FAILED | 1 | C17 |

This is **37/37 scenario-ID coverage across multiple sequential runs**, not a single successful 37-case Groq run. There were 46 HTTP 429 responses across the retained Groq run traces; the final 15-case retest had no rate limits. The 37-case reconciliation should therefore be labelled a multi-run reconciled result, not a matched one-shot full run.

Notable behavioral failures include: C06 unexpected `create_repair_request` when the plan expected clarification without a tool; C16 and C37 did not complete the expected cancellation flow; C19 did not complete rescheduling; C22/C24/C25 did not invoke the required booking/memory tools; C29 selected the wrong read path; C30 did not complete the multi-step repair-and-booking sequence; and C33 issued duplicate booking tool calls. C17 returned an application-facing HTTP 502 and is a request failure, not a reasoning failure.

The reconciled completed outcomes are 26 PASS and 10 FAIL among 36 usable scenario responses (72.2% pass among completed responses); C17 remains a request failure. This pass rate is not directly comparable to Gemini as a controlled one-shot rate because Groq outcomes were assembled across multiple attempts and targeted retests.

## 3. Cost, tokens and latency

The Groq evidence contains 122 provider-response records across the three usable run traces: 76 HTTP 200 responses with usage and 46 HTTP 429 responses. The 76 successful responses report 93,927 input tokens and 10,490 output tokens. At the configured published rates ($0.17/M input, $0.36/M output), the observed-usage estimate for these responses is approximately **$0.01974**. This is an estimate, not an invoice, and does not include the conservative historical reservation exposure carried by the spend guard.

The final cumulative Groq spend ledger reports **$2.62112554 total exposure**, including historical reservations, with **$1.87887446 remaining** under the $4.50 authorized cap. This is conservative budget exposure, not confirmed provider billing.

The Gemini full-run raw trace reports 127,725 input and 3,013 output tokens across 79 LLM calls. At the rate values recorded in the project comparison, the estimated usage cost is about **$0.04585**. The raw trace gives mean LLM-call latency about 5.02 seconds (median 4.29 seconds). Groq's successful provider responses report mean provider `total_time` about 214 ms (median about 177 ms), but this excludes the deliberate 60-second pacing waits and does not represent end-to-end scenario completion time. Do not compare these latency figures as identical end-to-end metrics.

No monthly cost should be asserted without a stated workload assumption (requests/day and average tokens/request). The assignment requires such an assumption; it is still missing.

## 4. Independent software verification

The extracted source tree was tested offline in the audit environment using `PYTHONPATH=.:backend pytest -q`: **146 tests passed in 4.67 seconds**. This confirms the test suite passes in this audit runtime. It does not prove a fresh Windows or BITS Prayogshala setup works, and it does not substitute for required Prayogshala screenshots.

## 5. Security and archive hygiene — critical

The uploaded ZIP contains a `.env` file with a configured Groq API-key-shaped credential (not a placeholder). Treat it as exposed: revoke/rotate that Groq key in the provider console, replace it in the local `.env`, and never include `.env` in a submission ZIP. The credential-like token was not found in the archived Git object database during this audit, but the ZIP itself contains it.

The ZIP also contains `.git` and `.venv` directories, making it unnecessarily large (about 156 MB compressed and 17,565 entries). Exclude `.git`, `.venv`, `.env`, caches, compiled files, runtime databases, logs with customer data, and temporary process files from the submission package. Keep `.env.example`, requirements, source, synthetic scenario plan, report JSON, and synthetic evaluation evidence.

## 6. Assignment readiness

| Task | Current evidence assessment | Remaining gap |
|---|---|---|
| 1 Design | Partial to strong | Architecture and C30 lifecycle are documented; preserve C30's incomplete-evidence caveat. |
| 2 Prompting/structured output | Partial | Prompt/settings pilot exists, but structured-output recovery and broad matched coverage remain incomplete. |
| 3 Tools/ReAct | Strong implementation, partial assignment evidence | 13 tools, confirmation, idempotency and restart tests; baseline comparison is narrow and provider failures remain. |
| 4 State/memory | Partial | Three fresh-process sessions and save/update/forget evidence exist; token-measured context budgets and alternative memory strategy evidence are incomplete. |
| 5 Model/cost/reliability | Partial but now useful | Gemini and Groq evidence can be compared with the multi-run caveat; monthly workload estimate still missing. |
| 6 Changing-rule challenge | Implemented and tested | Team's actual rationale/ownership must be supplied. |
| 7 Report | Draft only | Final report, required appendix screenshots, verified links and page check remain. |
| 8 Individual demo/contribution | Missing | Stream video, member-level contribution matrix, commit links and timestamps not supplied. |

Other required submission inputs still missing or unverified: four member names and BITS IDs; authoritative V10 calculation formula (do not invent it); GitHub repository URL, `assignment-1` tag and faculty access; Prayogshala run evidence/screenshots; Stream video URL/access; individual contributions with commit links and video timestamps. The archive's Git history contains only the early setup/architecture commits; the recent audit/evaluation work is in the working tree and is not evidenced as member commits in that Git history.

## 7. Final recommendation

Use the Gemini 37-case result as the cleaner single-run baseline, with 34 PASS / 2 FAIL / 1 INCOMPLETE and the C29/C32 plan-version caveat. Use the Groq 26 PASS / 10 FAIL / 1 REQUEST_FAILED result only as a multi-run reconciled evaluation with explicit rate-limit and transport history. Do not claim a fully matched 37-versus-37 single-run experiment. Finish the team/platform/demo inputs and add genuine Prayogshala screenshots before submission. Rotate the exposed Groq key and use a sanitized archive.
