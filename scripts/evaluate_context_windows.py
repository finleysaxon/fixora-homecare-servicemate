"""Compare the configured conversation-history windows without API calls."""

from __future__ import annotations

import json
import os
import tempfile
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="fixora_context_eval_") as tmp:
        os.environ["SERVICEMATE_DATABASE_PATH"] = str(
            Path(tmp) / "context_eval.sqlite3"
        )
        os.environ["SERVICEMATE_LOG_PATH"] = str(
            Path(tmp) / "context_eval.jsonl"
        )
        sys.path.insert(0, str(PROJECT_ROOT / "backend"))

        from app.main import ChatRequest, ChatHistoryMessage, _build_gemini_prompt, _build_groq_messages

        history = [
            ChatHistoryMessage(
                role="user" if index % 2 == 0 else "assistant",
                content=(
                    "Earlier service preference: OLD_DETAIL_K9"
                    if index == 0
                    else "Most recent appliance detail: RECENT_DETAIL_B4"
                    if index == 10
                    else f"Synthetic conversation turn {index + 1}."
                ),
            )
            for index in range(12)
        ]
        request_all = ChatRequest(
            customer_id="SYNTHETIC_CONTEXT_ONLY",
            message="Recall both the earlier preference and recent detail.",
            history=history,
        )
        gemini_all = _build_gemini_prompt(request_all)
        groq_all_messages = _build_groq_messages(request_all)
        groq_all_history = "\n".join(
            message["content"] for message in groq_all_messages[1:-1]
        )

        # Streamlit currently sends only its most recent six messages.
        request_from_ui = request_all.model_copy(update={"history": history[-6:]})
        gemini_ui = _build_gemini_prompt(request_from_ui)
        groq_ui_messages = _build_groq_messages(request_from_ui)
        groq_ui_history = "\n".join(
            message["content"] for message in groq_ui_messages[1:-1]
        )

        result = {
            "evaluation": "short-term conversation-history windows",
            "synthetic_history_messages": len(history),
            "strategy_results": [
                {
                    "strategy": "Gemini backend window (up to 12 messages)",
                    "messages_retained": min(12, len(history)),
                    "history_characters": len(gemini_all),
                    "old_detail_retained": "OLD_DETAIL_K9" in gemini_all,
                    "recent_detail_retained": "RECENT_DETAIL_B4" in gemini_all,
                },
                {
                    "strategy": "Groq backend window (up to 6 messages)",
                    "messages_retained": min(6, len(history)),
                    "history_characters": len(groq_all_history),
                    "old_detail_retained": "OLD_DETAIL_K9" in groq_all_history,
                    "recent_detail_retained": "RECENT_DETAIL_B4" in groq_all_history,
                },
                {
                    "strategy": "Current Streamlit submission (6 messages to either provider)",
                    "messages_submitted": min(6, len(history)),
                    "gemini_history_characters": len(gemini_ui),
                    "groq_history_characters": len(groq_ui_history),
                    "old_detail_retained_by_gemini": "OLD_DETAIL_K9" in gemini_ui,
                    "old_detail_retained_by_groq": "OLD_DETAIL_K9" in groq_ui_history,
                    "recent_detail_retained_by_gemini": "RECENT_DETAIL_B4" in gemini_ui,
                    "recent_detail_retained_by_groq": "RECENT_DETAIL_B4" in groq_ui_history,
                },
            ],
            "token_counts": None,
            "token_count_note": (
                "Exact provider token counts require provider-reported usage; "
                "they will be measured in the controlled API evaluation."
            ),
        }
        report_path = PROJECT_ROOT / "reports" / "CONTEXT_MEMORY_EVALUATION.json"
        report_path.parent.mkdir(exist_ok=True)
        report_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
