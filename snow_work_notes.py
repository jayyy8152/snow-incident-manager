"""
ServiceNow — Add Work Notes to an Incident via Table API

Authentication: Cookie-based (for SSO environments)
How to get your cookies:
  1. Log into your ServiceNow instance in the browser
  2. Open DevTools → Network tab
  3. Find any request to your instance
  4. Copy the Cookie header value
"""

import requests
import json

# ── Configuration ────────────────────────────────────────────────────
INSTANCE = "bayersi"  # e.g. "acme" for acme.service-now.com
BASE_URL = f"https://{INSTANCE}.service-now.com"

# The sys_id of the incident you want to update (found in the URL or via GET)
INCIDENT_SYS_ID = "your_incident_sys_id_here"

# Paste your full cookie string from the browser (DevTools → Network → Headers)
COOKIE_STRING = "paste_your_cookie_here"

# REQUIRED: X-UserToken (g_ck) — run `window.g_ck` in browser console
G_CK_TOKEN = "paste_your_g_ck_token_here"

# The work note you want to add
WORK_NOTE = "Investigating the issue — checking logs on the app server."


# ── Build the request ────────────────────────────────────────────────
def add_work_note(instance_url, sys_id, work_note, cookie_string):
    """PATCH an incident to append a work note."""

    url = f"{instance_url}/api/now/table/incident/{sys_id}"

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Cookie": cookie_string,
        "X-UserToken": G_CK_TOKEN,
    }

    payload = {
        "work_notes": work_note,
    }

    response = requests.patch(url, headers=headers, json=payload)
    return response


# ── Lookup: find incident sys_id by number (e.g. INC0012345) ────────
def find_incident_by_number(instance_url, incident_number, cookie_string):
    """GET the sys_id of an incident given its human-readable number."""

    url = f"{instance_url}/api/now/table/incident"

    headers = {
        "Accept": "application/json",
        "Cookie": cookie_string,
        "X-UserToken": G_CK_TOKEN,
    }

    params = {
        "sysparm_query": f"number={incident_number}",
        "sysparm_fields": "sys_id,number,short_description,state",
        "sysparm_limit": "1",
    }

    response = requests.get(url, headers=headers, params=params)
    return response


# ── Main ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Option A: If you already have the sys_id, go directly:
    # resp = add_work_note(BASE_URL, INCIDENT_SYS_ID, WORK_NOTE, COOKIE_STRING)

    # Option B: Look up by incident number first, then add work note:
    INCIDENT_NUMBER = "INC0012345"  # ← replace with your incident number

    print(f"Looking up {INCIDENT_NUMBER}...")
    lookup = find_incident_by_number(BASE_URL, INCIDENT_NUMBER, COOKIE_STRING)

    if lookup.status_code == 200:
        results = lookup.json().get("result", [])
        if results:
            sys_id = results[0]["sys_id"]
            short_desc = results[0].get("short_description", "")
            print(f"Found: {INCIDENT_NUMBER} — {short_desc}")
            print(f"sys_id: {sys_id}")

            print(f"\nAdding work note...")
            resp = add_work_note(BASE_URL, sys_id, WORK_NOTE, COOKIE_STRING)

            if resp.status_code == 200:
                print("Work note added successfully.")
                # Show the updated work_notes timestamp
                updated = resp.json().get("result", {})
                print(f"Updated at: {updated.get('sys_updated_on', 'N/A')}")
            else:
                print(f"Failed to add work note: {resp.status_code}")
                print(resp.text)
        else:
            print(f"No incident found with number {INCIDENT_NUMBER}")
    else:
        print(f"Lookup failed: {lookup.status_code}")
        print(lookup.text)
