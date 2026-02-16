"""Strowger AI — Anticipation Demo.

Simulates an incoming email and shows how the system automatically
classifies, suggests replies, extracts deadlines, and updates the calendar.
"""

import streamlit as st
import requests
import json
import time
from datetime import datetime, timedelta

API_BASE = "http://localhost:8000"

# ---------------------------------------------------------------------------
# Sample emails (simulate inbox)
# ---------------------------------------------------------------------------

SAMPLE_EMAILS = {
    "Urgent — Sprint Review rescheduled": {
        "sender": "sarah.manager@company.com",
        "sender_name": "Sarah Kobbi",
        "subject": "Urgent: Sprint Review moved to Friday + deliverables due",
        "body": (
            "Hi team,\n\n"
            "The sprint review has been moved to Friday at 3pm due to a client conflict. "
            "Please make sure all deliverables are submitted by Thursday evening.\n\n"
            "Also, the quarterly report deadline is February 28th. "
            "Let me know if you need any help.\n\n"
            "Best,\nSarah"
        ),
        "time": "10:32 AM",
    },
    "Interview confirmation": {
        "sender": "hr@techcorp.com",
        "sender_name": "HR TechCorp",
        "subject": "Interview for Data Science position — next steps",
        "body": (
            "Dear candidate,\n\n"
            "We are happy to move forward with your application for the Data Science position. "
            "Please let us know your availability for a technical interview next week.\n\n"
            "The interview will last approximately 1 hour and will cover machine learning "
            "fundamentals and a coding exercise.\n\n"
            "Please confirm before Wednesday.\n\n"
            "Best regards,\nHR Team"
        ),
        "time": "9:15 AM",
    },
    "Project deadline reminder": {
        "sender": "nour.directrice@client-corp.com",
        "sender_name": "Nour Directrice",
        "subject": "Rappel: livrables projet IA et comite de pilotage",
        "body": (
            "Bonjour equipe,\n\n"
            "Je vous rappelle les echeances importantes:\n"
            "- Prototype de detection: livraison avant le 15 mars 2026\n"
            "- Validation du dataset: avant le 1er mars\n"
            "- Presentation au comite: le 20 mars a 10h\n"
            "- Revue de code: vendredi prochain\n\n"
            "Merci de me confirmer que tout est en bonne voie.\n\n"
            "Cordialement,\nNour"
        ),
        "time": "8:45 AM",
    },
}

# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def check_api_health() -> bool:
    try:
        return requests.get(f"{API_BASE}/health", timeout=3).status_code == 200
    except Exception:
        return False


def call_process(message: str, context: dict) -> dict:
    r = requests.post(
        f"{API_BASE}/process",
        json={"message": message, "context": context},
        timeout=60,
    )
    return r.json()


def safe_parse_json(text: str) -> dict | None:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Result renderers — clean UI, no raw JSON
# ---------------------------------------------------------------------------

IMPORTANCE_COLORS = {
    "high": ("red", "HAUTE"),
    "medium": ("orange", "MOYENNE"),
    "low": ("green", "BASSE"),
}

URGENCY_COLORS = {
    "critical": "red",
    "high": "orange",
    "medium": "blue",
    "low": "green",
}


def render_classification(response_text: str):
    """Render email classification as a structured card."""
    data = safe_parse_json(response_text)
    if not data:
        st.markdown(response_text)
        return

    importance = data.get("importance", "medium")
    color, label = IMPORTANCE_COLORS.get(importance, ("gray", importance.upper()))
    score = data.get("score", 0)
    category = data.get("category", "other")
    reasoning = data.get("reasoning", "")

    col1, col2, col3 = st.columns(3)
    col1.metric("Importance", label)
    col2.metric("Category", category.replace("_", " ").title())
    col3.metric("Confidence", f"{score:.0%}" if isinstance(score, float) else str(score))

    if reasoning:
        st.caption(f"Reasoning: {reasoning}")


def render_replies(response_text: str):
    """Render reply suggestions as tabs by tone."""
    data = safe_parse_json(response_text)
    if not data:
        st.markdown(response_text)
        return

    replies = data.get("replies", [])
    if not replies:
        st.markdown(response_text)
        return

    tone_labels = [r.get("tone", f"Option {i+1}").title() for i, r in enumerate(replies)]
    reply_tabs = st.tabs(tone_labels)

    for tab, reply in zip(reply_tabs, replies):
        with tab:
            subject = reply.get("subject", "")
            body = reply.get("body", "")
            reasoning = reply.get("reasoning", "")

            if subject:
                st.markdown(f"**Subject:** {subject}")
            st.markdown(body)
            if reasoning:
                st.caption(f"Why this tone: {reasoning}")


def render_deadlines(response_text: str):
    """Render deadlines as a clean table."""
    data = safe_parse_json(response_text)
    if not data:
        st.markdown(response_text)
        return

    deadlines = data.get("deadlines", [])
    if not deadlines:
        st.info("No deadlines detected in this email.")
        return

    for dl in deadlines:
        urgency = dl.get("urgency", "medium")
        color = URGENCY_COLORS.get(urgency, "gray")
        date = dl.get("date", "N/A")
        desc = dl.get("description", "")
        confidence = dl.get("confidence", 0)

        st.markdown(
            f":{color}[**{urgency.upper()}**] &nbsp; "
            f"**{desc}** &mdash; {date} &nbsp; "
            f"*(confidence: {confidence:.0%})*"
        )


def render_calendar(response_text: str):
    """Render calendar response as readable text."""
    st.markdown(response_text or "_No events found_")


def render_calendar_created(response_text: str):
    """Render calendar creation confirmation."""
    st.markdown(response_text or "_Events added_")


# Map action → renderer
RENDERERS = {
    "email_classify": render_classification,
    "email_reply": render_replies,
    "doc_deadlines": render_deadlines,
    "calendar_check": render_calendar,
    "calendar_create_from_deadlines": render_calendar_created,
}


# ---------------------------------------------------------------------------
# Deadline → Calendar helper
# ---------------------------------------------------------------------------

def _parse_deadlines_from_result(step_results: list) -> list:
    for sr in step_results:
        if sr["step"]["action"] == "doc_deadlines" and sr["success"]:
            data = safe_parse_json(sr["result"].get("response", ""))
            if data:
                return data.get("deadlines", [])
    return []


def _build_calendar_from_deadlines(step_results: list) -> dict | None:
    deadlines = _parse_deadlines_from_result(step_results)
    if not deadlines:
        return None
    parts = [f"- {dl.get('description', '')} ({dl.get('date', '')})" for dl in deadlines]
    return {
        "message": f"ajoute ces deadlines a mon agenda:\n" + "\n".join(parts),
        "context": {},
    }


# ---------------------------------------------------------------------------
# Pipeline steps definition
# ---------------------------------------------------------------------------

PIPELINE_STEPS = [
    {
        "label": "Classifying email",
        "icon": "📧",
        "action": "email_classify",
        "build_request": lambda f, prev: {
            "message": "classifie cet email",
            "context": {
                "task": "email_classify",
                "subject": f["subject"],
                "body": f["body"],
                "sender": f["sender"],
            },
        },
    },
    {
        "label": "Generating reply suggestions",
        "icon": "💬",
        "action": "email_reply",
        "build_request": lambda f, prev: {
            "message": "reply to this email",
            "context": {
                "task": "email_reply",
                "subject": f["subject"],
                "body": f["body"],
                "sender": f["sender"],
            },
        },
    },
    {
        "label": "Extracting deadlines",
        "icon": "⏰",
        "action": "doc_deadlines",
        "build_request": lambda f, prev: {
            "message": "extract deadlines",
            "context": {
                "task": "doc_deadlines",
                "text": f"Subject: {f['subject']}\n\n{f['body']}",
            },
        },
    },
    {
        "label": "Checking calendar conflicts",
        "icon": "📅",
        "action": "calendar_check",
        "build_request": lambda f, prev: {
            "message": "montre mon agenda de cette semaine",
            "context": {},
        },
    },
    {
        "label": "Adding deadlines to calendar",
        "icon": "📅",
        "action": "calendar_create_from_deadlines",
        "build_request": lambda f, prev: _build_calendar_from_deadlines(prev),
    },
]

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Strowger AI",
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
        st.error("API Offline", icon="🔴")
        st.code("uvicorn app.main:app --port 8000", language="bash")
        st.stop()

    st.divider()
    st.subheader("Anticipation Pipeline")
    st.markdown(
        "When an email arrives, the system **automatically**:\n\n"
        "1. 📧 Classifies importance\n"
        "2. 💬 Drafts replies (3 tones)\n"
        "3. ⏰ Extracts deadlines\n"
        "4. 📅 Checks calendar conflicts\n"
        "5. 📅 Adds deadlines to calendar\n\n"
        "**Zero manual steps.**"
    )
    st.divider()
    st.subheader("Smart Meeting Prep")
    st.markdown(
        "MCP-driven preparation pipeline:\n\n"
        "**2h before** → anticipation briefs\n"
        "**30min before** → executive summaries"
    )
    st.divider()
    st.markdown(
        "```\n"
        "Email → LangGraph Decision\n"
        "  ├─ classify  (importance)\n"
        "  ├─ reply     (3 tones)\n"
        "  ├─ deadlines (dates)\n"
        "  ├─ calendar  (conflicts)\n"
        "  └─ create    (add events)\n"
        "\n"
        "MCP Calendar → Smart Prep\n"
        "  ├─ 2h:  fetch + prioritize\n"
        "  ├─ 2h:  anticipation briefs\n"
        "  ├─ 30m: fetch imminent\n"
        "  └─ 30m: executive summary\n"
        "```"
    )

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------

st.title("Strowger AI — Anticipation Demo")

tab_email, tab_autonomous, tab_mcp_prep = st.tabs([
    "📧 Email Pipeline",
    "🤖 Autonomous Assistant",
    "🎯 Smart Meeting Prep",
])

# =========================================================================
# TAB 1 — Email Pipeline
# =========================================================================

with tab_email:
    st.markdown("Select an incoming email. The system processes it **end-to-end** automatically.")

    st.markdown("### Inbox")

    email_names = list(SAMPLE_EMAILS.keys())

    cols = st.columns(len(email_names))
    for col, name in zip(cols, email_names):
        e = SAMPLE_EMAILS[name]
        with col:
            st.markdown(
                f"**{e['sender_name']}** &nbsp; `{e['time']}`\n\n"
                f"**{e['subject']}**\n\n"
                f"{e['body'][:80]}..."
            )

    selected_email_name = st.selectbox(
        "Select email to process",
        email_names,
        label_visibility="collapsed",
    )

    email = SAMPLE_EMAILS[selected_email_name]

    with st.expander(f"Full email from {email['sender_name']}", expanded=True):
        st.markdown(f"**From:** {email['sender_name']} &lt;{email['sender']}&gt;")
        st.markdown(f"**Subject:** {email['subject']}")
        st.markdown(f"**Time:** {email['time']}")
        st.divider()
        st.markdown(email["body"])

    if st.button(
        "Process Email  —  Run Anticipation Pipeline",
        type="primary",
        use_container_width=True,
    ):
        fields = {
            "subject": email["subject"],
            "body": email["body"],
            "sender": email["sender"],
        }
        total = len(PIPELINE_STEPS)
        step_results = []
        total_time = 0.0

        st.markdown("---")
        st.markdown("### Pipeline")
        progress_bar = st.progress(0)
        status_placeholder = st.empty()

        for i, step in enumerate(PIPELINE_STEPS):
            progress_bar.progress(i / total)
            labels = []
            for j, s in enumerate(PIPELINE_STEPS):
                if j < i:
                    labels.append(f"✅ {s['icon']} {s['label']}")
                elif j == i:
                    labels.append(f"🔄 **{s['icon']} {s['label']}...**")
                else:
                    labels.append(f"⬜ {s['icon']} {s['label']}")
            status_placeholder.markdown(" &nbsp;→&nbsp; ".join(labels))

            request_data = step["build_request"](fields, step_results)
            t0 = time.time()

            if request_data is None:
                duration = time.time() - t0
                total_time += duration
                step_results.append({
                    "step": step,
                    "result": {"response": "Skipped — no deadlines found", "status": "skipped"},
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
                    "result": {"response": str(e), "status": "error"},
                    "duration": duration,
                    "success": False,
                })

        progress_bar.progress(1.0)
        final_labels = []
        for j, s in enumerate(PIPELINE_STEPS):
            ok = step_results[j]["success"] if j < len(step_results) else False
            icon = "✅" if ok else "❌"
            final_labels.append(f"{icon} {s['icon']} {s['label']}")
        status_placeholder.markdown(" &nbsp;→&nbsp; ".join(final_labels))

        st.markdown("---")
        mcols = st.columns(4)
        mcols[0].metric("Steps", total)
        mcols[1].metric("Total Time", f"{total_time:.1f}s")
        mcols[2].metric("Avg / Step", f"{total_time / total:.1f}s")
        mcols[3].metric(
            "Success",
            f"{sum(1 for r in step_results if r['success'])}/{total}",
        )

        st.markdown("---")
        st.markdown("### Results")

        for i, sr in enumerate(step_results):
            step = sr["step"]
            result = sr["result"]
            duration = sr["duration"]
            success = sr["success"]
            action = step["action"]

            status_icon = "✅" if success else "❌"
            with st.expander(
                f"{status_icon} Step {i + 1}: {step['icon']} {step['label']}  ({duration:.1f}s)",
                expanded=True,
            ):
                if not success:
                    st.error(result.get("response", "Step failed"))
                    continue

                response_text = result.get("response", "")
                renderer = RENDERERS.get(action)
                if renderer:
                    renderer(response_text)
                else:
                    st.markdown(response_text or "_No content_")

        st.markdown("---")
        st.info(
            "**🧠 What the system anticipated**\n\n"
            f"From a single email by **{email['sender_name']}**, the system:\n"
            "1. **Classified** the email by importance and category\n"
            "2. **Generated** reply suggestions in multiple tones\n"
            "3. **Extracted** all deadlines and due dates\n"
            "4. **Checked** your calendar for scheduling conflicts\n"
            "5. **Added** the deadlines to your calendar\n\n"
            "*No manual steps required — the AI anticipated every follow-up action.*"
        )


# =========================================================================
# TAB 2 — Autonomous Assistant
# =========================================================================

AUTONOMOUS_STEPS = [
    {
        "label": "Scanning calendar (next 24h)",
        "icon": "📅",
        "build_request": lambda: {
            "message": "montre mon agenda des prochaines 24 heures",
            "context": {},
        },
    },
    {
        "label": "Prioritizing upcoming events",
        "icon": "⭐",
        "build_request": lambda: {
            "message": "prioritize my meetings for tomorrow",
            "context": {},
        },
    },
    {
        "label": "Generating preparation briefs",
        "icon": "📝",
        "build_request": lambda: {
            "message": (
                "For each of my upcoming meetings, generate a short preparation brief: "
                "what the meeting is about, what I should prepare, and key talking points."
            ),
            "context": {},
        },
    },
    {
        "label": "Checking for deadline conflicts",
        "icon": "⚠️",
        "build_request": lambda: {
            "message": (
                "Check if any of my upcoming deadlines conflict with my meetings. "
                "Suggest time blocks for focused work."
            ),
            "context": {},
        },
    },
]


def render_autonomous_event(text: str, step_label: str):
    """Format autonomous step output as readable cards."""
    st.markdown(text or "_No data_")


with tab_autonomous:
    st.markdown(
        "The assistant **proactively** scans your calendar, identifies what needs attention, "
        "and takes action — **no questions asked**."
    )

    st.markdown("### How it works")
    auto_cols = st.columns(4)
    auto_steps_info = [
        ("📅", "Scan", "Fetches your next 24h of events"),
        ("⭐", "Prioritize", "Ranks meetings by importance"),
        ("📝", "Prepare", "Generates briefs for each meeting"),
        ("⚠️", "Protect", "Detects conflicts, blocks focus time"),
    ]
    for col, (icon, title, desc) in zip(auto_cols, auto_steps_info):
        with col:
            st.markdown(f"### {icon}\n**{title}**\n\n{desc}")

    st.markdown("---")

    if st.button(
        "Start Autonomous Assistant",
        type="primary",
        use_container_width=True,
        key="auto_start",
    ):
        total = len(AUTONOMOUS_STEPS)
        auto_results = []
        total_time = 0.0

        progress = st.progress(0)
        status = st.empty()

        for i, step in enumerate(AUTONOMOUS_STEPS):
            progress.progress(i / total)
            labels = []
            for j, s in enumerate(AUTONOMOUS_STEPS):
                if j < i:
                    labels.append(f"✅ {s['icon']}")
                elif j == i:
                    labels.append(f"🔄 **{s['icon']} {s['label']}...**")
                else:
                    labels.append(f"⬜ {s['icon']}")
            status.markdown(" &nbsp;→&nbsp; ".join(labels))

            request_data = step["build_request"]()
            t0 = time.time()
            try:
                result = call_process(
                    request_data["message"],
                    request_data.get("context", {}),
                )
                duration = time.time() - t0
                total_time += duration
                auto_results.append({
                    "step": step,
                    "result": result,
                    "duration": duration,
                    "success": result.get("status") != "error",
                })
            except Exception as e:
                duration = time.time() - t0
                total_time += duration
                auto_results.append({
                    "step": step,
                    "result": {"response": str(e), "status": "error"},
                    "duration": duration,
                    "success": False,
                })

        progress.progress(1.0)
        final = []
        for j, s in enumerate(AUTONOMOUS_STEPS):
            ok = auto_results[j]["success"] if j < len(auto_results) else False
            final.append(f"{'✅' if ok else '❌'} {s['icon']} {s['label']}")
        status.markdown(" &nbsp;→&nbsp; ".join(final))

        # -- Metrics --
        st.markdown("---")
        mcols = st.columns(3)
        mcols[0].metric("Actions Taken", total)
        mcols[1].metric("Total Time", f"{total_time:.1f}s")
        mcols[2].metric(
            "Success",
            f"{sum(1 for r in auto_results if r['success'])}/{total}",
        )

        # -- Results --
        st.markdown("---")
        st.markdown("### Assistant Actions")

        for i, ar in enumerate(auto_results):
            step = ar["step"]
            result = ar["result"]
            duration = ar["duration"]
            success = ar["success"]

            icon = "✅" if success else "❌"
            with st.expander(
                f"{icon} {step['icon']} {step['label']}  ({duration:.1f}s)",
                expanded=True,
            ):
                if success:
                    st.markdown(result.get("response", "_No content_"))
                else:
                    st.error(result.get("response", "Action failed"))

        # -- Summary --
        st.markdown("---")
        now = datetime.now().strftime("%H:%M")
        st.success(
            f"**🤖 Autonomous scan complete** ({now})\n\n"
            "The assistant:\n"
            "1. **Scanned** your calendar for the next 24 hours\n"
            "2. **Prioritized** your meetings by importance\n"
            "3. **Prepared** briefing notes for each meeting\n"
            "4. **Detected** conflicts and suggested focus time\n\n"
            "*All actions were taken autonomously — zero human intervention.*"
        )


# =========================================================================
# TAB 3 — Smart Meeting Prep (MCP-driven)
# =========================================================================

def _call_calendar_reminder(hours_ahead: float) -> dict:
    """Call the calendar reminder REST endpoint."""
    try:
        r = requests.post(
            f"{API_BASE}/calendar/events/reminder",
            json={"hours_ahead": hours_ahead, "max_results": 10},
            timeout=30,
        )
        return r.json()
    except Exception as e:
        return {"status": "error", "result": str(e)}


def _call_calendar_prioritize(hours: int = 3) -> dict:
    """Call the calendar prioritize REST endpoint."""
    now = datetime.now()
    t_max = (now + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
    try:
        r = requests.post(
            f"{API_BASE}/calendar/events/prioritize",
            json={"time_max": t_max, "max_results": 10},
            timeout=30,
        )
        return r.json()
    except Exception as e:
        return {"status": "error", "result": str(e)}


MCP_PREP_STEPS = [
    # ---------- 2-hour anticipation window ----------
    {
        "label": "Fetching events in the next 2 hours",
        "icon": "📅",
        "window": "2h",
        "build_request": lambda _ctx: {
            "_direct_call": "reminder",
            "hours_ahead": 2.0,
        },
    },
    {
        "label": "Prioritizing upcoming meetings",
        "icon": "⭐",
        "window": "2h",
        "build_request": lambda _ctx: {
            "_direct_call": "prioritize",
            "hours": 2,
        },
    },
    {
        "label": "Generating anticipation briefs (2h window)",
        "icon": "📝",
        "window": "2h",
        "build_request": lambda ctx: {
            "message": (
                "Here are my meetings in the next 2 hours:\n"
                f"{ctx.get('events_2h', 'No events')}\n\n"
                "For EACH meeting generate:\n"
                "1. What the meeting is likely about\n"
                "2. What I should prepare (documents, data, questions)\n"
                "3. Key talking points\n"
                "4. Suggested actions to take BEFORE the meeting"
            ),
            "context": {},
        },
    },
    # ---------- 30-minute imminent window ----------
    {
        "label": "Fetching events in the next 30 minutes",
        "icon": "🔔",
        "window": "30min",
        "build_request": lambda _ctx: {
            "_direct_call": "reminder",
            "hours_ahead": 0.5,
        },
    },
    {
        "label": "Generating executive summary (30min window)",
        "icon": "⚡",
        "window": "30min",
        "build_request": lambda ctx: {
            "message": (
                "These meetings start in less than 30 minutes:\n"
                f"{ctx.get('events_30min', 'No events')}\n\n"
                "For EACH meeting, give me a SHORT executive summary:\n"
                "- One-line purpose\n"
                "- Key attendees to watch for\n"
                "- The ONE thing I must not forget\n"
                "- Suggested opening line\n"
                "Keep it concise — I'm about to walk in."
            ),
            "context": {},
        },
    },
]


with tab_mcp_prep:
    st.markdown(
        "The system uses **MCP tools** to scan your calendar and automatically "
        "prepares you at two key moments:"
    )

    pcol1, pcol2 = st.columns(2)
    with pcol1:
        st.markdown(
            "### 📝 2 hours before\n"
            "- Fetches upcoming events via MCP\n"
            "- Prioritizes by importance\n"
            "- Generates **anticipation briefs**\n"
            "  (prep docs, talking points, actions)"
        )
    with pcol2:
        st.markdown(
            "### ⚡ 30 minutes before\n"
            "- Fetches imminent events via MCP\n"
            "- Generates **executive summaries**\n"
            "  (purpose, key people, opening line)\n"
            "- Last-minute quick-read format"
        )

    st.markdown("---")

    if st.button(
        "Run Smart Meeting Prep",
        type="primary",
        use_container_width=True,
        key="mcp_prep_start",
    ):
        total = len(MCP_PREP_STEPS)
        prep_results = []
        total_time = 0.0
        ctx = {}  # shared context between steps

        progress = st.progress(0)
        status = st.empty()

        for i, step in enumerate(MCP_PREP_STEPS):
            progress.progress(i / total)

            # Status line
            labels = []
            for j, s in enumerate(MCP_PREP_STEPS):
                if j < i:
                    labels.append(f"✅ {s['icon']}")
                elif j == i:
                    labels.append(f"🔄 **{s['icon']} {s['label']}...**")
                else:
                    labels.append(f"⬜ {s['icon']}")
            status.markdown(" &nbsp;→&nbsp; ".join(labels))

            request_data = step["build_request"](ctx)
            t0 = time.time()

            try:
                if request_data.get("_direct_call") == "reminder":
                    result_raw = _call_calendar_reminder(request_data["hours_ahead"])
                    result = {
                        "response": result_raw.get("result", ""),
                        "status": result_raw.get("status", "success"),
                    }
                    # Store in context for downstream LLM steps
                    if request_data["hours_ahead"] >= 1.0:
                        ctx["events_2h"] = result_raw.get("result", "")
                    else:
                        ctx["events_30min"] = result_raw.get("result", "")

                elif request_data.get("_direct_call") == "prioritize":
                    result_raw = _call_calendar_prioritize(request_data["hours"])
                    result = {
                        "response": result_raw.get("result", ""),
                        "status": result_raw.get("status", "success"),
                    }
                else:
                    result = call_process(
                        request_data["message"],
                        request_data.get("context", {}),
                    )

                duration = time.time() - t0
                total_time += duration
                prep_results.append({
                    "step": step,
                    "result": result,
                    "duration": duration,
                    "success": result.get("status") != "error",
                })
            except Exception as e:
                duration = time.time() - t0
                total_time += duration
                prep_results.append({
                    "step": step,
                    "result": {"response": str(e), "status": "error"},
                    "duration": duration,
                    "success": False,
                })

        progress.progress(1.0)
        final = []
        for j, s in enumerate(MCP_PREP_STEPS):
            ok = prep_results[j]["success"] if j < len(prep_results) else False
            final.append(f"{'✅' if ok else '❌'} {s['icon']} {s['label']}")
        status.markdown(" &nbsp;→&nbsp; ".join(final))

        # -- Metrics --
        st.markdown("---")
        mcols = st.columns(4)
        mcols[0].metric("MCP Calls", total)
        mcols[1].metric("Total Time", f"{total_time:.1f}s")
        mcols[2].metric("Avg / Step", f"{total_time / total:.1f}s")
        mcols[3].metric(
            "Success",
            f"{sum(1 for r in prep_results if r['success'])}/{total}",
        )

        # -- Results split by window --
        st.markdown("---")
        st.markdown("### 📝 Anticipation — 2 hours before")
        for pr in prep_results:
            if pr["step"]["window"] != "2h":
                continue
            step = pr["step"]
            icon = "✅" if pr["success"] else "❌"
            with st.expander(
                f"{icon} {step['icon']} {step['label']}  ({pr['duration']:.1f}s)",
                expanded=True,
            ):
                if pr["success"]:
                    st.markdown(pr["result"].get("response", "_No content_"))
                else:
                    st.error(pr["result"].get("response", "Step failed"))

        st.markdown("---")
        st.markdown("### ⚡ Summary — 30 minutes before")
        for pr in prep_results:
            if pr["step"]["window"] != "30min":
                continue
            step = pr["step"]
            icon = "✅" if pr["success"] else "❌"
            with st.expander(
                f"{icon} {step['icon']} {step['label']}  ({pr['duration']:.1f}s)",
                expanded=True,
            ):
                if pr["success"]:
                    st.markdown(pr["result"].get("response", "_No content_"))
                else:
                    st.error(pr["result"].get("response", "Step failed"))

        # -- Summary --
        st.markdown("---")
        now_str = datetime.now().strftime("%H:%M")
        st.success(
            f"**🎯 Smart Prep complete** ({now_str})\n\n"
            "The system used **MCP tools** to:\n"
            "1. **Fetch** calendar events via Google Calendar MCP\n"
            "2. **Prioritize** meetings by importance score\n"
            "3. **Anticipate** (2h before) — generated prep briefs with talking points\n"
            "4. **Summarize** (30min before) — executive summaries for imminent meetings\n\n"
            "*All powered by the MCP pipeline — calendar data flows directly into the AI.*"
        )


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

st.markdown("---")
st.caption(
    f"Strowger AI | LangGraph + Bedrock Claude | {datetime.now().strftime('%Y-%m-%d %H:%M')}"
)
