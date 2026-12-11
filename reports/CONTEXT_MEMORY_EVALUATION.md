# Short-Term Conversation Memory Evaluation

## Method

`python scripts/evaluate_context_windows.py` builds one synthetic 12-message history with an early fact (`OLD_DETAIL_K9`), a later fact (`RECENT_DETAIL_B4`), and a follow-up request for both. It calls the current Gemini and Groq request builders directly. The script uses a disposable SQLite file and makes no provider request.

## Results

| Context path | Messages used | History text size | Early fact | Recent fact |
|---|---:|---:|---|---|
| Gemini backend, given all 12 messages | 12 | 614 characters | Retained | Retained |
| Groq backend, given all 12 messages | 6 | 203 characters | Dropped | Retained |
| Current Streamlit UI submission to either provider | 6 | Gemini rendering: 342 characters; Groq rendering: 203 characters | Dropped by both | Retained by both |

The machine-readable result is [CONTEXT_MEMORY_EVALUATION.json](CONTEXT_MEMORY_EVALUATION.json). The 12-message backend path retains the old fact at a larger history-text size. The current UI caps submitted history at six messages, so its effective behavior is six messages for both providers, regardless of Gemini's larger backend limit.

## Limits and follow-up

Character counts describe serialized history text only; they are not model-token counts and exclude system instructions, tool schemas, and provider serialization overhead. The one transcript measures deterministic retention, not response quality. The controlled Gemini/Groq phase will measure provider-reported token counts on identical six-message and 12-message cases, then compare quality and latency before changing the UI window.
