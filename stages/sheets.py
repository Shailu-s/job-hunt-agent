"""
Stage 3: Google Sheets Integration
Pushes ALL scored jobs (P1/P2/P3 — not skip) sorted by priority.
Skips URLs already in the sheet (duplicate prevention).

Column layout:
A: Priority | B: Job Title | C: Company | D: Location | E: Source | F: Job URL
G: AI Score | H: Match Reason | I: Cover Letter | J: Date Posted | K: Date Found | L: Status
M: Eligibility | N: Confidence | O: Resume Variant | P: Applied Date
Q: Follow-up Date | R: Notes
"""

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from stages.identity import job_fingerprint
from stages.inventory import annotate_inventory
from stages.liveness import check_alive
from stages.industry import industry_track, source_label

logger = logging.getLogger(__name__)

SCOPES      = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_NAME  = "Sheet1"
ARCHIVE_SHEET_NAME = "Archive"
HEADER      = [
    "Priority", "Job Title", "Company", "Location", "Source", "Job URL",
    "AI Score", "Match Reason", "Cover Letter", "Date Posted", "Date Found", "Status",
    "Eligibility", "Confidence", "Resume Variant", "Applied Date", "Follow-up Date", "Notes",
    "Role Family", "Query Family", "Search Query", "City", "Country",
    "Work Arrangement", "Remote Scope", "Employment Type", "Salary Currency",
    "Salary Period", "Salary Min", "Salary Max", "Salary Min Annual",
    "Salary Max Annual", "Experience Min", "Experience Max", "Age Days",
    "Last Checked", "Liveness", "Decision Reason", "Source Tier", "Model Version",
    "Date Provenance",
]
SHEET_RANGE = "A:AO"


class SheetAccessError(RuntimeError):
    """The Sheet could not be read safely, so the run must stop."""


@dataclass(frozen=True)
class ExistingJobs:
    urls: set[str]
    fingerprints: set[str]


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
            "Sheet header lacks Job URL in column F. Run python migrate_sheet_location.py before appending rows."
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


def _existing_jobs(svc, sheet_id: str) -> ExistingJobs:
    """Read tracked URLs and canonical company/title identities."""
    try:
        result = svc.spreadsheets().values().get(
            spreadsheetId=sheet_id, range=f"{SHEET_NAME}!{SHEET_RANGE}"
        ).execute()
        urls: set[str] = set()
        fingerprints: set[str] = set()
        for row in result.get("values", [])[1:]:
            title = row[1] if len(row) > 1 else ""
            company = row[2] if len(row) > 2 else ""
            url = row[5] if len(row) > 5 else ""
            if url:
                urls.add(url)
            fingerprint = job_fingerprint({"title": title, "company": company})
            if fingerprint:
                fingerprints.add(fingerprint)
        return ExistingJobs(urls=urls, fingerprints=fingerprints)
    except Exception as e:
        logger.error("Could not read existing jobs: %s", e)
        raise SheetAccessError("Could not safely read existing Sheet jobs") from e


def _existing_urls(svc, sheet_id: str) -> set[str]:
    """Compatibility helper for callers that only need URLs."""
    return _existing_jobs(svc, sheet_id).urls


def get_existing_urls(
    sheet_id: str | None = None,
    credentials_path: str = "credentials.json",
) -> set[str]:
    sheet_id = sheet_id or os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        raise SheetAccessError("GOOGLE_SHEET_ID not set")
    if not os.path.exists(credentials_path):
        raise SheetAccessError(f"credentials file not found at {credentials_path}")
    return _existing_urls(_service(credentials_path), sheet_id)


def get_existing_jobs(
    sheet_id: str | None = None,
    credentials_path: str = "credentials.json",
) -> ExistingJobs:
    sheet_id = sheet_id or os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        raise SheetAccessError("GOOGLE_SHEET_ID not set")
    if not os.path.exists(credentials_path):
        raise SheetAccessError(f"credentials file not found at {credentials_path}")
    return _existing_jobs(_service(credentials_path), sheet_id)


def _job_to_row(job: dict, today: str) -> list:
    location = job.get("location", "")
    if not location and job.get("is_remote"):
        location = "Remote"
    decision_reason = " | ".join(filter(None, (
        job.get("relevance_reason", ""),
        job.get("eligibility_reason", ""),
        job.get("inventory_reason", ""),
    )))
    return [
        job.get("priority", ""),
        job.get("title", ""),
        job.get("company", ""),
        location,
        source_label(job),
        job.get("url", ""),
        f"{job.get('ai_score', '')}★",
        job.get("match_reason", ""),
        job.get("cover_letter", ""),      # full cover letter text, no truncation
        job.get("date_posted", ""),       # real post date (staleness visible in sheet)
        today,
        job.get("lane") or ("Review" if job.get("priority") == "P3" else "Apply now"),
        job.get("eligibility_reason", ""),
        job.get("confidence", ""),
        job.get("resume_variant", ""),
        "",
        "",
        "",
        job.get("role_family", ""),
        job.get("query_family", ""),
        job.get("search_query", ""),
        job.get("city", ""),
        job.get("country", ""),
        job.get("work_arrangement", ""),
        job.get("remote_scope", ""),
        job.get("employment_type", ""),
        job.get("salary_currency", ""),
        job.get("salary_period", ""),
        job.get("salary_min", ""),
        job.get("salary_max", ""),
        job.get("salary_min_annual", ""),
        job.get("salary_max_annual", ""),
        job.get("experience_min_years", ""),
        job.get("experience_max_years", ""),
        job.get("age_days", ""),
        job.get("last_checked_at", ""),
        job.get("liveness", ""),
        decision_reason,
        job.get("source_tier", ""),
        job.get("model_version", ""),
        job.get("date_provenance", ""),
    ]


def _sheet_numeric_id(svc, sheet_id: str, title: str) -> int | None:
    metadata = svc.spreadsheets().get(spreadsheetId=sheet_id).execute()
    for sheet in metadata.get("sheets", []):
        properties = sheet.get("properties", {})
        if properties.get("title") == title:
            return properties.get("sheetId")
    return None


def _ensure_archive_sheet(svc, sheet_id: str) -> int:
    numeric_id = _sheet_numeric_id(svc, sheet_id, ARCHIVE_SHEET_NAME)
    if numeric_id is None:
        response = svc.spreadsheets().batchUpdate(
            spreadsheetId=sheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": ARCHIVE_SHEET_NAME}}}]},
        ).execute()
        numeric_id = response["replies"][0]["addSheet"]["properties"]["sheetId"]
    result = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{ARCHIVE_SHEET_NAME}!1:1"
    ).execute()
    existing = (result.get("values") or [[]])[0]
    if len(existing) < len(HEADER):
        svc.spreadsheets().values().update(
            spreadsheetId=sheet_id, range=f"{ARCHIVE_SHEET_NAME}!A1",
            valueInputOption="RAW", body={"values": [existing + HEADER[len(existing):]]},
        ).execute()
    return numeric_id


def _configure_simple_view(svc, sheet_id: str):
    """Keep automation fields available while showing only application fields."""
    numeric_id = _sheet_numeric_id(svc, sheet_id, SHEET_NAME)
    requests = [{
        "updateSheetProperties": {
            "properties": {"sheetId": numeric_id, "gridProperties": {"frozenRowCount": 1}},
            "fields": "gridProperties.frozenRowCount",
        }
    }]
    for start, end in ((7, 10), (12, 14), (15, 17), (18, 41)):
        requests.append({
            "updateDimensionProperties": {
                "range": {
                    "sheetId": numeric_id, "dimension": "COLUMNS",
                    "startIndex": start, "endIndex": end,
                },
                "properties": {"hiddenByUser": True},
                "fields": "hiddenByUser",
            }
        })
    requests.append({
        "updateDimensionProperties": {
            "range": {
                "sheetId": numeric_id, "dimension": "COLUMNS",
                "startIndex": 10, "endIndex": 11,
            },
            "properties": {"hiddenByUser": False},
            "fields": "hiddenByUser",
        }
    })
    svc.spreadsheets().batchUpdate(
        spreadsheetId=sheet_id, body={"requests": requests}
    ).execute()


def organize_sheet_view(
    sheet_id: str,
    credentials_path: str = "credentials.json",
) -> dict:
    """Label and group each day's Web3/Web2 jobs, then hide audit-only columns."""
    svc = _service(credentials_path)
    _ensure_header(svc, sheet_id)
    result = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{SHEET_NAME}!{SHEET_RANGE}"
    ).execute()
    rows = result.get("values", [])
    if len(rows) <= 1:
        _configure_simple_view(svc, sheet_id)
        return {"labeled": 0, "rows": 0}

    indexes = {name: index for index, name in enumerate(HEADER)}
    updates = []
    for row_number, raw in enumerate(rows[1:], start=2):
        row = list(raw) + [""] * (len(HEADER) - len(raw))
        job = {
            "title": row[indexes["Job Title"]],
            "company": row[indexes["Company"]],
            "source": row[indexes["Source"]],
            "role_family": row[indexes["Role Family"]],
            "description": row[indexes["Decision Reason"]],
        }
        label = source_label(job)
        if row[indexes["Source"]] != label:
            updates.append({
                "range": f"{SHEET_NAME}!E{row_number}",
                "values": [[label]],
            })
    if updates:
        svc.spreadsheets().values().batchUpdate(
            spreadsheetId=sheet_id,
            body={"valueInputOption": "RAW", "data": updates},
        ).execute()

    numeric_id = _sheet_numeric_id(svc, sheet_id, SHEET_NAME)
    svc.spreadsheets().batchUpdate(
        spreadsheetId=sheet_id,
        body={"requests": [{
            "sortRange": {
                "range": {
                    "sheetId": numeric_id, "startRowIndex": 1,
                    "endRowIndex": len(rows), "startColumnIndex": 0,
                    "endColumnIndex": len(HEADER),
                },
                "sortSpecs": [
                    {"dimensionIndex": indexes["Date Found"], "sortOrder": "DESCENDING"},
                    {"dimensionIndex": indexes["Source"], "sortOrder": "DESCENDING"},
                    {"dimensionIndex": indexes["AI Score"], "sortOrder": "DESCENDING"},
                ],
            }
        }]},
    ).execute()
    _configure_simple_view(svc, sheet_id)
    return {"labeled": len(updates), "rows": len(rows) - 1}


def refresh_sheet_inventory(
    sheet_id: str,
    credentials_path: str = "credentials.json",
    checker=check_alive,
    limit: int = 25,
) -> dict:
    """Recheck tracked applications and move closed unapplied rows to Archive."""
    svc = _service(credentials_path)
    _ensure_header(svc, sheet_id)
    result = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{SHEET_NAME}!{SHEET_RANGE}"
    ).execute()
    rows = result.get("values", [])
    if len(rows) <= 1:
        return {"checked": 0, "archived": 0}

    indexes = {name: index for index, name in enumerate(HEADER)}
    protected_statuses = {"applied", "interview", "offer", "rejected", "withdrawn"}
    active_updates = []
    archive_rows: list[tuple[int, list]] = []
    candidates: list[tuple[str, int, list]] = []
    for sheet_row, raw in enumerate(rows[1:], start=2):
        row = list(raw) + [""] * (len(HEADER) - len(raw))
        status = str(row[indexes["Status"]]).strip().lower()
        if status in protected_statuses:
            continue
        url = row[indexes["Job URL"]]
        if not url:
            continue
        candidates.append((str(row[indexes["Last Checked"]] or ""), sheet_row, row))

    candidates.sort(key=lambda item: (bool(item[0]), item[0], item[1]))
    checked = 0
    for _, sheet_row, row in candidates[:limit]:
        url = row[indexes["Job URL"]]
        job = {
            "url": url,
            "source": row[indexes["Source"]],
            "date_posted": row[indexes["Date Posted"]],
        }
        checked += 1
        annotated = annotate_inventory(job, alive=checker(job))
        row[indexes["Age Days"]] = annotated.get("age_days", "")
        row[indexes["Last Checked"]] = annotated["last_checked_at"]
        row[indexes["Liveness"]] = annotated["liveness"]
        row[indexes["Decision Reason"]] = annotated["inventory_reason"]
        row[indexes["Source Tier"]] = annotated["source_tier"]
        if annotated["inventory_action"] == "archive":
            archive_rows.append((sheet_row, row))
        else:
            active_updates.append({
                "range": f"{SHEET_NAME}!AI{sheet_row}:AN{sheet_row}",
                "values": [[
                    row[indexes["Age Days"]], row[indexes["Last Checked"]],
                    row[indexes["Liveness"]], row[indexes["Decision Reason"]],
                    row[indexes["Source Tier"]], row[indexes["Model Version"]],
                ]],
            })

    if active_updates:
        svc.spreadsheets().values().batchUpdate(
            spreadsheetId=sheet_id,
            body={"valueInputOption": "RAW", "data": active_updates},
        ).execute()
    if archive_rows:
        archive_id = _ensure_archive_sheet(svc, sheet_id)
        svc.spreadsheets().values().append(
            spreadsheetId=sheet_id, range=f"{ARCHIVE_SHEET_NAME}!A:{SHEET_RANGE.split(':')[1]}",
            valueInputOption="RAW", insertDataOption="INSERT_ROWS",
            body={"values": [row for _, row in archive_rows]},
        ).execute()
        main_id = _sheet_numeric_id(svc, sheet_id, SHEET_NAME)
        requests = [{"deleteDimension": {"range": {
            "sheetId": main_id, "dimension": "ROWS",
            "startIndex": row_number - 1, "endIndex": row_number,
        }}} for row_number, _ in sorted(archive_rows, reverse=True)]
        svc.spreadsheets().batchUpdate(
            spreadsheetId=sheet_id, body={"requests": requests}
        ).execute()
    return {"checked": checked, "archived": len(archive_rows)}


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
    existing = _existing_jobs(svc, sheet_id)
    seen_urls = set(existing.urls)
    seen_fingerprints = set(existing.fingerprints)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows: list[list] = []

    for job in jobs:
        if job.get("priority") == "skip":
            continue                          # don't clutter sheet with irrelevant jobs

        url = job.get("url", "")
        fingerprint = job_fingerprint(job)
        if url in seen_urls or (fingerprint and fingerprint in seen_fingerprints):
            continue                          # already in sheet

        rows.append(_job_to_row(job, today))
        if url:
            seen_urls.add(url)
        if fingerprint:
            seen_fingerprints.add(fingerprint)

    if not rows:
        logger.info("No new jobs to push (all duplicates or all skipped)")
        return 0

    svc.spreadsheets().values().append(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!{SHEET_RANGE}",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": rows},
    ).execute()

    logger.info("Pushed %d new rows to Google Sheet", len(rows))
    return len(rows)
