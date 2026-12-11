
import streamlit as st
from pathlib import Path
from datetime import date
import base64
import os
import requests
from dotenv import load_dotenv

# Load project-level environment configuration
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

SERVICEMATE_API_URL = os.getenv(
    "SERVICEMATE_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

# ============================================================
# FIXORA HOMECARE | SERVICEMATE
# Complete Customer Portal
# ============================================================

st.set_page_config(
    page_title="Fixora | ServiceMate",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================
# SESSION STATE
# ============================================================


defaults = {
    "page": "Overview",
    "model": "Gemini",
    "dark_mode": False,
    "messages": [],
    "requests": [],
    "appointments": [],
    "warranties": [],
    "repairs_db": [],
    "appointments_db": [],
    "warranties_db": [],
    "customer_id": "",
    "customer_name": "",
    "customer_authenticated": False,
    "pending_actions": []
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ============================================================
# THEME
# ============================================================

DARK = st.session_state.dark_mode

BLUE = "#3478F6"

if DARK:
    BG = "#101B2D"
    CARD = "#1B2B42"
    CARD_ALT = "#223650"
    TEXT = "#F1F5FC"
    MUTED = "#B4C2D5"
    BORDER = "#40536D"
    SIDEBAR = "#142239"
    INPUT = "#243750"
    PLACEHOLDER = "#A8B8CC"
    CHAT_BG = "#223650"
    CHAT_TEXT = "#F1F5FC"
else:
    BG = "#F3F6FB"
    CARD = "#FFFFFF"
    CARD_ALT = "#F7F9FC"
    TEXT = "#172B45"
    MUTED = "#718198"
    BORDER = "#DFE6EF"
    SIDEBAR = "#FFFFFF"
    INPUT = "#FFFFFF"
    PLACEHOLDER = "#718198"
    CHAT_BG = "#EAF2FF"
    CHAT_TEXT = "#172B45"

# ============================================================
# BACKGROUND IMAGE
# ============================================================

IMAGE_PATH = (
    Path(__file__).parent
    / "assets"
    / "fixora-background.png"
)

if IMAGE_PATH.exists():
    image_base64 = base64.b64encode(
        IMAGE_PATH.read_bytes()
    ).decode("utf-8")
else:
    image_base64 = ""

# ============================================================
# CSS
# ============================================================

st.markdown(f"""
<style>

@import url(
'https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap'
);

/* GLOBAL THEME */

:root {{
    color-scheme: {"dark" if DARK else "light"};
    --bg: {BG};
    --card: {CARD};
    --card-alt: {CARD_ALT};
    --text: {TEXT};
    --muted: {MUTED};
    --border: {BORDER};
    --sidebar: {SIDEBAR};
    --input: {INPUT};
    --placeholder: {PLACEHOLDER};
    --blue: #3478F6;
    --chat-bg: {CHAT_BG};
    --chat-text: {CHAT_TEXT};
    --primary-color: #3478F6;
    accent-color: #3478F6;
}}

html, body, [class*="stApp"] {{
    font-family: 'DM Sans', sans-serif !important;
}}

.stApp,
[data-testid="stAppViewContainer"] {{
    background: var(--bg) !important;
    color: var(--text) !important;
}}

[data-testid="stHeader"] {{
    background: var(--bg) !important;
}}

#MainMenu, footer {{
    visibility: hidden;
}}

.main .block-container {{
    max-width: 1500px;
    padding: 1.8rem 2.2rem 3rem;
}}

h1, h2, h3, h4, h5, p, label, li {{
    color: var(--text);
}}

.stMarkdown,
.stMarkdown p,
.stMarkdown li {{
    color: var(--text);
}}

h1 {{
    font-size: 31px !important;
    font-weight: 800 !important;
}}

h2 {{
    font-size: 22px !important;
    font-weight: 800 !important;
}}

h3 {{
    font-size: 17px !important;
    font-weight: 750 !important;
}}

/* ============================================================
   SIDEBAR
   ============================================================ */

[data-testid="stSidebar"],
[data-testid="stSidebar"] > div {{
    background: var(--sidebar) !important;
    color: var(--text) !important;
}}

[data-testid="stSidebar"] {{
    border-right: 1px solid var(--border) !important;
}}

[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{
    padding: 1rem !important;
}}

[data-testid="stSidebar"] * {{
    color: var(--text);
}}

.brand {{
    padding: 15px 4px 22px;
}}

.brand-icon {{
    width: 47px;
    height: 47px;
    border-radius: 14px;
    background: #3478F6;
    display: flex;
    align-items: center;
    justify-content: center;
    color: white !important;
    font-size: 25px;
}}

.brand-name {{
    font-size: 24px;
    font-weight: 850;
    color: var(--text) !important;
}}

.brand-sub {{
    color: var(--muted) !important;
    font-size: 9px;
    letter-spacing: 1.5px;
    font-weight: 800;
}}

.nav-heading {{
    font-size: 10px;
    letter-spacing: 1.6px;
    font-weight: 800;
    color: var(--muted) !important;
    margin: 18px 0 10px;
}}

[data-testid="stSidebar"] .stButton button {{
    background: transparent !important;
    border: 1px solid transparent !important;
    color: var(--text) !important;
    text-align: left !important;
    justify-content: flex-start !important;
    border-radius: 11px !important;
    min-height: 45px;
}}

[data-testid="stSidebar"] .stButton button[kind="primary"] {{
    background: #3478F6 !important;
    border-color: #3478F6 !important;
    color: #FFFFFF !important;
}}

[data-testid="stSidebar"] .stButton button[kind="primary"] * {{
    color: #FFFFFF !important;
}}


/* PROVIDER DROPDOWN - THEME-AWARE FIX */

[data-testid="stSidebar"] [data-testid="stSelectbox"]
[data-baseweb="select"] > div {{
    background: var(--input) !important;
    background-color: var(--input) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    box-shadow: none !important;
}}

/* Keep the arrow area the same color as the dropdown */
[data-testid="stSidebar"] [data-testid="stSelectbox"]
[data-baseweb="select"] > div > div {{
    background: transparent !important;
    background-color: transparent !important;
    border: none !important;
    box-shadow: none !important;
}}

/* Arrow and selected value */
[data-testid="stSidebar"] [data-testid="stSelectbox"] svg,
[data-testid="stSidebar"] [data-testid="stSelectbox"] span {{
    color: var(--text) !important;
    fill: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    opacity: 1 !important;
}}

/* Focus */
[data-testid="stSidebar"] [data-testid="stSelectbox"]
[data-baseweb="select"] > div:focus-within {{
    border: 1px solid #3478F6 !important;
    outline: none !important;
    box-shadow: 0 0 0 2px rgba(52,120,246,.15) !important;
}}

/* Dropdown options */
[data-baseweb="popover"],
[data-baseweb="menu"],
[role="listbox"] {{
    background: var(--card) !important;
    color: var(--text) !important;
}}

[role="option"] {{
    color: var(--text) !important;
}}

[role="option"]:hover,
[role="option"][aria-selected="true"] {{
    background: var(--card-alt) !important;
}}


/* ============================================================
   DARK MODE TOGGLE - BLUE WHEN ENABLED
   ============================================================ */

/* Streamlit toggle switch */

[data-testid="stSidebar"] [data-testid="stToggle"]
[role="switch"] {{
    background: #D5DCE6 !important;
    background-color: #D5DCE6 !important;
    border-color: #D5DCE6 !important;
    box-shadow: none !important;
    accent-color: #3478F6 !important;
}}

/* ON state */

[data-testid="stSidebar"] [data-testid="stToggle"]
[role="switch"][aria-checked="true"] {{
    background: #3478F6 !important;
    background-color: #3478F6 !important;
    border-color: #3478F6 !important;
    accent-color: #3478F6 !important;
}}

/* OFF state */

[data-testid="stSidebar"] [data-testid="stToggle"]
[role="switch"][aria-checked="false"] {{
    background: #D5DCE6 !important;
    background-color: #D5DCE6 !important;
    border-color: #D5DCE6 !important;
}}

/* Toggle handle */

[data-testid="stSidebar"] [data-testid="stToggle"]
[role="switch"]::after {{
    background: #FFFFFF !important;
    border-color: #FFFFFF !important;
}}

/* Toggle label */

[data-testid="stSidebar"] [data-testid="stToggle"] label,
[data-testid="stSidebar"] [data-testid="stToggle"] label span {{
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
}}

/* Fallback for browser checkbox implementations */

[data-testid="stSidebar"] input[type="checkbox"] {{
    accent-color: #3478F6 !important;
}}

/* ============================================================
   HERO BANNER
   ============================================================ */

.hero-banner {{
    background-color: #EAF3FC !important;
    background-image:
        linear-gradient(
            90deg,
            rgba(255,255,255,.97) 0%,
            rgba(255,255,255,.90) 42%,
            rgba(255,255,255,.08) 100%
        ),
        url("data:image/png;base64,{image_base64}");
    background-size: cover;
    background-position: center 55%;
    background-repeat: no-repeat;
    min-height: 265px;
    border-radius: 22px;
    padding: 36px 40px;
    margin: 8px 0 27px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    box-shadow: 0 10px 30px rgba(23,43,69,.09);
}}

.hero-banner h1 {{
    color: #172B45 !important;
    -webkit-text-fill-color: #172B45 !important;
    font-size: 34px !important;
    margin: 15px 0 8px;
    max-width: 590px;
}}

.hero-banner p {{
    color: #526A86 !important;
    -webkit-text-fill-color: #526A86 !important;
    font-size: 14px;
    max-width: 510px;
    line-height: 1.7;
}}

.hero-tag {{
    display: inline-block;
    width: fit-content;
    padding: 7px 12px;
    background: #E8F1FF;
    color: #245DC4 !important;
    border-radius: 20px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
}}

/* ============================================================
   TYPOGRAPHY AND SECTIONS
   ============================================================ */

.section-heading {{
    font-size: 18px;
    font-weight: 800;
    color: var(--text) !important;
    margin: 18px 0 13px;
}}

.section-subheading {{
    font-size: 12px;
    color: var(--muted) !important;
    margin-top: -8px;
    margin-bottom: 16px;
}}

/* ============================================================
   CARDS
   ============================================================ */

[data-testid="stVerticalBlockBorderWrapper"] {{
    background: var(--card) !important;
    background-color: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 17px !important;
    box-shadow: 0 7px 23px rgba(0,0,0,.06) !important;
    overflow: visible !important;
    box-sizing: border-box !important;
}}

[data-testid="stVerticalBlockBorderWrapper"] > div {{
    box-sizing: border-box !important;
    min-width: 0 !important;
    padding-bottom: 12px !important;
}}

[data-testid="stVerticalBlockBorderWrapper"] > div {{
    background: var(--card) !important;
}}

/* ============================================================
   SERVICE CARDS
   ============================================================ */

.service-icon {{
    width: 52px;
    height: 52px;
    border-radius: 15px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 27px;
    background: {"#29476C" if DARK else "#EAF2FF"};
    margin-bottom: 14px;
}}

.service-label {{
    color: {"#8DB7FF" if DARK else "#3478F6"} !important;
    font-size: 9px;
    letter-spacing: 1.5px;
    font-weight: 800;
}}

.service-description {{
    color: var(--muted) !important;
    font-size: 13px;
    line-height: 1.7;
    min-height: 62px;
}}

/* ============================================================
   METRICS
   ============================================================ */

[data-testid="stMetric"] {{
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 16px !important;
    padding: 18px !important;
    box-shadow: 0 5px 17px rgba(0,0,0,.06);
}}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] *,
[data-testid="stMetricValue"],
[data-testid="stMetricValue"] * {{
    color: var(--text) !important;
}}

/* ============================================================
   INPUTS
   ============================================================ */

.stApp input,
.stApp textarea,
.stApp [data-baseweb="input"] input,
.stApp [data-baseweb="textarea"] textarea {{
    background-color: var(--input) !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    border-color: var(--border) !important;
    caret-color: var(--text) !important;
}}

.stApp input::placeholder,
.stApp textarea::placeholder {{
    color: var(--placeholder) !important;
    -webkit-text-fill-color: var(--placeholder) !important;
    opacity: 1 !important;
}}

.stApp [data-baseweb="input"] > div,
.stApp [data-baseweb="textarea"] > div {{
    background: var(--input) !important;
    border-color: var(--border) !important;
    border-radius: 10px !important;
}}

.stApp [data-testid="stWidgetLabel"],
.stApp [data-testid="stWidgetLabel"] *,
.stApp .stTextInput label,
.stApp .stTextArea label,
.stApp .stDateInput label,
.stApp .stSelectbox label {{
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    font-weight: 600 !important;
}}

/* Customer welcome box - readable in both themes */
.customer-welcome {{
    background: var(--input) !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 12px;
    font-size: 14px;
    font-weight: 600;
    margin: 10px 0;
    overflow-wrap: anywhere;
}}

/* Welcome page information notice */
.customer-info-notice {{
    background: var(--input) !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    font-size: 14px;
    font-weight: 500;
    margin: 12px 0;
}}

/* ============================================================
   DATE PICKER
   ============================================================ */

.stApp [data-testid="stDateInput"] input {{
    background: var(--input) !important;
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
    border-color: var(--border) !important;
    color-scheme: {"dark" if DARK else "light"} !important;
}}

.stApp [data-testid="stDateInput"] svg {{
    color: var(--text) !important;
    fill: var(--text) !important;
}}

/* ============================================================
   CHAT
   ============================================================ */

.chat-welcome {{
    background: var(--chat-bg) !important;
    color: var(--chat-text) !important;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 15px 16px;
    font-size: 14px;
    line-height: 1.65;
    margin: 8px 0 14px;
}}

.chat-welcome * {{
    color: var(--chat-text) !important;
    -webkit-text-fill-color: var(--chat-text) !important;
}}

.stApp [data-testid="stChatMessage"] {{
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 13px !important;
}}

.stApp [data-testid="stChatMessage"] *,
.stApp [data-testid="stChatMessage"] p {{
    color: var(--text) !important;
}}

.stApp [data-testid="stChatInput"],
.stApp [data-testid="stChatInput"] > div {{
    background: var(--input) !important;
    border-color: var(--border) !important;
    border-radius: 12px !important;
}}

.stApp [data-testid="stChatInput"] textarea {{
    color: var(--text) !important;
    -webkit-text-fill-color: var(--text) !important;
}}

.stApp [data-testid="stChatInput"] textarea::placeholder {{
    color: var(--placeholder) !important;
    -webkit-text-fill-color: var(--placeholder) !important;
}}

/* ============================================================
   BUTTONS
   ============================================================ */

.stApp .stButton button,
.stApp .stFormSubmitButton button {{
    min-height: 44px !important;
    border-radius: 10px !important;
    border: 1px solid var(--border) !important;
    font-weight: 700 !important;
    transition: .2s ease;
}}

.stApp .stButton button:not([kind="primary"]),
.stApp .stFormSubmitButton button:not([kind="primary"]) {{
    background: var(--card) !important;
    color: var(--text) !important;
}}

.stApp .stButton button[kind="primary"],
.stApp .stFormSubmitButton button[kind="primary"] {{
    background: #3478F6 !important;
    color: #FFFFFF !important;
    border-color: #3478F6 !important;
}}

.stApp .stButton button[kind="primary"] *,
.stApp .stFormSubmitButton button[kind="primary"] * {{
    color: #FFFFFF !important;
}}

.stApp .stButton button:hover,
.stApp .stFormSubmitButton button:hover {{
    border-color: #3478F6 !important;
    transform: translateY(-2px);
}}



/* ============================================================
   ALERTS
   ============================================================ */

.stApp [data-testid="stAlert"] {{
    background: var(--card-alt) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
}}

.stApp [data-testid="stAlert"] *,
.stApp [data-testid="stAlert"] p {{
    color: var(--text) !important;
}}

/* ============================================================
   STATUS AND FOOTER
   ============================================================ */

.status {{
    display: inline-block;
    padding: 6px 11px;
    border-radius: 30px;
    background: {"#29476C" if DARK else "#E6F0FF"};
    color: {"#B9D4FF" if DARK else "#245DC4"} !important;
    font-size: 10px;
    font-weight: 800;
}}

.footer {{
    text-align: center;
    color: var(--muted) !important;
    font-size: 10px;
    letter-spacing: 1px;
    padding: 20px;
}}

/* ============================================================
   RESPONSIVE
   ============================================================ */

@media(max-width: 900px) {{
    .main .block-container {{
        padding: 1rem !important;
    }}

    .hero-banner {{
        min-height: 220px;
        padding: 24px;
        background-position: 65% center;
    }}

    .hero-banner h1 {{
        font-size: 25px !important;
    }}
}}

@media(max-width: 600px) {{
    .main .block-container {{
        padding: .8rem !important;
    }}

    .hero-banner {{
        min-height: 210px;
        padding: 20px;
        background-position: 68% center;
    }}

    .hero-banner h1 {{
        font-size: 23px !important;
    }}

    .hero-banner p {{
        max-width: 85%;
        font-size: 12px;
    }}
}}

</style>
""", unsafe_allow_html=True)

# ============================================================
# REUSABLE FUNCTIONS
# ============================================================

def navigate(page):
    st.session_state.page = page


def start_new_conversation():
    """Clear the visible chat while preserving customer data and pending approvals."""
    st.session_state.messages = []
    st.session_state.page = "AI Assistant"


def load_customer_history(customer_id):
    """Load the customer's persistent service history from the backend."""

    endpoints = {
        "repairs_db": "repairs",
        "appointments_db": "appointments",
        "warranties_db": "warranties",
    }

    try:
        for state_key, endpoint in endpoints.items():
            response = requests.get(
                f"{SERVICEMATE_API_URL}/api/customers/{customer_id}/{endpoint}",
                timeout=10
            )
            response.raise_for_status()

            data = response.json()

            result_key = endpoint
            st.session_state[state_key] = data.get(result_key, [])

        pending_response = requests.get(
            f"{SERVICEMATE_API_URL}/api/customers/{customer_id}/pending-actions",
            timeout=10,
        )
        pending_response.raise_for_status()
        st.session_state.pending_actions = pending_response.json().get(
            "pending_actions", []
        )

        return True

    except requests.exceptions.RequestException:
        st.error("Could not load your service history. Please refresh and try again.")
        return False



def login_customer(customer_id):
    """Validate an existing customer ID against the backend."""
    try:
        response = requests.get(
            f"{SERVICEMATE_API_URL}/api/customers/{customer_id.strip()}",
            timeout=10
        )
        response.raise_for_status()

        customer = response.json()["customer"]

        st.session_state.customer_id = customer["customer_id"]
        st.session_state.customer_name = customer["name"]
        st.session_state.customer_authenticated = True
        load_customer_history(customer["customer_id"])
        st.session_state.messages = []

        return True, f"Welcome back, {customer['name']}!"

    except requests.exceptions.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return False, "Customer ID not found. Please check it or register."
        return False, "Unable to validate your customer ID."

    except requests.exceptions.RequestException:
        return False, "Cannot connect to the backend. Please try again."


def register_customer(name, email, phone):
    """Register a new customer through the backend."""
    try:
        response = requests.post(
            f"{SERVICEMATE_API_URL}/api/customers/register",
            json={
                "name": name.strip(),
                "email": email.strip() or None,
                "phone": phone.strip() or None
            },
            timeout=10
        )
        response.raise_for_status()

        customer = response.json()["customer"]

        st.session_state.customer_id = customer["customer_id"]
        st.session_state.customer_name = customer["name"]
        st.session_state.customer_authenticated = True
        load_customer_history(customer["customer_id"])
        st.session_state.messages = []

        return True, customer["customer_id"]

    except requests.exceptions.HTTPError as exc:
        try:
            detail = exc.response.json().get("detail", "Registration failed.")
        except Exception:
            detail = "Registration failed."
        return False, detail

    except requests.exceptions.RequestException:
        return False, "Cannot connect to the backend. Please try again."



def hero(tag, title, description):
    st.markdown(f"""
    <div class="hero-banner">
        <div class="hero-tag">{tag}</div>
        <h1>{title}</h1>
        <p>{description}</p>
    </div>
    """, unsafe_allow_html=True)


def heading(title, subtitle=None):
    st.markdown(
        f'<div class="section-heading">{title}</div>',
        unsafe_allow_html=True
    )

    if subtitle:
        st.markdown(
            f'<div class="section-subheading">{subtitle}</div>',
            unsafe_allow_html=True
        )



def send_message(message):
    """Send a customer message to the ServiceMate backend."""

    history = st.session_state.messages[-6:].copy()

    st.session_state.messages.append({
        "role": "user",
        "content": message
    })

    try:
        response = requests.post(
            f"{SERVICEMATE_API_URL}/api/chat",
            json={
                "provider": st.session_state.model,
                "customer_id": st.session_state.customer_id,
                "message": message,
                "history": history
            },
            timeout=180
        )

        response.raise_for_status()
        response_data = response.json()
        st.write("DEBUG: Backend response keys:", list(response_data.keys()))
        st.write("DEBUG: Pending actions:", response_data.get("pending_actions", []))
        answer = response_data["reply"]

        existing_ids = {
            item.get("pending_action_id")
            for item in st.session_state.pending_actions
        }

        for action in response_data.get("pending_actions", []):
            action_id = action.get("pending_action_id")

            if action_id and action_id not in existing_ids:
                st.session_state.pending_actions.append(action)
                existing_ids.add(action_id)

    except requests.exceptions.ConnectionError:
        answer = (
            "I can't reach the ServiceMate backend right now. "
            "Please start the FastAPI backend and try again."
        )

    except requests.exceptions.Timeout:
        answer = (
            "The AI provider is taking longer than expected. "
            "Please try again in a moment."
        )

    except requests.exceptions.HTTPError as exc:
        try:
            detail = exc.response.json().get(
                "detail",
                "The AI request failed."
            )
        except Exception:
            detail = "The AI request failed."

        answer = f"ServiceMate: {detail}"

    except (KeyError, ValueError):
        answer = "The backend returned an unexpected response."

    except Exception:
        answer = "Something went wrong while contacting ServiceMate."

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer
    })

    st.session_state.page = "AI Assistant"

def _refresh_pending_actions(pending_action_id=None):
    """Reload the signed-in customer's action statuses after an uncertain response."""
    try:
        response = requests.get(
            f"{SERVICEMATE_API_URL}/api/customers/"
            f"{st.session_state.customer_id}/pending-actions",
            timeout=10,
        )
        response.raise_for_status()
        st.session_state.pending_actions = response.json().get(
            "pending_actions", []
        )
        if pending_action_id:
            status_response = requests.get(
                f"{SERVICEMATE_API_URL}/api/customers/"
                f"{st.session_state.customer_id}/pending-actions/"
                f"{pending_action_id}",
                timeout=10,
            )
            status_response.raise_for_status()
            state = status_response.json()
            if state.get("status") in {
                "confirmed", "cancelled", "failed", "expired"
            }:
                st.session_state.pending_actions = [
                    action
                    for action in st.session_state.pending_actions
                    if action.get("pending_action_id") != pending_action_id
                ]
            return state
    except Exception:
        # The original notice remains useful when the API cannot be reached.
        return None
    return None


def confirm_pending_action(pending_action_id, confirmed):
    """Confirm or reject a pending action through the backend API."""

    try:
        response = requests.post(
            f"{SERVICEMATE_API_URL}/api/confirm",
            json={
                "customer_id": st.session_state.customer_id,
                "pending_action_id": pending_action_id,
                "confirmed": confirmed
            },
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        confirmed_action = next(
            (
                action
                for action in st.session_state.pending_actions
                if action.get("pending_action_id") == pending_action_id
            ),
            {}
        )

        action_type = confirmed_action.get("action_type")
        action_result = result.get("result") or {}

        if result.get("success") and result.get("status") == "confirmed":

            if action_type == "create_repair_request":
                confirmation_context = (
                    "The repair request was successfully created. "
                    f"Request ID: {action_result.get('request_id')}. "
                    "This request already exists. Do not create it again."
                )

            elif action_type == "book_appointment":
                confirmation_context = (
                    "The appointment was successfully booked. "
                    f"Appointment ID: {action_result.get('appointment_id')}."
                )

            else:
                confirmation_context = result.get("message", "")

            st.session_state.messages.append({
                "role": "assistant",
                "content": confirmation_context
            })

            # Refresh persistent customer data after a confirmed action.
            load_customer_history(st.session_state.customer_id)

        status = result.get("status", "")
        message = result.get("message", "The action was processed.")

        if status in {"confirmed", "cancelled", "failed", "expired"}:
            st.session_state.pending_actions = [
                action
                for action in st.session_state.pending_actions
                if action.get("pending_action_id") != pending_action_id
            ]

        st.session_state.confirmation_notice = {
            "type": "success" if result.get("success") else "error",
            "message": message
        }

    except requests.exceptions.HTTPError as exc:
        try:
            detail_payload = exc.response.json().get(
                "detail",
                "The confirmation request could not be processed."
            )
        except Exception:
            detail_payload = "The confirmation request could not be processed."

        if isinstance(detail_payload, dict):
            detail = detail_payload.get(
                "message", "The confirmation request could not be processed."
            )
            status = detail_payload.get("status")
        else:
            detail = str(detail_payload)
            status = None

        if status in {"confirmed", "cancelled", "failed", "expired"}:
            st.session_state.pending_actions = [
                action
                for action in st.session_state.pending_actions
                if action.get("pending_action_id") != pending_action_id
            ]
            if status == "confirmed":
                stored_result = detail_payload.get("result") or {}
                result_message = stored_result.get("message")
                if result_message:
                    detail = f"{detail} {result_message}"
                record_id = next(
                    (
                        stored_result.get(key)
                        for key in ("request_id", "appointment_id", "enquiry_id")
                        if stored_result.get(key)
                    ),
                    None,
                )
                if record_id:
                    detail = f"{detail} Reference: {record_id}."
                _refresh_pending_actions()

                load_customer_history(st.session_state.customer_id)

        elif exc.response is not None and exc.response.status_code == 409:
            _refresh_pending_actions(pending_action_id)

        st.session_state.confirmation_notice = {
            "type": "success" if status == "confirmed" else "error",
            "message": detail
        }

    except requests.exceptions.ConnectionError:
        state = _refresh_pending_actions(pending_action_id)
        status_message = ""
        if state and state.get("status") == "confirmed":
            status_message = " The action completed successfully."
            result = state.get("result") or {}
            record_id = next(
                (
                    result.get(key)
                    for key in ("request_id", "appointment_id", "enquiry_id")
                    if result.get(key)
                ),
                None,
            )
            if record_id:
                status_message += f" Reference: {record_id}."

            # Refresh dashboard data after confirmed action
            load_customer_history(st.session_state.customer_id)
        elif state and state.get("status") == "pending":
            status_message = " The action is still pending and was not completed."
        elif state and state.get("status") == "manual_review":
            status_message = " The action needs support review before retrying."
        st.session_state.confirmation_notice = {
            "type": "success" if state and state.get("status") == "confirmed" else "error",
            "message": (
                "Cannot reach the backend. The action may have been recorded; "
                "the action list was refreshed where possible. Check its status "
                f"before trying again.{status_message}"
            )
        }

    except requests.exceptions.Timeout:
        state = _refresh_pending_actions(pending_action_id)
        status_message = ""
        if state and state.get("status") == "confirmed":
            status_message = " The action completed successfully."
            result = state.get("result") or {}
            record_id = next(
                (
                    result.get(key)
                    for key in ("request_id", "appointment_id", "enquiry_id")
                    if result.get(key)
                ),
                None,
            )
            if record_id:
                status_message += f" Reference: {record_id}."
            # Refresh dashboard data after confirmed action
            load_customer_history(st.session_state.customer_id)

        elif state and state.get("status") == "pending":
            status_message = " The action is still pending and was not completed."
        elif state and state.get("status") == "manual_review":
            status_message = " The action needs support review before retrying."
        st.session_state.confirmation_notice = {
            "type": "success" if state and state.get("status") == "confirmed" else "error",
            "message": (
                "The confirmation request timed out. The action may have been "
                "recorded; the action list was refreshed where possible. "
                f"Check its status before trying again.{status_message}"
            )
        }

    except Exception:
        st.session_state.confirmation_notice = {
            "type": "error",
            "message": (
                "An unexpected error occurred while processing the confirmation."
            )
        }


def render_pending_actions():
    """Display proposed actions with explicit Confirm and Reject controls."""

    if st.session_state.get("confirmation_notice"):
        notice = st.session_state.pop("confirmation_notice")

        if notice["type"] == "success":
            st.success(notice["message"])
        else:
            st.error(notice["message"])

    pending_actions = st.session_state.get("pending_actions", [])

    if not pending_actions:
        return

    st.markdown("### Action confirmation")

    st.caption(
        "Review each proposed change. Nothing is submitted until you confirm it."
    )

    action_titles = {
        "create_repair_request": "Repair request",
        "book_appointment": "Appointment booking",
        "reschedule_appointment": "Appointment rescheduling",
        "cancel_appointment": "Appointment cancellation",
        "submit_warranty_enquiry": "Warranty enquiry",
        "save_customer_memory": "Save customer preference",
        "remember_customer_information": "Save customer preference"
    }

    display_labels = {
        "appliance": "Appliance",
        "problem": "Problem",
        "urgency": "Urgency",
        "description": "Description",
        "appointment_date": "Appointment date",
        "appointment_time": "Appointment time",
        "appointment_id": "Appointment ID",
        "session_date": "Policy date",
        "cancellation_fee_inr": "Cancellation fee (INR)",
        "notice_hours": "Fee window (hours)",
        "fee_window_hours": "Fee window (hours)",
        "request_id": "Repair request ID",
        "address": "Service address",
        "memory_key": "Information to remember",
        "current_date": "Current appointment date",
        "current_time": "Current appointment time",
        "new_date": "New appointment date",
        "new_time": "New appointment time",
        "memory_value": "Value"
    }

    for action in pending_actions:

        action_id = action.get("pending_action_id")
        action_type = action.get("action_type", "proposed_action")
        arguments = action.get("arguments", {}) or {}

        with st.container(border=True):

            st.markdown(
                f"**{action_titles.get(action_type, 'Proposed action')}**"
            )

            if action.get("status") == "manual_review":
                st.info(
                    "This action needs support review before it can be retried. "
                    "No new operation will be attempted."
                )
                continue

            if action.get("status") == "processing":
                st.info(
                    "The action is still being checked. Refresh the action list "
                    "before trying again."
                )
                continue

            for key, value in arguments.items():

                if key in {"customer_id", "customer_confirmed"}:
                    continue

                label = display_labels.get(
                    key,
                    key.replace("_", " ").capitalize()
                )

                st.write(f"**{label}:** {value}")

            if st.session_state.get("dark_mode", False):
                warning_bg = "#3B321B"
                warning_text = "#FFE6A3"
                warning_border = "#806528"
            else:
                warning_bg = "#FFF8E1"
                warning_text = "#795500"
                warning_border = "#F0D98C"

            st.markdown(
                f"""
                <div style="
                    background-color: {warning_bg};
                    color: {warning_text};
                    border: 1px solid {warning_border};
                    border-radius: 10px;
                    padding: 14px 16px;
                    margin: 10px 0;
                    font-size: 15px;
                    line-height: 1.6;
                ">
                    <strong>Confirmation required:</strong>
                    Please confirm only if these details are correct.
                    Rejecting this proposal will make no changes.
                </div>
                """,
                unsafe_allow_html=True
            )

            confirm_col, reject_col = st.columns(2)

            with confirm_col:

                if st.button(
                    "Confirm",
                    key=f"confirm_{action_id}",
                    type="primary",
                    use_container_width=True
                ):
                    confirm_pending_action(action_id, True)
                    st.rerun()

            with reject_col:

                if st.button(
                    "Reject",
                    key=f"reject_{action_id}",
                    use_container_width=True
                ):
                    confirm_pending_action(action_id, False)
                    st.rerun()

# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:

    st.markdown("""
    <div class="brand">
        <div style="display:flex;align-items:center;gap:12px">
            <div class="brand-icon">🔧</div>
            <div>
                <div class="brand-name">FIXORA</div>
                <div class="brand-sub">HOMECARE SERVICE DESK</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.divider()

    st.markdown(
        '<div class="nav-heading">CUSTOMER WORKSPACE</div>',
        unsafe_allow_html=True
    )

    navigation = [
        ("Overview", "⌂  Overview"),
        ("AI Assistant", "✦  AI Assistant"),
        ("Appliance Services", "🔧  Appliance Services"),
        ("Appointments", "▦  Appointments"),
        ("Warranty Support", "◇  Warranty Support")
    ]

    for target, label in navigation:

        st.button(
            label,
            key="nav_" + target,
            type=(
                "primary"
                if st.session_state.page == target
                else "secondary"
            ),
            use_container_width=True,
            on_click=navigate,
            args=(target,)
        )

    st.divider()

    st.markdown(
        '<div class="nav-heading">PREFERENCES</div>',
        unsafe_allow_html=True
    )

    st.selectbox(
        "AI provider",
        ["Gemini", "Groq"],
        key="model"
    )

    st.caption(
        "☁️ Google Gemini API"
        if st.session_state.model == "Gemini"
        else "☁️ Groq Cloud API · GPT-OSS-20B"
    )

    st.toggle(
        "Dark mode",
        key="dark_mode"
    )

    st.divider()


# ============================================================
# CUSTOMER ACCESS CHECK - CENTERED CUSTOMER IDENTIFICATION
# ============================================================

if not st.session_state.customer_authenticated:

    st.markdown("<br>", unsafe_allow_html=True)

    left_space, center, right_space = st.columns([1, 1.5, 1])

    with center:

        with st.container(border=True):

            st.markdown(
                "<h2 style='text-align:center;'>Customer Identification</h2>",
                unsafe_allow_html=True
            )

            st.markdown(
                "<p style='text-align:center;'>"
                "Access your existing account or register as a new customer."
                "</p>",
                unsafe_allow_html=True
            )

            access_mode = st.radio(
                "Choose access",
                ["Existing customer", "New customer"],
                key="customer_access_mode",
                horizontal=True
            )

            if access_mode == "Existing customer":

                with st.form("existing_customer_form"):
                    existing_id = st.text_input(
                        "Customer ID",
                        placeholder="Enter your Customer ID"
                    )

                    login_submitted = st.form_submit_button(
                        "Access my account",
                        type="primary",
                        use_container_width=True
                    )

                if login_submitted:
                    if not existing_id.strip():
                        st.warning("Please enter your Customer ID.")
                    else:
                        success, message = login_customer(existing_id)

                        if success:
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)

            else:

                with st.form("new_customer_form"):
                    new_name = st.text_input("Full name")
                    new_email = st.text_input("Email address")
                    new_phone = st.text_input("Phone number")

                    register_submitted = st.form_submit_button(
                        "Register and continue",
                        type="primary",
                        use_container_width=True
                    )

                if register_submitted:
                    if len(new_name.strip()) < 2:
                        st.warning("Please enter your full name.")
                    else:
                        success, result = register_customer(
                            new_name,
                            new_email,
                            new_phone
                        )

                        if success:
                            st.session_state.new_customer_id_notice = result
                            st.rerun()
                        else:
                            st.error(result)

            if st.session_state.get("new_customer_id_notice"):
                st.success(
                    "Registration successful! Your Customer ID is: "
                    + st.session_state.new_customer_id_notice
                )
                st.caption(
                    "Save this ID. You will need it to access your account again."
                )
                del st.session_state.new_customer_id_notice

            st.markdown(
                "<div class='customer-info-notice'>"
                "Your customer information and service history will be "
                "associated with your Customer ID."
                "</div>",
                unsafe_allow_html=True
            )

    st.stop()



# ============================================================
# TOP HEADER WITH CUSTOMER PROFILE
# ============================================================

header_left, header_right = st.columns([5, 1])

with header_left:
    st.markdown(f"""
    <div style="
        color:{MUTED};
        font-size:11px;
        font-weight:800;
        letter-spacing:1px;
        padding-top:10px;">
        FIXORA HOMECARE / CUSTOMER PORTAL
    </div>
    """, unsafe_allow_html=True)

with header_right:
    with st.popover("👤 My Profile", use_container_width=True):

        st.markdown("### Customer Profile")

        st.write("**Name**")
        st.write(st.session_state.customer_name)

        st.write("**Your Customer ID**")

        # st.code provides a convenient copy control.
        st.code(st.session_state.customer_id, language=None)

        st.caption("Keep this ID safe. You need it to access your account again.")

        st.divider()

        if st.button(
            "Sign out",
            key="profile_signout",
            use_container_width=True
        ):
            st.session_state.customer_authenticated = False
            st.session_state.customer_id = ""
            st.session_state.customer_name = ""
            st.session_state.messages = []
            st.session_state.pending_actions = []
            st.rerun()



# ============================================================
# PAGE 1 - OVERVIEW
# ============================================================

if st.session_state.page == "Overview":

    hero(
        "YOUR HOME. OUR PRIORITY.",
        "Care for your home, made effortless.",
        "Book trusted appliance service, get repair assistance "
        "and manage your warranties with Fixora HomeCare."
    )

    heading(
        "Your service overview",
        "A quick look at your activity with Fixora."
    )


    m1, m2, m3, m4 = st.columns(4)

    with m1:
        st.metric(
            "Service requests",
            len(st.session_state.repairs_db)
        )

    with m2:
        st.metric(
            "Appointments",
            len(st.session_state.appointments_db)
        )

    with m3:
        st.metric(
            "Warranty enquiries",
            len(st.session_state.warranties_db)
        )

    with m4:
        st.metric(
            "AI provider",
            st.session_state.model
        )


    heading(
        "How can we help you today?",
        "Choose a service to get started."
    )

    a, b, c = st.columns(3, gap="medium")

    with a:
        with st.container(border=True):

            st.markdown("""
            <div class="service-icon">🔧</div>
            <div class="service-label">REPAIR & MAINTENANCE</div>
            <h3>Appliance repair</h3>
            <div class="service-description">
                Experiencing a problem? Tell us what's wrong
                and request professional repair assistance.
            </div>
            """, unsafe_allow_html=True)

            st.button(
                "Report an issue →",
                key="repair_action",
                type="primary",
                use_container_width=True,
                on_click=navigate,
                args=("Appliance Services",)
            )

    with b:
        with st.container(border=True):

            st.markdown("""
            <div class="service-icon">📅</div>
            <div class="service-label">EASY SCHEDULING</div>
            <h3>Book a technician</h3>
            <div class="service-description">
                Pick your preferred date and time
                for a convenient home service visit.
            </div>
            """, unsafe_allow_html=True)

            st.button(
                "Book a visit →",
                key="appointment_action",
                type="primary",
                use_container_width=True,
                on_click=navigate,
                args=("Appointments",)
            )

    with c:
        with st.container(border=True):

            st.markdown("""
            <div class="service-icon">🛡️</div>
            <div class="service-label">PRODUCT PROTECTION</div>
            <h3>Warranty support</h3>
            <div class="service-description">
                Need help with product coverage?
                Submit your details for a warranty enquiry.
            </div>
            """, unsafe_allow_html=True)

            st.button(
                "Explore warranty →",
                key="warranty_action",
                type="primary",
                use_container_width=True,
                on_click=navigate,
                args=("Warranty Support",)
            )

    heading("Your personal service assistant")

    left, right = st.columns([1.5, 1], gap="medium")

    with left:
        with st.container(border=True):

            st.markdown("### ✨ Meet ServiceMate")

            st.write(
                "Not sure what your appliance needs? "
                "Talk to ServiceMate for guidance on "
                "troubleshooting, service requests and appointments."
            )

            st.button(
                "Chat with ServiceMate →",
                key="overview_chat",
                type="primary",
                use_container_width=True,
                on_click=navigate,
                args=("AI Assistant",)
            )

    with right:
        with st.container(border=True):

            st.markdown("### Why Fixora?")

            st.markdown("""
            ✓ Convenient home service requests

            ✓ Simple appointment scheduling

            ✓ Warranty enquiry assistance

            ✓ Centralised service experience
            """)

    if st.session_state.requests or st.session_state.appointments:

        heading("Recent activity")

        x, y = st.columns(2)

        with x:
            with st.container(border=True):

                st.markdown("**Recent repair requests**")

                if st.session_state.requests:
                    for item in reversed(st.session_state.requests[-3:]):
                        st.write(
                            f"🔧 {item['appliance']} · {item['issue']}"
                        )
                else:
                    st.caption("No requests yet.")

        with y:
            with st.container(border=True):

                st.markdown("**Recent appointments**")

                if st.session_state.appointments:
                    for item in reversed(st.session_state.appointments[-3:]):
                        st.write(
                            f"📅 {item['appliance']} · {item['date']}"
                        )
                else:
                    st.caption("No appointments yet.")


# ============================================================
# PAGE 2 - AI ASSISTANT
# ============================================================

elif st.session_state.page == "AI Assistant":

    hero(
        "SERVICEMATE AI",
        "We're here to help.",
        "Describe your appliance issue and explore the next steps."
    )

    left, right = st.columns([2, 1], gap="large")

    with left:
        with st.container(border=True):

            chat_title, refresh_column = st.columns([4, 1])

            with chat_title:
                st.markdown("### 💬 Your conversation")

            with refresh_column:
                st.button(
                    "↻ New Conversation",
                    key="new_conversation",
                    help="Clear the visible chat and start a fresh conversation.",
                    use_container_width=True,
                    on_click=start_new_conversation
                )

            if not st.session_state.messages:

                st.markdown("""
                <div class="chat-welcome">
                    Welcome! Ask ServiceMate about appliance repairs,
                    troubleshooting, appointments or warranties.
                </div>
                """, unsafe_allow_html=True)

            for msg in st.session_state.messages:

                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

            # Display pending actions requiring customer confirmation.
            render_pending_actions()

            prompt = st.chat_input(
                "Type your appliance question here..."
            )

            if prompt and prompt.strip():
                send_message(prompt.strip())
                st.rerun()


    with right:
        with st.container(border=True):

            st.markdown("### Suggested questions")

            st.button(
                "🛡️ Check my warranty",
                key="prompt1",
                use_container_width=True,
                on_click=send_message,
                args=("I want to check my warranty.",)
            )

            st.button(
                "🔧 My appliance is not working",
                key="prompt2",
                use_container_width=True,
                on_click=send_message,
                args=("My appliance is not working.",)
            )

            st.button(
                "📅 Reschedule my appointment",
                key="prompt3",
                use_container_width=True,
                on_click=send_message,
                args=("I want to reschedule my appointment.",)
            )

            st.divider()

            st.markdown("**Selected online AI provider**")
            st.markdown(f"### {st.session_state.model}")

            provider_models = {
                "Groq": {
                    "provider": "Groq Cloud",
                    "model": "GPT-OSS-20B",
                },
                "Gemini": {
                    "provider": "Google Gemini API",
                    "model": "Gemini 3.5 Flash Lite",
                },
            }

            selected_provider = provider_models.get(
                st.session_state.model,
                {
                    "provider": st.session_state.model,
                    "model": "Configured model",
                },
            )

            st.caption(
                f"{selected_provider['provider']} · "
                f"{selected_provider['model']}"
            )

            try:
                provider_response = requests.get(
                    f"{SERVICEMATE_API_URL}/api/providers",
                    timeout=3,
                )
                provider_response.raise_for_status()

                provider_data = provider_response.json().get(
                    st.session_state.model, {}
                )

                if provider_data.get("configured"):

                    if st.session_state.dark_mode:
                        status_bg = "#18372D"
                        status_text = "#A7F3D0"
                        status_border = "#28634B"
                    else:
                        status_bg = "#EAF8F0"
                        status_text = "#17633D"
                        status_border = "#B8E2C8"

                    st.markdown(
                        f"""
                        <div style="
                            width: 100%;
                            max-width: 100%;
                            box-sizing: border-box;
                            background: {status_bg};
                            color: {status_text};
                            border: 1px solid {status_border};
                            border-radius: 10px;
                            padding: 12px;
                            font-size: 14px;
                            font-weight: 600;
                            overflow-wrap: anywhere;
                        ">
                            ✓ Configured · {selected_provider['model']}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.warning(
                        "Backend connected, but this provider is not configured. "
                        "Check the project .env file."
                    )

            except requests.RequestException:
                st.error(
                    "Backend offline. Start FastAPI to enable AI chat."
                )




# ============================================================
# PAGE 3 - APPLIANCE SERVICES
# ============================================================

elif st.session_state.page == "Appliance Services":

    hero(
        "REPAIR CENTRE",
        "Let's fix what's not working.",
        "Tell us about your appliance and our service team can "
        "review your repair request."
    )

    left, right = st.columns([1.6, 1], gap="large")

    with left:
        with st.container(border=True):

            st.markdown("### 🔧 Submit a repair request")

            with st.form("repair_form"):

                name = st.text_input(
                    "Your name",
                    placeholder="Enter your name"
                )

                appliance = st.selectbox(
                    "Select appliance",
                    [
                        "Refrigerator",
                        "Washing Machine",
                        "Air Conditioner",
                        "Microwave",
                        "Television",
                        "Dishwasher",
                        "Other"
                    ]
                )

                issue = st.selectbox(
                    "Problem",
                    [
                        "Not turning on",
                        "Not cooling or heating",
                        "Unusual noise",
                        "Water leakage",
                        "Display issue",
                        "Other"
                    ]
                )

                priority = st.radio(
                    "Urgency",
                    ["Normal", "High", "Emergency"],
                    horizontal=True
                )

                description = st.text_area(
                    "Describe your problem",
                    placeholder="Explain what happened...",
                    height=120
                )

                submit = st.form_submit_button(
                    "Submit repair request →",
                    type="primary",
                    use_container_width=True
                )

            if submit:

                if not name.strip() or not description.strip():
                    st.warning(
                        "Please provide your name and issue description."
                    )

                else:

                    st.session_state.requests.append({
                        "name": name,
                        "appliance": appliance,
                        "issue": issue,
                        "priority": priority,
                        "description": description
                    })

                    st.success(
                        "Repair request successfully recorded."
                    )

                    st.info(
                        "Preview mode: request is stored in the "
                        "current Streamlit session."
                    )

    with right:
        with st.container(border=True):

            st.markdown("### Before you submit")

            st.markdown("""
            **Step 1**

            Select the appliance.

            **Step 2**

            Identify the problem.

            **Step 3**

            Describe the symptoms.

            **Step 4**

            Submit your request.
            """)

            st.divider()

            st.markdown("### Safety first")

            st.caption(
                "Avoid opening electrical equipment or attempting "
                "repairs involving exposed wires, smoke or sparks."
            )

    if st.session_state.requests:

        heading("Your repair requests")

        for item in reversed(st.session_state.requests):

            with st.container(border=True):

                st.markdown(
                    f"**{item['appliance']} · {item['issue']}**"
                )

                st.write(f"Priority: {item['priority']}")
                st.caption(item["description"])


# ============================================================
# PAGE 4 - APPOINTMENTS
# ============================================================

elif st.session_state.page == "Appointments":

    # Refresh appointment records from the database.
    load_customer_history(st.session_state.customer_id)

    hero(
        "APPOINTMENT CENTRE",
        "Your time matters.",
        "Request a convenient technician visit at your home."
    )

    left, right = st.columns([1.6, 1], gap="large")

    with left:
        with st.container(border=True):

            st.markdown("### 📅 Book your service visit")

            with st.form("booking_form"):

                name = st.text_input("Customer name")

                appliance = st.selectbox(
                    "Appliance",
                    [
                        "Refrigerator",
                        "Washing Machine",
                        "Air Conditioner",
                        "Microwave",
                        "Television",
                        "Other"
                    ]
                )

                visit_date = st.date_input(
                    "Preferred date",
                    value=date.today(),
                    min_value=date.today()
                )

                time_slot = st.selectbox(
                    "Preferred time",
                    [
                        "09 AM - 11 AM",
                        "11 AM - 01 PM",
                        "02 PM - 04 PM",
                        "04 PM - 06 PM"
                    ]
                )

                address = st.text_area(
                    "Service address",
                    placeholder="Enter your full address...",
                    height=100
                )

                submit = st.form_submit_button(
                    "Request a technician →",
                    type="primary",
                    use_container_width=True
                )

            if submit:

                if not name.strip() or not address.strip():
                    st.warning("Please provide your name and address.")

                else:
                    appointment_message = (
                        f"I want to book a technician appointment for my "
                        f"{appliance}. "
                        f"My preferred appointment date is {visit_date.isoformat()}. "
                        f"My preferred time slot is {time_slot}. "
                        f"My service address is {address}. "
                        f"Please check my existing repair requests if applicable "
                        f"and prepare the appointment for my confirmation."
                    )

                    send_message(appointment_message)
                    st.rerun()


    with right:
        with st.container(border=True):

            st.markdown("### Your visit checklist")

            st.markdown("""
            ✓ Appliance model details

            ✓ Serial number

            ✓ Description of the issue

            ✓ Correct service address
            """)

            st.divider()

            st.markdown("### Booking status")

            st.caption(
                "Your request will require service-team confirmation."
            )

            st.markdown(
                '<span class="status">Awaiting confirmation</span>',
                unsafe_allow_html=True
            )

    if st.session_state.appointments_db:

        heading("Your booked appointments")

        for item in reversed(st.session_state.appointments_db):

            with st.container(border=True):

                st.markdown(
                    f"**Appointment ID: {item['appointment_id']}**"
                )

                st.write(
                    f"Date: {item['appointment_date']}"
                )

                st.write(
                    f"Time: {item['appointment_time']}"
                )

                st.write(
                    f"Status: {item['status']}"
                )

                st.caption(
                    f"Service address: {item.get('address') or 'Not provided'}"
                )

    else:
        st.info("No appointments have been booked yet.")


# ============================================================
# PAGE 5 - WARRANTY SUPPORT
# ============================================================

elif st.session_state.page == "Warranty Support":

    hero(
        "WARRANTY CARE",
        "Protect what matters.",
        "Submit your product details to enquire about warranty coverage."
    )

    left, right = st.columns([1.6, 1], gap="large")

    with left:
        with st.container(border=True):

            st.markdown("### 🛡️ Warranty enquiry")

            with st.form("warranty_form"):

                name = st.text_input("Customer name")

                appliance = st.selectbox(
                    "Appliance",
                    [
                        "Refrigerator",
                        "Washing Machine",
                        "Air Conditioner",
                        "Microwave",
                        "Television",
                        "Other"
                    ]
                )

                serial = st.text_input(
                    "Serial number",
                    placeholder="Enter product serial number"
                )

                purchase_date = st.date_input(
                    "Purchase date",
                    value=date.today(),
                    max_value=date.today()
                )

                submit = st.form_submit_button(
                    "Submit warranty enquiry →",
                    type="primary",
                    use_container_width=True
                )

            if submit:

                if not name.strip() or not serial.strip():

                    st.warning(
                        "Please enter your name and serial number."
                    )

                else:

                    warranty_message = (
                        f"I want to submit a warranty enquiry for my "
                        f"{appliance}. "
                        f"My name is {name.strip()}. "
                        f"My product serial number is {serial.strip()}. "
                        f"My purchase date is {purchase_date.isoformat()}. "
                        f"Please prepare the warranty enquiry and ask "
                        f"for my confirmation before submitting it."
                    )

                    send_message(warranty_message)
                    st.rerun()

    with right:
        with st.container(border=True):

            st.markdown("### Documents to keep ready")

            st.markdown("""
            ✓ Purchase invoice

            ✓ Product serial number

            ✓ Product model

            ✓ Purchase date
            """)

            st.divider()

            st.markdown("### Warranty assistance")

            st.caption(
                "ServiceMate helps collect your enquiry details. "
                "Final coverage is subject to verification."
            )

    if st.session_state.warranties_db:

        heading("Submitted warranty enquiries")

        for item in reversed(st.session_state.warranties_db):

            with st.container(border=True):

                st.markdown(
                    f"**{item.get('appliance', 'Appliance')}**"
                )

                st.write(
                    f"Serial number: "
                    f"{item.get('serial_number', 'Not available')}"
                )

                st.caption(
                    f"Purchase date: "
                    f"{item.get('purchase_date', 'Not available')}"
                )

                st.caption(
                    f"Status: {item.get('status', 'Pending verification')}"
                )



# ============================================================
# FOOTER
# ============================================================

st.divider()

st.markdown("""
<div class="footer">
    FIXORA HOMECARE · SERVICEMATE · CUSTOMER SERVICE PORTAL
    <br><br>
    GROUP 117 · VARIANT V10
</div>
""", unsafe_allow_html=True)
