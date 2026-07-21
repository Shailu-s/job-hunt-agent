"""
Stage 2: AI Scoring + Cover Letters

Scores every job 1-5 stars using OpenAI.
Output per job: score + one-sentence reason.
For P1 and P2 jobs: also generates a short cover letter (~150 words).

Cost: ~80 input tokens + ~30 output tokens per job for scoring via gpt-4o-mini.
      ~300 tokens per cover letter (P1/P2 only) via gpt-4o-mini.
~85 jobs total = <=$0.05 per full run.
"""

import json
import logging
import os
import re
import time

import openai
from openai import OpenAI

from stages.eligibility import CandidateEligibilityPolicy
from stages.qualification import qualify_job
from stages.industry import industry_track

logger = logging.getLogger(__name__)

MODEL            = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
MAX_TOKENS       = 60    # score JSON: {"score":5,"reason":"...20 words..."}
COVER_MAX_TOKENS = 220   # ~150 words cover letter
DESC_CHARS       = 600   # job description chars sent to AI
COVER_DESC_CHARS = 1500

SCORE_PROMPT = """\
Rank a job that already passed deterministic role, location, and compensation policy.
Candidate: Senior Backend+Blockchain Engineer, 6yrs.
Skills: {skills}
Relevant experience: {evidence}

Job: {title} at {company}
Location: {location_line}
Eligibility: eligible ({eligibility_reason})
Description: {description}

Role family: {role_family}
Rules: 5=excellent evidence-backed fit, 4=strong with minor gaps, 3=worth reviewing, 2=weak, 1=irrelevant.
The candidate can build backend systems in Go, Python, JavaScript, TypeScript, Node.js, and Rust,
and blockchain systems with Solidity, EVM, Geth, P2P, indexers, DeFi, and rollups.
Language-flexible SDE roles are valid. Judge transferable backend/system-design experience, not keyword identity alone.
Eligibility policy: {eligibility_rules}
Do not reconsider deterministic eligibility and do not invent location, salary, or authorization restrictions.

Return ONLY this JSON: {{"score":<1-5>,"reason":"<max 15 words>"}}"""

COVER_LETTER_PROMPT = """\
Cover letter, 3 short paragraphs, max 120 words total.
Candidate: {name}, Senior Backend & Blockchain Engineer, 6+ years Golang+Solidity.
Role: {title} at {company}. {description}
Use this verified experience: {evidence}
Start: "Dear Hiring Manager,". Para1: why this role. Para2: one relevant achievement. Para3: call to action.
End: "Sincerely,\\n{name}". No date. No filler."""


def _slim(profile: dict) -> dict:
    return {
        "name": profile.get("name", ""),
        "current_title": profile.get("current_title", ""),
        "experience_years": profile.get("experience_years", ""),
        "skills": ", ".join(profile.get("skills", [])),
        "preferred_roles": ", ".join(profile.get("preferred_roles", [])[:6]),
    }


_CONTEXT_STOPWORDS = {
    "and", "the", "for", "with", "from", "using", "build", "built",
    "engineer", "engineering", "developer", "senior", "role", "systems",
}
_BASELINE_SKILLS = {
    "golang", "solidity", "typescript", "python", "rust", "grpc",
    "rest apis", "postgresql", "docker", "kubernetes", "aws", "gcp",
    "evm", "smart contracts", "distributed systems",
}


def _tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9+#.-]{3,}", text.lower())
        if token not in _CONTEXT_STOPWORDS
    }


def _candidate_context(profile: dict, job: dict, skill_limit: int = 24) -> dict[str, str]:
    """Select skills and verified resume evidence relevant to one job."""
    job_text = f"{job.get('title', '')} {job.get('description', '')}"
    job_tokens = _tokens(job_text)

    ranked_skills = []
    for index, skill in enumerate(profile.get("skills", [])):
        skill_text = str(skill)
        skill_lower = skill_text.lower()
        overlap = len(_tokens(skill_text) & job_tokens)
        exact = 4 if skill_lower in job_text.lower() else 0
        baseline = 1 if skill_lower in _BASELINE_SKILLS else 0
        ranked_skills.append((exact + overlap + baseline, -index, skill_text))
    ranked_skills.sort(reverse=True)
    skills = [skill for score, _, skill in ranked_skills if score > 0][:skill_limit]

    bullets = []
    for experience in profile.get("resume_bullets", {}).get("experience", []):
        for bullet in experience.get("bullets", []):
            overlap = len(_tokens(str(bullet)) & job_tokens)
            bullets.append((overlap, -len(bullets), str(bullet)))
    bullets.sort(reverse=True)
    evidence = [bullet for _, _, bullet in bullets[:3]]

    return {
        "skills": ", ".join(skills),
        "evidence": " | ".join(evidence),
    }


def _location_line(job: dict) -> str:
    """Location context for the score prompt. Absence of a location must not
    read as non-remote: niche boards list remote jobs without a location."""
    loc = (job.get("location") or "").strip()
    if job.get("is_remote"):
        return f"{loc} (listed as remote)" if loc else "not stated (listed as remote)"
    if loc:
        return loc
    return "not stated"


def _to_priority(score: int) -> str:
    return {5: "P1", 4: "P2", 3: "P3"}.get(score, "skip")


def _to_lane(priority: str) -> str:
    if priority in {"P1", "P2"}:
        return "Apply now"
    if priority == "P3":
        return "Review"
    return "Skip"


def _has_direct_fit_evidence(job: dict) -> bool:
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    signals = (
        "golang", "go backend", "python", "node.js", "nodejs", "typescript",
        "javascript", "rust", "solidity", "blockchain", "smart contract",
        "evm", "ethereum", "geth", "defi", "rollup", "distributed systems",
        "p2p", "libp2p", "grpc", "postgresql",
    )
    return any(signal in text for signal in signals)


def _confidence(priority: str, scoring_status: str) -> str:
    if scoring_status == "fallback":
        return "Low"
    if priority == "P1":
        return "High"
    if priority in {"P2", "P3"}:
        return "Medium"
    return "Low"


def _resume_variant(job: dict) -> str:
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    blockchain_signals = (
        "solidity", "smart contract", "evm", "blockchain", "defi", "web3",
        "protocol", "rollup", "layer 2", "l2", "ethereum", "vault",
    )
    backend_signals = (
        "backend", "golang", "distributed systems", "microservices", "grpc",
        "postgres", "platform", "api", "infrastructure",
    )
    blockchain_score = sum(signal in text for signal in blockchain_signals)
    backend_score = sum(signal in text for signal in backend_signals)
    if blockchain_score >= 2 or blockchain_score > backend_score:
        return "Blockchain / Solidity"
    return "Backend / Go"


def _heuristic_score(job: dict, profile: dict) -> tuple[int, str]:
    """
    Offline deterministic fallback scoring used when LLM calls are disabled.
    """
    title = (job.get("title") or "").lower()
    desc = (job.get("description") or "").lower()[:1200]
    text = f"{title} {desc}"

    role_signals = [
        "golang", "python", "node.js", "typescript", "javascript", "rust",
        "go backend", "backend engineer", "backend developer",
        "blockchain", "web3", "defi", "smart contract", "solidity",
        "protocol engineer", "evm", "l2", "rollup", "foundry", "hardhat",
        "distributed systems", "microservices", "grpc", "postgresql",
    ]
    score_hits = sum(1 for s in role_signals if s in text)

    preferred_roles = [r.lower() for r in profile.get("preferred_roles", [])]
    preferred_hit = any(r and r in text for r in preferred_roles[:8])

    role_family = job.get("role_family") or qualify_job(job, profile).role.family
    if score_hits >= 7:
        score = 5
    elif score_hits >= 3:
        score = 4
    elif score_hits >= 1 or preferred_hit or role_family != "excluded":
        score = 3
    else:
        score = 2

    reason = f"Heuristic {role_family} fit based on {score_hits} evidence matches."
    return score, reason


def _apply_staleness(job: dict, priority: str) -> str:
    """Demote jobs older than 60 days by one priority level."""
    from datetime import datetime, timezone
    date_str = job.get("date_posted") or job.get("date_found", "")
    if not date_str:
        return priority
    try:
        posted = datetime.fromisoformat(str(date_str).replace("Z", "+00:00"))
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - posted).days
        if age_days > 60:
            demotion = {"P1": "P2", "P2": "P3", "P3": "skip"}
            new_p = demotion.get(priority, priority)
            if new_p != priority:
                logger.info("  Demoted %s→%s (job posted %d days ago)", priority, new_p, age_days)
            return new_p
    except Exception:
        pass
    return priority


def _model() -> str:
    return os.getenv("OPENAI_MODEL", MODEL)


def _chat(client: OpenAI, prompt: str, max_tokens: int, json_mode: bool = False) -> str:
    kwargs = {
        "model": _model(),
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    delays = (1, 2, 4)
    for attempt in range(len(delays) + 1):
        try:
            resp = client.chat.completions.create(**kwargs)
            text = resp.choices[0].message.content or ""
            return text.strip()
        except openai.RateLimitError:
            if attempt == len(delays):
                raise
            delay = delays[attempt]
            logger.warning("OpenAI rate limited request; retrying in %ss", delay)
            time.sleep(delay)
        except openai.APIStatusError as e:
            if not (500 <= e.status_code < 600) or attempt == len(delays):
                raise
            delay = delays[attempt]
            logger.warning("OpenAI server error %s; retrying in %ss", e.status_code, delay)
            time.sleep(delay)
        except (openai.APIConnectionError, openai.APITimeoutError) as e:
            if attempt == len(delays):
                raise
            delay = delays[attempt]
            logger.warning(
                "OpenAI connection error (%s); retrying in %ss",
                type(e).__name__, delay,
            )
            time.sleep(delay)
    return ""


def _generate_cover_letter(client: OpenAI, job: dict, profile: dict) -> str:
    """Generate a short cover letter for a P1/P2 job."""
    context = _candidate_context(profile, job)
    prompt = COVER_LETTER_PROMPT.format(
        name=profile.get("name", ""),
        title=job.get("title", ""),
        company=job.get("company", ""),
        description=(job.get("description", "") or "")[:COVER_DESC_CHARS],
        evidence=context["evidence"],
    )
    try:
        return _chat(client, prompt, COVER_MAX_TOKENS)
    except Exception as e:
        logger.warning("Cover letter generation failed for '%s': %s", job.get("title", ""), e)
        return ""


def score_jobs(
    jobs: list[dict],
    profile: dict,
    api_key: str | None = None,
    use_llm: bool = True,
) -> list[dict]:
    """
    Score all jobs and generate cover letters for P1/P2.
    Returns all jobs enriched with:
      ai_score (1-5), match_reason (str), priority (P1/P2/P3/skip), cover_letter (str)
    """
    client = None
    slim = _slim(profile)
    eligibility_policy = CandidateEligibilityPolicy.from_profile(profile)
    scored = []
    errors = 0

    if use_llm:
        client = OpenAI(api_key=api_key) if api_key else OpenAI()
        logger.info("Scoring %d jobs with %s...", len(jobs), _model())
    else:
        logger.info("Scoring %d jobs with offline heuristic mode (no LLM API calls)...", len(jobs))

    for i, job in enumerate(jobs):
        logger.info("[%d/%d] %s @ %s", i + 1, len(jobs), job["title"], job["company"])

        scoring_status = "llm" if use_llm else "heuristic"
        qualification = qualify_job(job, profile)
        eligibility = qualification.eligibility
        try:
            if not qualification.qualified:
                score = 1
                reason = f"Ineligible: {qualification.reason}"[:150]
            elif use_llm:
                candidate_context = _candidate_context(profile, job)
                prompt = SCORE_PROMPT.format(
                    name=slim["name"],
                    current_title=slim["current_title"],
                    experience_years=slim["experience_years"],
                    skills=candidate_context["skills"],
                    evidence=candidate_context["evidence"],
                    preferred_roles=slim["preferred_roles"],
                    title=job["title"],
                    company=job["company"],
                    location_line=_location_line(job),
                    eligibility_reason=eligibility.reason,
                    role_family=qualification.role.family,
                    eligibility_rules=eligibility_policy.prompt_rules(),
                    description=job.get("description", "")[:DESC_CHARS],
                )
                text = _chat(client, prompt, MAX_TOKENS, json_mode=True)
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
            fallback_score, fallback_reason = _heuristic_score(job, profile)
            score = min(fallback_score, 3)
            reason = f"LLM unavailable; review: {fallback_reason}"[:150]
            scoring_status = "fallback"

        priority = _to_priority(score)
        if qualification.qualified and qualification.lane == "Review":
            priority = "P3"
            reason = f"Review facts missing; AI fit {score}/5: {reason}"[:150]
        elif priority == "P1" and not _has_direct_fit_evidence(job):
            priority = "P2"
            reason = f"Strong transferable fit; direct stack evidence limited: {reason}"[:150]

        # Demote stale jobs (older than 60 days) by one priority level
        priority = _apply_staleness(job, priority)

        job["ai_score"]     = score
        job["match_reason"] = reason
        job["priority"]     = priority
        job["lane"]         = qualification.lane if qualification.qualified and qualification.lane == "Review" else _to_lane(priority)
        job["eligibility_reason"] = eligibility.reason if eligibility else qualification.reason
        job["role_family"] = qualification.role.family
        job["industry_track"] = industry_track(job)
        job["confidence"]   = _confidence(priority, scoring_status)
        job["resume_variant"] = _resume_variant(job)
        job["cover_letter"] = ""
        job["scoring_status"] = scoring_status
        job["model_version"] = _model() if use_llm else "heuristic-v2"

        logger.info("  %s (%d★) — %s", priority, score, reason[:70])

        # Generate cover letter for P1 jobs only (5★) — cost saving
        if use_llm and priority == "P1" and job["lane"] == "Apply now":
            logger.info("  Generating cover letter...")
            job["cover_letter"] = _generate_cover_letter(client, job, profile)
            if job["cover_letter"]:
                logger.info("  Cover letter: %d chars", len(job["cover_letter"]))
        if use_llm and i < len(jobs) - 1:
            time.sleep(0.3)

        scored.append(job)

    p1 = sum(1 for j in scored if j["priority"] == "P1")
    p2 = sum(1 for j in scored if j["priority"] == "P2")
    p3 = sum(1 for j in scored if j["priority"] == "P3")
    logger.info(
        "Scoring done: %d scored, %d errors | P1=%d P2=%d P3=%d skip=%d",
        len(scored), errors, p1, p2, p3, len(scored) - p1 - p2 - p3,
    )
    return scored
