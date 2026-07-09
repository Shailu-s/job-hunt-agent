"""
Clears the Google Sheet and rebuilds it from today's scored_jobs artifact.
Applies staleness demotion, fixes column order, correct headers.
Run once: python rebuild_sheet.py
"""
import json
import os
import glob
from datetime import datetime, timezone
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

load_dotenv()

SCOPES     = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_NAME = "Sheet1"
HEADER     = ["Priority", "Job Title", "Company", "Location", "Source", "Job URL",
               "AI Score", "Match Reason", "Cover Letter", "Date Posted", "Date Found", "Status"]

sheet_id = os.getenv("GOOGLE_SHEET_ID")
creds    = Credentials.from_service_account_file("credentials.json", scopes=SCOPES)
svc      = build("sheets", "v4", credentials=creds)

# --- Load most recent scored_jobs artifact ---
files = sorted(glob.glob("generated/scored_jobs_*.json"), reverse=True)
if not files:
    print("No scored_jobs artifact found in generated/. Run agent.py first.")
    exit(1)

latest = files[0]
print(f"Loading: {latest}")
with open(latest) as f:
    jobs = json.load(f)

print(f"Total jobs in artifact: {len(jobs)}")

# --- Apply staleness demotion ---
def apply_staleness(job, priority):
    date_str = job.get("date_posted") or ""
    if not date_str:
        return priority
    try:
        posted = datetime.fromisoformat(str(date_str).replace("Z", "+00:00"))
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - posted).days
        if age_days > 60:
            demotion = {"P1": "P2", "P2": "P3", "P3": "skip"}
            new_p = demotion.get(priority, priority)
            if new_p != priority:
                print(f"  Demoted {priority}→{new_p}: {job.get('title','')} ({age_days}d old)")
            return new_p
    except Exception:
        pass
    return priority

# --- Re-sort and filter ---
priority_order = {"P1": 0, "P2": 1, "P3": 2, "skip": 3}

for job in jobs:
    orig = job.get("priority", "skip")
    job["priority"] = apply_staleness(job, orig)

jobs.sort(key=lambda j: priority_order.get(j.get("priority", "skip"), 3))

p1   = sum(1 for j in jobs if j.get("priority") == "P1")
p2   = sum(1 for j in jobs if j.get("priority") == "P2")
p3   = sum(1 for j in jobs if j.get("priority") == "P3")
skip = sum(1 for j in jobs if j.get("priority") == "skip")
print(f"After staleness demotion: P1={p1} P2={p2} P3={p3} skip={skip}")

today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

# --- Build rows ---
rows = [HEADER]
for job in jobs:
    if job.get("priority") == "skip":
        continue
    rows.append([
        job.get("priority", ""),
        job.get("title", ""),
        job.get("company", ""),
        job.get("location", "") or ("Remote" if job.get("is_remote") else ""),
        job.get("source", ""),
        job.get("url", ""),
        f"{job.get('ai_score', '')}★",
        job.get("match_reason", ""),
        job.get("cover_letter", ""),
        job.get("date_posted", ""),
        today,
        "To Apply",
    ])

print(f"Rows to write (excl header): {len(rows)-1}")

# --- Clear sheet ---
svc.spreadsheets().values().clear(
    spreadsheetId=sheet_id, range=f"{SHEET_NAME}!A:Z"
).execute()
print("Sheet cleared.")

# --- Write all rows ---
svc.spreadsheets().values().update(
    spreadsheetId=sheet_id,
    range=f"{SHEET_NAME}!A1",
    valueInputOption="RAW",
    body={"values": rows},
).execute()
print(f"Done. Wrote {len(rows)} rows (including header) to sheet.")
print(f"P1={p1}  P2={p2}  P3={p3}  (skip={skip} excluded)")
