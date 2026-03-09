"""
Stage 2: AI Scoring

Scores every job 1-5 stars using claude-haiku (cheapest model).
Output per job: score + one-sentence reason. That's it.
NO cover letters, NO resumes generated here — that's Stage 3.

Cost: ~80 input tokens + ~30 output tokens per job via haiku.
~85 jobs = ~$0.01 per full run.
"""

import json
import logging
import re
import time

import anthropic

logger = logging.getLogger(__name__)

MODEL      = "claude-haiku-4-5-20251001"
MAX_TOKENS = 60   # score JSON is tiny: {"score":5,"reason":"...20 words..."}

SCORE_PROMPT = """\
You are a strict job-fit evaluator. Score how well this candidate fits the job.

Candidate:
Name: {name} | Title: {current_title} | Experience: {experience_years} years
Core skills: {skills}
Preferred roles: {preferred_roles}

IMPORTANT:
- Candidate is a strong backend engineer (Golang) AND blockchain engineer — both are genuine skills
- Pure Golang/backend role = good fit even without blockchain
- Blockchain/web3/DeFi/smart contract role = great fit
- Penalise only if role requires completely different primary stack (PHP, Java, Ruby, .NET, mobile, frontend, ML/AI)
- Penalise if role is management, sales, design, or non-engineering

Job:
Title: {title}
Company: {company}
Description: {description}

Return ONLY this JSON, nothing else:
{{"score": <1-5>, "reason": "<one sentence, max 20 words>"}}

5=near-perfect match | 4=strong, minor gaps | 3=partial | 2=weak | 1=not relevant
Score 4+ only if candidate genuinely has the core skills required."""


def _slim(profile: dict) -> dict:
    return {
        "name": profile.get("name", ""),
        "current_title": profile.get("current_title", ""),
        "experience_years": profile.get("experience_years", ""),
        "skills": ", ".join(profile.get("skills", [])[:15]),
        "preferred_roles": ", ".join(profile.get("preferred_roles", [])[:6]),
    }


def _to_priority(score: int) -> str:
    return {5: "P1", 4: "P2", 3: "P3"}.get(score, "skip")


def _heuristic_score(job: dict, profile: dict) -> tuple[int, str]:
    """
    Offline deterministic fallback scoring used when LLM calls are disabled.
    """
    title = (job.get("title") or "").lower()
    desc = (job.get("description") or "").lower()[:1200]
    text = f"{title} {desc}"

    non_fit_patterns = [
        r"\bjunior\b", r"\bintern\b", r"\bprincipal\b", r"\bstaff\b",
        r"\bmanager\b", r"\bdirector\b", r"\bvp\b", r"\bhead of\b",
        r"\bsales\b", r"\bmarketing\b", r"\bdesigner\b", r"\bml engineer\b",
        r"\bdata scientist\b", r"\bjava developer\b", r"\bphp developer\b",
        r"\bruby developer\b", r"\bfront.?end\b", r"\bmobile\b",
    ]
    if any(re.search(p, text) for p in non_fit_patterns):
        return 1, "Filtered by role/seniority/stack mismatch patterns."

    role_signals = [
        "golang", "go backend", "backend engineer", "backend developer",
        "blockchain", "web3", "defi", "smart contract", "solidity",
        "protocol engineer", "evm", "l2", "rollup", "foundry", "hardhat",
    ]
    score_hits = sum(1 for s in role_signals if s in text)

    preferred_roles = [r.lower() for r in profile.get("preferred_roles", [])]
    preferred_hit = any(r and r in text for r in preferred_roles[:8])

    if score_hits >= 6:
        score = 5
    elif score_hits >= 3:
        score = 4
    elif score_hits >= 1 or preferred_hit:
        score = 3
    else:
        score = 2

    reason = f"Heuristic fit based on {score_hits} role/domain keyword matches."
    return score, reason


def score_jobs(
    jobs: list[dict],
    profile: dict,
    api_key: str | None = None,
    use_llm: bool = True,
) -> list[dict]:
    """
    Score all jobs. Returns all jobs enriched with:
      ai_score (1-5), match_reason (str), priority (P1/P2/P3/skip)
    No cover letters or resumes — those are generated separately in Stage 3.
    """
    client = None
    if use_llm:
        client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    slim = _slim(profile)
    scored = []
    errors = 0

    if use_llm:
        logger.info("Scoring %d jobs with %s...", len(jobs), MODEL)
    else:
        logger.info("Scoring %d jobs with offline heuristic mode (no LLM API calls)...", len(jobs))

    for i, job in enumerate(jobs):
        logger.info("[%d/%d] %s @ %s", i + 1, len(jobs), job["title"], job["company"])

        try:
            if use_llm:
                prompt = SCORE_PROMPT.format(
                    name=slim["name"],
                    current_title=slim["current_title"],
                    experience_years=slim["experience_years"],
                    skills=slim["skills"],
                    preferred_roles=slim["preferred_roles"],
                    title=job["title"],
                    company=job["company"],
                    description=job.get("description", "")[:600],
                )
                resp = client.messages.create(
                    model=MODEL,
                    max_tokens=MAX_TOKENS,
                    messages=[{"role": "user", "content": prompt}],
                )
                text = resp.content[0].text.strip()
                if text.startswith("```"):
                    text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                data = json.loads(text)
                score = max(1, min(5, int(data.get("score", 1))))
                reason = str(data.get("reason", ""))[:150]
            else:
                score, reason = _heuristic_score(job, profile)
        except Exception as e:
            logger.warning("Score failed for '%s': %s", job["title"], e)
            errors += 1
            continue

        job["ai_score"]     = score
        job["match_reason"] = reason
        job["priority"]     = _to_priority(score)
        job["cover_letter"] = ""   # filled later in Stage 3 if requested
        job["resume"]       = ""   # filled later in Stage 3 if requested

        logger.info("  %s (%d★) — %s", job["priority"], score, reason[:70])
        scored.append(job)

        if use_llm and i < len(jobs) - 1:
            time.sleep(0.3)

    p1 = sum(1 for j in scored if j["priority"] == "P1")
    p2 = sum(1 for j in scored if j["priority"] == "P2")
    p3 = sum(1 for j in scored if j["priority"] == "P3")
    logger.info(
        "Scoring done: %d scored, %d errors | P1=%d P2=%d P3=%d skip=%d",
        len(scored), errors, p1, p2, p3, len(scored) - p1 - p2 - p3,
    )
    return scored
