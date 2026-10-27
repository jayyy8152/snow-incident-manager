"""
ServiceNow Incident Manager — Streamlit UI
Run: streamlit run app.py
"""

import streamlit as st
import requests
import json
import re
import os
from datetime import datetime
from dotenv import load_dotenv

# ── Load .env ────────────────────────────────────────────────────────
load_dotenv()
MGA_API_KEY = os.getenv("MGA_API_KEY", "")
MGA_ASSISTANT_ID = os.getenv("MGA_ASSISTANT_ID", "")
MGA_BASE_URL = os.getenv("MGA_BASE_URL", "https://chat.int.bayer.com/api/v2")

# ── Page Config ──────────────────────────────────────────────────────
st.set_page_config(
    page_title="ServiceNow Incident Manager",
    page_icon="🔧",
    layout="wide",
)

st.title("🔧 ServiceNow Incident Manager")

# ── Session State Defaults ───────────────────────────────────────────
if "connection_ok" not in st.session_state:
    st.session_state.connection_ok = False
if "incident_data" not in st.session_state:
    st.session_state.incident_data = None
if "journal_entries" not in st.session_state:
    st.session_state.journal_entries = []
if "log" not in st.session_state:
    st.session_state.log = []
if "ai_analysis" not in st.session_state:
    st.session_state.ai_analysis = ""
if "ai_conversation_id" not in st.session_state:
    st.session_state.ai_conversation_id = None


def log_event(action, status, detail=""):
    st.session_state.log.insert(0, {
        "time": datetime.now().strftime("%H:%M:%S"),
        "action": action,
        "status": status,
        "detail": detail,
    })


# ── Sidebar: Connection Settings ─────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Connection")

    instance = st.text_input("Instance name", value="bayersi", help="e.g. 'acme' for acme.service-now.com")
    base_url = f"https://{instance}.service-now.com"
    st.caption(f"→ {base_url}")

    cookie_string = st.text_area(
        "Cookie string",
        height=120,
        placeholder="Paste your full Cookie header from browser DevTools here...",
        help="DevTools → Network → any request → Headers → Cookie",
    )

    user_token = st.text_input(
        "X-UserToken (g_ck) — REQUIRED",
        type="password",
        placeholder="Run window.g_ck in browser console",
        help="REQUIRED for bayersi. In browser console: window.g_ck",
    )

    st.divider()

    # ── Connection Check ─────────────────────────────────────────────
    if st.button("🔌 Test Connection", use_container_width=True):
        if not cookie_string.strip():
            st.error("Paste your cookie string first.")
        elif not user_token.strip():
            st.error("X-UserToken (g_ck) is required. Run `window.g_ck` in browser console.")
        else:
            with st.spinner("Testing connection..."):
                try:
                    headers = {"Accept": "application/json", "Cookie": cookie_string, "X-UserToken": user_token.strip()}
                    # Fetch one incident — lightweight check
                    resp = requests.get(
                        f"{base_url}/api/now/table/incident?sysparm_limit=1&sysparm_fields=number",
                        headers=headers,
                        timeout=15,
                    )
                    if resp.status_code == 200:
                        st.session_state.connection_ok = True
                        st.success(f"Connected to {instance} ✓")
                        log_event("Connection Test", "✅ OK", f"{base_url}")
                    else:
                        st.session_state.connection_ok = False
                        st.error(f"HTTP {resp.status_code} — check cookies")
                        log_event("Connection Test", f"❌ {resp.status_code}", resp.text[:200])
                except requests.exceptions.RequestException as e:
                    st.session_state.connection_ok = False
                    st.error(f"Connection failed: {e}")
                    log_event("Connection Test", "❌ Error", str(e)[:200])

    if st.session_state.connection_ok:
        st.success("Status: Connected ✓")
    else:
        st.warning("Status: Not verified")

    # ── AI Agent Status ──────────────────────────────────────────────
    st.divider()
    st.header("🤖 AI Agent")
    if MGA_API_KEY:
        st.success(f"API Key: ✓ loaded")
        if MGA_ASSISTANT_ID:
            st.caption(f"Assistant: `{MGA_ASSISTANT_ID[:8]}...`")
        else:
            st.caption("No assistant_id — will use model directly")
    else:
        st.warning("MGA_API_KEY not set in .env")


# ── Helper: strip HTML from journal values ──────────────────────────
def strip_html(text):
    """Remove HTML tags from ServiceNow journal entries."""
    clean = re.sub(r'<[^>]+>', '', text)
    return clean.strip()


# ── Helper: fetch journal entries (work notes + comments) ───────────
def fetch_journal_entries(base_url, sys_id):
    """Query sys_journal_field for all work_notes and comments on an incident."""
    try:
        resp = requests.get(
            f"{base_url}/api/now/table/sys_journal_field",
            headers=build_headers(),
            params={
                "sysparm_query": f"element_id={sys_id}^name=incident^elementINwork_notes,comments^ORDERBYDESCsys_created_on",
                "sysparm_fields": "element,value,sys_created_on,sys_created_by",
                "sysparm_limit": "200",
            },
            timeout=20,
        )
        if resp.status_code == 200:
            entries = resp.json().get("result", [])
            log_event("Journal Fetch", "✅", f"{len(entries)} entries")
            return entries
        else:
            log_event("Journal Fetch", f"❌ {resp.status_code}", resp.text[:200])
            return []
    except requests.exceptions.RequestException as e:
        log_event("Journal Fetch", "❌ Error", str(e)[:200])
        return []


# ── Helper: build headers ────────────────────────────────────────────
def build_headers(content_type=False):
    h = {
        "Accept": "application/json",
        "Cookie": cookie_string,
    }
    if content_type:
        h["Content-Type"] = "application/json"
    if user_token.strip():
        h["X-UserToken"] = user_token.strip()
    return h


# ── Helper: stream chat agent response ───────────────────────────────
def stream_chat_agent(messages, conversation_id=None):
    """Call the myGenAssist Chat Agent API with streaming.
    Yields content deltas as strings. Returns conversation_id via session state.
    """
    if not MGA_API_KEY:
        yield "❌ MGA_API_KEY not set in .env file."
        return

    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {MGA_API_KEY}",
    }

    body = {
        "messages": messages,
        "assistant_id": MGA_ASSISTANT_ID or None,
        "stream": True,
        "hidden": True,
        "tool_keys": [],
    }
    if not MGA_ASSISTANT_ID:
        body["model"] = "gpt-5.2"
        body["temperature"] = 0
    if conversation_id:
        body["conversation_id"] = conversation_id

    try:
        resp = requests.post(
            f"{MGA_BASE_URL}/chat/agent",
            headers=headers,
            json=body,
            stream=True,
            timeout=120,
        )
        if resp.status_code != 200:
            yield f"❌ Chat Agent returned HTTP {resp.status_code}: {resp.text[:300]}"
            log_event("AI Analysis", f"❌ {resp.status_code}", resp.text[:200])
            return

        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            if line.startswith("data: "):
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    # Extract conversation_id from first chunk if available
                    if chunk.get("conversation_id"):
                        st.session_state.ai_conversation_id = chunk["conversation_id"]
                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except json.JSONDecodeError:
                    continue

        log_event("AI Analysis", "✅", "Streaming complete")
    except requests.exceptions.RequestException as e:
        yield f"\n\n❌ Request failed: {e}"
        log_event("AI Analysis", "❌ Error", str(e)[:200])


def build_incident_prompt(inc, journal_entries):
    """Build a structured prompt from incident data + journal entries."""
    parts = []
    parts.append(f"Incident Number: {inc.get('number', 'N/A')}")
    parts.append(f"State: {inc.get('state', 'N/A')}")
    parts.append(f"Priority: {inc.get('priority', 'N/A')}")
    parts.append(f"Category: {inc.get('category', 'N/A')}")
    parts.append(f"Assigned To: {inc.get('assigned_to', 'N/A')}")
    parts.append(f"Assignment Group: {inc.get('assignment_group', 'N/A')}")
    parts.append(f"Opened At: {inc.get('opened_at', 'N/A')}")
    parts.append(f"Short Description: {inc.get('short_description', 'N/A')}")
    parts.append(f"Description: {inc.get('description', 'N/A')}")

    if journal_entries:
        parts.append("\n--- Work Notes & Comments Timeline ---")
        for entry in journal_entries:
            etype = entry.get("element", "unknown")
            author = entry.get("sys_created_by", "unknown")
            ts = entry.get("sys_created_on", "")
            text = strip_html(entry.get("value", ""))
            label = "Work Note" if etype == "work_notes" else "Comment"
            parts.append(f"[{ts}] {label} by {author}: {text}")
    else:
        parts.append("\nNo work notes or comments available.")

    return "\n".join(parts)


# ── Tabs ─────────────────────────────────────────────────────────────
tab_incident, tab_worknotes, tab_update, tab_analysis, tab_log = st.tabs([
    "🔍 Lookup Incident",
    "📝 Add Work Notes",
    "🔄 Update Incident",
    "📊 Analysis",
    "📋 Activity Log",
])

# ══════════════════════════════════════════════════════════════════════
# TAB 1: Lookup Incident
# ══════════════════════════════════════════════════════════════════════
with tab_incident:
    st.subheader("Lookup Incident")

    col1, col2 = st.columns([2, 1])
    with col1:
        inc_number = st.text_input("Incident Number", placeholder="INC0012345")
    with col2:
        st.write("")
        st.write("")
        lookup_btn = st.button("🔍 Lookup", use_container_width=True)

    if lookup_btn and inc_number.strip():
        if not cookie_string.strip():
            st.error("Set your cookie in the sidebar first.")
        else:
            with st.spinner(f"Looking up {inc_number}..."):
                try:
                    resp = requests.get(
                        f"{base_url}/api/now/table/incident",
                        headers=build_headers(),
                        params={
                            "sysparm_query": f"number={inc_number.strip()}",
                            "sysparm_fields": "sys_id,number,short_description,description,state,priority,assigned_to,assignment_group,opened_at,sys_updated_on,category,subcategory,caller_id",
                            "sysparm_display_value": "true",
                            "sysparm_limit": "1",
                        },
                        timeout=15,
                    )
                    if resp.status_code == 200:
                        results = resp.json().get("result", [])
                        if results:
                            st.session_state.incident_data = results[0]
                            log_event("Lookup", "✅", f"{inc_number} found")
                            # Auto-fetch journal entries
                            sys_id = results[0].get("sys_id", "")
                            if sys_id:
                                st.session_state.journal_entries = fetch_journal_entries(base_url, sys_id)
                            else:
                                st.session_state.journal_entries = []
                        else:
                            st.session_state.incident_data = None
                            st.session_state.journal_entries = []
                            st.warning(f"No incident found with number {inc_number}")
                            log_event("Lookup", "⚠️ Not found", inc_number)
                    else:
                        st.error(f"HTTP {resp.status_code}")
                        log_event("Lookup", f"❌ {resp.status_code}", resp.text[:200])
                except requests.exceptions.RequestException as e:
                    st.error(f"Request failed: {e}")
                    log_event("Lookup", "❌ Error", str(e)[:200])

    # Display incident details
    if st.session_state.incident_data:
        inc = st.session_state.incident_data
        st.divider()

        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Number", inc.get("number", "—"))
        col_b.metric("State", inc.get("state", "—"))
        col_c.metric("Priority", inc.get("priority", "—"))

        st.markdown(f"**Short Description:** {inc.get('short_description', '—')}")
        st.markdown(f"**Description:** {inc.get('description', '—')}")

        # ── Recent Activity Preview (top 3 journal entries) ──────────
        journal = st.session_state.journal_entries
        if journal:
            st.divider()
            st.markdown("**📋 Recent Activity**")
            for entry in journal[:3]:
                etype = entry.get("element", "")
                badge = "🔧 Work Note" if etype == "work_notes" else "💬 Comment"
                author = entry.get("sys_created_by", "unknown")
                timestamp = entry.get("sys_created_on", "")
                raw_value = entry.get("value", "")
                preview = strip_html(raw_value)[:200]
                if len(strip_html(raw_value)) > 200:
                    preview += "…"
                st.markdown(
                    f"> **{badge}** — {author} · `{timestamp}`\n> {preview}"
                )

            # ── Full Journal Expander ────────────────────────────────
            with st.expander(f"📜 Full Work Notes & Comments ({len(journal)} entries)"):
                journal_filter = st.radio(
                    "Filter",
                    ["All", "Work Notes only", "Comments only"],
                    horizontal=True,
                    key="journal_filter",
                )

                for entry in journal:
                    etype = entry.get("element", "")
                    if journal_filter == "Work Notes only" and etype != "work_notes":
                        continue
                    if journal_filter == "Comments only" and etype != "comments":
                        continue

                    badge = "🔧 Work Note" if etype == "work_notes" else "💬 Comment"
                    author = entry.get("sys_created_by", "unknown")
                    timestamp = entry.get("sys_created_on", "")
                    full_text = strip_html(entry.get("value", ""))

                    st.markdown(f"**{badge}** — {author} · `{timestamp}`")
                    st.text(full_text)
                    st.markdown("---")
        else:
            st.info("No work notes or comments found for this incident.")

        # ── AI Analyze Button ────────────────────────────────────────
        st.divider()
        if st.button("🤖 Analyze Incident", use_container_width=True):
            if not MGA_API_KEY:
                st.error("Set MGA_API_KEY in your .env file to use AI analysis.")
            else:
                prompt_text = build_incident_prompt(inc, st.session_state.journal_entries)
                messages = [{"role": "user", "content": f"Analyze this ServiceNow incident and provide your assessment:\n\n{prompt_text}"}]

                with st.spinner("🤖 AI is analyzing the incident..."):
                    response_container = st.empty()
                    full_response = ""
                    for chunk in stream_chat_agent(messages, st.session_state.ai_conversation_id):
                        full_response += chunk
                        response_container.markdown(full_response + "▌")
                    response_container.markdown(full_response)
                    st.session_state.ai_analysis = full_response
                    log_event("AI Analysis", "✅", f"{inc.get('number', '')} analyzed")

        with st.expander("Full Details"):
            st.json(inc)

        st.caption(f"sys_id: `{inc.get('sys_id', '')}`")


# ══════════════════════════════════════════════════════════════════════
# TAB 2: Add Work Notes
# ══════════════════════════════════════════════════════════════════════
with tab_worknotes:
    st.subheader("Add Work Notes / Comments")

    wn_inc = st.text_input("Incident Number", placeholder="INC0012345", key="wn_inc")

    note_type = st.radio(
        "Note type",
        ["work_notes (internal)", "comments (customer-visible)"],
        horizontal=True,
    )
    field_name = "work_notes" if "work_notes" in note_type else "comments"

    work_note_text = st.text_area(
        "Note content",
        height=150,
        placeholder="Type your work note here...",
    )

    if st.button("📤 Submit Note", use_container_width=True):
        if not cookie_string.strip():
            st.error("Set your cookie in the sidebar first.")
        elif not wn_inc.strip():
            st.error("Enter an incident number.")
        elif not work_note_text.strip():
            st.error("Enter a note.")
        else:
            with st.spinner("Resolving incident & posting note..."):
                try:
                    # Step 1: Resolve sys_id
                    lookup_resp = requests.get(
                        f"{base_url}/api/now/table/incident",
                        headers=build_headers(),
                        params={
                            "sysparm_query": f"number={wn_inc.strip()}",
                            "sysparm_fields": "sys_id,number",
                            "sysparm_limit": "1",
                        },
                        timeout=15,
                    )
                    if lookup_resp.status_code != 200:
                        st.error(f"Lookup failed: HTTP {lookup_resp.status_code}")
                        log_event("Work Note", f"❌ Lookup {lookup_resp.status_code}", "")
                    else:
                        results = lookup_resp.json().get("result", [])
                        if not results:
                            st.error(f"Incident {wn_inc} not found.")
                            log_event("Work Note", "❌ Not found", wn_inc)
                        else:
                            sys_id = results[0]["sys_id"]

                            # Step 2: PATCH the note
                            patch_resp = requests.patch(
                                f"{base_url}/api/now/table/incident/{sys_id}",
                                headers=build_headers(content_type=True),
                                json={field_name: work_note_text.strip()},
                                timeout=15,
                            )
                            if patch_resp.status_code == 200:
                                st.success(f"✅ {field_name} added to {wn_inc}")
                                log_event("Work Note", "✅", f"{field_name} → {wn_inc}")
                            else:
                                st.error(f"PATCH failed: HTTP {patch_resp.status_code}")
                                st.code(patch_resp.text[:500])
                                log_event("Work Note", f"❌ {patch_resp.status_code}", patch_resp.text[:200])
                except requests.exceptions.RequestException as e:
                    st.error(f"Request failed: {e}")
                    log_event("Work Note", "❌ Error", str(e)[:200])


# ══════════════════════════════════════════════════════════════════════
# TAB 3: Update Incident Fields
# ══════════════════════════════════════════════════════════════════════
with tab_update:
    st.subheader("Update Incident Fields")

    upd_inc = st.text_input("Incident Number", placeholder="INC0012345", key="upd_inc")

    st.markdown("Set the fields you want to update (leave blank to skip):")

    col1, col2 = st.columns(2)
    with col1:
        new_state = st.selectbox("State", [
            "", "1 - New", "2 - In Progress", "3 - On Hold",
            "6 - Resolved", "7 - Closed",
        ])
        new_priority = st.selectbox("Priority", [
            "", "1 - Critical", "2 - High", "3 - Moderate", "4 - Low", "5 - Planning",
        ])
    with col2:
        new_assigned_to = st.text_input("Assigned To (user_name or sys_id)")
        new_assignment_group = st.text_input("Assignment Group (name or sys_id)")

    new_short_desc = st.text_input("Short Description (leave blank to skip)")
    close_notes = st.text_area("Close Notes (required if resolving)", height=80)

    if st.button("🔄 Update Incident", use_container_width=True):
        if not cookie_string.strip():
            st.error("Set your cookie in the sidebar first.")
        elif not upd_inc.strip():
            st.error("Enter an incident number.")
        else:
            # Build payload from non-empty fields
            payload = {}
            if new_state:
                payload["state"] = new_state.split(" - ")[0]
            if new_priority:
                payload["priority"] = new_priority.split(" - ")[0]
            if new_assigned_to.strip():
                payload["assigned_to"] = new_assigned_to.strip()
            if new_assignment_group.strip():
                payload["assignment_group"] = new_assignment_group.strip()
            if new_short_desc.strip():
                payload["short_description"] = new_short_desc.strip()
            if close_notes.strip():
                payload["close_notes"] = close_notes.strip()

            if not payload:
                st.warning("No fields to update — fill in at least one field.")
            else:
                with st.spinner("Updating..."):
                    try:
                        # Resolve sys_id
                        lookup_resp = requests.get(
                            f"{base_url}/api/now/table/incident",
                            headers=build_headers(),
                            params={
                                "sysparm_query": f"number={upd_inc.strip()}",
                                "sysparm_fields": "sys_id",
                                "sysparm_limit": "1",
                            },
                            timeout=15,
                        )
                        results = lookup_resp.json().get("result", []) if lookup_resp.status_code == 200 else []
                        if not results:
                            st.error(f"Incident {upd_inc} not found.")
                            log_event("Update", "❌ Not found", upd_inc)
                        else:
                            sys_id = results[0]["sys_id"]
                            patch_resp = requests.patch(
                                f"{base_url}/api/now/table/incident/{sys_id}",
                                headers=build_headers(content_type=True),
                                json=payload,
                                timeout=15,
                            )
                            if patch_resp.status_code == 200:
                                st.success(f"✅ {upd_inc} updated: {list(payload.keys())}")
                                log_event("Update", "✅", f"{upd_inc} — {list(payload.keys())}")
                            else:
                                st.error(f"PATCH failed: HTTP {patch_resp.status_code}")
                                st.code(patch_resp.text[:500])
                                log_event("Update", f"❌ {patch_resp.status_code}", patch_resp.text[:200])
                    except requests.exceptions.RequestException as e:
                        st.error(f"Request failed: {e}")
                        log_event("Update", "❌ Error", str(e)[:200])


# ══════════════════════════════════════════════════════════════════════
# TAB 4: Analysis
# ══════════════════════════════════════════════════════════════════════
with tab_analysis:
    st.subheader("Incident Analysis")
    st.divider()

    st.markdown("Fetch recent incidents and see breakdowns by state, priority, and assignment group.")

    col1, col2 = st.columns(2)
    with col1:
        analysis_query = st.text_input(
            "Filter query (sysparm_query)",
            value="active=true",
            help="e.g. active=true, priority=1, assignment_group=Network",
        )
    with col2:
        analysis_limit = st.slider("Max incidents to fetch", 10, 500, 100)

    if st.button("📊 Run Analysis", use_container_width=True):
        if not cookie_string.strip():
            st.error("Set your cookie in the sidebar first.")
        else:
            with st.spinner(f"Fetching up to {analysis_limit} incidents..."):
                try:
                    resp = requests.get(
                        f"{base_url}/api/now/table/incident",
                        headers=build_headers(),
                        params={
                            "sysparm_query": analysis_query,
                            "sysparm_fields": "number,short_description,state,priority,assignment_group,assigned_to,opened_at,category",
                            "sysparm_display_value": "true",
                            "sysparm_limit": str(analysis_limit),
                        },
                        timeout=30,
                    )
                    if resp.status_code == 200:
                        incidents = resp.json().get("result", [])
                        log_event("Analysis", "✅", f"{len(incidents)} incidents fetched")

                        if not incidents:
                            st.info("No incidents matched the query.")
                        else:
                            st.success(f"Fetched {len(incidents)} incidents")

                            import pandas as pd
                            df = pd.DataFrame(incidents)

                            # Summary metrics
                            m1, m2, m3 = st.columns(3)
                            m1.metric("Total Incidents", len(df))
                            if "priority" in df.columns:
                                critical = len(df[df["priority"].str.contains("Critical|1", na=False)])
                                m2.metric("Critical (P1)", critical)
                            if "state" in df.columns:
                                open_count = len(df[~df["state"].str.contains("Closed|Resolved|Canceled", na=False)])
                                m3.metric("Open", open_count)

                            st.divider()

                            # Charts
                            chart1, chart2 = st.columns(2)
                            with chart1:
                                if "state" in df.columns:
                                    st.markdown("**By State**")
                                    state_counts = df["state"].value_counts()
                                    st.bar_chart(state_counts)

                            with chart2:
                                if "priority" in df.columns:
                                    st.markdown("**By Priority**")
                                    prio_counts = df["priority"].value_counts()
                                    st.bar_chart(prio_counts)

                            if "assignment_group" in df.columns:
                                st.markdown("**By Assignment Group (top 15)**")
                                group_counts = df["assignment_group"].value_counts().head(15)
                                st.bar_chart(group_counts)

                            if "category" in df.columns:
                                st.markdown("**By Category**")
                                cat_counts = df["category"].value_counts()
                                st.bar_chart(cat_counts)

                            # Data table
                            with st.expander("📋 Raw Data Table"):
                                st.dataframe(df, use_container_width=True)

                            # ── AI Summary of bulk data ──────────────
                            st.divider()
                            if st.button("🤖 AI Summary of Incidents", use_container_width=True):
                                if not MGA_API_KEY:
                                    st.error("Set MGA_API_KEY in your .env file to use AI analysis.")
                                else:
                                    summary_parts = []
                                    summary_parts.append(f"Total incidents: {len(df)}")
                                    if "state" in df.columns:
                                        summary_parts.append(f"By State: {df['state'].value_counts().to_dict()}")
                                    if "priority" in df.columns:
                                        summary_parts.append(f"By Priority: {df['priority'].value_counts().to_dict()}")
                                    if "assignment_group" in df.columns:
                                        summary_parts.append(f"By Assignment Group (top 10): {df['assignment_group'].value_counts().head(10).to_dict()}")
                                    if "category" in df.columns:
                                        summary_parts.append(f"By Category: {df['category'].value_counts().to_dict()}")
                                    summary_text = "\n".join(summary_parts)

                                    messages = [{"role": "user", "content": f"Analyze these ServiceNow incident statistics and identify trends, anomalies, and actionable recommendations:\n\n{summary_text}"}]

                                    with st.spinner("🤖 AI is summarizing..."):
                                        ai_container = st.empty()
                                        full_resp = ""
                                        for chunk in stream_chat_agent(messages):
                                            full_resp += chunk
                                            ai_container.markdown(full_resp + "▌")
                                        ai_container.markdown(full_resp)
                                        log_event("AI Bulk Summary", "✅", f"{len(df)} incidents summarized")

                    else:
                        st.error(f"HTTP {resp.status_code}")
                        log_event("Analysis", f"❌ {resp.status_code}", resp.text[:200])
                except requests.exceptions.RequestException as e:
                    st.error(f"Request failed: {e}")
                    log_event("Analysis", "❌ Error", str(e)[:200])


# ══════════════════════════════════════════════════════════════════════
# TAB 5: Activity Log
# ══════════════════════════════════════════════════════════════════════
with tab_log:
    st.subheader("Activity Log")
    if st.session_state.log:
        for entry in st.session_state.log:
            st.markdown(
                f"`{entry['time']}` **{entry['action']}** {entry['status']} — {entry['detail']}"
            )
    else:
        st.info("No activity yet. Actions will be logged here.")

    if st.button("🗑️ Clear Log"):
        st.session_state.log = []
        st.rerun()
