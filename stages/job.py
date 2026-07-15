"""Canonical normalized job model and snapshot helpers."""

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any, Iterable


@dataclass(frozen=True)
class JobPosting:
    title: str
    company: str
    url: str
    description: str
    source: str
    location: str
    is_remote: bool
    date_posted: str
    date_provenance: str

    @classmethod
    def from_source(
        cls,
        title: Any,
        company: Any,
        url: Any,
        description: Any,
        source: str,
        date_posted: Any,
        location: Any = "",
        is_remote: Any = None,
    ) -> "JobPosting":
        def clean(value: Any, default: str = "") -> str:
            if value is None:
                return default
            if isinstance(value, float) and math.isnan(value):
                return default
            text = str(value).strip()
            return default if text.lower() == "nan" else text

        parsed_date = date_posted
        if isinstance(parsed_date, str):
            try:
                parsed_date = datetime.fromisoformat(
                    parsed_date.replace("Z", "+00:00")
                ).date()
            except (ValueError, TypeError):
                parsed_date = None
        elif hasattr(parsed_date, "date"):
            parsed_date = parsed_date.date()

        return cls(
            title=clean(title),
            company=clean(company, "Unknown"),
            url=clean(url),
            description=clean(description)[:4000],
            source=source,
            location=clean(location),
            is_remote=bool(is_remote) if is_remote is not None else False,
            date_posted=str(parsed_date) if parsed_date else "",
            date_provenance="source" if parsed_date else "unknown",
        )

    def to_record(self) -> dict:
        return {
            "title": self.title,
            "company": self.company,
            "url": self.url,
            "description": self.description,
            "source": self.source,
            "location": self.location,
            "is_remote": self.is_remote,
            "date_posted": self.date_posted,
            "date_provenance": self.date_provenance,
            "_date_known": self.date_provenance == "source",
        }


def normalize_job(**fields: Any) -> dict:
    """Compatibility interface used by source adapters."""
    return JobPosting.from_source(**fields).to_record()


def snapshot_jobs(jobs: Iterable[dict], strip_internal: bool = False) -> tuple[dict, ...]:
    """Return independent records so later stages cannot rewrite this snapshot."""
    snapshots = []
    for job in jobs:
        snapshot = deepcopy(job)
        if strip_internal:
            snapshot.pop("_date_known", None)
        snapshots.append(snapshot)
    return tuple(snapshots)
