# Fixora HomeCare – ServiceMate

## Project information

- Course: AIMLCZG521 – Conversational AI
- Assignment: Group Assignment 1
- Group: 117
- Variant: V10 – Changing Rules
- Domain: Appliance Repair Service
- Special challenge: Changing Rules

## Current application structure

- `frontend/streamlit_app.py` – customer portal and Streamlit UI
- `frontend/assets/fixora-background.png` – approved Fixora background
- `backend/app/main.py` – FastAPI service and AI provider integration
- `.env.example` – configuration template
- `data/fixora.db` – SQLite customer and service data (created by the backend)

The current frontend is Streamlit (not React). The backend is FastAPI.

## AI integration in this version

ServiceMate can send chat messages to either:

1. **Gemini** – hosted model using `HOSTED_LLM_API_KEY`.
2. **Groq** – hosted OpenAI-compatible API using the configured Groq model.

The selected provider in the Streamlit sidebar is passed to the backend. The backend returns the model response to the conversation panel.

ServiceMate uses its registered tools and SQLite database for customer history, repair requests, appointment booking, cancellation and rescheduling, warranty enquiries, effective-dated business rules, and customer memory. State-changing actions require explicit confirmation.

## Setup on Windows

Run these commands from the project root folder.

### 1. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
py -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment variables

Create your `.env` file from the template:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the provider you want to use.

For Gemini:
- Set `HOSTED_LLM_API_KEY` to your Gemini API key.
- Keep or update `HOSTED_LLM_MODEL` to a model available to your API key.

For Groq:
- Set `GROQ_API_KEY` to your Groq API key.
- Keep or update `GROQ_MODEL` to a model available to your API key.

`SERVICEMATE_DATABASE_PATH` optionally selects the SQLite file. It defaults to the project’s `data/fixora.db`. Pytest and the standalone tool script set it to a temporary database.

Never paste API keys into source code or commit the real `.env` file.

### 4. Start the FastAPI backend

Open Terminal 1 at the project root:

```powershell
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Check the backend:
- Health: http://127.0.0.1:8000/health
- API documentation: http://127.0.0.1:8000/docs
- Provider configuration: http://127.0.0.1:8000/api/providers

### 5. Start the Streamlit frontend

Open Terminal 2 at the project root and activate the same virtual environment:

```powershell
streamlit run frontend/streamlit_app.py
```

Open the local URL printed by Streamlit (normally http://localhost:8501).

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Application information |
| GET | `/health` | Backend health check |
| GET | `/api/providers` | Provider configuration status (no secrets) |
| POST | `/api/chat` | Send a chat message to the selected AI provider |
| POST | `/api/confirm` | Confirm or reject a prepared database change |
| GET | `/api/customers/{customer_id}/pending-actions` | Recover unexpired approvals after a UI reload |

## Tool and provider evidence

The backend appends one privacy-filtered JSONL event for each provider request, agent tool attempt, and confirmation decision. By default it writes to `logs/servicemate.jsonl`; set `SERVICEMATE_LOG_PATH` to use a different path. Events include a trace ID, provider/model, status, timing, token counts when returned, tool name, and argument names. Prompts, model responses, customer IDs, appointment dates/times, addresses, contact details, memory values, and free-text descriptions are not written to new traces. The SQLite `tool_logs` table applies the same value filtering to new records. The evaluation log is ignored by Git and can be retained with the final submission evidence.

The historical local database contains raw customer references and some unredacted address, repair-problem, and appointment schedule fields from older writes. Keep `data/fixora.db` out of the submission package. Review the aggregate findings without printing values with:

```powershell
python scripts/audit_tool_logs.py
```

Pending approvals are stored in SQLite. The frontend reloads unexpired approvals from the API when it loads a customer's history, so an approval is still available after a Streamlit session reload. Confirmed, rejected, expired, and failed actions are not offered as active approvals.

## V10 cancellation policy

The rule version is selected using the backend's current session date. The old rule is effective through 30 November 2026 and has no cancellation fee. Starting 1 December 2026, the new rule charges ₹250 when cancellation is requested **at or within 24 hours of the appointment start**. Exactly 24 hours is included in the fee window; more than 24 hours has no fee. The appointment cannot be cancelled once it has started. A cancellation still requires explicit customer confirmation, including when the fee is ₹0.

Appointment dates and times are interpreted as local service times. Keep the backend host's local clock and timezone configured for the service location.

## Tests and live provider probes

Run the ordinary pytest suite from the project root:

```powershell
python -m pytest -q
```

Pytest uses a disposable SQLite database. The manually invoked provider probes are kept outside pytest discovery and make live API requests:

```powershell
python scripts/provider_smoke_gemini.py
python scripts/provider_smoke_groq.py
```

Do not use the live probes as offline unit tests; provider availability, latency, and usage depend on the external services.

Run the synthetic memory and context-window evaluations without provider calls:

```powershell
python scripts/evaluate_customer_memory.py
python scripts/evaluate_context_windows.py
```

Their results are saved under `reports/`; the memory session's redacted trace is copied to `evidence/`.

The 37-case conversational suite and provider comparison make live Gemini/Groq requests. They use synthetic customers in a temporary database and are intentionally not part of pytest discovery. Every live run must include a persistent spend ledger and an explicitly approved cap; for the currently authorized Groq experiment, the runner and ledger enforce a $4.50 total cap that includes verified historical Groq exposure. Gemini remains capped at $0.05. The runner may mark remaining cases `SKIPPED` when the next worst-case request would exceed the cap. Never count skipped or rate-limited cases as passes.

Example for one approved five-case run:

```powershell
python scripts/run_conversation_scenarios.py --provider Gemini --ids C01,C07,C16,C30,C37 --label controlled --spend-cap-usd 0.05 --spend-ledger reports/GEMINI_EXPERIMENT_SPEND.json
```

For the authorized GPT-OSS-20B 37-case run, the corrected harness requires a new experiment folder, a same-folder spend ledger, `--raw-trace-path`, and the hash-verified [historical exposure manifest](reports/GROQ_HISTORICAL_EXPOSURE_20261211.json). It reserves the full published 131,072-token context plus the request's bounded output before each provider call; HTTP 429 or missing/ambiguous usage retains the full reservation. The $4.50 cap includes $0.72900779 of conservatively computed prior Groq exposure. Do not reuse or reset historical ledgers.

The scenario plan is `evaluations/scenario_plan.json`. Review raw reports and privacy-filtered traces in `reports/` and `evidence/`. The reviewed historical aggregate is `reports/SCENARIO_EVALUATION_REVIEWED.json`. Current scenario and model results are in `reports/SCENARIO_EVALUATION.md`, `reports/LLM_COMPARISON.md`, and `reports/TASK2_TASK5_PROMPT_OPTIMIZATION.md`. Use the same five IDs, prompts, rules and evaluator for a paired comparison; provider rate limits can leave cases incomplete.

## Current limitations

- Customer access currently uses a customer ID. The assignment does not require password authentication; this demo has not been designed as a production identity system.
- Chat transcript state is held in the Streamlit session. Persistent service records, customer memory, tool logs, and pending actions are stored in SQLite.
- The three-process memory evaluation, original Gemini 37-case run and separate retests, matched five-case model pilot, controlled prompt/settings runs, deterministic C30 baseline, synthetic frontend reload check, Phase 2 process-recovery tests, and tool-log audit are recorded under `reports/` and `evidence/`. The current provider comparison is not a complete 37-case Gemini/Groq comparison. Structured-output recovery, token-measured context strategy comparison, reliable Groq evaluation, a workload-based monthly cost estimate, screenshots/Prayogshala evidence, demo, and team/package evidence remain open. The existing three-page technical-report PDF is a stale draft and has not been refreshed from the current results.

## Project documentation

- [Architecture and design](ARCHITECTURE.md)
- [User guide](USER_GUIDE.md)
- [Test and evaluation report](TEST_REPORT.md)
- [Assignment compliance matrix](ASSIGNMENT_COMPLIANCE.md)
- [Task 2/5 prompting and optimization evidence](reports/TASK2_TASK5_PROMPT_OPTIMIZATION.md)
- [Technical report source](reports/FINAL_REPORT.md) and [PDF draft](output/pdf/ServiceMate_V10_Assignment_Report_DRAFT.pdf)
- [Project audit and phased change log](PROJECT_AUDIT.md)

To rebuild the PDF with the pinned documentation dependencies, install `requirements-docs.txt` in a Python environment and run `python scripts/build_final_report.py`.

## Team contributions

To be completed with member names, responsibilities and GitHub commit references.


## Independent audit (11 December 2026)

The latest model comparison and evidence reconciliation are in `reports/LLM_COMPARISON.md` and `reports/INDEPENDENT_AUDIT_20261211.md`. The updated report PDF is `output/pdf/ServiceMate_V10_Final_Audit_Report_DRAFT.pdf`. The package is still a draft: complete the items in `SUBMISSION_READINESS_CHECKLIST.md`. Never include `.env`, `.git`, `.venv`, the SQLite database, or runtime logs in a submission ZIP. The uploaded archive contained a configured Groq credential in `.env`; revoke/rotate that key before further use.
