"""Quick script to read and display full sheet state."""
import os
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

load_dotenv()
sheet_id = os.getenv("GOOGLE_SHEET_ID")
creds = Credentials.from_service_account_file(
    "credentials.json", scopes=["https://www.googleapis.com/auth/spreadsheets"]
)
svc = build("sheets", "v4", credentials=creds)

result = svc.spreadsheets().values().get(
    spreadsheetId=sheet_id, range="Sheet1!A1:L200"
).execute()
rows = result.get("values", [])

print(f"Total rows (incl header): {len(rows)}")
print(f"Header ({len(rows[0])} cols): {rows[0]}")
print()

for i, row in enumerate(rows[1:], 1):
    while len(row) < 12:
        row.append("")
    priority, title, company, location, source, url, score, reason, col9, col10, col11, col12 = row[:12]
    # Figure out where cover letter actually is
    cover_i = col9.strip()
    print(f"[{i:03d}] {priority} {score} | cover_I={'YES' if cover_i else 'NO'} ({len(cover_i)}ch) | {title[:45]} @ {company[:20]} | {location[:20]}")
    if url:
        print(f"       URL: {url[:80]}")
