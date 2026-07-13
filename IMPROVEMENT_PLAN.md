# Improvement Plan — job-hunt-agent (Shailendra / Blockchain+Golang)

> **For the implementing agent:** Execute the phases in order. Each phase is one PR
> (branch names given). Do not merge phases into a single PR — they will be reviewed
> separately. Every phase has acceptance criteria; run them before opening the PR.
> Never commit `.env`, `credentials.json`, `token.json`, or anything under `generated/`.
>
> **Environment:** Python 3.13 venv at `./venv`. Activate with `source venv/bin/activate`
> from this directory. Test commands that need no network/API:
> `python agent.py --offline-test-data --no-llm --dry-run`

## Current architecture (context)

```
agent.py                 orchestrator (3 stages, CLI flags: --dry-run --no-llm --offline-test-data)
stages/discover.py       Stage 1: scrape 4 sources → dedupe → age filter → location filter → A+B relevance prefilter
stages/score.py          Stage 2: LLM scores every job 1–5★ → priority P1/P2/P3/skip; cover letter for P1
stages/sheets.py         Stage 3: append P1/P2/P3 rows to Google Sheet (dedup by URL against column E)
config/searches.yaml     jobspy search terms + web3.career tags + remoteok tags
config/profile.json      candidate profile used in prompts
run_agent.sh             launchd entry point (daily 8 AM), logs to agent.log
```

Sources: (1) python-jobspy → LinkedIn+Indeed for USA/India/UAE, (2) web3.career HTML
scrape (9 tag pages × 3 pages), (3) RemoteOK JSON API, (4) CryptoJobsList RSS.

---

## Phase 1 — Migrate LLM from Anthropic to OpenAI  (branch: `feat/openai-migration`)

The owner will supply an OpenAI API key. All LLM calls move to the OpenAI API.
**Do not hardcode any key.** Leave `OPENAI_API_KEY=` blank in `.env.example`; the
owner pastes the real key into `.env` manually after merge.

### 1.1 `requirements.txt`
- Remove `anthropic>=0.39.0`.
- Add `openai>=1.50.0`.
- Run `pip install -r requirements.txt` in the venv.

### 1.2 `stages/score.py`
- Replace `import anthropic` with `from openai import OpenAI`.
- Replace module constants:
  ```python
  MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")   # cheap; owner may switch to gpt-5-mini via env
  ```
  (add `import os`). Keep `MAX_TOKENS`, `COVER_MAX_TOKENS`, `DESC_CHARS` unchanged.
- In `score_jobs()`: build the client as
  `client = OpenAI(api_key=api_key) if api_key else OpenAI()`.
- Replace both `client.messages.create(...)` calls with Chat Completions:
  ```python
  resp = client.chat.completions.create(
      model=MODEL,
      max_tokens=MAX_TOKENS,            # or COVER_MAX_TOKENS for the cover letter
      messages=[{"role": "user", "content": prompt}],
  )
  text = resp.choices[0].message.content.strip()
  ```
- For the score call, additionally pass `response_format={"type": "json_object"}`
  so the JSON parse never sees markdown fences. Keep the existing ```-stripping
  fallback anyway (defensive).
- Prompt changes to `SCORE_PROMPT` (two edits, nothing else):
  1. Since json_object mode requires the word "JSON" in the prompt, change the last
     line to: `Return ONLY this JSON: {{"score":<1-5>,"reason":"<max 15 words>"}}`.
  2. **Location eligibility (critical):** the candidate lives in India and wants
     REMOTE-ONLY roles — fully remote jobs workable FROM India, whether the company
     is Indian or foreign. He does not want onsite or hybrid roles anywhere,
     **including India**, and cannot relocate.
     Add this rule line to the prompt before the Return line:
     `Candidate is in India and wants fully-remote roles only (workable from India). Score 1 if job is onsite or hybrid anywhere (including India), or requires US/EU/UAE work authorization, citizenship, or residency ("US only", "must be located in the US", "EST hours onsite", etc). Remote-from-anywhere and remote-in-India jobs are fine.`
- Add basic resilience: wrap each API call with 3 retries and exponential backoff
  (1s, 2s, 4s) on `openai.RateLimitError` and `openai.APIStatusError` (5xx only).
  A small helper `_chat(client, prompt, max_tokens, json_mode=False)` used by both
  the scorer and the cover-letter generator keeps this in one place.

### 1.3 `agent.py`
- Replace `api_key = os.getenv("ANTHROPIC_API_KEY")` with `os.getenv("OPENAI_API_KEY")`
  and update the error message.

### 1.4 Config/docs
- `.env.example`: replace the `ANTHROPIC_API_KEY` block with:
  ```
  # OpenAI API key — https://platform.openai.com/api-keys
  OPENAI_API_KEY=
  # Optional: override the model (default gpt-4o-mini)
  OPENAI_MODEL=
  ```
- Update `README.md` and `AGENT.md`: every mention of Anthropic/claude-haiku/
  ANTHROPIC_API_KEY becomes OpenAI/OPENAI_API_KEY, and update the cost note
  (gpt-4o-mini is ~$0.15/M input, $0.60/M output — a full run stays ≲ $0.05).
- Do NOT edit `.env` (owner-managed).

### 1.5 Model tiering (follow-up — ride along with any later phase's PR)
Scoring and cover letters have different quality needs. Split the model config:
- `OPENAI_SCORE_MODEL` (default `gpt-4o-mini`) — bulk 1–5 classification, cheap tier is fine.
- `OPENAI_COVER_MODEL` (default `gpt-5.1`; verify the exact current model id at
  implementation time) — cover letters are recruiter-facing, only a few per run,
  so use the best available model. Note: newer models may require
  `max_completion_tokens` instead of `max_tokens` in Chat Completions — handle
  both in `_chat` (try `max_completion_tokens`, fall back on a 400 mentioning it).
- Keep `OPENAI_MODEL` as a global override for both if set.
- Raise cover-letter input quality: pass up to 1500 chars of description (new
  `COVER_DESC_CHARS = 1500`, scoring keeps `DESC_CHARS = 300`) and include 2–3
  `resume_bullets` highlights from `config/profile.json` in `COVER_LETTER_PROMPT`
  so letters cite something concrete instead of generic filler. Bump
  `COVER_MAX_TOKENS` to 400.
- Update `.env.example` and README env-var table.

### Acceptance criteria
- `python agent.py --offline-test-data --no-llm --dry-run` runs end-to-end with exit 0.
- `grep -ri anthropic --include='*.py' .` (excluding venv) returns nothing.
- With `OPENAI_API_KEY` unset and no `--no-llm`, the agent exits with a clear error.
- `python agent.py --offline-test-data --dry-run` (owner runs this with a real key
  post-merge) scores the 3 sample jobs and produces a cover letter for the P1 job.

---

## Phase 2 — Location column in the sheet  (branch: `feat/location-column`)

Jobs already carry a `location` field from Stage 1 (`_normalize_job`), it is just
never written to the sheet. Add it as **column D** (after Company).

### 2.1 New layout (12 columns, A–L)
```
A Priority | B Job Title | C Company | D Location | E Source | F Job URL
G AI Score | H Match Reason | I Cover Letter | J Date Posted | K Date Found | L Status
```

### 2.2 `stages/sheets.py`
- Update `HEADER` to the layout above.
- `_existing_urls`: read range `F:F` instead of `E:E`.
- In `push_to_sheets`, build the row with `job.get("location", "")` in position 4;
  if location is empty and `job.get("is_remote")` is true, write `"Remote"` instead
  of blank. Update the append range to `A:L`.
- Update the module docstring column map.
- **Header-shape guard:** in `_ensure_header`, if a header row exists but
  `header_row[0][:6]` does not end with `"Job URL"` at index 5 (i.e. the sheet is
  still the old 11-column layout), log an error telling the operator to run the
  migration script, and raise `RuntimeError` — do not append rows into a
  misaligned sheet.

### 2.3 One-time migration script `migrate_sheet_location.py` (repo root)
- Loads `.env`, connects with `credentials.json` (same as sheets.py).
- If the current header already has `Location` in column D → print "already migrated", exit 0.
- Otherwise use `spreadsheets().batchUpdate` with an `insertDimension` request to
  insert one column at index 3 (0-based) of Sheet1, then write the header cell
  `Sheet1!D1 = "Location"`. Existing rows get an empty Location cell — that is fine.
- Print row/column counts before and after.
- Add a short "Migration" section to README telling the operator to run
  `python migrate_sheet_location.py` once after deploying this PR.

### 2.4 `rebuild_sheet.py` and `read_sheet.py`
- Both scripts reference the column layout — update them to the 12-column layout
  (inspect them first; keep their behavior otherwise identical).

### Acceptance criteria
- `python agent.py --offline-test-data --no-llm --dry-run` exits 0.
- Unit-style check (can be a short `tests/test_sheets_rows.py` with a fake job dict,
  no network): the row built for a job has length 12 and `row[3]` == the job's
  location, `row[5]` == URL.
- Migration script is idempotent (running twice is safe).

---

## Phase 3 — Freshness: stop old/expired jobs  (branch: `feat/freshness-filter`)

Problem today: sources without dates (CryptoJobsList RSS, most web3.career rows,
RemoteOK partially) bypass the age filter via `_date_known=False`, and
`_filter_recent` also keeps jobs whose date fails to parse. Old and even expired
listings end up in the sheet.

### 3.1 Tighten the age filter (`stages/discover.py`)
- `_filter_recent`: on date-parse failure, treat as unknown (do NOT auto-keep known-date jobs with garbage dates; route them through the unknown-date policy below).
- New config keys in `searches.yaml` (with defaults in code):
  ```yaml
  niche_sources_max_age_hours: 336   # tighten 720 → 14 days
  unknown_date_policy: keep          # keep | drop
  ```
  Apply `unknown_date_policy` in `_filter_recent`: when `drop`, jobs with unknown
  dates are removed. Default stays `keep` (CryptoJobsList would otherwise vanish),
  but the knob must exist.

### 3.2 Recover real dates where possible
- **web3.career**: the `<time datetime=...>` parse in `_parse_web3career_page`
  already exists — verify against the live page structure (fetch one page during
  development and log how many rows yielded a date). If the selector is stale, fix it.
  Rows with a recovered date must set `_date_known=True` so the niche age window
  applies to them.
- **CryptoJobsList RSS**: `entry.published_parsed` is already read; verify whether
  the feed actually provides it now. If it does, these become dated jobs too.

### 3.3 Expired-listing check (post-scoring, cheap)
New module `stages/liveness.py`:
- `def check_alive(job: dict, timeout: int = 10) -> bool`
- Only called for jobs that will be pushed (priority P1/P2/P3) **and** whose source
  is `linkedin` or `indeed` (niche boards rarely 404). Cap at 40 checks per run.
- Logic: `GET` the job URL with the existing browser UA header, `allow_redirects=True`.
  - HTTP 404/410 → dead.
  - LinkedIn: page text contains "No longer accepting applications" → dead.
  - Indeed: page text contains "This job has expired" → dead.
  - Any network error / timeout / 403 (bot-block) → assume alive (never drop a job
    because *we* got blocked).
- 0.5 s sleep between checks.
- Wire into `agent.py` between Stage 2 and Stage 3: drop dead jobs, log
  `Liveness: X checked, Y dead, Z pushed`.
- Add CLI flag `--no-liveness` to skip (for fast local runs) and skip it
  automatically in `--dry-run`.

### 3.4 Remote-only eligibility hardening (`stages/discover.py`)

The candidate is India-based and wants **fully remote roles only** (workable from
India). Onsite/hybrid roles are unwanted everywhere — including India. The USA/UAE
entries in `searches.yaml` exist ONLY to surface remote-from-anywhere jobs at
foreign companies. `_passes_location` currently keeps any job with a "remote"
mention or an unknown location, AND keeps India onsite jobs — both too loose.
Harden it:

- **Restrictive-remote detection:** many "remote" US jobs are US-only. In
  `_passes_location`, before returning `remote_flag`/`remote_text`, scan the first
  ~800 chars of the description for restriction phrases and DROP on match:
  `"us only"`, `"u.s. only"`, `"usa only"`, `"us-based"`, `"us based"`,
  `"located in the us"`, `"located in the united states"`,
  `"authorized to work in the us"`, `"us work authorization"`,
  `"us citizen"`, `"green card"`, `"w2 only"`, `"within the united states"`,
  `"eu only"`, `"europe only"`, `"uk only"`, `"emea only"`,
  `"north america only"`, `"americas only"`, `"must be based in"` (unless followed
  within 40 chars by "india"). Return reason `restricted_remote:<phrase>`.
- **Onsite/hybrid anywhere:** if the description or title contains `"onsite"`,
  `"on-site"`, `"in office"`, `"in-office"`, or `"hybrid"` and there is no clear
  fully-remote signal (`"fully remote"`, `"100% remote"`, `"remote-first"`,
  `is_remote` flag), drop it (reason `onsite_or_hybrid`) — **India offices
  included**. A job whose `location` names a city with no remote signal at all is
  also dropped (this replaces the old rule that kept India-located onsite jobs).
- Keep truly unknown locations (niche remote boards carry no location and are
  remote by nature).
- Log dropped-job counts per reason so the effect is visible in `agent.log`.
- These phrase lists must live as module-level constants (like `_INDIA_TERMS`)
  so they're easy to extend.

### 3.5 Sheet-aware dedup BEFORE scoring (cost saver)
- In `agent.py`, after Stage 1 and before Stage 2: if a sheet is configured and not
  `--dry-run`, fetch `_existing_urls` (export it properly from `stages/sheets.py`,
  e.g. a public `get_existing_urls(sheet_id)` helper) and drop already-tracked URLs
  from `jobs` before scoring. Log how many were skipped. This avoids paying the LLM
  to re-score jobs that are already in the sheet every single day.

### Acceptance criteria
- Offline run still exits 0.
- With `unknown_date_policy: drop` set temporarily, a live discover run keeps only
  dated jobs (verify via the `generated/discovered_jobs_filtered_*.json` artifact).
- `check_alive` has a tiny unit test with `requests` monkeypatched (404 → False,
  timeout → True).
- Unit tests for `_passes_location` (no network): a job with description containing
  "remote — US only" is dropped; "onsite, Dubai" is dropped; "hybrid, Bangalore"
  is dropped (remote-only policy — India offices are NOT acceptable); "fully
  remote, work from anywhere" is kept; a niche-board job with empty location is kept.
- A repeat live run scores ~0 already-seen jobs (check the "skipped (already in
  sheet)" log line).

---

## Phase 4 — Scraper robustness & coverage  (branch: `feat/scraper-improvements`)

### 4.1 Shared HTTP hygiene (`stages/discover.py`)
- One `requests.Session` reused across web3.career/RemoteOK, with
  `Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503])`
  via `HTTPAdapter`.
- Per-source try/except already exists — keep, but add a per-source summary dict
  `{source: {fetched, kept_after_age, errors}}` logged at the end of Stage 1 so a
  silently dying source is visible in `agent.log`.

### 4.2 web3.career description enrichment
- Rows currently get only `Tags: ... Location: ...` as description — weak input for
  scoring. After the prefilter (so only ~relevant jobs), fetch the job detail page
  for **web3career jobs only** (cap 25/run, 1 s sleep) and replace `description`
  with the first ~1500 chars of the posting body. Best-effort: on any error keep
  the tag-based description.

### 4.3 New/rebalanced sources
Reminder: the candidate is India-based and remote-only. Every source added here
must flow through `_normalize_job` and the Phase 3.4 remote-only eligibility
filter; onsite-only boards must not be added. Target roles for all new sources:
**senior backend engineer** and **senior blockchain/web3 engineer**.

Each new scraper follows the existing pattern in `stages/discover.py`: its own
`scrape_<source>()` function, module-level constants for URLs/tags, per-source
try/except, results wired into `discover_jobs()` with a log line, and config
knobs in `searches.yaml`.

**4.3a — jobspy extensions (existing dependency, cheapest wins first)**
- Add `zip_recruiter` and `google` to the jobspy `sites` lists in
  `config/searches.yaml` for the USA searches (`google` needs
  `google_search_term` — set it to `"<term> remote jobs"` in `scrape_jobspy` when
  the site list contains google). Keep `is_remote=True` on all jobspy calls
  (already the case — do not remove it). Try `glassdoor` on one search too; if it
  is consistently blocked, leave it out and note that in the PR.
- Add two new searches to `searches.yaml`:
  `"senior backend engineer"` and `"senior blockchain engineer"`
  (locations USA + India, sites as above, `hours_old: 48`, `results_per_site: 15`).

**4.3b — Remotive (free public JSON API, remote-only by definition)**
- `GET https://remotive.com/api/remote-jobs?search=<term>` for terms
  `golang`, `blockchain`, `solidity`, `backend engineer` (configurable as
  `remotive_terms` in `searches.yaml`).
- Response fields map cleanly: `title`, `company_name`, `url`,
  `description` (HTML — strip tags with BeautifulSoup), `publication_date`
  (real date → `_date_known=True`), `candidate_required_location`
  (→ `location`; this is where "USA Only" vs "Worldwide" shows up, so the Phase
  3.4 filter gets real signal). `source="remotive"`.

**4.3c — WeWorkRemotely (RSS, remote-only by definition)**
- Parse `https://weworkremotely.com/categories/remote-programming-jobs.rss` and
  `https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss`
  with the already-installed `feedparser` (same pattern as `scrape_crypto_rss`).
  Entries include title (`Company: Role` format — split on first `: `), link,
  summary, and published date. Region restrictions appear in the entry body
  (e.g. "Region: USA Only") — the Phase 3.4 filter handles them; make sure the
  region line survives into `description`. `source="weworkremotely"`.

**4.3d — Wellfound (best-effort ONLY — likely blocked)**
- Wellfound (ex-AngelList) has no public API and sits behind aggressive
  Cloudflare/DataDome bot protection; python-jobspy does not support it.
  Time-box this to ~1 hour: try their job-search URL with the shared session
  and realistic headers for role slugs `blockchain-engineer` and
  `backend-engineer` filtered to remote. If responses are challenge pages or
  403s, **do not** add workarounds (no headless browsers, no CAPTCHA/bot-evasion
  services) — drop it and record the finding in the PR description. If a
  server-rendered page or JSON endpoint works, implement `scrape_wellfound()`
  with the standard pattern, capped politeness (1 req/s), `source="wellfound"`.

**4.3e — Greenhouse/Lever company boards (most reliable source of all)**
Many top web3/backend companies host jobs on Greenhouse or Lever, which expose
free, stable, official JSON endpoints with real dates — no scraping fragility:
- Greenhouse: `GET https://boards-api.greenhouse.io/v1/boards/<board>/jobs?content=true`
  → `jobs[]` with `title`, `absolute_url`, `location.name`, `updated_at`, `content`.
- Lever: `GET https://api.lever.co/v0/postings/<org>?mode=json`
  → list with `text` (title), `hostedUrl`, `categories.location`, `createdAt` (ms
  epoch), `descriptionPlain`.
- New `searches.yaml` section (executor: verify each slug resolves before
  committing; drop dead ones and say so in the PR):
  ```yaml
  greenhouse_boards: [chainlink, alchemy, ondofinance, offchainlabs, xai]
  lever_orgs: [ledger, kraken, matterlabs]
  ```
- One `scrape_company_boards()` function handling both; `source="greenhouse"` /
  `"lever"`. All jobs go through the normal prefilter + remote-only filter, so
  non-engineering and onsite postings from these boards are dropped automatically.

**Rebalance existing niche sources**
- Add remoteok tags `ethereum`, `rust`, `backend` to `searches.yaml`.
- Verify each new source live once and record per-source counts in the PR
  description (fetched / kept after filters).

### 4.4 Operational hygiene
- `agent.log` is 9 MB and grows forever. In `setup_logging` switch the file handler
  to `logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3)`.
- `generated/` has ~950 files. Add a cleanup at the start of `run()`: delete
  artifacts older than 14 days (glob `generated/*.json` / `*.txt`, check mtime).

### Acceptance criteria
- Offline run exits 0.
- One live run completes with the per-source summary visible in the log and no
  unhandled exceptions; attach the summary to the PR description.
- Log file rotates (verify handler config; no need to actually hit 2 MB).

---

## Phase 5 (optional, last) — Telegram notification  (branch: `feat/telegram-notify`)

After a successful Sheets push, send one Telegram message via bot API:
`POST https://api.telegram.org/bot<TOKEN>/sendMessage` with a summary like
`Job agent: 12 new jobs (P1=3 P2=5 P3=4) → sheet link`. Config via
`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` in `.env` (add to `.env.example`, blank).
Silently skip if unset. Best-effort: failures are logged, never fatal.

---

## PR conventions (all phases)

- Base branch: `main`. One PR per phase, titled `Phase N: <name>`.
- PR description must include: what changed, how it was tested (paste the
  acceptance-criteria command outputs), and any live-run stats.
- Keep diffs minimal — no reformatting of untouched code, match existing style
  (logging via module logger, defensive try/except around network calls).
- Update `README.md`/`AGENT.md` in the same PR whenever behavior or env vars change.
