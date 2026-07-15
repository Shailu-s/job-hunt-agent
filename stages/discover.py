"""
Stage 1: Job Discovery
Sources:
  1. python-jobspy  — LinkedIn + Indeed, multi-region (USA / India / UAE)
  2. web3.career    — HTML scrape, filtered by role tag (solidity, golang, defi, etc.)
  3. remoteok.com   — free public JSON API, tagged by skill
  4. cryptojobslist — RSS feed (no dates, all entries pass age filter)

After collecting, runs a two-pass relevance filter before returning:
  Pass A — title blocklist  : drop obvious non-engineering / wrong-level roles
  Pass B — keyword scoring  : require at least one core-skill signal in title+description
"""

import logging
import math
import re
import time
import html
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import requests
import yaml
from bs4 import BeautifulSoup
from jobspy import scrape_jobs
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from stages.eligibility import CandidateEligibilityPolicy
from stages.identity import job_fingerprint

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(_HEADERS)
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


_SESSION = _build_session()

# ---------------------------------------------------------------------------
# Relevance filter — Pass A (title blocklist) + Pass B (keyword scoring)
# ---------------------------------------------------------------------------

# Roles / seniority levels we never want — matched against the job TITLE only.
# Keep this tight: only things that are *never* relevant regardless of description.
_TITLE_BLOCKLIST: list[str] = [
    # seniority mismatches
    r"\bjunior\b", r"\bintern(ship)?\b", r"\bentry.?level\b",
    r"\bdistinguished\b",
    # management / leadership
    r"\bvp\b", r"\bvice.?president\b", r"\bdirector\b",
    r"\bhead of\b", r"\bchief\b", r"\bc[tse]o\b",
    r"\bmanager\b",
    # non-engineering functions
    r"\bsales\b", r"\bmarketing\b", r"\bgrowth\b",
    r"\bdesigner?\b", r"\bux\b", r"\bui\b", r"\bproduct design\b",
    r"\brecruit(er|ment)?\b", r"\btalent\b", r"\bhr\b", r"\bpeople ops\b",
    r"\bcustomer.?success\b", r"\bcustomer.?support\b", r"\baccount.?manager\b",
    r"\bcommunity\b", r"\bcontent\b", r"\bcopywriter\b", r"\bwriter\b",
    r"\blegal\b", r"\bcounsel\b", r"\bcompliance\b", r"\bparalegal\b",
    r"\bfinance\b", r"\baccounting\b", r"\bcontroller\b", r"\btreasury\b",
    r"\banalyst\b", r"\bresearch(er)?\b",
    r"\bcoordinator\b", r"\boperations.?specialist\b", r"\bops.?lead\b",
    r"\bpartnership\b", r"\bbusiness.?develop\b",
    # wrong tech stacks that appear in title
    r"\bwordpress\b", r"\bshopify\b", r"\bdrupal\b",
    r"\bandroid\b", r"\bios developer\b", r"\bflutter\b", r"\breact.?native\b",
    r"\bphp developer\b", r"\bruby developer\b", r"\brails developer\b",
    r"\b\.net developer\b", r"\bjava developer\b",
    r"\bfrontend developer\b", r"\bfront.?end developer\b",
    # data / ML (not your domain)
    r"\bdata scientist\b", r"\bml engineer\b", r"\bai engineer\b",
    r"\bmachine learning engineer\b", r"\bdata analyst\b",
    r"\bdata engineer\b", r"\bmlops\b",
    # other
    r"\bpenetration tester\b",
    r"\bdevops engineer\b", r"\bsre\b", r"\bsite reliability\b",
    r"\bcloud engineer\b",
]

# Compiled once at module load
_TITLE_BLOCKLIST_RE = [re.compile(p, re.IGNORECASE) for p in _TITLE_BLOCKLIST]

# Core signals — at least ONE must appear somewhere in title + first 600 chars of description.
# These are your actual skill/domain keywords.
_CORE_SIGNALS: list[str] = [
    # languages you work in
    r"\bgolang\b", r"\bgo\b(?=.*engineer|.*developer|.*backend|.*backend)",
    r"\bsolidity\b", r"\brust\b(?=.*engineer|.*developer|.*blockchain|.*smart)",
    # domains
    r"\bblockchain\b", r"\bsmart.?contract\b", r"\bevm\b", r"\bweb3\b",
    r"\bdefi\b", r"\bdecentrali[sz]ed.?finance\b",
    r"\bl2\b", r"\blayer.?2\b", r"\brollup\b", r"\bop.?stack\b",
    r"\bmev\b", r"\bliquid(ity)?.?pool\b", r"\bamm\b", r"\bdex\b",
    r"\bprotocol.?engineer\b", r"\bblockchain.?engineer\b",
    r"\bcrypto.?engineer\b", r"\bcrypto.?backend\b",
    # tech stack signals (title or description)
    r"\bgrpc\b", r"\bethereum\b", r"\bgeth\b", r"\bfoundry\b",
    r"\bhardhat\b", r"\bopenzeppelin\b", r"\blibp2p\b",
    r"\bgo-ethereum\b", r"\bindexer\b", r"\bcross.?chain\b",
]

_CORE_SIGNALS_RE = [re.compile(p, re.IGNORECASE) for p in _CORE_SIGNALS]

# Bonus signals — used to rescue vague titles like "Senior Engineer" where
# description clearly shows the role is backend-engineering adjacent.
_BONUS_SIGNALS: list[str] = [
    r"\bbackend\b", r"\bbackend.?engineer\b", r"\bserver.?side\b",
    r"\bapi\b", r"\bmicroservice\b", r"\bdistributed.?system\b",
    r"\bkubernetes\b", r"\bdocker\b", r"\bpostgre\b", r"\bredis\b",
    r"\baws\b", r"\bci.?cd\b",
]

_BONUS_SIGNALS_RE = [re.compile(p, re.IGNORECASE) for p in _BONUS_SIGNALS]


def _passes_relevance(job: dict) -> tuple[bool, str]:
    """
    Return (keep: bool, reason: str).
    Pass A: reject if title matches any blocklist pattern.
    Pass B: keep if title+description snippet contains >= 1 core signal,
            OR >= 3 bonus signals (catches good vague titles).
    """
    title = job.get("title", "")
    desc_snippet = (job.get("description", "") or "")[:600]
    haystack = f"{title} {desc_snippet}"

    # Pass A — title blocklist
    for pattern in _TITLE_BLOCKLIST_RE:
        if pattern.search(title):
            return False, f"blocklist:{pattern.pattern}"

    # Pass B — must have a core signal
    for pattern in _CORE_SIGNALS_RE:
        if pattern.search(haystack):
            return True, f"core:{pattern.pattern}"

    # Pass B fallback — 3+ bonus signals (generic "Senior Engineer" with Go+gRPC+Postgres)
    bonus_hits = sum(1 for p in _BONUS_SIGNALS_RE if p.search(haystack))
    if bonus_hits >= 3:
        return True, f"bonus_signals:{bonus_hits}"

    return False, "no_signal"


def prefilter_jobs(jobs: list[dict]) -> list[dict]:
    """Apply A+B relevance filter. Logs a summary of what was dropped."""
    kept, dropped = [], []
    for job in jobs:
        ok, reason = _passes_relevance(job)
        if ok:
            kept.append(job)
        else:
            dropped.append((job["title"], job["source"], reason))

    logger.info(
        "Prefilter: %d kept, %d dropped (from %d)",
        len(kept), len(dropped), len(jobs),
    )
    if dropped:
        logger.debug("Dropped jobs:")
        for title, source, reason in dropped[:20]:
            logger.debug("  [%s] %s — %s", source, title, reason)

    return kept


# ---------------------------------------------------------------------------
# Canonical job dict
# ---------------------------------------------------------------------------

def _normalize_job(
    title: str,
    company: str,
    url: str,
    description: str,
    source: str,
    date_posted: Any,
    location: str = "",
    is_remote: Any = None,
) -> dict:
    """Return a standardised job dict."""
    def _clean(value: Any, default: str = "") -> str:
        if value is None:
            return default
        if isinstance(value, float) and math.isnan(value):
            return default
        text = str(value).strip()
        if text.lower() == "nan":
            return default
        return text

    if isinstance(date_posted, str):
        try:
            date_posted = datetime.fromisoformat(
                date_posted.replace("Z", "+00:00")
            ).date()
        except (ValueError, TypeError):
            date_posted = None
    elif hasattr(date_posted, "date"):
        date_posted = date_posted.date()

    return {
        "title": _clean(title),
        "company": _clean(company, "Unknown"),
        "url": _clean(url),
        "description": _clean(description)[:4000],
        "source": source,
        "location": _clean(location),
        "is_remote": bool(is_remote) if is_remote is not None else False,
        "date_posted": (
            str(date_posted) if date_posted
            else str(datetime.now(timezone.utc).date())
        ),
        "_date_known": date_posted is not None,
    }


def _passes_location(job: dict) -> tuple[bool, str]:
    """Compatibility helper; the policy implementation lives in eligibility.py."""
    decision = CandidateEligibilityPolicy().evaluate(job)
    return decision.eligible, decision.reason


def location_filter(
    jobs: list[dict],
    policy: CandidateEligibilityPolicy | None = None,
) -> list[dict]:
    """Apply the candidate's eligibility policy and log rejected jobs."""
    policy = policy or CandidateEligibilityPolicy()
    kept, dropped = [], []
    for job in jobs:
        decision = policy.evaluate(job)
        (kept if decision.eligible else dropped).append(
            job if decision.eligible
            else (job["title"], job.get("location", ""), decision.reason)
        )
    logger.info("Location filter: %d kept, %d dropped (from %d)", len(kept), len(dropped), len(jobs))
    for title, loc, reason in dropped[:20]:
        logger.debug("  dropped (loc): %s [%s] — %s", title, loc, reason)
    return kept


# ---------------------------------------------------------------------------
# Source 1: python-jobspy — LinkedIn + Indeed, multi-region
# ---------------------------------------------------------------------------

def scrape_jobspy(searches_path: str = "config/searches.yaml", return_errors: bool = False):
    """
    Scrape jobs per search entry.  Each search may specify multiple
    {location, country_indeed} pairs (USA / India / UAE).
    """
    with open(searches_path) as f:
        config = yaml.safe_load(f)

    all_jobs: list[dict] = []
    errors = 0
    for search in config.get("searches", []):
        term = search["term"]
        default_sites = search.get("sites", ["linkedin", "indeed"])
        hours_old = search.get("hours_old", 48)
        results_wanted = search.get("results_per_site", 15)

        locations = search.get("locations") or [
            {"location": search.get("location", "USA"), "country_indeed": "USA"}
        ]

        for loc_cfg in locations:
            location = loc_cfg["location"]
            country_indeed = loc_cfg.get("country_indeed", "USA")
            sites = loc_cfg.get("sites", default_sites)
            is_remote = loc_cfg.get("is_remote", True)

            logger.info("JobSpy: '%s' | %s | sites=%s", term, location, sites)
            try:
                kwargs = {}
                if "google" in sites:
                    kwargs["google_search_term"] = f"{term} jobs remote"
                df = scrape_jobs(
                    site_name=sites,
                    search_term=term,
                    location=location,
                    is_remote=is_remote,
                    results_wanted=results_wanted,
                    hours_old=hours_old,
                    country_indeed=country_indeed,
                    **kwargs,
                )
                before = len(all_jobs)
                for _, row in df.iterrows():
                    all_jobs.append(
                        _normalize_job(
                            title=row.get("title"),
                            company=row.get("company"),
                            url=row.get("job_url"),
                            description=row.get("description", ""),
                            source=str(row.get("site", "jobspy")),
                            date_posted=row.get("date_posted"),
                            location=row.get("location", ""),
                            is_remote=row.get("is_remote"),
                        )
                    )
                logger.info(
                    "JobSpy: +%d for '%s' / %s",
                    len(all_jobs) - before, term, location,
                )
            except Exception as e:
                errors += 1
                logger.error("JobSpy failed for '%s' / %s: %s", term, location, e)

    if return_errors:
        return all_jobs, errors
    return all_jobs


# ---------------------------------------------------------------------------
# Source 2: web3.career — HTML scrape, role-filtered pages
# ---------------------------------------------------------------------------

WEB3_CAREER_BASE = "https://web3.career"

# Each entry is a URL path suffix that web3.career uses for filtered listings.
WEB3_CAREER_TAGS = [
    "remote+solidity-jobs",
    "remote+golang-jobs",
    "remote+smart-contract-jobs",
    "remote+defi-jobs",
    "remote+protocol-engineer-jobs",
    "remote+blockchain-engineer-jobs",
    "remote+backend-engineer-jobs",
    "remote+web3-engineer-jobs",
    "remote+rust-jobs",
]


def _parse_web3career_page(soup: BeautifulSoup, tag: str) -> list[dict]:
    """Extract job rows from a web3.career listing page."""
    jobs = []
    rows = soup.find_all("tr")[1:]  # skip header row
    for row in rows:
        cells = row.find_all("td")
        if len(cells) < 2:
            continue
        # 2026-07 layout: cell[0] holds title (h2), company (h3), and location;
        # cell[1] the <time> posted date; cell[2] salary; cell[3] tags.
        title_cell = cells[0]
        link_tag = title_cell.find("a", href=True)
        if not link_tag:
            continue
        h2 = title_cell.find("h2")
        title = (h2 or link_tag).get_text(strip=True)
        rel_url = link_tag.get("href", "")
        url = f"{WEB3_CAREER_BASE}{rel_url}" if rel_url.startswith("/") else rel_url

        h3 = title_cell.find("h3")
        company = h3.get_text(strip=True) if h3 else "Unknown"
        loc_span = title_cell.select_one(".job-location-mobile")
        location = (
            loc_span.get_text(" ", strip=True).replace("📍", "").strip()
            if loc_span else ""
        )
        salary    = cells[2].get_text(strip=True) if len(cells) > 2 else ""
        tags_text = cells[3].get_text(" ", strip=True) if len(cells) > 3 else ""

        description = f"Tags: {tags_text}. Location: {location}. Salary: {salary}."

        # Posted date from <time datetime="..."> anywhere in the row
        date_posted = None
        time_tag = row.find("time")
        if time_tag and time_tag.get("datetime"):
            try:
                dt_str = time_tag["datetime"].strip()
                from datetime import datetime as _dt
                dt = _dt.fromisoformat(dt_str)
                date_posted = dt.strftime("%Y-%m-%d")
            except Exception:
                pass
        if date_posted is None and len(cells) > 1:
            date_posted = _relative_date(cells[1].get_text(" ", strip=True))

        jobs.append(
            _normalize_job(
                title=title,
                company=company,
                url=url,
                description=description,
                source="web3career",
                date_posted=date_posted,
                location=location,
                is_remote=True,  # only remote+ tag pages are scraped
            )
        )
    return jobs


def scrape_web3career(
    tags: list[str] | None = None,
    max_pages: int = 3,
    return_errors: bool = False,
):
    """
    Scrape web3.career filtered listing pages.
    Paginates up to max_pages per tag.
    Politely sleeps 1 s between requests.
    """
    if tags is None:
        tags = WEB3_CAREER_TAGS

    all_jobs: list[dict] = []
    errors = 0

    for tag in tags:
        logger.info("web3.career: scraping tag=%s (up to %d pages)", tag, max_pages)
        tag_jobs = []

        for page in range(1, max_pages + 1):
            url = f"{WEB3_CAREER_BASE}/{tag}?page={page}"
            try:
                resp = _SESSION.get(url, timeout=15)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
                page_jobs = _parse_web3career_page(soup, tag)
                if not page_jobs:
                    break  # no more results
                tag_jobs.extend(page_jobs)
                time.sleep(1)
            except Exception as e:
                errors += 1
                logger.error("web3.career failed for %s page %d: %s", tag, page, e)
                break

        dated = sum(1 for job in tag_jobs if job.get("_date_known"))
        logger.info("web3.career: %d jobs for tag=%s (%d dated)", len(tag_jobs), tag, dated)
        all_jobs.extend(tag_jobs)

    if return_errors:
        return all_jobs, errors
    return all_jobs


def enrich_web3career_descriptions(jobs: list[dict], cap: int = 25) -> list[dict]:
    enriched = 0
    for job in jobs:
        if enriched >= cap:
            break
        if job.get("source") != "web3career" or not job.get("url"):
            continue
        try:
            resp = _SESSION.get(job["url"], timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = " ".join(soup.get_text(" ", strip=True).split())
            if text:
                job["description"] = text[:1500]
                enriched += 1
            time.sleep(1)
        except Exception as e:
            logger.debug("web3.career detail fetch failed for %s: %s", job.get("url", ""), e)
    logger.info("web3.career descriptions enriched: %d", enriched)
    return jobs


# ---------------------------------------------------------------------------
# Source 3: remoteok.com — free public JSON API
# ---------------------------------------------------------------------------

REMOTEOK_URL = "https://remoteok.com/api"


def scrape_remoteok(tags: list[str] | None = None, return_errors: bool = False):
    """Fetch jobs from the remoteok.com public API for each tag."""
    if not tags:
        tags = ["blockchain", "web3", "golang", "solidity", "defi"]

    jobs: list[dict] = []
    seen_ids: set[str] = set()
    errors = 0

    for tag in tags:
        logger.info("RemoteOK: fetching tag=%s", tag)
        try:
            resp = _SESSION.get(
                REMOTEOK_URL,
                params={"tag": tag},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            items = [j for j in data if isinstance(j, dict) and j.get("position")]
            added = 0
            for item in items:
                job_id = str(item.get("id", item.get("slug", "")))
                if job_id and job_id in seen_ids:
                    continue
                if job_id:
                    seen_ids.add(job_id)
                jobs.append(
                    _normalize_job(
                        title=item.get("position", ""),
                        company=item.get("company", "Unknown"),
                        url=item.get("url", ""),
                        description=item.get("description", ""),
                        source="remoteok",
                        date_posted=item.get("date"),
                    )
                )
                added += 1
            logger.info("RemoteOK: +%d for tag=%s", added, tag)
            time.sleep(0.5)
        except Exception as e:
            errors += 1
            logger.error("RemoteOK failed for tag=%s: %s", tag, e)

    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Source 4: cryptocurrencyjobs.co — engineering listings
# ---------------------------------------------------------------------------

CRYPTOCURRENCYJOBS_BASE = "https://cryptocurrencyjobs.co"
CRYPTOCURRENCYJOBS_PATHS = ["/engineering/"]


def _relative_date(text: str):
    text = text.strip().lower()
    today = datetime.now(timezone.utc).date()
    if text == "today":
        return today
    match = re.fullmatch(r"(\d+)\s*(h|d|w|mo|m|y)", text)
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2)
    days_by_unit = {
        "h": 0,
        "d": amount,
        "w": amount * 7,
        "m": amount * 30,
        "mo": amount * 30,
        "y": amount * 365,
    }
    days = days_by_unit[unit]
    return today - timedelta(days=days)


def scrape_cryptocurrencyjobs(
    paths: list[str] | None = None,
    return_errors: bool = False,
):
    if paths is None:
        paths = CRYPTOCURRENCYJOBS_PATHS

    jobs: list[dict] = []
    errors = 0
    seen_urls: set[str] = set()
    for path in paths:
        url = f"{CRYPTOCURRENCYJOBS_BASE}{path}"
        logger.info("Cryptocurrency Jobs: fetching %s", url)
        try:
            resp = _SESSION.get(url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            added = 0
            for heading in soup.find_all("h2"):
                link = heading.find("a", href=True)
                if not link:
                    continue
                title = link.get_text(" ", strip=True)
                href = link["href"]
                job_url = f"{CRYPTOCURRENCYJOBS_BASE}{href}" if href.startswith("/") else href
                if not title or job_url in seen_urls:
                    continue
                seen_urls.add(job_url)

                company_tag = heading.find_next("h3")
                company = company_tag.get_text(" ", strip=True) if company_tag else "Unknown"
                parent_text = heading.parent.get_text(" ", strip=True) if heading.parent else title
                date_posted = None
                for token in parent_text.split():
                    date_posted = _relative_date(token)
                    if date_posted:
                        break

                jobs.append(
                    _normalize_job(
                        title=title,
                        company=company,
                        url=job_url,
                        description=parent_text,
                        source="cryptocurrencyjobs",
                        date_posted=date_posted,
                        is_remote="remote" in parent_text.lower(),
                    )
                )
                added += 1
            logger.info("Cryptocurrency Jobs: +%d for %s", added, path)
        except Exception as e:
            errors += 1
            logger.error("Cryptocurrency Jobs failed for %s: %s", path, e)

    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Source 5: cryptojobslist.com RSS
# ---------------------------------------------------------------------------

CRYPTO_RSS_URL = "https://cryptojobslist.com/rss"


def scrape_crypto_rss(return_errors: bool = False):
    """
    Parse the CryptoJobsList RSS feed.
    NOTE: This feed publishes no dates — all entries get today's date and
    pass the age filter unconditionally. ~100 engineering + non-engineering
    roles; the relevance prefilter will clean out the non-tech ones.
    """
    jobs: list[dict] = []
    errors = 0
    logger.info("CryptoJobsList: fetching RSS")
    try:
        feed = feedparser.parse(CRYPTO_RSS_URL)
        for entry in feed.entries:
            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                published = datetime(*entry.published_parsed[:6]).date()
            jobs.append(
                _normalize_job(
                    title=entry.get("title", ""),
                    company=entry.get("author", "Unknown"),
                    url=entry.get("link", ""),
                    description=entry.get("summary", ""),
                    source="cryptojobslist",
                    date_posted=published,
                )
            )
        dated = sum(1 for job in jobs if job.get("_date_known"))
        logger.info("CryptoJobsList: %d entries (%d dated)", len(jobs), dated)
    except Exception as e:
        errors += 1
        logger.error("CryptoJobsList RSS failed: %s", e)
    if return_errors:
        return jobs, errors
    return jobs



# ---------------------------------------------------------------------------
# Source 6: jobstash.xyz — crypto-native job aggregator (public middleware API)
# ---------------------------------------------------------------------------

JOBSTASH_API_URL = "https://middleware.jobstash.xyz/jobs/list"
JOBSTASH_JOB_BASE = "https://jobstash.xyz/jobs"


def scrape_jobstash(
    pages: int = 2,
    limit: int = 100,
    return_errors: bool = False,
):
    """
    Fetch recent jobs from the JobStash middleware API (newest first).
    Jobs carry real epoch timestamps, locationType (REMOTE/...), and tags;
    the relevance prefilter and remote-only location filter clean the rest.
    """
    jobs: list[dict] = []
    errors = 0
    for page in range(1, pages + 1):
        logger.info("JobStash: fetching page %d (limit=%d)", page, limit)
        try:
            resp = _SESSION.get(
                JOBSTASH_API_URL,
                params={"page": page, "limit": limit},
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json().get("data", [])
            if not data:
                break
            added = 0
            for item in data:
                if not isinstance(item, dict) or not item.get("title"):
                    continue
                org = item.get("organization") or {}
                company = org.get("name") if isinstance(org, dict) else None
                url = item.get("url") or ""
                if not url and item.get("shortUUID"):
                    url = f"{JOBSTASH_JOB_BASE}/{item['shortUUID']}"
                tags = item.get("tags") or []
                tag_names = ", ".join(
                    t.get("name", "") for t in tags if isinstance(t, dict)
                )
                desc_parts = [
                    item.get("summary") or "",
                    item.get("description") or "",
                    " ".join(item.get("requirements") or []),
                    f"Tags: {tag_names}" if tag_names else "",
                ]
                date_posted = None
                ts = item.get("timestamp")
                if isinstance(ts, (int, float)) and ts > 0:
                    date_posted = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).date()
                jobs.append(
                    _normalize_job(
                        title=item.get("title", ""),
                        company=company or "Unknown",
                        url=url,
                        description=" ".join(p for p in desc_parts if p),
                        source="jobstash",
                        date_posted=date_posted,
                        location=item.get("location", ""),
                        is_remote=(item.get("locationType") == "REMOTE"),
                    )
                )
                added += 1
            logger.info("JobStash: +%d for page %d", added, page)
            time.sleep(0.5)
        except Exception as e:
            errors += 1
            logger.error("JobStash failed for page %d: %s", page, e)
            break

    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Source 7: a16z portfolio job board (Consider.com public API)
# ---------------------------------------------------------------------------
# One POST returns every remote Engineering job across the a16z portfolio.
# Jobs carry real timestamps, a `remote` flag, and direct ATS apply URLs
# (Greenhouse/Lever), so liveness checks and dedup work on the real posting.

A16Z_API_URL = "https://portfoliojobs.a16z.com/api-boards/search-jobs"
A16Z_BOARD_ID = "andreessen-horowitz"


def scrape_a16z(max_jobs: int = 400, return_errors: bool = False):
    """Fetch remote Engineering jobs from the a16z portfolio board."""
    jobs: list[dict] = []
    errors = 0
    logger.info("a16z: fetching remote Engineering jobs (max %d)", max_jobs)
    try:
        resp = _SESSION.post(
            A16Z_API_URL,
            json={
                "meta": {"size": max_jobs},
                "board": {"id": A16Z_BOARD_ID, "isParent": True},
                "query": {"remoteOnly": True, "departments": ["Engineering"]},
            },
            timeout=30,
        )
        resp.raise_for_status()
        for item in resp.json().get("jobs", []):
            if not isinstance(item, dict) or not item.get("title"):
                continue

            def _labels(field: str) -> str:
                return ", ".join(
                    (v.get("label") or "").removeprefix("resume:")
                    for v in (item.get(field) or [])
                    if isinstance(v, dict)
                )

            # List results carry no free-text description; surface the
            # structured fields so the prefilter and scorer have signal.
            desc_parts = [
                f"Roles: {_labels('jobTypes')}" if item.get("jobTypes") else "",
                f"Skills: {_labels('skills')}" if item.get("skills") else "",
                f"Seniority: {_labels('jobSeniorities')}" if item.get("jobSeniorities") else "",
                f"Markets: {_labels('markets')}" if item.get("markets") else "",
                f"Min years exp: {item['minYearsExp']}" if item.get("minYearsExp") else "",
            ]
            jobs.append(
                _normalize_job(
                    title=item.get("title", ""),
                    company=item.get("companyName", "Unknown"),
                    url=item.get("url") or item.get("applyUrl") or "",
                    description=" | ".join(p for p in desc_parts if p),
                    source="a16z",
                    date_posted=item.get("timeStamp"),
                    location=", ".join(item.get("locations") or []),
                    is_remote=item.get("remote", True),
                )
            )
        logger.info("a16z: +%d remote Engineering jobs", len(jobs))
    except Exception as e:
        errors += 1
        logger.error("a16z board failed: %s", e)
    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Source 8: Y Combinator jobs via the official Hacker News API
# ---------------------------------------------------------------------------
# YC's own job search (workatastartup.com / ycombinator.com/jobs) is
# login-walled and bot-blocked, but every YC company job post on HN is public
# through the Firebase API with real timestamps. Low volume (~30 live posts).

HN_JOBSTORIES_URL = "https://hacker-news.firebaseio.com/v0/jobstories.json"
HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{id}.json"


def scrape_hn_jobs(max_items: int = 50, return_errors: bool = False):
    """Fetch YC company job posts from the Hacker News jobstories feed."""
    jobs: list[dict] = []
    errors = 0
    logger.info("HN jobs: fetching jobstories feed")
    try:
        ids = _SESSION.get(HN_JOBSTORIES_URL, timeout=15).json() or []
    except Exception as e:
        errors += 1
        logger.error("HN jobstories feed failed: %s", e)
        if return_errors:
            return jobs, errors
        return jobs

    for item_id in ids[:max_items]:
        try:
            item = _SESSION.get(HN_ITEM_URL.format(id=item_id), timeout=15).json() or {}
            title = item.get("title", "")
            if not title:
                continue
            # Titles look like "Acme (YC W25) Is Hiring Senior Backend Engineer"
            company = title.split(" (YC")[0].strip() if " (YC" in title else "YC startup"
            date_posted = None
            if isinstance(item.get("time"), (int, float)):
                date_posted = datetime.fromtimestamp(item["time"], tz=timezone.utc).date()
            # HN titles rarely say "remote" explicitly; let the location
            # filter judge from title+text rather than forcing a flag.
            text = re.sub(r"<[^>]+>", " ", item.get("text", "") or "")
            jobs.append(
                _normalize_job(
                    title=title,
                    company=company,
                    url=item.get("url") or f"https://news.ycombinator.com/item?id={item_id}",
                    description=text,
                    source="yc-hn",
                    date_posted=date_posted,
                    location="",
                    is_remote="remote" in (title + text).lower(),
                )
            )
        except Exception as e:
            errors += 1
            logger.warning("HN item %s failed: %s", item_id, e)
    logger.info("HN jobs: +%d YC job posts", len(jobs))
    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Source 9: official company ATS boards (Greenhouse, Lever, Ashby)
# ---------------------------------------------------------------------------

def _board_entry(entry: dict | str) -> tuple[str, str]:
    if isinstance(entry, str):
        return entry, entry
    return str(entry.get("slug", "")), str(entry.get("company", entry.get("slug", "")))


def scrape_company_boards(
    greenhouse_boards: list[dict | str] | None = None,
    lever_orgs: list[dict | str] | None = None,
    ashby_boards: list[dict | str] | None = None,
    return_errors: bool = False,
):
    """Fetch public job JSON from verified company ATS boards."""
    jobs: list[dict] = []
    errors = 0

    for entry in greenhouse_boards or []:
        slug, company = _board_entry(entry)
        try:
            response = _SESSION.get(
                f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
                params={"content": "true"}, timeout=20,
            )
            response.raise_for_status()
            for item in response.json().get("jobs", []):
                description = BeautifulSoup(
                    html.unescape(item.get("content", "")), "html.parser"
                ).get_text(" ", strip=True)
                location = (item.get("location") or {}).get("name", "")
                jobs.append(_normalize_job(
                    title=item.get("title", ""), company=company,
                    url=item.get("absolute_url", ""), description=description,
                    source="greenhouse", date_posted=item.get("updated_at"),
                    location=location, is_remote="remote" in location.lower(),
                ))
        except Exception as error:
            errors += 1
            logger.error("Greenhouse board failed for %s: %s", slug, error)

    for entry in lever_orgs or []:
        slug, company = _board_entry(entry)
        try:
            response = _SESSION.get(
                f"https://api.lever.co/v0/postings/{slug}",
                params={"mode": "json"}, timeout=20,
            )
            response.raise_for_status()
            for item in response.json():
                categories = item.get("categories") or {}
                location = categories.get("location", "")
                created = item.get("createdAt")
                date_posted = None
                if isinstance(created, (int, float)):
                    date_posted = datetime.fromtimestamp(
                        created / 1000, tz=timezone.utc
                    ).date()
                description = item.get("descriptionPlain", "") or ""
                jobs.append(_normalize_job(
                    title=item.get("text", ""), company=company,
                    url=item.get("hostedUrl", ""), description=description,
                    source="lever", date_posted=date_posted, location=location,
                    is_remote="remote" in f"{location} {description[:500]}".lower(),
                ))
        except Exception as error:
            errors += 1
            logger.error("Lever board failed for %s: %s", slug, error)

    for entry in ashby_boards or []:
        slug, company = _board_entry(entry)
        try:
            response = _SESSION.get(
                f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=20
            )
            response.raise_for_status()
            for item in response.json().get("jobs", []):
                jobs.append(_normalize_job(
                    title=item.get("title", ""), company=company,
                    url=item.get("jobUrl") or item.get("applyUrl", ""),
                    description=item.get("descriptionPlain", "") or "",
                    source="ashby", date_posted=item.get("publishedAt"),
                    location=item.get("location", ""),
                    is_remote=item.get("isRemote", False),
                ))
        except Exception as error:
            errors += 1
            logger.error("Ashby board failed for %s: %s", slug, error)

    logger.info("Company ATS boards: +%d jobs (%d errors)", len(jobs), errors)
    if return_errors:
        return jobs, errors
    return jobs


# ---------------------------------------------------------------------------
# Deduplication & age filter
# ---------------------------------------------------------------------------

def _deduplicate(jobs: list[dict]) -> list[dict]:
    """
    Remove duplicate jobs by URL first, then by normalised title+company.
    The same job often appears with different URLs when scraped across
    multiple regions (e.g. LinkedIn India vs LinkedIn USA).
    """
    seen_urls: set[str] = set()
    seen_keys: set[str] = set()
    unique: list[dict] = []

    for job in jobs:
        url = job["url"]
        key = job_fingerprint(job)

        if url and url in seen_urls:
            continue
        if key and key in seen_keys:
            continue

        if url:
            seen_urls.add(url)
        if key:
            seen_keys.add(key)
        unique.append(job)

    return unique


def _filter_recent(jobs: list[dict], max_age_hours: int, unknown_date_policy: str = "keep") -> list[dict]:
    """
    Keep jobs posted within max_age_hours.
    Jobs with unknown dates follow unknown_date_policy: keep | drop.
    """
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


def _quarantine_if_missing_dates(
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


def _strip_internal(jobs: list[dict]) -> list[dict]:
    for job in jobs:
        job.pop("_date_known", None)
    return jobs


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def discover_jobs(
    searches_path: str = "config/searches.yaml",
    candidate_profile: dict | None = None,
    max_age_hours: int = 48,
    return_trace: bool = False,
) -> list[dict] | dict[str, list[dict]]:
    """
    Run all discovery sources → deduplicate → age-filter → relevance prefilter.
    Returns a clean, relevant list of job dicts ready for AI scoring.
    """
    with open(searches_path) as f:
        config = yaml.safe_load(f)

    niche_max_age = config.get("niche_sources_max_age_hours", 336)
    unknown_date_policy = config.get("unknown_date_policy", "keep")
    remoteok_tags = config.get("remoteok_tags", ["blockchain", "web3", "golang", "solidity", "defi"])
    web3career_tags = config.get("web3career_tags", WEB3_CAREER_TAGS)
    web3career_pages = config.get("web3career_pages", 3)
    cryptocurrencyjobs_paths = config.get("cryptocurrencyjobs_paths", CRYPTOCURRENCYJOBS_PATHS)

    all_jobs: list[dict] = []
    source_summary = {
        "jobspy": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "web3career": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "remoteok": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "cryptocurrencyjobs": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "cryptojobslist": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "jobstash": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "a16z": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "yc-hn": {"fetched": 0, "kept_after_age": 0, "errors": 0},
        "company-ats": {"fetched": 0, "kept_after_age": 0, "errors": 0},
    }

    # 1. python-jobspy (LinkedIn + Indeed, multi-region, age-filtered strictly)
    scraped_jobspy, jobspy_errors = scrape_jobspy(searches_path, return_errors=True)
    jobspy_jobs = _filter_recent(scraped_jobspy, max_age_hours, unknown_date_policy)
    source_summary["jobspy"] = {
        "fetched": len(scraped_jobspy),
        "kept_after_age": len(jobspy_jobs),
        "errors": jobspy_errors,
    }
    all_jobs.extend(jobspy_jobs)
    logger.info("JobSpy after age filter: %d", len(jobspy_jobs))

    # 2. web3.career (niche source)
    scraped_web3, web3_errors = scrape_web3career(
        tags=web3career_tags,
        max_pages=web3career_pages,
        return_errors=True,
    )
    web3_fetched = len(scraped_web3)
    scraped_web3, web3_healthy = _quarantine_if_missing_dates(
        "web3career", scraped_web3
    )
    if not web3_healthy:
        web3_errors += 1
    web3_jobs = _filter_recent(scraped_web3, niche_max_age, unknown_date_policy)
    source_summary["web3career"] = {
        "fetched": web3_fetched,
        "kept_after_age": len(web3_jobs),
        "errors": web3_errors,
        "healthy": web3_healthy,
    }
    all_jobs.extend(web3_jobs)
    logger.info("web3.career: %d", len(web3_jobs))

    # 3. remoteok (niche age window for crypto/web3 listings)
    scraped_remoteok, remoteok_errors = scrape_remoteok(tags=remoteok_tags, return_errors=True)
    remoteok_jobs = _filter_recent(scraped_remoteok, niche_max_age, unknown_date_policy)
    source_summary["remoteok"] = {
        "fetched": len(scraped_remoteok),
        "kept_after_age": len(remoteok_jobs),
        "errors": remoteok_errors,
    }
    all_jobs.extend(remoteok_jobs)
    logger.info("RemoteOK after age filter: %d", len(remoteok_jobs))

    # 4. Cryptocurrency Jobs engineering listings
    scraped_cryptocurrencyjobs, cryptocurrencyjobs_errors = scrape_cryptocurrencyjobs(
        paths=cryptocurrencyjobs_paths,
        return_errors=True,
    )
    cryptocurrencyjobs = _filter_recent(
        scraped_cryptocurrencyjobs,
        niche_max_age,
        unknown_date_policy,
    )
    source_summary["cryptocurrencyjobs"] = {
        "fetched": len(scraped_cryptocurrencyjobs),
        "kept_after_age": len(cryptocurrencyjobs),
        "errors": cryptocurrencyjobs_errors,
    }
    all_jobs.extend(cryptocurrencyjobs)
    logger.info("Cryptocurrency Jobs after age filter: %d", len(cryptocurrencyjobs))

    # 5. CryptoJobsList RSS — removed 2026-07: feed returns 0 entries (dead).
    # source_summary keeps its zeroed "cryptojobslist" entry for schema stability.

    # 6. JobStash (crypto-native aggregator; real dates)
    scraped_jobstash, jobstash_errors = scrape_jobstash(
        pages=config.get("jobstash_pages", 2),
        return_errors=True,
    )
    jobstash_jobs = _filter_recent(scraped_jobstash, niche_max_age, unknown_date_policy)
    source_summary["jobstash"] = {
        "fetched": len(scraped_jobstash),
        "kept_after_age": len(jobstash_jobs),
        "errors": jobstash_errors,
    }
    all_jobs.extend(jobstash_jobs)
    logger.info("JobStash after age filter: %d", len(jobstash_jobs))

    # 7. a16z portfolio board (remote Engineering; real dates, ATS apply URLs)
    scraped_a16z, a16z_errors = scrape_a16z(
        max_jobs=config.get("a16z_max_jobs", 400),
        return_errors=True,
    )
    a16z_jobs = _filter_recent(scraped_a16z, niche_max_age, unknown_date_policy)
    source_summary["a16z"] = {
        "fetched": len(scraped_a16z),
        "kept_after_age": len(a16z_jobs),
        "errors": a16z_errors,
    }
    all_jobs.extend(a16z_jobs)
    logger.info("a16z after age filter: %d", len(a16z_jobs))

    # 8. YC job posts via the Hacker News API (real dates)
    scraped_hn, hn_errors = scrape_hn_jobs(
        max_items=config.get("hn_jobs_max_items", 50),
        return_errors=True,
    )
    hn_jobs = _filter_recent(scraped_hn, niche_max_age, unknown_date_policy)
    source_summary["yc-hn"] = {
        "fetched": len(scraped_hn),
        "kept_after_age": len(hn_jobs),
        "errors": hn_errors,
    }
    all_jobs.extend(hn_jobs)
    logger.info("YC (HN) after age filter: %d", len(hn_jobs))

    # 9. Verified official company ATS JSON boards
    scraped_ats, ats_errors = scrape_company_boards(
        greenhouse_boards=config.get("greenhouse_boards", []),
        lever_orgs=config.get("lever_orgs", []),
        ashby_boards=config.get("ashby_boards", []),
        return_errors=True,
    )
    ats_jobs = _filter_recent(scraped_ats, niche_max_age, unknown_date_policy)
    source_summary["company-ats"] = {
        "fetched": len(scraped_ats),
        "kept_after_age": len(ats_jobs),
        "errors": ats_errors,
    }
    all_jobs.extend(ats_jobs)
    logger.info("Company ATS after age filter: %d", len(ats_jobs))
    logger.info("Stage 1 source summary: %s", source_summary)

    raw_jobs = list(all_jobs)

    # Deduplicate across all sources
    deduped_jobs = _deduplicate(all_jobs)
    logger.info("After dedup: %d", len(deduped_jobs))

    # Location filter — remote-only policy (workable from India)
    eligibility_policy = CandidateEligibilityPolicy.from_profile(candidate_profile)
    located_jobs = location_filter(deduped_jobs, eligibility_policy)

    # Relevance prefilter (A+B)
    filtered_jobs = prefilter_jobs(located_jobs)
    filtered_jobs = enrich_web3career_descriptions(filtered_jobs)

    raw_jobs = _strip_internal(raw_jobs)
    deduped_jobs = _strip_internal(deduped_jobs)
    filtered_jobs = _strip_internal(filtered_jobs)

    logger.info("Stage 1 complete: %d relevant jobs", len(filtered_jobs))
    if return_trace:
        return {
            "raw": raw_jobs,
            "deduped": deduped_jobs,
            "filtered": filtered_jobs,
        }
    return filtered_jobs
