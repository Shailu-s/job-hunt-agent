#!/usr/bin/env python3
"""
Job Hunt Agent — Main Orchestrator

Stage 1: Discover  — scrape + prefilter jobs (no API cost)
Stage 2: Score     — OpenAI scores all jobs 1-5★, generates cover letters for P1/P2 (~$0.02-0.05/run)
Stage 3: Sheets    — push ALL scored jobs (P1/P2/P3) sorted by priority
"""

import argparse
import glob
import json
import logging
import logging.handlers
import os
import sys
import time
from datetime import datetime, timezone

from dotenv import load_dotenv

from stages.discover import discover_jobs, location_filter, prefilter_jobs
from stages.eligibility import CandidateEligibilityPolicy
from stages.discovery_run import DiscoveryRun
from stages.liveness import check_alive
from stages.inventory import annotate_inventory
from stages.score import score_jobs
from stages.identity import job_fingerprint
from stages.sheets import (
    get_existing_jobs, organize_sheet_view, push_to_sheets, refresh_sheet_inventory,
)


def setup_logging(log_file: str = "agent.log"):
    fmt = "%(asctime)s [%(levelname)s] %(name)s — %(message)s"
    logging.basicConfig(
        level=logging.INFO, format=fmt, datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.handlers.RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3),
        ],
    )


def load_profile(path: str = "config/profile.json") -> dict:
    with open(path) as f:
        return json.load(f)


def _today_tag() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _run_tag(start: datetime) -> str:
    return start.strftime("%Y%m%dT%H%M%SZ")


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


def _persist_run_metrics(
    logger: logging.Logger,
    metrics: dict,
    start: datetime,
):
    path = os.path.join("generated", f"run_metrics_{_run_tag(start)}.json")
    _write_json_artifact(path, metrics)
    logger.info("Run metrics saved: %s", path)


def _cleanup_old_artifacts(logger: logging.Logger, max_age_days: int = 14):
    cutoff = time.time() - (max_age_days * 24 * 60 * 60)
    removed = 0
    for pattern in ("generated/*.json", "generated/*.txt"):
        for path in glob.glob(pattern):
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError as e:
                logger.warning("Could not remove old artifact %s: %s", path, e)
    if removed:
        logger.info("Cleaned up %d generated artifacts older than %d days", removed, max_age_days)


def _apply_liveness(scored: list[dict], logger: logging.Logger, limit: int = 40) -> list[dict]:
    checked = 0
    inventory: list[dict] = []
    for original in scored:
        job = dict(original)
        if job.get("priority") not in {"P1", "P2", "P3"}:
            inventory.append(job)
            continue
        alive = True
        if checked < limit and job.get("url"):
            checked += 1
            alive = check_alive(job)
            if checked < limit:
                time.sleep(0.15)
        annotated = annotate_inventory(job, alive=alive)
        inventory.append(annotated)

    active = [job for job in inventory if job.get("inventory_action") != "archive"]
    archived = len(inventory) - len(active)
    pushable = sum(1 for job in active if job.get("priority") in {"P1", "P2", "P3"})
    logger.info("Inventory: %d checked, %d archived, %d pushable", checked, archived, pushable)
    return active


def _assert_scoring_health(
    scored: list[dict],
    logger: logging.Logger,
    minimum_batch: int = 10,
):
    """Fail loudly when a meaningful batch is rejected in its entirety."""
    pushable = sum(
        1 for job in scored if job.get("priority") in {"P1", "P2", "P3"}
    )
    if len(scored) >= minimum_batch and pushable == 0:
        message = (
            f"Scoring anomaly: all {len(scored)} jobs were skipped; "
            "aborting before Sheet write"
        )
        logger.error(message)
        raise RuntimeError(message)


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
    no_llm: bool = False,
    offline_test_data: bool = False,
    no_liveness: bool = False,
    discovery_artifact: str | None = None,
):
    load_dotenv()
    setup_logging()
    logger = logging.getLogger("agent")
    _cleanup_old_artifacts(logger)

    start = datetime.now(timezone.utc)
    logger.info("=" * 60)
    logger.info("Job Hunt Agent — %s", start.strftime("%Y-%m-%d %H:%M UTC"))
    logger.info("Mode: %s", "DRY RUN" if dry_run else "LIVE")
    logger.info("=" * 60)

    profile = load_profile()
    api_key = os.getenv("OPENAI_API_KEY")
    if not no_llm and not api_key:
        logger.error("OPENAI_API_KEY not set.")
        sys.exit(1)
    if no_llm:
        logger.info("LLM API disabled: using offline heuristic scoring, no cover letters.")

    # ------------------------------------------------------------------
    # Stage 1: Discover
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 1: DISCOVER ---")
    if discovery_artifact:
        with open(discovery_artifact) as artifact_file:
            jobs = json.load(artifact_file)
        jobs = location_filter(jobs, CandidateEligibilityPolicy.from_profile(profile))
        jobs = prefilter_jobs(jobs)
        discovery_run = DiscoveryRun(
            raw=tuple(dict(job) for job in jobs),
            deduped=tuple(dict(job) for job in jobs),
            eligible=tuple(dict(job) for job in jobs),
            filtered=tuple(dict(job) for job in jobs),
            source_summary={"artifact": {
                "fetched": len(jobs), "kept_after_age": len(jobs), "errors": 0,
                "healthy": True, "duration_seconds": 0,
            }},
        )
        logger.info("[ARTIFACT] Loaded %d previously discovered jobs", len(jobs))
    elif offline_test_data:
        jobs = load_offline_test_jobs()
        discovery_run = DiscoveryRun(
            raw=tuple(dict(job) for job in jobs),
            deduped=tuple(dict(job) for job in jobs),
            eligible=tuple(dict(job) for job in jobs),
            filtered=tuple(dict(job) for job in jobs),
            source_summary={
                "offline": {
                    "fetched": len(jobs),
                    "kept_after_age": len(jobs),
                    "errors": 0,
                    "healthy": True,
                    "duration_seconds": 0,
                }
            },
        )
        logger.info("[OFFLINE TEST] Loaded %d local sample jobs", len(jobs))
    else:
        discovery_run = discover_jobs(
            searches_path="config/searches.yaml",
            candidate_profile=profile,
        )
    jobs = [dict(job) for job in discovery_run.filtered]
    metrics = discovery_run.metrics()
    metrics["started_at"] = start.isoformat()
    logger.info("Discovered %d relevant jobs", len(jobs))
    _persist_stage_artifacts(logger, "discovered_jobs_raw", discovery_run.raw)
    _persist_stage_artifacts(logger, "discovered_jobs_deduped", discovery_run.deduped)
    _persist_stage_artifacts(logger, "discovered_jobs_filtered", discovery_run.filtered)
    if not jobs:
        metrics["funnel"]["new_after_sheet_dedup"] = 0
        metrics["funnel"]["scored"] = 0
        metrics["funnel"]["pushed"] = 0
        _persist_run_metrics(logger, metrics, start)
        logger.warning("No jobs found. Exiting.")
        return

    sheet_id = os.getenv("GOOGLE_SHEET_ID", "")
    if not dry_run and sheet_id and sheet_id != "your_google_sheet_id_here":
        existing = get_existing_jobs(sheet_id)
        before = len(jobs)
        jobs = [
            job for job in jobs
            if job.get("url", "") not in existing.urls
            and (
                not job_fingerprint(job)
                or job_fingerprint(job) not in existing.fingerprints
            )
        ]
        logger.info("Sheet dedup: skipped %d already in sheet", before - len(jobs))
        if not jobs:
            metrics["funnel"]["new_after_sheet_dedup"] = 0
            metrics["funnel"]["scored"] = 0
            metrics["funnel"]["pushed"] = 0
            _persist_run_metrics(logger, metrics, start)
            logger.warning("No new jobs after sheet dedup. Exiting.")
            return
    metrics["funnel"]["new_after_sheet_dedup"] = len(jobs)

    # ------------------------------------------------------------------
    # Stage 2: Score ALL jobs + cover letters for P1/P2
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 2: SCORE + COVER LETTERS ---")
    scored = score_jobs(jobs, profile, api_key=api_key, use_llm=not no_llm)
    _persist_stage_artifacts(logger, "scored_jobs", scored)
    metrics["funnel"]["scored"] = len(scored)
    metrics["scoring"] = {
        "fallback": sum(1 for job in scored if job.get("scoring_status") == "fallback"),
        "apply_now": sum(1 for job in scored if job.get("lane") == "Apply now"),
        "review": sum(1 for job in scored if job.get("lane") == "Review"),
        "skip": sum(1 for job in scored if job.get("priority") == "skip"),
    }
    _persist_run_metrics(logger, metrics, start)
    _assert_scoring_health(scored, logger)

    priority_order = {"P1": 0, "P2": 1, "P3": 2, "skip": 3}
    track_order = {"Web3": 0, "Web2": 1}
    scored.sort(key=lambda j: (
        track_order.get(j.get("industry_track", "Web2"), 1),
        priority_order.get(j.get("priority", "skip"), 3),
        -int(j.get("ai_score") or 0),
    ))

    p1   = [j for j in scored if j.get("priority") == "P1"]
    p2   = [j for j in scored if j.get("priority") == "P2"]
    p3   = [j for j in scored if j.get("priority") == "P3"]
    skip = [j for j in scored if j.get("priority") == "skip"]
    logger.info("P1=%d  P2=%d  P3=%d  skip=%d", len(p1), len(p2), len(p3), len(skip))

    if not dry_run and not no_liveness:
        scored = _apply_liveness(scored, logger)
        _persist_stage_artifacts(logger, "active_inventory", scored)
        p1   = [j for j in scored if j.get("priority") == "P1"]
        p2   = [j for j in scored if j.get("priority") == "P2"]
        p3   = [j for j in scored if j.get("priority") == "P3"]
        skip = [j for j in scored if j.get("priority") == "skip"]

    # ------------------------------------------------------------------
    # Stage 3: Push ALL (P1/P2/P3) to Sheets, sorted by priority
    # ------------------------------------------------------------------
    logger.info("\n--- Stage 3: PUSH TO SHEETS ---")
    if dry_run:
        added = 0
        pushable = [job for job in scored if job.get("priority") in {"P1", "P2", "P3"}]
        logger.info("[DRY RUN] Would push %d jobs to Sheets", len(pushable))
        for j in pushable[:5]:
            stars = "★" * j.get("ai_score", 0) + "☆" * (5 - j.get("ai_score", 0))
            logger.info("  [%s] %s %s @ %s", j.get("priority"), stars, j.get("title"), j.get("company"))
        if len(pushable) > 5:
            logger.info("  ... and %d more", len(pushable) - 5)
    elif not sheet_id or sheet_id == "your_google_sheet_id_here":
        added = 0
        logger.warning("GOOGLE_SHEET_ID not configured — skipping Sheets push")
    else:
        added = push_to_sheets(scored, sheet_id=sheet_id)
        logger.info("Pushed %d new rows to Google Sheets", added)
        if not no_liveness:
            inventory_sync = refresh_sheet_inventory(sheet_id)
            logger.info("Sheet inventory: %s", inventory_sync)
        view_sync = organize_sheet_view(sheet_id)
        logger.info("Sheet view: %s", view_sync)
    metrics["funnel"]["pushable_after_liveness"] = sum(
        1 for job in scored if job.get("priority") in {"P1", "P2", "P3"}
    )
    metrics["funnel"]["pushed"] = added
    metrics["finished_at"] = datetime.now(timezone.utc).isoformat()
    _persist_run_metrics(logger, metrics, start)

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
    logger.info("  Duration   : %.1fs", elapsed)
    logger.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="AI Job Hunt Agent")
    parser.add_argument("--dry-run", action="store_true",
                        help="Score but skip Sheets write")
    parser.add_argument("--no-llm", action="store_true",
                        help="Disable OpenAI calls; use offline heuristic scoring and skip cover letters")
    parser.add_argument("--offline-test-data", action="store_true",
                        help="Skip scraping and use local sample jobs for smoke testing")
    parser.add_argument("--no-liveness", action="store_true",
                        help="Skip expired-listing checks before pushing to Sheets")
    parser.add_argument("--discovery-artifact",
                        help="Resume from a discovered_jobs_filtered JSON artifact")
    args = parser.parse_args()
    run(
        dry_run=args.dry_run,
        no_llm=args.no_llm,
        offline_test_data=args.offline_test_data,
        no_liveness=args.no_liveness,
        discovery_artifact=args.discovery_artifact,
    )


if __name__ == "__main__":
    main()
