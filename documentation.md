# ServiceNow User API — Documentation & Learnings

## Overview

This project interacts with the **ServiceNow Table API** to manage incidents — specifically adding **work notes** via scripted HTTP requests.

---

## API Reference

### Base URL

```
https://<instance>.service-now.com/api/now/table/incident
```

### Endpoints Used

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/now/table/incident?sysparm_query=number=INC...` | Look up an incident by number |
| `PATCH` | `/api/now/table/incident/<sys_id>` | Update an incident (e.g. add work notes) |

### Key Fields

| Field | Type | Description |
|-------|------|-------------|
| `sys_id` | string | Unique internal ID for every record |
| `number` | string | Human-readable incident number (e.g. `INC0012345`) |
| `work_notes` | journal | Appends a new work note entry (does not overwrite) |
| `comments` | journal | Appends a customer-visible comment |
| `state` | integer | Incident state (1=New, 2=In Progress, 6=Resolved, 7=Closed) |
| `short_description` | string | Title of the incident |

---

## Authentication

### What we tried

| Method | Works? | Notes |
|--------|--------|-------|
| Basic Auth (user/pass) | **No** | Blocked by SSO/SAML on our instance |
| Cookie only | **No** | Returns 401 even though `X-Is-Logged-In: true` — API requires CSRF token |
| **Cookie + X-UserToken (g_ck)** | **YES ✅** | The working method! Both are required |
| OAuth 2.0 | Not tested | Preferred for production integrations |

### How to grab cookies

1. Log into ServiceNow in the browser
2. Open DevTools (`F12`) → **Network** tab
3. Click any request to your instance
4. In **Headers**, copy the full `Cookie:` value
5. Paste it into the script's `COOKIE_STRING` variable

### Important cookies

- `JSESSIONID` — session identifier
- `glide_user_route` — sticky routing
- `glide_session_store` — session state

### X-UserToken (g_ck) — REQUIRED

- **This is mandatory** for REST API calls on bayersi — cookies alone return 401
- The server responds `X-Is-Logged-In: true` with cookies, but still rejects without the token
- To get it: run `window.g_ck` in the browser console
- Or: look for `X-UserToken` in any XHR request header in DevTools
- Must be sent as the `X-UserToken` HTTP header

---

## Failures & Lessons Learned

> Add entries here as we encounter issues. Date each entry.

### 2026-04-02 — Initial Setup

- **Learning**: Basic auth doesn't work when SSO is enforced. Cookie-based auth is the workaround.
- **Learning**: The `work_notes` field is a **journal** type — PATCH appends, it never overwrites previous entries.
- **Learning**: `sys_id` (not `number`) is required in the URL path for PATCH requests. Use a GET query to resolve number → sys_id first.

### 2026-04-03 — X-UserToken (g_ck) is REQUIRED

- **Failure**: All requests returned 401 even with valid, non-expired cookies. Response had `X-Is-Logged-In: true` but still rejected.
- **Root cause**: The bayersi instance requires the `X-UserToken` header (CSRF token / g_ck) for all REST API calls — not just for writes.
- **Fix**: Send `X-UserToken: <g_ck value>` with every request alongside the cookie.
- **How to get g_ck**: In browser console → `window.g_ck`
- **Test results**: Cookie only → 401, Cookie + X-UserToken → 200 ✅

### 2026-04-02 — Cookie Expiry (401)

- **Failure**: Got `401 User is not authenticated` with cookies grabbed on April 1.
- **Root cause**: The `UX-Token` contains a JWT with an `expiry` field (epoch ms). Our token expired at `1775216368628` (April 1, 2026).
- **Fix**: Re-login to ServiceNow and grab fresh cookies. Sessions seem to expire after ~24 hours.
- **Tip**: Check the `UX-Token` expiry before troubleshooting other issues — decode the URL-encoded JSON and look at `expiry`.

---

## Common Errors

| Error | Cause | Fix |
|-------|-------|-----|
| `401 Unauthorized` | Cookies expired or missing | Re-grab cookies from browser |
| `403 Forbidden` | CSRF token missing/invalid | Add `X-UserToken` header with `g_ck` value |
| `404 Not Found` | Wrong `sys_id` or wrong table name | Verify sys_id via GET lookup first |
| `405 Method Not Allowed` | Using POST instead of PATCH on existing record | Use `PATCH` to update, `POST` to create |

---

## Useful sysparm Parameters (for GET)

| Parameter | Example | Purpose |
|-----------|---------|---------|
| `sysparm_query` | `number=INC0012345` | Filter records |
| `sysparm_fields` | `sys_id,number,state` | Limit returned fields |
| `sysparm_limit` | `1` | Max records to return |
| `sysparm_display_value` | `true` | Return display values instead of internal values |

---

## Project Files

| File | Purpose |
|------|---------|
| `snow_work_notes.py` | CLI script — lookup incident, add work notes |
| `app.py` | Streamlit UI — full incident manager with tabs |
| `documentation.md` | This file — learnings, failures, reference |

### Running the UI

```bash
pip install streamlit requests pandas
streamlit run app.py
```

### UI Tabs

| Tab | What it does |
|-----|-------------|
| **Lookup Incident** | Search by INC number, view full details |
| **Add Work Notes** | Post work_notes or comments to an incident |
| **Update Incident** | Change state, priority, assignment, short description |
| **Analysis** | Fetch incidents in bulk, see charts by state/priority/group/category |
| **Activity Log** | See a timestamped log of all actions in the session |

---

## Chat Agent API (myGenAssist)

### Overview

We use the **myGenAssist Chat Agent API** to power AI-driven incident analysis. The agent receives incident details + work notes/comments as context and returns structured assessments, troubleshooting steps, and recommendations.

### Endpoint

```
POST https://chat.int.bayer.com/api/v2/chat/agent
```

### Authentication

```
Authorization: Bearer <MGA_API_KEY>
```

API key stored in `.env` as `MGA_API_KEY`.

### Assistant

| Field | Value |
|-------|-------|
| **Name** | IAM Team assist v3 |
| **ID** | `80eebfb4-1614-4448-be98-bdc1fc2a5aa6` |
| **Model** | GPT-5.2 (400K input / 128K output tokens) |
| **Temperature** | 0.5 |
| **Reasoning Effort** | low |
| **Access** | private |
| **Topic** | Technical And IT Support |
| **Total Conversations** | 103 |
| **Owners** | Jan Wolken, Jay Bhanushali |

### Uploaded Knowledge Base Files

| File | Status |
|------|--------|
| Incident handling.docx | finished |
| Request handling.docx | finished |
| Graph-Permissions-Matrix(Permission-Matrix).csv | finished |

### System Prompt Summary

The assistant uses a 3-tier logic:
1. **Exact KB match** → Use exact wording from documentation
2. **Partial match** → Use documented parts + low-entropy IAM reasoning for gaps
3. **No match** → Generate using standard Entra ID/IAM practices only

Response includes: Match Type, Closest KB Match, Initial Assessment, Troubleshooting Steps, Resolution Status, Work Notes Update, and Engineering Template.

### Minimal Request Body

```json
{
  "messages": [
    {"role": "user", "content": "Analyze this incident: ..."}
  ],
  "assistant_id": "80eebfb4-1614-4448-be98-bdc1fc2a5aa6",
  "stream": true,
  "hidden": true,
  "tool_keys": []
}
```

> When `assistant_id` is provided, the assistant's model, temperature, and system prompt are used. Body parameters for model/temperature/instructions are ignored.

### Streaming Response

With `stream: true`, returns **Server-Sent Events (SSE)**. Each `data:` line contains a JSON chunk with incremental content deltas. Final event is `data: [DONE]`.

### Other Assistants Available

| Name | ID | Model | Notes |
|------|----|-------|-------|
| IAM Team Assist v3 copy | `2e5acd48-f6d9-4cbc-b6d2-cb00916a271d` | GPT-5 | Copy of v3, reasoning_effort=high |
| IAM Assist v2 | `7b768a23-30ce-466a-b110-03a870c7ef3a` | Gemini 2.5 Flash | Model deprecated |

### List Assistants

```
GET https://chat.int.bayer.com/api/v2/assistants?category=my_assistants&limit=50
Authorization: Bearer <MGA_API_KEY>
```

### Get Assistant Details

```
GET https://chat.int.bayer.com/api/v2/assistants/{assistant_id}
Authorization: Bearer <MGA_API_KEY>
```

---

## Future Goals

- [x] Read existing work notes from an incident
- [x] Resolve/close an incident via API
- [x] AI-powered incident analysis via Chat Agent API
- [ ] Attach files to an incident
- [ ] Move to OAuth 2.0 for persistent auth
- [ ] Bulk-update multiple incidents
- [ ] Export analysis data to CSV
