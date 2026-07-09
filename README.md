# Job Hunt Agent

An AI-powered job hunting agent that scrapes jobs from multiple platforms, scores them against your profile using OpenAI, generates tailored resumes/cover letters, publishes them to Google Docs, and tracks everything in a Google Sheet.

Default model: `gpt-4o-mini` at about $0.15/M input tokens and $0.60/M output tokens. A full run stays ≲ $0.05.

## Quick Start

### 1. Clone and install

```bash
git clone <your-repo-url>
cd job-hunt-agent
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Get your OpenAI API key

1. Go to [platform.openai.com/api-keys](https://platform.openai.com/api-keys)
2. Sign up or log in
3. Go to **API Keys** → **Create Key**
4. Copy the key

### 3. Set up Google APIs (Sheets + Docs)

This is a one-time setup to let the agent write to your Google Sheet and create Google Docs.

**A. Create a Google Cloud project:**

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Click **Select a project** → **New Project** → name it "job-hunt-agent" → **Create**
3. Make sure your new project is selected in the top bar

**B. Enable the APIs:**

1. Go to **APIs & Services** → **Library**
2. Search for "Google Sheets API" → click it → **Enable**
3. Search for "Google Docs API" → click it → **Enable**
4. Search for "Google Drive API" → click it → **Enable**

**C. Create a Service Account:**

1. Go to **APIs & Services** → **Credentials**
2. Click **+ CREATE CREDENTIALS** → **Service Account**
3. Name: "job-hunt-agent" → **Create and Continue**
4. Role: **Editor** → **Continue** → **Done**
5. Click on the service account you just created
6. Go to **Keys** tab → **Add Key** → **Create New Key** → **JSON** → **Create**
7. A `credentials.json` file will download — move it to the `job-hunt-agent/` folder

**D. Create and share your Google Sheet:**

1. Create a new Google Sheet at [sheets.google.com](https://sheets.google.com)
2. Name it "Job Hunt Tracker" (or whatever you like)
3. Copy the Sheet ID from the URL: `https://docs.google.com/spreadsheets/d/SHEET_ID_HERE/edit`
4. Click **Share** → paste your service account email (found in `credentials.json` under `client_email`, looks like `job-hunt-agent@project.iam.gserviceaccount.com`)
5. Give it **Editor** access → **Send**

### 4. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:

```
OPENAI_API_KEY=sk-your-key-here
# Optional: override the model (default gpt-4o-mini)
OPENAI_MODEL=
GOOGLE_SHEET_ID=your-sheet-id-here
```

### 5. Customize your profile

Edit `config/profile.json` with your details (already pre-filled — review and tweak as needed).

Edit `config/searches.yaml` to add or modify search terms.

### 6. Run it

**Dry run** (scrapes and scores, but does not write to Sheets/Docs):

```bash
python agent.py --dry-run
```

**Full run:**

```bash
python agent.py
```

**Next batch of 10 docs (jobs 11-20 from P1/P2 pool):**

```bash
python agent.py --top-n 10 --offset 10
```

**Offline smoke test (no scraping, no LLM API calls):**

```bash
python agent.py --dry-run --no-llm --offline-test-data
```

**Retry Google Docs publish for an existing batch (no LLM calls):**

```bash
# Plan only (no Google API calls)
python retry_docs_publish.py --top-n 10 --offset 0 --dry-run

# Publish docs and backfill URL columns in sheet
python retry_docs_publish.py --top-n 10 --offset 0 --update-sheet
```

### 7. Verify Phase 1 (optional)

If you want to test that job scraping works before running the full agent:

```bash
python verify_jobspy.py
```

## GitHub Actions Setup (Daily Automation)

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit: job hunt agent"
git remote add origin <your-repo-url>
git push -u origin main
```

### 2. Add GitHub Secrets

Go to your repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

Add these three secrets:

| Secret Name | Value |
|---|---|
| `OPENAI_API_KEY` | Your OpenAI API key |
| `GOOGLE_SHEET_ID` | Your Google Sheet ID |
| `GOOGLE_CREDENTIALS_JSON` | Base64-encoded credentials.json (see below) |

**To base64-encode your credentials.json:**

```bash
# macOS/Linux
base64 -i credentials.json | tr -d '\n'

# Windows PowerShell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("credentials.json"))
```

Copy the full output and paste it as the `GOOGLE_CREDENTIALS_JSON` secret.

### 3. Verify the workflow

- The agent runs automatically at 7am UTC daily
- You can trigger it manually: repo → **Actions** → **Daily Job Hunt** → **Run workflow**
- Cover letters are uploaded as artifacts in each run
- Check the agent log artifact for debugging

## Project Structure

```
job-hunt-agent/
├── agent.py              # Main orchestrator
├── config/
│   ├── profile.json      # Your skills, title, preferences
│   └── searches.yaml     # Search terms + filters
├── stages/
│   ├── discover.py       # Job scraping (JobSpy + APIs + RSS)
│   ├── score.py          # AI scoring via OpenAI
│   ├── generate_docs.py  # Tailored resume + cover letter generation
│   ├── google_docs.py    # Publish generated docs to Google Docs
│   └── sheets.py         # Google Sheets integration
├── .env.example          # Environment variable template
├── requirements.txt      # Python dependencies
├── verify_jobspy.py      # Phase 1 verification script
├── AGENT.md              # Detailed technical documentation
└── .github/workflows/
    └── daily_run.yml     # GitHub Actions cron schedule
```

## Troubleshooting

**"No jobs found"** — LinkedIn and Indeed rate-limit aggressively. Try reducing `results_per_site` in `searches.yaml` or removing `linkedin` from sites temporarily.

**"OPENAI_API_KEY not set"** — Make sure your `.env` file exists and contains the key, or set it as an environment variable.

**"credentials.json not found"** — Download it from Google Cloud Console (see step 3 above) and place it in the project root.

**Google Sheets "permission denied"** — Make sure you shared the sheet with the service account email from `credentials.json`.
