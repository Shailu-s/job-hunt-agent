"""
Stage 1: Job Discovery
Sources:
  1. python-jobspy       — LinkedIn + Indeed, multi-region (USA / India / UAE)
  2. web3.career         — HTML scrape, filtered by role tag (solidity, golang, defi, etc.)
  3. remoteok.com        — free public JSON API, tagged by skill
  4. cryptojobslist      — RSS feed (no dates, all entries pass age filter)
  5. remote3.co          — RSS feed (/api/rss), dated entries
  6. cryptocurrencyjobs  — HTML scrape of /engineering/ page, relative dates
  7. Hacker News         — monthly "Who is hiring?" RSS via hnrss.org

After collecting, runs a two-pass relevance filter before returning:
  Pass A — title blocklist  : drop obvious non-engineering / wrong-level roles
  Pass B — keyword scoring  : require at least one core-skill signal in title+description
"""

import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import requests
import yaml
from bs4 import BeautifulSoup
from jobspy import scrape_jobs

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}

# ---------------------------------------------------------------------------
# Relevance filter — Pass A (title blocklist) + Pass B (keyword scoring)
# ---------------------------------------------------------------------------

# Roles / seniority levels we never want — matched against the job TITLE only.
# Keep this tight: only things that are *never* relevant regardless of description.
_TITLE_BLOCKLIST: list[str] = [
    # seniority mismatches
    r"\bjunior\b", r"\bintern(ship)?\b", r"\bentry.?level\b",
    r"\bstaff\b", r"\bprincipal\b", r"\bdistinguished\b",
    # management / leadership
    r"\bvp\b", r"\bvice.?president\b", r"\bdirector\b",
    r"\bhead of\b", r"\bchief\b", r"\bc[tse]o\b",
    r"\bmanager\b", r"\bteam.?lead\b",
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
    r"\bfull.?stack developer\b", r"\bfull.?stack engineer\b",
    r"\bfullstack\b",
    # data / ML (not your domain)
    r"\bdata scientist\b", r"\bml engineer\b", r"\bai engineer\b",
    r"\bmachine learning engineer\b", r"\bdata analyst\b",
    r"\bdata engineer\b", r"\bmlops\b",
    # other
    r"\bsecurity engineer\b", r"\bpenetration tester\b",
    r"\bdevops engineer\b", r"\bsre\b", r"\bsite reliability\b",
    r"\bcloud engineer\b", r"\binfrastructure engineer\b",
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
) -> dict:
    """Return a standardised job dict."""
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
        "title": str(title or "").strip(),
        "company": str(company or "Unknown").strip(),
        "url": str(url or "").strip(),
        "description": str(description or "").strip()[:4000],
        "source": source,
        "date_posted": (
            str(date_posted) if date_posted
            else str(datetime.now(timezone.utc).date())
        ),
        "_date_known": date_posted is not None,
    }


# ---------------------------------------------------------------------------
# Source 1: python-jobspy — LinkedIn + Indeed, multi-region
# ---------------------------------------------------------------------------

def scrape_jobspy(searches_path: str = "config/searches.yaml") -> list[dict]:
    """
    Scrape jobs per search entry.  Each search may specify multiple
    {location, country_indeed} pairs (USA / India / UAE).
    """
    with open(searches_path) as f:
        config = yaml.safe_load(f)

    all_jobs: list[dict] = []
    for search in config.get("searches", []):
        term = search["term"]
        sites = search.get("sites", ["linkedin", "indeed"])
        hours_old = search.get("hours_old", 48)
        results_wanted = search.get("results_per_site", 15)

        locations = search.get("locations") or [
            {"location": search.get("location", "USA"), "country_indeed": "USA"}
        ]

        for loc_cfg in locations:
            location = loc_cfg["location"]
            country_indeed = loc_cfg.get("country_indeed", "USA")

            logger.info("JobSpy: '%s' | %s | sites=%s", term, location, sites)
            try:
                df = scrape_jobs(
                    site_name=sites,
                    search_term=term,
                    location=location,
                    is_remote=True,
                    results_wanted=results_wanted,
                    hours_old=hours_old,
                    country_indeed=country_indeed,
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
                        )
                    )
                logger.info(
                    "JobSpy: +%d for '%s' / %s",
                    len(all_jobs) - before, term, location,
                )
            except Exception as e:
                logger.error("JobSpy failed for '%s' / %s: %s", term, location, e)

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
        # First cell contains the job title link
        title_cell = cells[0]
        link_tag = title_cell.find("a", href=True)
        if not link_tag:
            continue
        title = link_tag.get_text(strip=True)
        rel_url = link_tag.get("href", "")
        url = f"{WEB3_CAREER_BASE}{rel_url}" if rel_url.startswith("/") else rel_url

        company   = cells[1].get_text(strip=True) if len(cells) > 1 else "Unknown"
        location  = cells[3].get_text(strip=True) if len(cells) > 3 else ""
        tags_text = cells[5].get_text(strip=True) if len(cells) > 5 else ""

        description = f"Tags: {tags_text}. Location: {location}."

        # Parse exact date from <time datetime="2026-03-09 05:03:09+07:00"> in cell[2]
        date_posted = None
        if len(cells) > 2:
            time_tag = cells[2].find("time")
            if time_tag and time_tag.get("datetime"):
                try:
                    dt_str = time_tag["datetime"].strip()
                    dt = datetime.fromisoformat(dt_str)
                    date_posted = dt.strftime("%Y-%m-%d")
                except Exception:
                    pass

        jobs.append(
            _normalize_job(
                title=title,
                company=company,
                url=url,
                description=description,
                source="web3career",
                date_posted=date_posted,
            )
        )
    return jobs


def scrape_web3career(
    tags: list[str] | None = None,
    max_pages: int = 3,
) -> list[dict]:
    """
    Scrape web3.career filtered listing pages.
    Paginates up to max_pages per tag.
    Politely sleeps 1 s between requests.
    """
    if tags is None:
        tags = WEB3_CAREER_TAGS

    all_jobs: list[dict] = []

    for tag in tags:
        logger.info("web3.career: scraping tag=%s (up to %d pages)", tag, max_pages)
        tag_jobs = []

        for page in range(1, max_pages + 1):
            url = f"{WEB3_CAREER_BASE}/{tag}?page={page}"
            try:
                resp = requests.get(url, headers=_HEADERS, timeout=15)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
                page_jobs = _parse_web3career_page(soup, tag)
                if not page_jobs:
                    break  # no more results
                tag_jobs.extend(page_jobs)
                time.sleep(1)
            except Exception as e:
                logger.error("web3.career failed for %s page %d: %s", tag, page, e)
                break

        logger.info("web3.career: %d jobs for tag=%s", len(tag_jobs), tag)
        all_jobs.extend(tag_jobs)

    return all_jobs


# ---------------------------------------------------------------------------
# Source 3: remoteok.com — free public JSON API
# ---------------------------------------------------------------------------

REMOTEOK_URL = "https://remoteok.com/api"


def scrape_remoteok(tags: list[str] | None = None) -> list[dict]:
    """Fetch jobs from the remoteok.com public API for each tag."""
    if not tags:
        tags = ["blockchain", "web3", "golang", "solidity", "defi", "full-stack-developer","go","smart contract"]

    jobs: list[dict] = []
    seen_ids: set[str] = set()

    for tag in tags:
        logger.info("RemoteOK: fetching tag=%s", tag)
        try:
            resp = requests.get(
                REMOTEOK_URL,
                params={"tag": tag},
                headers=_HEADERS,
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
            logger.error("RemoteOK failed for tag=%s: %s", tag, e)

    return jobs


# ---------------------------------------------------------------------------
# Source 4: cryptojobslist.com RSS
# ---------------------------------------------------------------------------

CRYPTO_RSS_URL = "https://api.cryptojobslist.com/rss.xml"


def scrape_crypto_rss() -> list[dict]:
    """
    Parse the CryptoJobsList RSS feed.
    NOTE: This feed publishes no dates — all entries get today's date and
    pass the age filter unconditionally. ~100 engineering + non-engineering
    roles; the relevance prefilter will clean out the non-tech ones.
    """
    jobs: list[dict] = []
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
        logger.info("CryptoJobsList: %d entries", len(jobs))
    except Exception as e:
        logger.error("CryptoJobsList RSS failed: %s", e)
    return jobs


# ---------------------------------------------------------------------------
# Source 5: remote3.co — RSS feed with keyword pre-filter
# ---------------------------------------------------------------------------

REMOTE3_RSS_URL = "https://www.remote3.co/api/rss"

# Only keep RSS entries whose title contains at least one of these keywords.
# Category pages on remote3 use JS rendering so RSS + pre-filter is the only option.
_REMOTE3_KEYWORDS = [
    "golang", "go ", "solidity", "blockchain", "web3", "defi",
    "smart contract", "backend", "protocol", "ethereum", "evm",
    "rust", "crypto", "layer 2", "l2", "geth", "grpc",
    "full stack", "fullstack", "full-stack",
    "distributed systems", "microservice","p2p",
]


def scrape_remote3_rss() -> list[dict]:
    """
    Parse the remote3.co RSS feed.
    Title format: "Job Title at Company" — company extracted from the suffix.
    pubDate is present in RFC 822 format.
    Pre-filters by keyword so irrelevant roles (content creator, CPO, etc.) are
    dropped before hitting the main relevance prefilter.
    """
    jobs: list[dict] = []
    logger.info("remote3: fetching RSS")
    try:
        feed = feedparser.parse(REMOTE3_RSS_URL)
        skipped = 0
        for entry in feed.entries:
            raw_title = entry.get("title", "")
            title_lower = raw_title.lower()
            if not any(kw in title_lower for kw in _REMOTE3_KEYWORDS):
                skipped += 1
                continue

            # "Senior Engineer at Acme" → title="Senior Engineer", company="Acme"
            if " at " in raw_title:
                job_title, company = raw_title.rsplit(" at ", 1)
            else:
                job_title, company = raw_title, "Unknown"

            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                published = datetime(*entry.published_parsed[:6]).date()

            jobs.append(
                _normalize_job(
                    title=job_title.strip(),
                    company=company.strip(),
                    url=entry.get("link", ""),
                    description=entry.get("summary", ""),
                    source="remote3",
                    date_posted=published,
                )
            )
        logger.info("remote3: %d entries kept, %d skipped by keyword filter", len(jobs), skipped)
    except Exception as e:
        logger.error("remote3 RSS failed: %s", e)
    return jobs


# ---------------------------------------------------------------------------
# Source 6: cryptocurrencyjobs.co — tag-filtered HTML scrape
# ---------------------------------------------------------------------------

CRYPTOCURRENCYJOBS_BASE = "https://cryptocurrencyjobs.co"

# Tag pages that match your skills — each is a separate listing page
CRYPTOCURRENCYJOBS_TAGS = [
    "golang",
    "go",
    "full-stack-engineer",
    "solidity",
    "blockchain",
    "web3",
    "full-stack-developer",
    "smart-contracts",
    "defi",
    "backend",
    "ethereum",
]


def _parse_relative_date(rel: str) -> str | None:
    """
    Convert relative date strings like '1d', '5d', '2w' to ISO date strings.
    Returns None if unparseable.
    """
    rel = rel.strip().lower()
    today = datetime.now(timezone.utc).date()
    m = re.match(r"(\d+)([dw])", rel)
    if not m:
        return None
    amount, unit = int(m.group(1)), m.group(2)
    delta = timedelta(days=amount if unit == "d" else amount * 7)
    return str(today - delta)


def scrape_cryptocurrencyjobs(tags: list[str] | None = None) -> list[dict]:
    """
    Scrape cryptocurrencyjobs.co tag-specific listing pages.
    HTML structure per job entry (inside <li>):
        <a href="/<tag>/<slug>/"><h2>Job Title</h2></a>
        <h3><a href="/startups/<company>/">Company</a></h3>
        <div>6d</div>   ← relative date
    Company is in <h3> sibling of the title link inside the same <li>.
    """
    if tags is None:
        tags = CRYPTOCURRENCYJOBS_TAGS

    jobs: list[dict] = []
    seen_urls: set[str] = set()

    for tag in tags:
        url = f"{CRYPTOCURRENCYJOBS_BASE}/{tag}/"
        logger.info("cryptocurrencyjobs: scraping tag=%s", tag)
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # Job title links wrap an <h2> — reliable selector across all tag pages
            for link in soup.find_all("a", href=True):
                if not link.find("h2"):
                    continue

                href = link.get("href", "")
                job_url = f"{CRYPTOCURRENCYJOBS_BASE}{href}" if href.startswith("/") else href
                if job_url in seen_urls:
                    continue
                seen_urls.add(job_url)

                title = link.find("h2").get_text(strip=True)
                if not title:
                    continue

                # Company is in <h3><a href="/startups/..."> — sibling inside same <li>
                company = "Unknown"
                li = link.find_parent("li")
                if li:
                    h3 = li.find("h3")
                    if h3:
                        company_link = h3.find("a")
                        if company_link:
                            company = company_link.get_text(strip=True)

                # Date: <div> with exactly a relative date like "6d" or "2w"
                date_posted = None
                if li:
                    for div in li.find_all("div"):
                        text = div.get_text(strip=True)
                        if re.match(r"^\d+[dw]$", text):
                            date_posted = _parse_relative_date(text)
                            break

                jobs.append(
                    _normalize_job(
                        title=title,
                        company=company,
                        url=job_url,
                        description="",
                        source="cryptocurrencyjobs",
                        date_posted=date_posted,
                    )
                )

            time.sleep(0.5)
        except Exception as e:
            logger.error("cryptocurrencyjobs failed for tag=%s: %s", tag, e)

    logger.info("cryptocurrencyjobs: %d jobs across %d tags", len(jobs), len(tags))
    return jobs


# ---------------------------------------------------------------------------
# Source 7: Hacker News "Who is hiring?" — hnrss.org RSS
# ---------------------------------------------------------------------------

HN_WHOISHIRING_RSS = "https://hnrss.org/whoishiring"

# HN comment text is HTML — convert block tags to newlines, strip the rest
_HTML_BLOCK_RE = re.compile(r"<(?:br\s*/?|/?p|/?li|/?div)[^>]*>", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")

# HN has no tag pages — filter by keyword presence in full comment text
_HN_KEYWORDS = [
    "golang", "go ", "solidity", "blockchain", "web3", "defi",
    "smart contract", "backend", "protocol", "ethereum", "evm",
    "rust", "crypto", "layer 2", "l2", "geth", "grpc",
    "full stack", "fullstack", "full-stack",
    "distributed systems", "microservice","p2p",
]


def _strip_html(text: str) -> str:
    text = _HTML_BLOCK_RE.sub("\n", text)
    text = _HTML_TAG_RE.sub("", text)
    return text.strip()


def scrape_hn_whoishiring() -> list[dict]:
    """
    Parse the hnrss.org/whoishiring RSS feed — comments from the monthly
    'Ask HN: Who is hiring?' thread.

    Valid job posts use one of these first-line formats:
        Format A: "Company | Location | Type | URL"
        Format B: "Company (https://...) — Job Title"

    Skips sub-thread replies that start with "Location:" and have no pipe
    separator — those are location clarifications, not job posts.
    """
    jobs: list[dict] = []
    logger.info("HN whoishiring: fetching RSS")
    try:
        feed = feedparser.parse(HN_WHOISHIRING_RSS)
        skipped = 0
        for entry in feed.entries:
            raw_desc = entry.get("summary", entry.get("description", ""))
            description = _strip_html(raw_desc).strip()

            first_line = description.split("\n")[0].strip() if description else ""

            # Skip sub-thread replies: "Location: X" with no pipe separator
            if not first_line or (
                first_line.lower().startswith("location:")
                and "|" not in first_line
            ):
                skipped += 1
                continue

            # Keyword filter — drop posts with no relevant tech signal
            desc_lower = description.lower()
            if not any(kw in desc_lower for kw in _HN_KEYWORDS):
                skipped += 1
                continue

            # Format A: "Company | Location | ..."  (most common)
            if "|" in first_line:
                parts = [p.strip() for p in first_line.split("|")]
                company = parts[0]
                title = f"{parts[0]} — {parts[1]}" if len(parts) >= 2 else parts[0]

            # Format B: "Company (url) — Job Title"
            elif " — " in first_line:
                left, right = first_line.split(" — ", 1)
                # Strip inline URLs like "(https://company.com)"
                company = re.sub(r"\s*\(https?://[^)]+\)", "", left).strip()
                title = right.strip()

            else:
                # Unrecognised format — use first 60 chars as both
                company = first_line[:60]
                title = first_line

            # Clean company name (remove any leftover inline URLs)
            company = re.sub(r"\s*\(https?://[^)]+\)", "", company).strip() or "Unknown"

            url = entry.get("link", "")

            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                published = datetime(*entry.published_parsed[:6]).date()

            jobs.append(
                _normalize_job(
                    title=title,
                    company=company,
                    url=url,
                    description=description[:4000],
                    source="hn_whoishiring",
                    date_posted=published,
                )
            )
        logger.info("HN whoishiring: %d entries kept, %d skipped", len(jobs), skipped)
    except Exception as e:
        logger.error("HN whoishiring RSS failed: %s", e)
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
    def _key(job: dict) -> str:
        title = re.sub(r"[^a-z0-9]", "", job.get("title", "").lower())
        company = re.sub(r"[^a-z0-9]", "", job.get("company", "").lower())
        return f"{title}::{company}"

    seen_urls: set[str] = set()
    seen_keys: set[str] = set()
    unique: list[dict] = []

    for job in jobs:
        url = job["url"]
        key = _key(job)

        if url and url in seen_urls:
            continue
        if key in seen_keys:
            continue

        if url:
            seen_urls.add(url)
        seen_keys.add(key)
        unique.append(job)

    return unique


def _filter_recent(jobs: list[dict], max_age_hours: int) -> list[dict]:
    """
    Keep jobs posted within max_age_hours.
    Jobs with _date_known=False (CryptoJobsList, web3.career) always pass —
    their dates are unknown, not old.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=max_age_hours)).date()
    recent = []
    for job in jobs:
        if not job.get("_date_known", True):
            recent.append(job)
            continue
        try:
            posted = datetime.strptime(job["date_posted"], "%Y-%m-%d").date()
            if posted >= cutoff:
                recent.append(job)
        except (ValueError, TypeError):
            recent.append(job)
    return recent


def _strip_internal(jobs: list[dict]) -> list[dict]:
    for job in jobs:
        job.pop("_date_known", None)
    return jobs


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def discover_jobs(
    searches_path: str = "config/searches.yaml",
    profile_skills: list[str] | None = None,
    max_age_hours: int = 48,
    return_trace: bool = False,
) -> list[dict] | dict[str, list[dict]]:
    """
    Run all discovery sources → deduplicate → age-filter → relevance prefilter.
    Returns a clean, relevant list of job dicts ready for AI scoring.
    """
    with open(searches_path) as f:
        config = yaml.safe_load(f)

    niche_max_age = config.get("niche_sources_max_age_hours", 240)
    remoteok_tags = config.get("remoteok_tags", ["blockchain", "web3", "golang", "solidity", "defi"])
    web3career_tags = config.get("web3career_tags", WEB3_CAREER_TAGS)
    web3career_pages = config.get("web3career_pages", 3)
    cryptocurrencyjobs_tags = config.get("cryptocurrencyjobs_tags", CRYPTOCURRENCYJOBS_TAGS)

    all_jobs: list[dict] = []

    # 1. python-jobspy (LinkedIn + Indeed, multi-region, age-filtered strictly)
    jobspy_jobs = _filter_recent(scrape_jobspy(searches_path), max_age_hours)
    all_jobs.extend(jobspy_jobs)
    logger.info("JobSpy after age filter: %d", len(jobspy_jobs))

    # 2. web3.career (no dates — passes age filter; niche source)
    web3_jobs = scrape_web3career(tags=web3career_tags, max_pages=web3career_pages)
    all_jobs.extend(web3_jobs)
    logger.info("web3.career: %d", len(web3_jobs))

    # 3. remoteok (10-day window for niche crypto/web3 listings)
    remoteok_jobs = _filter_recent(scrape_remoteok(tags=remoteok_tags), niche_max_age)
    all_jobs.extend(remoteok_jobs)
    logger.info("RemoteOK after age filter: %d", len(remoteok_jobs))

    # 4. CryptoJobsList RSS (no dates — all pass)
    crypto_jobs = scrape_crypto_rss()
    all_jobs.extend(crypto_jobs)
    logger.info("CryptoJobsList: %d", len(crypto_jobs))

    # 5. remote3.co RSS (dated entries, use niche age window)
    remote3_jobs = _filter_recent(scrape_remote3_rss(), niche_max_age)
    all_jobs.extend(remote3_jobs)
    logger.info("remote3 after age filter: %d", len(remote3_jobs))

    # 6. cryptocurrencyjobs.co HTML scrape (tag-filtered, use niche age window)
    cryptojobs_jobs = _filter_recent(scrape_cryptocurrencyjobs(tags=cryptocurrencyjobs_tags), niche_max_age)
    all_jobs.extend(cryptojobs_jobs)
    logger.info("cryptocurrencyjobs after age filter: %d", len(cryptojobs_jobs))

    # 7. HN "Who is hiring?" RSS (dated, monthly thread — use niche age window)
    hn_jobs = _filter_recent(scrape_hn_whoishiring(), niche_max_age)
    all_jobs.extend(hn_jobs)
    logger.info("HN whoishiring after age filter: %d", len(hn_jobs))

    raw_jobs = list(all_jobs)

    # Deduplicate across all sources
    deduped_jobs = _deduplicate(all_jobs)
    logger.info("After dedup: %d", len(deduped_jobs))

    # Relevance prefilter (A+B)
    filtered_jobs = prefilter_jobs(deduped_jobs)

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
