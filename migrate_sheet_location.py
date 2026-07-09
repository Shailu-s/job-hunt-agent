#!/usr/bin/env python3
"""Insert the Location column into the Google Sheet once."""

import os

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_NAME = "Sheet1"


def _service(credentials_path: str = "credentials.json"):
    creds = Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
    return build("sheets", "v4", credentials=creds)


def _sheet_props(svc, sheet_id: str) -> dict:
    meta = svc.spreadsheets().get(spreadsheetId=sheet_id).execute()
    for sheet in meta.get("sheets", []):
        props = sheet.get("properties", {})
        if props.get("title") == SHEET_NAME:
            return props
    raise RuntimeError(f"{SHEET_NAME} not found")


def main() -> int:
    load_dotenv()
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "")
    if not sheet_id:
        print("GOOGLE_SHEET_ID not set.")
        return 1
    if not os.path.exists("credentials.json"):
        print("credentials.json not found.")
        return 1

    svc = _service()
    props = _sheet_props(svc, sheet_id)
    grid = props.get("gridProperties", {})
    print(f"before: rows={grid.get('rowCount')} cols={grid.get('columnCount')}")

    header = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range=f"{SHEET_NAME}!1:1"
    ).execute().get("values", [[]])[0]

    if len(header) > 3 and header[3] == "Location":
        print("already migrated")
        props = _sheet_props(svc, sheet_id)
        grid = props.get("gridProperties", {})
        print(f"after: rows={grid.get('rowCount')} cols={grid.get('columnCount')}")
        return 0

    svc.spreadsheets().batchUpdate(
        spreadsheetId=sheet_id,
        body={
            "requests": [
                {
                    "insertDimension": {
                        "range": {
                            "sheetId": props["sheetId"],
                            "dimension": "COLUMNS",
                            "startIndex": 3,
                            "endIndex": 4,
                        },
                        "inheritFromBefore": True,
                    }
                }
            ]
        },
    ).execute()
    svc.spreadsheets().values().update(
        spreadsheetId=sheet_id,
        range=f"{SHEET_NAME}!D1",
        valueInputOption="RAW",
        body={"values": [["Location"]]},
    ).execute()

    props = _sheet_props(svc, sheet_id)
    grid = props.get("gridProperties", {})
    print(f"after: rows={grid.get('rowCount')} cols={grid.get('columnCount')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
