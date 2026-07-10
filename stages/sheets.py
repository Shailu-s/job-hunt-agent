"""
Stage 3: Google Sheets Integration
Pushes ALL scored jobs (P1/P2/P3 — not skip) sorted by priority.
Skips URLs already in the sheet (duplicate prevention).

Column layout:
A: Priority | B: Job Title | C: Company | D: Location | E: Source | F: Job URL
G: AI Score | H: Match Reason | I: Cover Letter | J: Date Posted | K: Date Found | L: Status
"""

import logging
import os
from datetime import datetime, timezone

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

SCOPES      = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_NAME  = "Sheet1"
HEADER      = [
    "Priority", "Job Title", "Company", "Location", "Source", "Job URL",
    "AI Score", "Match Reason", "Cover Letter", "Date Posted", "Date Found", "Status",
]


def _service(credentials_path: str = "credentials.json"):
    creds = Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
    return build("sheets", "v4", credentials=creds)


def _ensure_header(svc, sheet_id: str):
    result = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{SHEET_NAME}!1:1"
    ).execute()
    header_row = result.get("values", [])
    if not header_row or not header_row[0]:
        svc.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range=f"{SHEET_NAME}!A1",
            valueInputOption="RAW",
            body={"values": [HEADER]},
        ).execute()
        logger.info("Header row written to sheet")
        return

    existing = header_row[0]
    if len(existing) < 6 or existing[5] != "Job URL":
        logger.error(
            "Sheet header is not the 12-column layout. Run python migrate_sheet_location.py before appending rows."
        )
        raise RuntimeError("Sheet header requires migration")

    if len(existing) < len(HEADER):
        merged = existing + HEADER[len(existing):]
        svc.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range=f"{SHEET_NAME}!A1",
            valueInputOption="RAW",
            body={"values": [merged]},
        ).execute()
        logger.info("Header row upgraded from %d to %d columns", len(existing), len(HEADER))


def _existing_urls(svc, sheet_id: str) -> set[str]:
    """Read column F (Job URL) to find already-inserted jobs."""
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=sheet_id, range=f"{SHEET_NAME}!F:F"
        ).execute()
        return {row[0] for row in result.get("values", []) if row}
    except Exception as e:
        logger.error("Could not read existing URLs: %s", e)
        return set()


def get_existing_urls(
    sheet_id: str | None = None,
    credentials_path: str = "credentials.json",
) -> set[str]:
    sheet_id = sheet_id or os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        logger.error("GOOGLE_SHEET_ID not set.")
        return set()
    if not os.path.exists(credentials_path):
        logger.error("credentials.json not found at %s", credentials_path)
        return set()
    return _existing_urls(_service(credentials_path), sheet_id)


def _job_to_row(job: dict, today: str) -> list:
    location = job.get("location", "")
    if not location and job.get("is_remote"):
        location = "Remote"
    return [
        job.get("priority", ""),
        job.get("title", ""),
        job.get("company", ""),
        location,
        job.get("source", ""),
        job.get("url", ""),
        f"{job.get('ai_score', '')}★",
        job.get("match_reason", ""),
        job.get("cover_letter", ""),      # full cover letter text, no truncation
        job.get("date_posted", ""),       # real post date (staleness visible in sheet)
        today,
        "To Apply",
    ]


def push_to_sheets(
    jobs: list[dict],
    sheet_id: str | None = None,
    credentials_path: str = "credentials.json",
) -> int:
    """
    Append new jobs to the Google Sheet.
    - Pushes P1, P2, P3 — skips 'skip' priority jobs (not worth tracking)
    - Jobs expected pre-sorted by priority (P1 first)
    - Deduplicates by URL against what's already in the sheet
    - Full cover letter text is stored in column H
    Returns number of rows added.
    """
    sheet_id = sheet_id or os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        logger.error("GOOGLE_SHEET_ID not set.")
        return 0
    if not os.path.exists(credentials_path):
        logger.error("credentials.json not found at %s", credentials_path)
        return 0

    svc = _service(credentials_path)
    _ensure_header(svc, sheet_id)
    seen = _existing_urls(svc, sheet_id)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows: list[list] = []

    for job in jobs:
        if job.get("priority") == "skip":
            continue                          # don't clutter sheet with irrelevant jobs

        url = job.get("url", "")
        if url in seen:
            continue                          # already in sheet

        rows.append(_job_to_row(job, today))

    if not rows:
        logger.info("No new jobs to push (all duplicates or all skipped)")
        return 0

    svc.spreadsheets().values().append(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!A:L",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": rows},
    ).execute()

    logger.info("Pushed %d new rows to Google Sheet", len(rows))
    return len(rows)
