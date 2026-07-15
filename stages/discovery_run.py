"""Structured result and metrics for one discovery execution."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DiscoveryRun:
    raw: list[dict]
    deduped: list[dict]
    eligible: list[dict]
    filtered: list[dict]
    source_summary: dict[str, dict]

    def metrics(self) -> dict:
        return {
            "sources": self.source_summary,
            "funnel": {
                "fresh_from_sources": len(self.raw),
                "deduped": len(self.deduped),
                "eligible": len(self.eligible),
                "relevant": len(self.filtered),
            },
        }
