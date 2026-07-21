"""Active-inventory lifecycle for published job applications."""

from dataclasses import dataclass
from datetime import datetime, timezone

from stages.industry import raw_source


FIRST_PARTY_SOURCES = {"greenhouse", "lever", "ashby", "google-careers", "company-ats"}


@dataclass(frozen=True)
class InventoryDecision:
    status: str
    action: str
    reason: str
    age_days: int | None
    last_checked_at: str


def source_tier(job: dict) -> str:
    return "first_party" if raw_source(job.get("source", "")) in FIRST_PARTY_SOURCES else "aggregator"


def _age_days(job: dict, now: datetime) -> int | None:
    value = job.get("date_posted")
    if not value:
        return None
    try:
        posted = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        return max(0, (now - posted).days)
    except (TypeError, ValueError):
        return None


def assess_inventory(job: dict, alive: bool, now: datetime | None = None) -> InventoryDecision:
    """Return the active/expired/closed state and its required Sheet action."""
    now = now or datetime.now(timezone.utc)
    checked = now.isoformat()
    age = _age_days(job, now)
    if not alive:
        return InventoryDecision("closed", "archive", "application_closed", age, checked)

    maximum_age = 90 if source_tier(job) == "first_party" else 14
    if age is not None and age > maximum_age:
        return InventoryDecision(
            "expired", "archive", f"{source_tier(job)}_older_than_{maximum_age}_days",
            age, checked,
        )
    return InventoryDecision("active", "keep", "application_live", age, checked)


def annotate_inventory(job: dict, alive: bool, now: datetime | None = None) -> dict:
    decision = assess_inventory(job, alive=alive, now=now)
    enriched = dict(job)
    enriched.update({
        "source_tier": source_tier(job),
        "liveness": decision.status,
        "inventory_action": decision.action,
        "inventory_reason": decision.reason,
        "age_days": decision.age_days,
        "last_checked_at": decision.last_checked_at,
    })
    return enriched
