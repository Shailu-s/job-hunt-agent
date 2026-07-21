"""Best-effort expired-listing checks before pushing jobs to Sheets."""

import logging

import requests

from stages.industry import raw_source

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0 Safari/537.36"
    )
}


def check_alive(job: dict, timeout: int = 10) -> bool:
    url = job.get("url", "")
    if not url:
        return True

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
    except requests.RequestException as e:
        logger.debug("Liveness check assumed alive after network error for %s: %s", url, e)
        return True

    if resp.status_code in (404, 410):
        return False
    if resp.status_code == 403:
        return True

    text = (resp.text or "").lower()
    source = raw_source(job.get("source", ""))
    if source == "linkedin" and "no longer accepting applications" in text:
        return False
    if source == "indeed" and "this job has expired" in text:
        return False
    return True
