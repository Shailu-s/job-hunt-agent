"""Canonical identity for cross-source and cross-run job deduplication."""

import html
import re


_UNKNOWN_COMPANIES = {"", "unknown", "nan", "n/a", "confidential"}
_COMPANY_SUFFIXES = re.compile(
    r"\b(?:incorporated|inc|limited|ltd|llc|plc|pvt|private)\b", re.IGNORECASE
)


def _normalize(text: str) -> str:
    text = html.unescape(str(text or "")).lower()
    text = re.sub(r"\bsr\.?\b", "senior", text)
    text = re.sub(r"\bremote\b|\bhybrid\b", " ", text)
    return re.sub(r"[^a-z0-9]+", "", text)


def job_fingerprint(job: dict) -> str:
    """Return a stable company/title identity, or empty when company is unknown."""
    company_raw = html.unescape(str(job.get("company") or "")).strip().lower()
    if company_raw in _UNKNOWN_COMPANIES:
        return ""
    company = _normalize(_COMPANY_SUFFIXES.sub(" ", company_raw))
    title = _normalize(job.get("title") or "")
    if not company or not title:
        return ""
    return f"{company}::{title}"
