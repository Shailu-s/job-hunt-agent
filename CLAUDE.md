# job-hunt-agent — CLAUDE.md

Daily job-hunt agent for **Shailendra Singh** (Senior Backend & Blockchain Engineer).
Pipeline: Discover (scrapers) → Score + cover letters (OpenAI `gpt-4o-mini`) → push P1/P2/P3 to Google Sheet.

## How it runs (two schedules, both active)

| Runner | Schedule | Config |
|---|---|---|
| GitHub Actions | 8:00 AM IST daily (`30 2 * * *` UTC) | `.github/workflows/daily_run.yml`, secrets: `OPENAI_API_KEY`, `GOOGLE_SHEET_ID`, `GOOGLE_CREDENTIALS_JSON` (base64) |
| Local launchd | 12:00 PM IST daily | `~/Library/LaunchAgents/com.shailendra.jobhuntagent.plist` → `run_agent.sh` |

Running both is intentional: each run dedups against the sheet **before** scoring, so the noon local
run only picks up what the morning GitHub run missed (e.g. if LinkedIn blocks datacenter IPs).
Local logs: `agent.log` (structured) + `cron.log` (stdout/stderr).

## 2026-07-14 incident + fixes (context for future changes)

- **Root cause of hung/slow runs**: the Mac slept through the 8 AM launchd run — the process only
  executed in 2–6 s DarkWake bursts every ~16 min; "connection reset by peer" was TCP dying during
  sleep. Jul 13's run hung for 16 h and blocked launchd.
- `run_agent.sh` now wraps the run in `caffeinate -imsu` + a 45-min watchdog kill. Note:
  caffeinate cannot prevent clamshell sleep on battery — hence the GitHub Actions migration.
- Scoring prompt (`stages/score.py`) explicitly protects Rust roles (Rust is in the profile;
  the model was wrongly skipping Rust jobs as 1★). `DESC_CHARS=600`.
- Removed dead sources: `zip_recruiter` (403s) from `config/searches.yaml`, CryptoJobsList RSS
  (empty feed) from `stages/discover.py`.

## Check-back (due ~2026-07-17)

Verify GitHub Actions is actually working:
1. `gh run list -R Shailu-s/job-hunt-agent --workflow daily_run.yml --limit 5` — runs green?
2. Download a run's `agent-log` artifact and check the Stage 1 source summary — is the
   **linkedin/jobspy** count healthy, or is LinkedIn blocking runner IPs (0 results / 429s)?
3. If LinkedIn is blocked on runners, keep the noon local run as the LinkedIn sweep; otherwise
   consider retiring launchd.

## Search policy (2026-07-17, per Shailendra)

Include backend roles in Go, Python, JavaScript, TypeScript, Node.js, and Rust;
language-flexible SDE roles; blockchain/protocol/security roles; and software-heavy
SRE. Exclude DevOps/cloud/data/AI, pure frontend/mobile, operations-heavy SRE, and
Java/Kotlin/Scala/C#/PHP/Ruby/C++ specialist roles.

Bengaluru, Hyderabad, and Pune onsite/hybrid/remote roles are eligible. Other India
cities require explicit INR 50 LPA. Disclosed compensation must be at least INR 30
LPA in preferred cities or USD 50,000 for foreign remote work. Foreign roles must be
explicitly workable from India.

Deterministic qualification lives in `stages/qualification.py`; AI ranks but cannot
override hard role, geography, or compensation decisions.
Prefer missing a borderline job over pushing a noise row. Stale rows are moved to the
sheet's **Archive** tab. First-party live applications have a 90-day window and
aggregator-only jobs a 14-day window.

New rows use two Sheet lanes: P1/P2 → `Apply now`; P3 and scoring fallbacks → `Review`.

## Conventions

- Never commit `.env`, `credentials.json`, `token.json` (gitignored).
- `config/profile.json` + `config/searches.yaml` drive discovery; `IMPROVEMENT_PLAN.md` holds the
  phased roadmap with acceptance criteria.
- Sister repo: `uma-job-agent` (same architecture, retargeted to Uma Lodhi, 2D animator).
  Changes of this kind should usually be mirrored there.

## Agent skills

### Issue tracker

Issues and PRDs are tracked in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default five-role triage vocabulary. See `docs/agents/triage-labels.md`.

### Domain docs

This is a single-context repository. See `docs/agents/domain.md`.
