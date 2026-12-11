# ServiceMate User Guide

**Group 117 | Variant V10 | Appliance Repair Service**

## Start the local app

Use Windows PowerShell from the project root. The complete setup is also in [README.md](README.md).

1. Create and activate a virtual environment:

~~~powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
~~~

2. Install project dependencies and create the local environment file:

~~~powershell
py -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
~~~

3. Add a provider key to .env. Gemini uses HOSTED_LLM_API_KEY and HOSTED_LLM_MODEL. Groq uses GROQ_API_KEY and GROQ_MODEL. Keep credentials out of source files and logs.

4. Start the FastAPI service in Terminal 1:

~~~powershell
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
~~~

5. Start Streamlit in Terminal 2:

~~~powershell
streamlit run frontend/streamlit_app.py
~~~

Open the Streamlit URL shown in Terminal 2, normally http://localhost:8501. The app uses data/fixora.db by default. Testing and evaluation scripts use disposable databases; do not point them at customer data.

## Customer workflows

- Enter the customer ID to open the service portal. This assignment demo does not use passwords.
- Review repair requests, appointments, and warranty enquiries in the customer overview.
- Select the AI provider in the sidebar and ask for repair, appointment, cancellation, warranty, or memory help.
- Provide required appliance, problem, date, or time details when prompted.
- Review a proposed write in the confirmation card. Confirm to apply it or Reject to leave the business record unchanged.
- For cancellation, the old effective rule has a zero fee. From 1 December 2026, the new rule charges INR 250 at or within 24 hours of appointment start, including exactly 24 hours. More than 24 hours has no fee. An appointment cannot be cancelled once it has started. A confirmation is required even when the fee is zero.
- For saved customer preferences, the assistant asks before saving or changing a value. Forgetting a saved value also requires confirmation.
- Use New Conversation to clear the current session transcript while staying in the customer portal.

## Recovery and records

Chat history is session state. A full browser reload may return to customer-ID entry; sign in again. Active confirmation proposals are stored in SQLite and are reloaded after sign-in. Confirmed, rejected, expired, and failed actions do not return as active proposals.

The customer portal is a coursework demonstration, not a production authentication system. The historical local database contains unredacted values in old tool-log rows. Keep data/fixora.db out of reports and the final ZIP. The read-only aggregate audit is available through scripts/audit_tool_logs.py.

## Verification commands

Run ordinary offline tests:

~~~powershell
python -m pytest -q
~~~

Run live provider probes or the synthetic conversational suite only when provider credentials and quota are available. These commands make API requests and are separate from pytest discovery:

~~~powershell
python scripts/provider_smoke_gemini.py
python scripts/provider_smoke_groq.py
python scripts/run_conversation_scenarios.py --provider Gemini --label full
~~~

The scenario suite and evaluations use temporary SQLite databases. See [TEST_REPORT.md](TEST_REPORT.md) for the last verified results and their limits.
