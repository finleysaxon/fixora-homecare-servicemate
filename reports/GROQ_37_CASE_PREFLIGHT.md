# Groq GPT-OSS-20B 37-Case Evaluation Preflight

**Status:** offline guard/evidence corrections completed; live evaluation not launched. Waiting for user review.  
**Authorization:** one evaluation, maximum additional Groq exposure USD $0.05. This record does not authorize other provider calls.  
**Verified:** 11 December 2026.

## Fixed evaluation configuration

- Provider/model: Groq `openai/gpt-oss-20b`.
- Scenarios: all `C01` through `C37`, in assignment-plan order, sequentially.
- Prompt/settings: production baseline prompt at temperature `0.4`; no few-shot/compact variant.
- Database: temporary SQLite file for the run; a distinct synthetic customer is created for each scenario.
- The runner rejects partial ID selections, retries of the full suite, other models, other prompt variants, and other temperatures for this authorized Groq run.
- The experiment requires a new output folder. The spend ledger, configuration, scenario-plan snapshot, sanitized trace, results, and raw trace are stored together. Existing folders or evidence paths are refused; historical ledgers cannot be reset or reused.

## Spend bound

Groq's official [GPT-OSS-20B model page](https://console.groq.com/docs/model/openai/gpt-oss-20b) lists standard input pricing of $0.17 per million tokens, output pricing of $0.36 per million tokens, a 131,072-token context window, and a 65,536-token maximum completion. The page also lists tool use. Rates were checked on 11 December 2026; no cached pilot rate was substituted.

For accepted Groq calls, the guard reserves input at the **entire 131,072-token context ceiling**, not a byte-length/tokenizer heuristic. It reserves the request's integer `max_completion_tokens`, requiring it to be positive and no greater than 65,536. It rejects non-JSON requests, absent/invalid output bounds, and `n` values other than exactly 1 before sending. This makes the input bound defensible without relying on an unavailable tokenizer or hidden server framing.

At the application setting of 768 output tokens, the maximum reservation per request is:

`(131,072 × $0.17 + 768 × $0.36) / 1,000,000 = $0.02255872`

The spend-ledger constructor itself rejects any cap above the authorized $0.05, independently of the runner's cap check. Previously recorded ledgers were not reset, overwritten, or reused.

Two unknown-usage reservations would consume $0.04511744, leaving $0.00488256. A third maximum reservation would be blocked under the $0.05 cap. Exact reported token usage below the reservation releases only the unused difference; cached-input discounts are not assumed.

HTTP 429 always retains the full request reservation, even if a response includes token fields. Missing, malformed, negative, incomplete, or internally inconsistent usage (including a `total_tokens` sum mismatch when supplied) on any other status also retains the full reservation. Provider usage beyond either reserved token bound records the larger exposure and permanently halts the ledger. An in-flight reservation is counted in the ledger's accounted and remaining totals and is conservatively charged after restart.

The runner processes no automatic retries. Thus rate-limited scenarios remain rate-limited/incomplete and are not counted as passes; no Retry-After value is ignored for an attempted retry.

## Raw evidence and credential exclusion

The separate raw JSONL trace records, without truncation or redaction:

- Application chat and confirmation request/response bodies.
- Complete provider JSON request bodies, including system/user prompts and tool schemas.
- Complete provider response bodies, including model text and tool-call arguments.
- Local tool-dispatch arguments and results, plus exceptions by type.

HTTP headers, environment variables, and credentials are never passed to the trace writer. The writer rejects credential-bearing field names (authorization/header, API key, secret, password, token credential, and cookie fields). Trace-write failures halt the spend ledger; a provider request is blocked if its request trace cannot be written.

The evidence folder includes a run configuration with model/settings, prompt hash, scenario-plan hash, exact tool schemas, cap and paths; an exact scenario-plan snapshot; the independent spend ledger; a raw trace; a privacy-filtered application audit trace; and the scenario-by-scenario report with status, tool outcomes, confirmation checks, and final synthetic customer state.

## Offline verification

The focused evaluator/trace suite passed **51 tests in 0.45 s**. The full offline suite passed **132 tests in 4.42 s** with 0 failures and 0 skips. `compileall`, `pip check`, and `git diff --check` passed. Pytest emitted the existing `pytest-asyncio` fixture-loop-scope deprecation warning.

The project database SHA-256 was unchanged before and after the full verification: `B771490FA46A656B91621D143D68DBAA4927F8AC6C68B0952354CAD26BAB166A`. Tests use temporary databases. No Groq/Gemini API call was made, no experiment ledger/folder was created, and no project database was modified.

## Review gate

The 37-case run has **not** started. The user asked to review the exact changes and offline results before the Groq experiment. This preflight document does not count as evaluation results and does not alter historical Gemini/Groq reports.
