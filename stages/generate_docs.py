"""
Stage 3: Document Generation

Generates BOTH a tailored resume AND cover letter for each job.
Called only for top N jobs (default 10) — NOT for all scored jobs.

Two entry points:
  generate_docs(jobs, profile, top_n=10)  — daily pipeline, top N by score
  generate_for_job(job, profile)          — manual mode, single job on demand

Cost per job: 2 haiku calls (~500 input + ~400 output tokens each) = ~$0.006/job
10 jobs = ~$0.06 per daily run.
"""

import logging
import os
import re
import time

import anthropic

logger = logging.getLogger(__name__)

GENERATED_DIR  = "generated"
RESUMES_DIR    = os.path.join(GENERATED_DIR, "resumes")
COVERS_DIR     = os.path.join(GENERATED_DIR, "cover_letters")

MODEL      = "claude-haiku-4-5-20251001"

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

COVER_PROMPT = """\
Write a concise, professional cover letter for this job application.

Candidate:
Name: {name}
Title: {current_title}, {experience_years} years experience
Summary: {summary}
Key skills: {skills}

Job:
Title: {title}
Company: {company}
Description: {description}

Rules:
- 3 short paragraphs, max 180 words total
- Para 1: why this specific role/company excites you (1-2 sentences, be specific)
- Para 2: your 2-3 most relevant skills/achievements for THIS job specifically
- Para 3: one-sentence call to action
- Address to "Hiring Manager"
- No filler phrases like "I am writing to express my interest"
- No subject line, no JSON — just the letter text"""

RESUME_PROMPT = """\
Tailor this candidate's resume bullets for the specific job below.
Reorder and rewrite bullets to emphasise the most relevant experience first.
Do NOT invent experience. Only use what's provided.

Candidate master resume:
{master_resume}

Job to tailor for:
Title: {title}
Company: {company}
Description: {description}

Return a plain-text resume in this exact format:
{name}
{contact}

SUMMARY
[2-sentence tailored summary emphasising match with this specific role]

EXPERIENCE
[reordered/rewritten bullets — keep all jobs, rewrite bullets to highlight relevance]

SKILLS
[reorder skills list to put most relevant to this job first]

EDUCATION
{education}

Keep it to one page worth of text. No JSON, no markdown, just plain text."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_name(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "_", text)
    return text[:40]


def _call(client: anthropic.Anthropic, prompt: str, max_tokens: int) -> str:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text.strip()


def _build_master_resume_text(profile: dict) -> str:
    """Convert profile.json resume_bullets into readable text for the prompt."""
    rb = profile.get("resume_bullets", {})
    lines = []
    for exp in rb.get("experience", []):
        lines.append(f"{exp['title']} @ {exp['company']} ({exp['period']})")
        for b in exp.get("bullets", []):
            lines.append(f"  - {b}")
        lines.append("")
    return "\n".join(lines)


def _build_contact(profile: dict) -> str:
    contact = profile.get("resume_bullets", {}).get("contact", {})
    parts = [v for v in contact.values() if v]
    return " | ".join(parts)


# ---------------------------------------------------------------------------
# Core generation
# ---------------------------------------------------------------------------

def generate_for_job(job: dict, profile: dict, api_key: str | None = None) -> dict:
    """
    Generate cover letter + tailored resume for a single job.
    Returns the job dict enriched with 'cover_letter' and 'resume' keys.
    Also saves both files to generated/cover_letters/ and generated/resumes/
    """
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    os.makedirs(COVERS_DIR, exist_ok=True)
    os.makedirs(RESUMES_DIR, exist_ok=True)

    company  = _safe_name(job.get("company", "company"))
    title    = _safe_name(job.get("title", "role"))
    desc     = job.get("description", "")[:1200]

    # --- Cover letter ---
    logger.info("  Generating cover letter for %s @ %s...", job["title"], job["company"])
    cover_prompt = COVER_PROMPT.format(
        name=profile.get("name", ""),
        current_title=profile.get("current_title", ""),
        experience_years=profile.get("experience_years", ""),
        summary=profile.get("summary", "")[:300],
        skills=", ".join(profile.get("skills", [])[:12]),
        title=job["title"],
        company=job["company"],
        description=desc,
    )
    cover_text = _call(client, cover_prompt, max_tokens=300)
    time.sleep(0.3)

    # --- Tailored resume ---
    logger.info("  Generating resume for %s @ %s...", job["title"], job["company"])
    resume_prompt = RESUME_PROMPT.format(
        master_resume=_build_master_resume_text(profile),
        title=job["title"],
        company=job["company"],
        description=desc,
        name=profile.get("name", ""),
        contact=_build_contact(profile),
        education=profile.get("resume_bullets", {}).get("education", ""),
    )
    resume_text = _call(client, resume_prompt, max_tokens=600)

    # --- Save files ---
    cover_path  = os.path.join(COVERS_DIR,  f"cover_{company}_{title}.txt")
    resume_path = os.path.join(RESUMES_DIR, f"resume_{company}_{title}.txt")

    header = (
        f"Position : {job.get('title')}\n"
        f"Company  : {job.get('company')}\n"
        f"Priority : {job.get('priority','?')} ({job.get('ai_score','?')}★)\n"
        f"URL      : {job.get('url')}\n"
        f"{'='*60}\n\n"
    )

    with open(cover_path, "w") as f:
        f.write(header + cover_text)

    with open(resume_path, "w") as f:
        f.write(header + resume_text)

    job["cover_letter"]  = cover_text
    job["resume"]        = resume_text
    job["cover_path"]    = cover_path
    job["resume_path"]   = resume_path

    logger.info("  Saved: %s", cover_path)
    logger.info("  Saved: %s", resume_path)
    return job


# ---------------------------------------------------------------------------
# Batch generation — top N jobs only
# ---------------------------------------------------------------------------

def generate_docs(
    scored_jobs: list[dict],
    profile: dict,
    top_n: int = 10,
    offset: int = 0,
    api_key: str | None = None,
) -> list[dict]:
    """
    Generate resume + cover letter for the top_n highest-scoring jobs only.
    Jobs are expected to be pre-sorted by priority (P1 first).
    Returns the subset that got documents generated.
    """
    # Take top_n from P1 first, then P2 if needed, with offset for "next batch" runs
    pool = [j for j in scored_jobs if j.get("priority") in ("P1", "P2")]
    candidates = pool[offset: offset + top_n]

    if not candidates:
        logger.info("No P1/P2 jobs to generate docs for.")
        return []

    logger.info(
        "Generating docs for %d jobs from P1/P2 pool (offset=%d, pool=%d)...",
        len(candidates), offset, len(pool)
    )

    done = []

    for i, job in enumerate(candidates):
        logger.info("[%d/%d] %s @ %s", i + 1, len(candidates), job["title"], job["company"])
        try:
            generate_for_job(job, profile, api_key=api_key)
            done.append(job)
        except Exception as e:
            logger.error("Doc generation failed for '%s': %s", job["title"], e)
        time.sleep(0.3)

    logger.info("Docs generated: %d cover letters + %d resumes", len(done), len(done))
    return done
