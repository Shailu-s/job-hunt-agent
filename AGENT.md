# AGENT.md - Job Hunt Agent

## Purpose

Daily job-search pipeline for backend, language-flexible SDE, Solidity, and blockchain
protocol roles. It targets foreign remote roles workable from India and onsite,
hybrid, or remote roles in Bengaluru, Hyderabad, and Pune.

## Architecture

```text
Stage 1: Discover - multi-source scraping, freshness, location, relevance filters
Stage 2: Score    - OpenAI score 1-5 plus short reason; cover letter for P1
Stage 3: Sheets   - append P1/P2/P3 rows, dedupe by URL and canonical company/title
```

## Stage 1 - Discover

`stages/discover.py` uses:

- python-jobspy: LinkedIn, Indeed, and Google across USA/global remote and India
- USA jobspy searches: ZipRecruiter and Google Jobs as extra sources
- web3.career filtered pages
- RemoteOK public API
- Cryptocurrency Jobs engineering listings
- JobStash, a16z portfolio jobs, and YC/Hacker News jobs
- Official Greenhouse, Lever, and Ashby boards, including PhonePe, Postman, and CRED
- Google Careers India, four global remote feeds, and published Web3 recruiter boards

The flow is:

1. Scrape configured searches and niche sources.
2. Apply freshness filters. Unknown dates follow `unknown_date_policy` (`keep` by default).
3. Deduplicate by URL and canonical `title+company`.
4. Apply the preferred-city, compensation, experience, and foreign-remote policy.
5. Apply the explicit role taxonomy before any AI call.
6. Enrich up to 25 relevant web3.career jobs from their detail pages.

The source summary log has `{source: {fetched, kept_after_age, errors}}` so failing
sources are visible in `agent.log`.

## Stage 2 - Score

- Default model: `gpt-4o-mini`
- Override: `OPENAI_MODEL`
- Hard role/location/compensation decisions are deterministic; OpenAI only ranks
  qualified or uncertain jobs.
- API calls retry rate limits and OpenAI 5xx errors with 1s, 2s, and 4s backoff.
- `--no-llm` uses the deterministic local heuristic and skips cover letters.

Score scale:

| Score | Priority | Meaning |
|---|---|---|
| 5 | P1 | Exceptional evidence-backed match |
| 4 | P2 | Strong backend/SDE/blockchain overlap with small gaps |
| 3 | P3 | Partial fit |
| 1-2 | skip | Not worth tracking |

## Stage 3 - Sheets

Sheet layout:

```text
A Priority | B Job Title | C Company | D Location | E Source | F Job URL
G AI Score | H Match Reason | I Cover Letter | J Date Posted | K Date Found | L Status
M Eligibility | N Confidence | O Resume Variant | P Applied Date | Q Follow-up Date | R Notes
```

S–AO contain role/query provenance, normalized eligibility facts, liveness,
decision evidence, source tier, and model version. These audit columns are hidden
in the default view. Source is displayed as `Web3 • source` or `Web2 • source`,
and each date is sorted into a Web3 group followed by a Web2 group.

Before scoring live runs, the agent reads existing Sheet URLs and canonical job
fingerprints and skips already tracked jobs. It checks new and existing published
applications, keeps first-party jobs up to 90 days, expires aggregator-only jobs
after 14 days, and moves closed unapplied rows to `Archive`.
Blank-location LinkedIn jobs are enriched from the public job detail page; major
aggregator jobs with an unresolved location are rejected unless their text
explicitly verifies an India-compatible worldwide/global/Asia remote scope.

## Operations

Setup:

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Offline smoke test:

```bash
python agent.py --offline-test-data --no-llm --dry-run
```

Live scrape without LLM or Sheets writes:

```bash
python agent.py --no-llm --dry-run
```

Full run:

```bash
python agent.py
```

Skip liveness checks:

```bash
python agent.py --no-liveness
```

## Migration

Run once only when migrating the legacy sheet that lacks the Location column:

```bash
python migrate_sheet_location.py
```

It inserts Location at column D and is safe to run more than once.

## Environment

| Variable | Required | Notes |
|---|---|---|
| `OPENAI_API_KEY` | Yes unless `--no-llm` | OpenAI API key |
| `OPENAI_MODEL` | No | Defaults to `gpt-4o-mini` |
| `GOOGLE_SHEET_ID` | For Sheets | Target sheet ID |
| `GOOGLE_CREDENTIALS_JSON` | GitHub Actions only | Base64 service-account JSON |

Never commit `.env`, `credentials.json`, `token.json`, or anything under `generated/`.
