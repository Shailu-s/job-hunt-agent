# Job Hunt Agent

Job-search agent for backend, language-flexible SDE, Solidity, and blockchain protocol roles.
It scrapes multiple job sources, filters by freshness/location/relevance, scores fit with
OpenAI, generates a cover letter for P1 roles, and appends P1/P2/P3 jobs to Google Sheets.
P1/P2 rows use the `Apply now` status; P3 and scoring fallbacks use `Review`.

Default model: `gpt-4o-mini` at about $0.15/M input tokens and $0.60/M output tokens.
A full run stays <= $0.05.

## Setup

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `.env`:

```bash
OPENAI_API_KEY=
OPENAI_MODEL=
GOOGLE_SHEET_ID=your-sheet-id-here
```

Leave `OPENAI_MODEL` blank to use `gpt-4o-mini`.

## Google Sheets

Create a Google service account with Sheets API access, download `credentials.json`,
place it in the repo root, and share the target sheet with the service account email.

The first 18 columns preserve the application workflow:

```text
A Priority | B Job Title | C Company | D Location | E Source | F Job URL
G AI Score | H Match Reason | I Cover Letter | J Date Posted | K Date Found | L Status
M Eligibility | N Confidence | O Resume Variant | P Applied Date | Q Follow-up Date | R Notes
```

Columns S–AO append role/query provenance, normalized city and work arrangement,
salary and experience facts, age, liveness, decision reasons, source tier, model,
and date provenance. They are hidden in the normal Sheet view because they are
automation/audit fields; the user-facing view keeps Priority, job/company/location,
Web2/Web3 source, apply link, score, Date Found, Status, Resume Variant, and Notes
visible and editable.
Rows are grouped within each day with Web3 jobs first and Web2 jobs second.
Existing rows and manually edited statuses are not rewritten.

## Migration

After deploying the location-column change, run this once:

```bash
python migrate_sheet_location.py
```

The script is idempotent. If the sheet is already migrated it prints `already migrated`.

## Run

Offline smoke test, no network and no LLM:

```bash
python agent.py --offline-test-data --no-llm --dry-run
```

Live scrape with heuristic scoring only:

```bash
python agent.py --no-llm --dry-run
```

Full run:

```bash
python agent.py
```

Skip expired-listing checks for a live run:

```bash
python agent.py --no-liveness
```

## Sources

- python-jobspy: 38 bounded LinkedIn, Indeed, and Google query variants for global
  remote and India onsite/hybrid/remote roles
- web3.career filtered pages
- RemoteOK public API
- Cryptocurrency Jobs engineering listings
- Official ATS boards including PhonePe, Postman, CRED, Fireblocks, Consensys,
  Offchain Labs, Ledger, Alchemy, Eigen Labs, and OP Labs
- Official Google Careers India results
- Remotive, We Work Remotely, Arbeitnow, and Jobicy remote feeds
- Published Plexus, RecruitBlock, and Proof of Talent recruiter boards

The agent logs a per-source summary at the end of Stage 1. It also enriches up to
25 relevant web3.career jobs with detail-page text before scoring.

Blank-location LinkedIn results are resolved through the public guest job detail
before eligibility checks. If LinkedIn, Indeed, or Google still has no verifiable
location or worldwide-remote scope, the listing is rejected rather than assumed
to be globally remote.

Bengaluru, Hyderabad, and Pune onsite/hybrid/remote jobs are eligible. Other India
cities require disclosed compensation of at least INR 50 LPA. Disclosed pay below
INR 30 LPA in preferred cities or USD 50,000 for foreign remote roles is rejected.
Foreign roles must be explicitly workable from India; a remote flag never overrides
a concrete foreign location restriction.

## Freshness

JobSpy results use each query's `hours_old` window. Verified first-party applications
remain discoverable for 90 days while live; aggregator-only jobs expire after 14 days.
Daily liveness checks move closed, unapplied rows to `Archive`; applied/interview/offer
rows are protected.

## Artifacts

Each run writes trace files under `generated/`:

- `discovered_jobs_raw_*.json|txt`
- `discovered_jobs_deduped_*.json|txt`
- `discovered_jobs_filtered_*.json|txt`
- `scored_jobs_*.json|txt`
- `active_inventory_*.json|txt`
- `run_metrics_*.json`

The agent removes root-level generated `.json` and `.txt` artifacts older than 14 days.

## Environment Variables

| Variable | Required | Notes |
|---|---|---|
| `OPENAI_API_KEY` | Yes unless `--no-llm` | OpenAI API key |
| `OPENAI_MODEL` | No | Optional model override, default `gpt-4o-mini` |
| `GOOGLE_SHEET_ID` | For Sheets | Long ID from the sheet URL |
| `GOOGLE_CREDENTIALS_JSON` | GitHub Actions only | Base64-encoded `credentials.json` |

## Troubleshooting

`OPENAI_API_KEY not set.` - Add it to `.env` or run with `--no-llm`.

`credentials.json not found` - Place the service-account JSON in the repo root.

Old sheet layout error - Run `python migrate_sheet_location.py` before the next live push.
