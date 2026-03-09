"""
Stage 4: Google Sheets Integration
Pushes ALL scored jobs (P1/P2/P3 — not skip) sorted by priority.
Skips URLs already in the sheet (duplicate prevention).

Column layout:
A: Priority | B: Job Title | C: Company | D: Source | E: Job URL
F: AI Score | G: Match Reason | H: Cover Letter | I: Resume | J: Date Found | K: Status
L: Cover Letter Doc URL | M: Resume Doc URL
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
    "Priority", "Job Title", "Company", "Source", "Job URL",
    "AI Score", "Match Reason", "Cover Letter", "Resume", "Date Found", "Status",
    "Cover Letter Doc URL", "Resume Doc URL",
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
    """Read column E (Job URL) to find already-inserted jobs."""
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=sheet_id, range=f"{SHEET_NAME}!E:E"
        ).execute()
        return {row[0] for row in result.get("values", []) if row}
    except Exception as e:
        logger.error("Could not read existing URLs: %s", e)
        return set()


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

        # Cover letter and resume: first 800 chars as preview, full in generated/
        cover_preview = (job.get("cover_letter") or "")[:800]
        resume_preview = (job.get("resume") or "")[:800]

        rows.append([
            job.get("priority", ""),
            job.get("title", ""),
            job.get("company", ""),
            job.get("source", ""),
            url,
            f"{job.get('ai_score', '')}★",
            job.get("match_reason", ""),
            cover_preview,
            resume_preview,
            today,
            "To Apply",
            job.get("cover_letter_doc_url", ""),
            job.get("resume_doc_url", ""),
        ])

    if not rows:
        logger.info("No new jobs to push (all duplicates or all skipped)")
        return 0

    svc.spreadsheets().values().append(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!A:M",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": rows},
    ).execute()

    logger.info("Pushed %d new rows to Google Sheet", len(rows))
    return len(rows)


def _url_to_row_map(svc, sheet_id: str) -> dict[str, int]:
    """
    Return mapping: job_url -> row_number (1-based in Google Sheets).
    URLs are expected in column E, starting at row 2.
    """
    result = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{SHEET_NAME}!E2:E"
    ).execute()
    values = result.get("values", [])
    mapping: dict[str, int] = {}
    for idx, row in enumerate(values, start=2):
        if row and row[0]:
            mapping[row[0]] = idx
    return mapping


def update_doc_urls(
    jobs: list[dict],
    sheet_id: str | None = None,
    credentials_path: str = "credentials.json",
) -> int:
    """
    Update existing rows in Google Sheet with Google Doc URLs (columns L and M).
    Matches rows by Job URL (column E).
    Returns number of updated rows.
    """
    sheet_id = sheet_id or os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        logger.error("GOOGLE_SHEET_ID not set.")
        return 0
    if not os.path.exists(credentials_path):
        logger.error("credentials.json not found at %s", credentials_path)
        return 0

    svc = _service(credentials_path)
    row_map = _url_to_row_map(svc, sheet_id)

    updates = []
    for job in jobs:
        url = job.get("url", "")
        if not url or url not in row_map:
            continue
        cover_url = job.get("cover_letter_doc_url", "")
        resume_url = job.get("resume_doc_url", "")
        if not cover_url and not resume_url:
            continue
        row = row_map[url]
        updates.append({
            "range": f"{SHEET_NAME}!L{row}:M{row}",
            "values": [[cover_url, resume_url]],
        })

    if not updates:
        logger.info("No sheet rows eligible for doc URL updates")
        return 0

    svc.spreadsheets().values().batchUpdate(
        spreadsheetId=sheet_id,
        body={
            "valueInputOption": "RAW",
            "data": updates,
        },
    ).execute()
    logger.info("Updated doc URLs for %d sheet rows", len(updates))
    return len(updates)
