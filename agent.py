#!/usr/bin/env python3
"""
Job Hunt Agent — Main Orchestrator

Stage 1: Discover  — scrape + prefilter jobs (no API cost)
Stage 2: Score     — haiku scores all jobs 1-5★, score+reason only (~$0.01/run)
Stage 3: Docs      — resume + cover letter for top N jobs only (~$0.006/job)
Stage 4: Sheets    — push ALL scored jobs sorted by priority

Default: top 10 jobs get docs. Override with --top-n.
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

from stages.discover import discover_jobs
from stages.score import score_jobs
from stages.generate_docs import generate_docs
from stages.google_docs import publish_docs_to_google
from stages.sheets import push_to_sheets


def setup_logging(log_file: str = "agent.log"):
    fmt = "%(asctime)s [%(levelname)s] %(name)s — %(message)s"
    logging.basicConfig(
        level=logging.INFO, format=fmt, datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, mode="a"),
        ],
    )


def load_profile(path: str = "config/profile.json") -> dict:
    with open(path) as f:
        return json.load(f)


def _today_tag() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _write_json_artifact(path: str, payload: list[dict]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(payload, f, indent=2, ensure_ascii=True)


def _write_text_artifact(path: str, jobs: list[dict]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    for i, job in enumerate(jobs, start=1):
        score = job.get("ai_score")
        priority = job.get("priority")
        meta = f"[{i:03d}] {job.get('title','')} @ {job.get('company','')} | {job.get('source','')} | {job.get('date_posted','')}"
        if score is not None and priority is not None:
            meta += f" | {priority} {score}★"
        lines.append(meta)
        lines.append(f"URL: {job.get('url','')}")
        desc = (job.get("description", "") or "").replace("\n", " ").strip()
        if desc:
            lines.append(f"Desc: {desc[:280]}")
        reason = (job.get("match_reason", "") or "").strip()
        if reason:
            lines.append(f"Reason: {reason}")
        lines.append("")
    with open(path, "w") as f:
        f.write("\n".join(lines))


def _persist_stage_artifacts(logger: logging.Logger, stage_name: str, jobs: list[dict]):
    tag = _today_tag()
    base = os.path.join("generated", f"{stage_name}_{tag}")
    json_path = f"{base}.json"
    txt_path = f"{base}.txt"
    _write_json_artifact(json_path, jobs)
    _write_text_artifact(txt_path, jobs)
    logger.info("Artifact saved: %s", json_path)
    logger.info("Artifact saved: %s", txt_path)


def load_offline_test_jobs() -> list[dict]:
    """Small deterministic dataset for offline smoke testing."""
    return [
        {
            "title": "Senior Golang Backend Engineer",
            "company": "Example Protocol",
            "url": "https://example.com/jobs/1",
            "description": "Build backend services in Golang, gRPC, PostgreSQL for blockchain indexers and APIs.",
            "source": "offline",
            "date_posted": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        },
        {
            "title": "Blockchain Protocol Engineer",
            "company": "L2 Labs",
            "url": "https://example.com/jobs/2",
            "description": "Work on EVM, smart contracts, Solidity, rollups, and protocol design for DeFi systems.",
            "source": "offline",
            "date_posted": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        },
        {
            "title": "Frontend React Engineer",
            "company": "UI Corp",
            "url": "https://example.com/jobs/3",
            "description": "Build pixel-perfect React user interfaces and design systems.",
            "source": "offline",
            "date_posted": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        },
    ]


def run(
    dry_run: bool = False,
    top_n: int = 10,
    offset: int = 0,
    no_llm: bool = False,
    offline_test_data: bool = False,
):
    load_dotenv()
    setup_logging()
    logger = logging.getLogger("agent")

    start = datetime.now(timezone.utc)
    logger.info("=" * 60)
    logger.info("Job Hunt Agent — %s", start.strftime("%Y-%m-%d %H:%M UTC"))
    logger.info("Mode: %s | Top-N docs: %d", "DRY RUN" if dry_run else "LIVE", top_n)
    logger.info("=" * 60)

    profile = load_profile()
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not no_llm and not api_key:
        logger.error("ANTHROPIC_API_KEY not set.")
        sys.exit(1)
    if no_llm:
        logger.info("LLM API disabled: using offline heuristic scoring and skipping doc generation.")

    # ------------------------------------------------------------------
    # Stage 1: Discover
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 1: DISCOVER ---")
    if offline_test_data:
        jobs = load_offline_test_jobs()
        discovery_trace = {
            "raw": list(jobs),
            "deduped": list(jobs),
            "filtered": list(jobs),
        }
        logger.info("[OFFLINE TEST] Loaded %d local sample jobs", len(jobs))
    else:
        discovery_trace = discover_jobs(
            searches_path="config/searches.yaml",
            profile_skills=profile.get("skills", []),
            return_trace=True,
        )
        jobs = discovery_trace["filtered"]
    logger.info("Discovered %d relevant jobs", len(jobs))
    _persist_stage_artifacts(logger, "discovered_jobs_raw", discovery_trace["raw"])
    _persist_stage_artifacts(logger, "discovered_jobs_deduped", discovery_trace["deduped"])
    _persist_stage_artifacts(logger, "discovered_jobs_filtered", discovery_trace["filtered"])
    if not jobs:
        logger.warning("No jobs found. Exiting.")
        return

    # ------------------------------------------------------------------
    # Stage 2: Score ALL jobs (haiku, score+reason only, no docs)
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 2: SCORE ---")
    scored = score_jobs(jobs, profile, api_key=api_key, use_llm=not no_llm)
    _persist_stage_artifacts(logger, "scored_jobs", scored)

    priority_order = {"P1": 0, "P2": 1, "P3": 2, "skip": 3}
    scored.sort(key=lambda j: priority_order.get(j.get("priority", "skip"), 3))

    p1   = [j for j in scored if j.get("priority") == "P1"]
    p2   = [j for j in scored if j.get("priority") == "P2"]
    p3   = [j for j in scored if j.get("priority") == "P3"]
    skip = [j for j in scored if j.get("priority") == "skip"]
    logger.info("P1=%d  P2=%d  P3=%d  skip=%d", len(p1), len(p2), len(p3), len(skip))

    # ------------------------------------------------------------------
    # Stage 3: Generate resume + cover letter for top N only
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 3: GENERATE DOCS (top %d, offset %d) ---", top_n, offset)
    if dry_run:
        logger.info("[DRY RUN] Skipping doc generation")
        docs_done = []
    elif no_llm:
        logger.info("[NO LLM] Skipping doc generation")
        docs_done = []
    else:
        docs_done = generate_docs(scored, profile, top_n=top_n, offset=offset, api_key=api_key)
        logger.info("Generated docs for %d jobs", len(docs_done))

    # ------------------------------------------------------------------
    # Stage 3.5: Publish docs to Google Docs (fallback-safe)
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 3.5: PUBLISH TO GOOGLE DOCS ---")
    docs_published = 0
    if dry_run:
        logger.info("[DRY RUN] Skipping Google Docs publishing")
    elif not docs_done:
        logger.info("No generated docs to publish")
    else:
        docs_published = publish_docs_to_google(docs_done, profile=profile)
        logger.info("Published Google Docs for %d jobs", docs_published)

    # ------------------------------------------------------------------
    # Stage 4: Push current batch to Sheets
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 4: PUSH TO SHEETS ---")
    sheet_id = os.getenv("GOOGLE_SHEET_ID", "")
    jobs_for_sheet = docs_done if (not dry_run and not no_llm) else scored
    if dry_run:
        logger.info("[DRY RUN] Would push %d jobs to Sheets", len(jobs_for_sheet))
        for j in jobs_for_sheet[:5]:
            stars = "★" * j["ai_score"] + "☆" * (5 - j["ai_score"])
            logger.info("  [%s] %s %s @ %s", j["priority"], stars, j["title"], j["company"])
        if len(jobs_for_sheet) > 5:
            logger.info("  ... and %d more", len(jobs_for_sheet) - 5)
    elif not sheet_id or sheet_id == "your_google_sheet_id_here":
        logger.warning("GOOGLE_SHEET_ID not configured — skipping Sheets push")
    else:
        added = push_to_sheets(jobs_for_sheet, sheet_id=sheet_id)
        logger.info("Pushed %d new rows to Google Sheets", added)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    elapsed = (datetime.now(timezone.utc) - start).total_seconds()
    logger.info("\n" + "=" * 60)
    logger.info("SUMMARY")
    logger.info("  Discovered : %d jobs", len(jobs))
    logger.info("  Scored     : %d jobs", len(scored))
    logger.info("  P1 (5★)    : %d", len(p1))
    logger.info("  P2 (4★)    : %d", len(p2))
    logger.info("  P3 (3★)    : %d  (logged only)", len(p3))
    logger.info("  Docs made  : %d jobs (top %d from offset %d)", len(docs_done), top_n, offset)
    logger.info("  Docs gdoc  : %d jobs", docs_published)
    logger.info("  Duration   : %.1fs", elapsed)
    logger.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="AI Job Hunt Agent")
    parser.add_argument("--dry-run", action="store_true",
                        help="Score but skip doc generation and Sheets write")
    parser.add_argument("--top-n", type=int, default=10,
                        help="Generate docs for top N jobs (default: 10)")
    parser.add_argument("--offset", type=int, default=0,
                        help="Start index in P1/P2 pool for doc generation (default: 0)")
    parser.add_argument("--no-llm", action="store_true",
                        help="Disable Anthropic calls; use offline heuristic scoring and skip docs")
    parser.add_argument("--offline-test-data", action="store_true",
                        help="Skip scraping and use local sample jobs for smoke testing")
    args = parser.parse_args()
    run(
        dry_run=args.dry_run,
        top_n=args.top_n,
        offset=max(0, args.offset),
        no_llm=args.no_llm,
        offline_test_data=args.offline_test_data,
    )


if __name__ == "__main__":
    main()
