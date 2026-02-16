"""Strowger AI — Anticipation Demo (Streamlit Chat UI).

Showcases how the system proactively chains actions: classify → reply →
check calendar → extract deadlines — all from a single input.
"""

import streamlit as st
import requests
import json
import time
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

API_BASE = "http://localhost:8000"

# ---------------------------------------------------------------------------
# Anticipation chains — the core demo concept
# ---------------------------------------------------------------------------
# Each scenario defines a sequence of steps the system will execute
# automatically, showing how it "anticipates" what the user needs.

ANTICIPATION_SCENARIOS = {
    "📧 New Email Received": {
        "description": "Paste an email and watch the system automatically classify it, suggest replies, and detect deadlines.",
        "input_fields": {
            "subject": "Urgent: Sprint Review moved to Friday + deliverables due",
            "body": (
                "Hi team,\n\n"
                "The sprint review has been moved to Friday at 3pm due to a client conflict. "
                "Please make sure all deliverables are submitted by Thursday evening.\n\n"
                "Also, the quarterly report deadline is February 28th. "
                "Let me know if you need any help.\n\n"
                "Best,\nSarah"
            ),
            "sender": "sarah.manager@company.com",
        },
        "steps": [
            {
                "label": "Classifying email",
                "icon": "📧",
                "action": "email_classify",
                "build_request": lambda fields, prev: {
                    "message": "classifie cet email",
                    "context": {
                        "task": "email_classify",
                        "subject": fields["subject"],
                        "body": fields["body"],
                        "sender": fields["sender"],
                    },
                },
            },
            {
                "label": "Generating reply suggestions",
                "icon": "💬",
                "action": "email_reply",
                "build_request": lambda fields, prev: {
                    "message": "reply to this email",
                    "context": {
                        "task": "email_reply",
                        "subject": fields["subject"],
                        "body": fields["body"],
                        "sender": fields["sender"],
                    },
                },
            },
            {
                "label": "Extracting deadlines from email",
                "icon": "⏰",
                "action": "doc_deadlines",
                "build_request": lambda fields, prev: {
                    "message": "extract deadlines",
                    "context": {
                        "task": "doc_deadlines",
                        "text": f"Subject: {fields['subject']}\n\n{fields['body']}",
                    },
                },
            },
            {
                "label": "Checking calendar for conflicts",
                "icon": "📅",
                "action": "calendar_check",
                "build_request": lambda fields, prev: {
                    "message": "montre mon agenda de cette semaine",
                    "context": {},
                },
            },
            {
                "label": "Adding deadlines to calendar",
                "icon": "📅",
                "action": "calendar_create_from_deadlines",
                "depends_on": 2,
                "build_request": lambda fields, prev: _build_calendar_from_deadlines(prev),
            },
        ],
    },
    "📄 Document Intelligence": {
        "description": "Submit a document and watch the system extract topics, analyze structure, and find deadlines.",
        "input_fields": {
            "text": (
                "# Projet IA Santé — Compte Rendu\n\n"
                "## 1. Contexte\n"
                "L'intelligence artificielle transforme le secteur de la santé. "
                "Les modèles de deep learning permettent de détecter des maladies "
                "à partir d'images médicales.\n\n"
                "## 2. Objectifs\n"
                "- Développer un prototype de détection avant le 15 mars 2026\n"
                "- Valider le dataset avant le 1er mars\n"
                "- Présentation au comité le 20 mars\n\n"
                "## 3. Architecture Technique\n"
                "Le système utilise un pipeline RAG avec LangGraph pour "
                "l'orchestration des agents. Le traitement du langage naturel "
                "facilite l'analyse des dossiers patients.\n\n"
                "## 4. Prochaines étapes\n"
                "La revue de code est prévue pour vendredi prochain. "
                "Le déploiement en staging est planifié pour le 10 mars."
            ),
        },
        "steps": [
            {
                "label": "Extracting topics",
                "icon": "📑",
                "action": "doc_topics",
                "build_request": lambda fields, prev: {
                    "message": "quels sont les sujets de ce document",
                    "context": {"task": "doc_topics", "text": fields["text"]},
                },
            },
            {
                "label": "Analyzing document structure",
                "icon": "🏗️",
                "action": "doc_structure",
                "build_request": lambda fields, prev: {
                    "message": "analyse la structure",
                    "context": {"task": "doc_structure", "text": fields["text"]},
                },
            },
            {
                "label": "Detecting deadlines",
                "icon": "⏰",
                "action": "doc_deadlines",
                "build_request": lambda fields, prev: {
                    "message": "extract deadlines",
                    "context": {"task": "doc_deadlines", "text": fields["text"]},
                },
            },
            {
                "label": "Adding deadlines to calendar",
                "icon": "📅",
                "action": "calendar_create_from_deadlines",
                "depends_on": 2,
                "build_request": lambda fields, prev: _build_calendar_from_deadlines(prev),
            },
        ],
    },
    "📅 Smart Calendar Assistant": {
        "description": "Ask about your schedule and watch the system fetch events, detect conflicts, and prioritize your day.",
        "input_fields": {},
        "steps": [
            {
                "label": "Fetching your calendar",
                "icon": "📅",
                "action": "calendar_list",
                "build_request": lambda fields, prev: {
                    "message": "montre mon agenda de cette semaine",
                    "context": {},
                },
            },
            {
                "label": "Prioritizing events",
                "icon": "⭐",
                "action": "calendar_prioritize",
                "build_request": lambda fields, prev: {
                    "message": "prioritize my meetings for the week",
                    "context": {},
                },
            },
        ],
    },
    "💬 Free Chat (AI routing)": {
        "description": "Type anything. The AI autonomously decides which tools to invoke.",
        "input_fields": {},
        "steps": [],
    },
}

STEP_STATUS_ICONS = {
    "pending": "⬜",
    "running": "🔄",
    "done": "✅",
    "error": "❌",
}

# ---------------------------------------------------------------------------
# Deadline → Calendar helper
# ---------------------------------------------------------------------------

def _parse_deadlines_from_result(step_results: list) -> list:
    """Extract deadline list from a previous step result."""
    for sr in step_results:
        if sr["step"]["action"] == "doc_deadlines" and sr["success"]:
            response_text = sr["result"].get("response", "")
            try:
                data = json.loads(response_text)
                return data.get("deadlines", [])
            except (json.JSONDecodeError, TypeError):
                pass
    return []


def _build_calendar_from_deadlines(step_results: list) -> dict | None:
    """Build a calendar creation request from extracted deadlines."""
    deadlines = _parse_deadlines_from_result(step_results)
    if not deadlines:
        return None
    # Build a natural language message asking to create all deadlines as events
    parts = []
    for dl in deadlines:
        date = dl.get("date", "")
        desc = dl.get("description", "")
        parts.append(f"- {desc} ({date})")
    deadline_list = "\n".join(parts)
    return {
        "message": f"ajoute ces deadlines à mon agenda:\n{deadline_list}",
        "context": {},
    }


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def check_api_health() -> bool:
    try:
        r = requests.get(f"{API_BASE}/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def call_process(message: str, context: dict) -> dict:
    payload = {"message": message, "context": context}
    r = requests.post(f"{API_BASE}/process", json=payload, timeout=60)
    return r.json()


# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Strowger AI — Anticipation Demo",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🧠 Strowger AI")
    st.caption("Intelligent Anticipation Engine")

    api_ok = check_api_health()
    if api_ok:
        st.success("API Connected", icon="✅")
    else:
        st.error("API Offline — start the server first", icon="🔴")
        st.code("uvicorn app.main:app --port 8000", language="bash")
        st.stop()

    st.divider()
    st.subheader("What is anticipation?")
    st.markdown(
        "Unlike a simple chatbot, Strowger AI **chains actions automatically**.\n\n"
        "From a single input, it:\n"
        "1. **Understands** intent via LLM routing\n"
        "2. **Executes** the primary task\n"
        "3. **Anticipates** follow-up needs\n"
        "4. **Chains** additional actions proactively\n\n"
        "No extra prompts needed."
    )
    st.divider()
    st.subheader("Pipeline")
    st.markdown(
        "```\n"
        "Input → Decision Node (LLM)\n"
        "  ├─→ email_classify\n"
        "  ├─→ email_reply\n"
        "  ├─→ doc_topics\n"
        "  ├─→ doc_structure\n"
        "  ├─→ doc_deadlines\n"
        "  ├─→ calendar_*\n"
        "  ├─→ web_search\n"
        "  └─→ response\n"
        "```"
    )

# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

if "results" not in st.session_state:
    st.session_state.results = []

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------

st.title("Strowger AI — Anticipation Demo")
st.markdown(
    "Watch how the system **thinks ahead**. One input triggers a full chain of intelligent actions."
)

# Scenario tabs
scenario_names = list(ANTICIPATION_SCENARIOS.keys())
tabs = st.tabs(scenario_names)

for tab, name in zip(tabs, scenario_names):
    scenario = ANTICIPATION_SCENARIOS[name]

    with tab:
        st.markdown(f"**{scenario['description']}**")

        # -- Free chat mode --
        if name == "💬 Free Chat (AI routing)":
            user_input = st.text_input(
                "Type your message",
                placeholder="e.g. 'cherche des articles sur le machine learning'",
                key="free_chat_input",
            )
            if st.button("Send", key="free_chat_send", type="primary"):
                if user_input.strip():
                    with st.spinner("AI is routing your request..."):
                        t0 = time.time()
                        result = call_process(user_input.strip(), {})
                        duration = time.time() - t0

                    st.markdown("---")
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.markdown("### 🤖 Response")
                        st.markdown(result.get("response", "_No response_"))
                    with col2:
                        st.metric("Time", f"{duration:.1f}s")
                        details = {
                            k: v
                            for k, v in result.items()
                            if k not in ("response", "status")
                        }
                        if details:
                            with st.expander("Details"):
                                st.json(details)
            continue

        # -- Anticipation scenarios --

        # Editable input fields
        fields = {}
        if scenario["input_fields"]:
            st.markdown("#### Input")
            for field_name, default_value in scenario["input_fields"].items():
                if field_name == "text" or field_name == "body":
                    fields[field_name] = st.text_area(
                        field_name.replace("_", " ").title(),
                        value=default_value,
                        height=200,
                        key=f"{name}_{field_name}",
                    )
                else:
                    fields[field_name] = st.text_input(
                        field_name.replace("_", " ").title(),
                        value=default_value,
                        key=f"{name}_{field_name}",
                    )

        # Launch button
        run_key = f"run_{name}"
        if st.button(
            f"Run Anticipation Chain ({len(scenario['steps'])} steps)",
            key=run_key,
            type="primary",
            use_container_width=True,
        ):
            st.markdown("---")

            # -- Pipeline progress header --
            st.markdown("### Anticipation Pipeline")

            progress_bar = st.progress(0)
            status_container = st.container()

            step_results = []
            total = len(scenario["steps"])
            total_time = 0.0

            for i, step in enumerate(scenario["steps"]):
                # Update progress
                progress_bar.progress((i) / total)

                # Show current step status
                with status_container:
                    cols = st.columns(total)
                    for j in range(total):
                        with cols[j]:
                            s = scenario["steps"][j]
                            if j < i:
                                st.markdown(f"✅ **{s['icon']} {s['label']}**")
                            elif j == i:
                                st.markdown(f"🔄 **{s['icon']} {s['label']}...**")
                            else:
                                st.markdown(f"⬜ {s['icon']} {s['label']}")

                # Execute the step
                request_data = step["build_request"](fields, step_results)
                t0 = time.time()

                # If build_request returned None, the dependency had no data
                if request_data is None:
                    duration = time.time() - t0
                    total_time += duration
                    step_results.append({
                        "step": step,
                        "result": {"response": "Skipped — no data from previous step", "status": "skipped"},
                        "duration": duration,
                        "success": False,
                    })
                    continue

                try:
                    result = call_process(
                        request_data["message"],
                        request_data.get("context", {}),
                    )
                    duration = time.time() - t0
                    total_time += duration
                    step_results.append({
                        "step": step,
                        "result": result,
                        "duration": duration,
                        "success": result.get("status") != "error",
                    })
                except Exception as e:
                    duration = time.time() - t0
                    total_time += duration
                    step_results.append({
                        "step": step,
                        "result": {"response": str(e)},
                        "duration": duration,
                        "success": False,
                    })

            # Final progress
            progress_bar.progress(1.0)
            with status_container:
                cols = st.columns(total)
                for j in range(total):
                    with cols[j]:
                        s = scenario["steps"][j]
                        ok = step_results[j]["success"]
                        icon = "✅" if ok else "❌"
                        st.markdown(f"{icon} **{s['icon']} {s['label']}**")

            # -- Summary metrics --
            st.markdown("---")
            st.markdown("### Results")

            mcols = st.columns(3)
            mcols[0].metric("Total Steps", total)
            mcols[1].metric("Total Time", f"{total_time:.1f}s")
            mcols[2].metric(
                "Success Rate",
                f"{sum(1 for r in step_results if r['success'])}/{total}",
            )

            # -- Detailed results per step --
            for i, sr in enumerate(step_results):
                step = sr["step"]
                result = sr["result"]
                duration = sr["duration"]
                success = sr["success"]

                icon = "✅" if success else "❌"
                with st.expander(
                    f"{icon} Step {i + 1}: {step['icon']} {step['label']} — {duration:.1f}s",
                    expanded=(i == 0),
                ):
                    response = result.get("response", "")
                    if success:
                        st.markdown(response or "_No content_")
                    else:
                        st.error(response or "Step failed")

                    details = {
                        k: v
                        for k, v in result.items()
                        if k not in ("response", "status")
                    }
                    if details:
                        st.json(details)

            # -- Anticipation summary --
            st.markdown("---")
            st.markdown("### 🧠 What the system anticipated")

            if name == "📧 New Email Received":
                st.info(
                    "From a **single email**, the system automatically:\n"
                    "1. **Classified** the email by importance and category\n"
                    "2. **Generated** reply suggestions in multiple tones\n"
                    "3. **Extracted** deadlines mentioned in the email\n"
                    "4. **Checked** your calendar for scheduling conflicts\n"
                    "5. **Added** the deadlines to your calendar as events\n\n"
                    "*No manual steps required — the AI anticipated every follow-up action.*"
                )
            elif name == "📄 Document Intelligence":
                st.info(
                    "From a **single document**, the system automatically:\n"
                    "1. **Identified** the key topics and themes\n"
                    "2. **Analyzed** the document structure and sections\n"
                    "3. **Detected** all deadlines and due dates\n"
                    "4. **Added** the deadlines to your calendar\n\n"
                    "*The AI understood the document needed multi-dimensional analysis "
                    "and proactively scheduled the deadlines.*"
                )
            elif name == "📅 Smart Calendar Assistant":
                st.info(
                    "From a **simple calendar request**, the system:\n"
                    "1. **Fetched** upcoming events\n"
                    "2. **Prioritized** meetings by importance\n\n"
                    "*The AI anticipated that seeing events alone isn't enough — "
                    "you need to know what matters most.*"
                )

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

st.markdown("---")
st.caption(
    f"Strowger AI — Anticipation Engine | "
    f"LangGraph + Bedrock Claude | {datetime.now().strftime('%Y-%m-%d %H:%M')}"
)
