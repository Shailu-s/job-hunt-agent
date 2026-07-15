"""Shared execution policy for job discovery source adapters."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
import time
from typing import Callable


logger = logging.getLogger(__name__)


FetchJobs = Callable[[], tuple[list[dict], int]]


@dataclass(frozen=True)
class SourceAdapter:
    name: str
    fetch: FetchJobs
    max_age_hours: int
    minimum_dated_ratio: float | None = None


@dataclass(frozen=True)
class DiscoverySourcesResult:
    jobs: list[dict]
    summary: dict[str, dict]


def filter_recent(
    jobs: list[dict],
    max_age_hours: int,
    unknown_date_policy: str = "keep",
) -> list[dict]:
    """Keep jobs within the configured age and apply unknown-date policy."""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=max_age_hours)).date()
    recent = []
    for job in jobs:
        if not job.get("_date_known", True):
            if unknown_date_policy == "keep":
                recent.append(job)
            continue
        try:
            posted = datetime.strptime(job["date_posted"], "%Y-%m-%d").date()
            if posted >= cutoff:
                recent.append(job)
        except (ValueError, TypeError):
            if unknown_date_policy == "keep":
                recent.append(job)
    return recent


def quarantine_if_missing_dates(
    source: str,
    jobs: list[dict],
    minimum_dated_ratio: float = 0.5,
) -> tuple[list[dict], bool]:
    """Quarantine a normally dated source when its parser loses date data."""
    if not jobs:
        return jobs, True
    dated = sum(1 for job in jobs if job.get("_date_known"))
    ratio = dated / len(jobs)
    if ratio < minimum_dated_ratio:
        logger.error(
            "%s health check failed: only %d/%d jobs dated (%.0f%%); quarantining source",
            source, dated, len(jobs), ratio * 100,
        )
        return [], False
    return jobs, True


def run_sources(
    adapters: list[SourceAdapter],
    unknown_date_policy: str = "keep",
) -> DiscoverySourcesResult:
    """Run adapters sequentially with one freshness, health, and reporting policy."""
    all_jobs: list[dict] = []
    summary: dict[str, dict] = {}

    for adapter in adapters:
        started = time.monotonic()
        errors = 0
        healthy = True
        try:
            fetched_jobs, errors = adapter.fetch()
        except Exception as error:
            logger.exception("%s adapter failed: %s", adapter.name, error)
            fetched_jobs = []
            errors = 1
            healthy = False

        fetched_count = len(fetched_jobs)
        if adapter.minimum_dated_ratio is not None:
            fetched_jobs, dates_healthy = quarantine_if_missing_dates(
                adapter.name, fetched_jobs, adapter.minimum_dated_ratio
            )
            healthy = healthy and dates_healthy
            if not dates_healthy:
                errors += 1

        kept_jobs = filter_recent(
            fetched_jobs, adapter.max_age_hours, unknown_date_policy
        )
        duration = round(time.monotonic() - started, 3)
        summary[adapter.name] = {
            "fetched": fetched_count,
            "kept_after_age": len(kept_jobs),
            "errors": errors,
            "healthy": healthy,
            "duration_seconds": duration,
        }
        all_jobs.extend(kept_jobs)
        logger.info(
            "%s after runner policy: %d/%d kept, errors=%d, healthy=%s, %.1fs",
            adapter.name, len(kept_jobs), fetched_count, errors, healthy, duration,
        )

    logger.info("Stage 1 source summary: %s", summary)
    return DiscoverySourcesResult(jobs=all_jobs, summary=summary)
