# AGENT.md — Technical Documentation & Roadmap

## What This Agent Does

Automated job hunting pipeline that runs daily. Scrapes jobs, scores each one against your
profile with AI, generates a tailored resume + cover letter for only the top 10 matches,
and logs everything to a Google Sheet sorted by priority.

---

## Architecture

```
Stage 1: Discover   — scrape + prefilter          (no API cost)
Stage 2: Score      — OpenAI, score 1-5 + reason  (≲$0.05/run)
Stage 3: Docs       — resume + cover, top 10 only (~$0.06 for 10 jobs)
Stage 4: Sheets     — push all scored jobs         (free)
```

**Cost design — kept minimal intentionally:**
- Scoring uses `gpt-4o-mini` by default, tiny prompts, score+reason only — no docs during scoring
- Documents generated for top 10 jobs only by default (not all P1/P2)
- User can request more: `--top-n 15` or manual mode for individual jobs
- `gpt-4o-mini` is about $0.15/M input tokens and $0.60/M output tokens; a full run stays ≲ $0.05

---

## The 4 Stages

### Stage 1: Discover (`stages/discover.py`)

Sources (all free, no API keys needed):
- **python-jobspy** — LinkedIn + Indeed, multi-region (USA / India / UAE)
- **web3.career** — HTML scrape of filtered pages (solidity, golang, defi, etc.), 3 pages each
- **remoteok.com** — free public JSON API, 30-day window for niche crypto/web3 roles
- **cryptojobslist.com** — RSS feed (no dates — all entries included)

After collecting, runs a two-pass relevance prefilter:
- **Pass A (title blocklist):** drops interns, juniors, staff, managers, sales, designers, fullstack, PHP/Java/Ruby devs, data scientists, DevOps, etc.
- **Pass B (keyword scoring):** requires at least one core-skill signal (golang, solidity, blockchain, defi, evm, web3, smart contract, L2, etc.) in title + first 600 chars of description

Result: ~85 relevant jobs from ~420 raw (78% noise removed before any API calls).

Deduplication is by URL first, then by normalised `title+company` (catches same job scraped
across multiple regions with different URLs).

### Stage 2: Score (`stages/score.py`)

- Model: `gpt-4o-mini` by default (`OPENAI_MODEL` can override it)
- Input: slim profile (name, title, skills, preferred roles) + job title + first 600 chars of description
- Output per job: `score (1-5)` + `reason (1 sentence, ≤20 words)` — nothing else
- **No cover letters or resumes generated here**
- All scored jobs returned (including P3 and skip) so Sheet has full picture

Score scale:
| Score | Priority | Meaning |
|-------|----------|---------|
| 5★ | P1 | Near-perfect: core skills + right seniority + right domain |
| 4★ | P2 | Strong: most skills match, minor gaps |
| 3★ | P3 | Partial: some relevant skills, logged only |
| 1-2★ | skip | Not relevant |

### Stage 3: Generate Docs (`stages/generate_docs.py`)

Two OpenAI calls per job:
1. **Cover letter** — 3 paragraphs, ~180 words, tailored to this specific role
2. **Tailored resume** — reorders and rewrites bullets from `profile.json` master resume
   to emphasise the most relevant experience for this specific job

Files saved to:
```
generated/
├── cover_letters/cover_{company}_{title}.txt
└── resumes/resume_{company}_{title}.txt
```

**Top 10 only by default.** Override: `python agent.py --top-n 15`

For single job on demand: `python manual.py --url "https://..."` (Phase 6)

### Stage 4: Sheets (`stages/sheets.py`)

Pushes ALL scored jobs (P1 + P2 + P3, not skip) to Google Sheet, sorted by priority.

Columns:
| A | B | C | D | E | F | G | H | I | J |
|---|---|---|---|---|---|---|---|---|---|
| Priority | Job Title | Company | Source | Job URL | AI Score | Match Reason | Cover Letter | Date Found | Status |

- Priority column: P1 / P2 / P3 — sort by this to see best jobs first
- Status defaults to "To Apply" — update manually as you apply
- Cover Letter column: truncated preview (full version in generated/cover_letters/)
- Duplicate check by URL before inserting

---

## Running Locally

```bash
# Setup (one time)
cd job-hunt-agent
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in keys

# Daily run — score all, generate docs for top 10, push to Sheets
python agent.py

# Dry run — score only, no docs, no Sheets write
python agent.py --dry-run

# Generate docs for top 15 instead of 10
python agent.py --top-n 15

# Single job on demand (Phase 6 — not yet built)
python manual.py --url "https://jobs.lever.co/uniswap/..."
```

---

## Environment Variables

| Variable | Required | Notes |
|---|---|---|
| `OPENAI_API_KEY` | Yes | platform.openai.com → API Keys |
| `OPENAI_MODEL` | No | Optional model override; defaults to `gpt-4o-mini` |
| `GOOGLE_SHEET_ID` | For Sheets | Long string in Sheet URL |
| `GOOGLE_CREDENTIALS_JSON` | GitHub Actions only | Base64-encoded credentials.json |

Local: put in `.env` file. GitHub Actions: set as repository secrets.

---

## Profile & Resume (`config/profile.json`)

Contains:
- Skills, experience, preferred roles — used for scoring
- `resume_bullets` — master resume bullets used by Stage 3 to generate tailored resumes
  **Update this with your real experience before generating resumes.**
  Contact info (email, GitHub, LinkedIn) is also here.

---

## GitHub Actions (`/.github/workflows/daily_run.yml`)

Runs at 7am UTC daily. Can also be triggered manually from the Actions tab.
Requires secrets: `OPENAI_API_KEY`, `GOOGLE_SHEET_ID`, `GOOGLE_CREDENTIALS_JSON`.

---

## Roadmap (Phases)

### ✅ Phase 1 — Job Discovery (DONE)
- Multi-source scraping: LinkedIn, Indeed, web3.career, remoteok, cryptojobslist
- Multi-region: USA + India + UAE
- A+B relevance prefilter (78% noise removed)
- Title+company deduplication

### ✅ Phase 2 — AI Scoring (DONE)
- 1-5★ scoring with OpenAI
- Priority labels: P1/P2/P3/skip
- Scoring prompt correctly handles Golang-backend + blockchain dual expertise
- Score only — no docs generated during scoring

### ✅ Phase 3 — Document Generation (DONE)
- Resume + cover letter per job (both files)
- Top 10 only by default (configurable via --top-n)
- Resume tailored from master resume bullets in profile.json
- On-demand generation via manual.py (Phase 6)

### ✅ Phase 4 — Google Sheets (DONE)
- Pushes P1/P2/P3 jobs sorted by priority (skip excluded — not worth tracking)
- Columns: Priority | Title | Company | Source | URL | Score | Reason | Cover Letter | Resume | Date | Status
- Header auto-written on first run
- Duplicate prevention by URL (reads column E before inserting)
- Cover letter + resume: 800-char preview in sheet, full files in generated/

### 🔲 Phase 5 — Telegram Notification
- After Sheets push, send message: "X new jobs — Y are P1, Z are P2. Sheet: [link]"
- Free Telegram bot via @BotFather
- Needs: TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID in .env

### 🔲 Phase 6 — Manual Job Link Mode
- `python manual.py --url "https://..."` — fetches JD, scores it, generates resume+cover, pushes to Sheet
- Handles most ATS systems (Lever, Greenhouse, Indeed, LinkedIn)
- Fallback: paste JD text manually if page is JS-only

### 🔲 Phase 7 — Feedback Loop
- "Feedback" column in Sheet: type "good fit" / "bad fit" / "got interview"
- Agent reads feedback on next run, includes in scoring prompt
- Simple but effective — no ML needed

### 🔲 Phase 8 — PDF Output
- Convert .txt resumes to PDF using reportlab or weasyprint
- Do Phase 6 first — validate resume quality before adding formatting

---

## Known Limitations

- **LinkedIn rate limiting:** may block if too many requests. Reduce `results_per_site` if needed.
- **web3.career page 2+ sometimes returns 403:** handled gracefully, falls back to page 1 results.
- **CryptoJobsList RSS has no dates:** all 100 entries always included; relevance filter cleans noise.
- **remoteok posts infrequently:** 30-day window used; ~10-15 relevant jobs per run.
- **JS-rendered job pages in manual mode (Phase 6):** fallback to manual paste if needed.
- **Resume bullets in profile.json are placeholder:** update with your real experience before use.
