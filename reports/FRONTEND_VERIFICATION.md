# Frontend Verification

## Setup

FastAPI and Streamlit were started on `127.0.0.1:8822` and `127.0.0.1:8823` with `APP_ENV=test`, a temporary `SERVICEMATE_DATABASE_PATH`, a temporary log path, and a controlled test clock. The temporary SQLite database contained one synthetic customer, one refrigerator repair, and one pending appointment-booking proposal. No provider chat call was sent. The test folder and both server processes were removed after verification.

## Results

| Check | Observed result |
|---|---|
| Backend health | `/health` returned successfully. |
| Streamlit health | `/_stcore/health` returned successfully. |
| Existing-customer sign-in | The synthetic customer ID was accepted and displayed as “Synthetic Frontend Customer.” |
| Customer history | Overview showed 1 service request, 0 appointments, and 0 warranty enquiries. |
| Pending action card | The AI Assistant page displayed “Action confirmation,” “Appointment booking,” the synthetic refrigerator proposal dated 22 December 2026, “Confirmation required,” and both Confirm and Reject controls. |
| Reload recovery | A full browser reload returned to the customer-ID screen. Re-entering the same synthetic ID and opening the assistant restored the pending booking card from the backend. |
| New Conversation | The control was present in the assistant page. Its action was not exercised in this browser pass. |
| Confirmation button | Confirm and Reject were visible but not clicked; this frontend pass was limited to rendering and reload recovery, so it created no appointment. API and live Gemini scenario runs separately verified confirmation behavior. |

The observed accessibility excerpt is saved at [`frontend_accessibility_excerpt.txt`](../evidence/frontend_accessibility_excerpt.txt). It records UI text only and contains a synthetic customer reference. This is console-style evidence; no screenshot file was captured in this pass.

## Limitations

The customer must re-enter the synthetic customer ID after a hard reload because the login identity is session state, while the pending action is restored from SQLite after sign-in. The test verified the card's recovery path, not a process crash after a pending action is claimed as `processing`. The New Conversation control was found but not activated. No real customer database or external provider call was used.
