# ServiceMate Architecture and Design

**Group 117 | Variant V10 | Appliance Repair Service | Changing Rules**

## Runtime architecture

~~~mermaid
flowchart LR
    Customer[Customer in browser] --> UI[Streamlit portal\nfrontend/streamlit_app.py]
    UI -->|HTTP chat, history, confirm| API[FastAPI conversation manager\nbackend/app/main.py]
    API -->|prompt + tool schemas| LLM[Gemini or Groq]
    LLM -->|text or function call| API
    API --> REG[Validated tool registry\nbackend/app/agent.py]
    REG --> OPS[Service operations\nbackend/app/agent_tools.py]
    OPS --> DB[(SQLite\nbackend/app/database.py)]
    API -->|pending action| DB
    UI -->|explicit confirm or reject| API
    API -->|allowlisted operation after confirmation| DB
    API --> LOG[Privacy-filtered telemetry\nbackend/app/audit_log.py]
    UI -->|recent chat history in request| STATE[Streamlit session state]
    DB --> MEMORY[Customer memory and pending actions]
    MEMORY --> API
~~~

The browser UI is Streamlit. FastAPI owns provider selection, prompt construction, bounded tool-call loops, validation, and confirmation dispatch. The agent registry in agent.py exposes 13 allowlisted tools; agent_tools.py implements service operations; database.py owns SQLite persistence. The code does not use a separate orchestration framework.

## State and storage

| State | Location | Lifetime and scope |
|---|---|---|
| Current chat transcript | Streamlit session state; sent as ChatRequest history | Session lifetime; a hard reload ends the local login/chat session. The UI re-fetches the customer history and pending approvals after sign-in. |
| Service records | SQLite | Persistent customers, repairs, appointments, warranty enquiries, and effective-dated business rules. |
| Long-term customer memory | SQLite customer_memory table | Persistent, scoped to the current customer. Save, update, and forget actions require confirmation. |
| Pending write proposals | SQLite pending_actions table | Persistent until confirmed, rejected, expired, or failed. Reload recovery returns only active proposals for the signed-in customer. |
| Evaluation telemetry | JSONL and SQLite tool_logs | New writes retain metadata and redacted values. Historical rows in the local ignored database include customer-linked information and are excluded from assignment evidence. |

Pytest and standalone evaluations override SERVICEMATE_DATABASE_PATH to use temporary databases. The real local database was inspected read-only during the log audit and was not used for test writes.

## Agent lifecycle and safety boundaries

1. The API assembles the system instruction, customer-scoped saved memory, recent chat history, and tool schemas.
2. Gemini or Groq returns a response or a tool call. The API limits the tool loop and validates arguments.
3. Read-only tools retrieve customer records and current effective-dated rules. Appointment cancellation and rescheduling require an ID returned by that customer's appointment lookup during the current agent request.
4. A write tool creates a pending proposal and does not update the business record. The UI displays the proposed change and requires explicit customer confirmation.
5. The API checks ownership, expiry, pending status, and allowlisted operation before it executes a confirmed action. Replays are rejected.
6. The tool outcome is returned to the model, and the API records metadata without prompts, response text, customer IDs, contact details, memory values, repair descriptions, or appointment dates/times.

The assistant must not invent records, claim an uncompleted mutation, expose another customer's memory, or skip confirmation. It uses retrieved appointment IDs and reports tool failures honestly.

## Pattern choices and alternatives

- Read-only status questions should use the narrowest customer-scoped retrieval tool. A short greeting does not need database tools. A deterministic FAQ such as office hours could bypass the agent, but the current chat endpoint routes messages through an LLM; that shortcut is a design option rather than an implemented path.
- Multi-step work uses the project's bounded ReAct-style function-call loop because later steps depend on earlier tool results. Scenario C30 exercises dependent repair and appointment actions. `scripts/run_deterministic_baseline.py` also runs a narrow deterministic parser baseline against the same synthetic C30 repair-and-booking task; the single-case result is recorded in `reports/DETERMINISTIC_BASELINE_C30.json`. This parser is a bounded comparison, not a general customer-service agent.
- The tool registry and explicit confirmation protocol keep mutation authority in application code. A framework-managed graph was considered unnecessary for the current bounded workflows; the custom loop is small enough to audit. The one-case deterministic comparison remains limited evidence.
- SQLite keeps the coursework demo portable and supports durable pending approvals and memory. A managed server database could support multiple production instances, but the assignment evidence does not justify replacing the existing architecture.
- V10 rules are stored with effective dates and retrieved by session date. The inclusive exactly-24-hour boundary is documented and tested, so a model does not decide the fee from free-form prose alone.

## Authentication scope

The current demo identifies a customer by ID. The supplied assignment does not make password-based authentication mandatory, so password login was not added. Customer-ID lookup is not production identity verification; the report treats this as a demo limitation rather than claiming secure account authentication.

## Prompt versions and evaluation-only alternatives

`backend/app/prompting.py` loads one of the baseline, few-shot, or compact prompt files from `backend/prompts/`. The baseline is the production default. Few-shot and compact are selected only by the standalone evaluation runner; no alternative prompt or temperature setting has been promoted. The matched results and limitations are in `reports/TASK2_TASK5_PROMPT_OPTIMIZATION.md`.

## Assignment evidence and open design work

The live Gemini multi-step case and logs are summarized in [SCENARIO_EVALUATION.md](reports/SCENARIO_EVALUATION.md). A one-case deterministic C30 comparison and the controlled prompt/settings pilot are recorded separately. Remaining gaps include structured-output recovery, token-measured context strategies, a reliable Groq comparison, broader baseline cases, workload-based monthly cost, screenshots, and team/submission evidence. These are tracked in [ASSIGNMENT_COMPLIANCE.md](ASSIGNMENT_COMPLIANCE.md).
