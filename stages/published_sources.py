"""Adapters for published remote feeds and recruiter job pages."""

from datetime import datetime, timezone
import json
import logging
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup

from stages.job import normalize_job


logger = logging.getLogger(__name__)
_HEADERS = {"User-Agent": "job-hunt-agent/1.0 (+personal job search)"}
GOOGLE_CAREERS_URL = "https://www.google.com/about/careers/applications/jobs/results/"


def _text(html: str) -> str:
    return BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)


def _date(value) -> str:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%d")
    return str(value or "")


def normalize_remotive(payload: dict) -> list[dict]:
    jobs = []
    for item in payload.get("jobs", []):
        salary = item.get("salary") or ""
        jobs.append(normalize_job(
            title=item.get("title"), company=item.get("company_name"),
            url=item.get("url"), description=f"{_text(item.get('description', ''))} Salary: {salary}",
            source="remotive", date_posted=item.get("publication_date"),
            location=item.get("candidate_required_location", ""), is_remote=True,
        ))
    return jobs


def normalize_jobicy(payload: dict) -> list[dict]:
    jobs = []
    for item in payload.get("jobs", []):
        salary = " ".join(str(item.get(key) or "") for key in (
            "annualSalaryMin", "annualSalaryMax", "salaryCurrency"
        )).strip()
        jobs.append(normalize_job(
            title=item.get("jobTitle"), company=item.get("companyName"),
            url=item.get("url"), description=f"{_text(item.get('jobDescription', ''))} Salary: {salary}",
            source="jobicy", date_posted=item.get("pubDate"),
            location=item.get("jobGeo", ""), is_remote=True,
        ))
    return jobs


def normalize_arbeitnow(payload: dict) -> list[dict]:
    jobs = []
    for item in payload.get("data", []):
        jobs.append(normalize_job(
            title=item.get("title"), company=item.get("company_name"),
            url=item.get("url"), description=_text(item.get("description", "")),
            source="arbeitnow", date_posted=_date(item.get("created_at")),
            location=item.get("location", ""), is_remote=item.get("remote", False),
        ))
    return jobs


def normalize_remote_rss(entries, source: str) -> list[dict]:
    jobs = []
    for entry in entries:
        title = entry.get("title", "")
        company = entry.get("author") or entry.get("company") or "Unknown"
        if source == "weworkremotely" and ":" in title:
            company, title = (part.strip() for part in title.split(":", 1))
        jobs.append(normalize_job(
            title=title, company=company, url=entry.get("link"),
            description=_text(entry.get("summary", "")), source=source,
            date_posted=entry.get("published"), location="Remote", is_remote=True,
        ))
    return jobs


def fetch_remote_feeds(return_errors: bool = False):
    jobs: list[dict] = []
    errors = 0
    endpoints = (
        ("remotive", "https://remotive.com/api/remote-jobs"),
        ("jobicy", "https://jobicy.com/api/v2/remote-jobs?count=100&geo=apac"),
        ("arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    )
    normalizers = {
        "remotive": normalize_remotive,
        "jobicy": normalize_jobicy,
        "arbeitnow": normalize_arbeitnow,
    }
    for source, url in endpoints:
        try:
            response = requests.get(url, headers=_HEADERS, timeout=25)
            response.raise_for_status()
            jobs.extend(normalizers[source](response.json()))
        except Exception as error:
            errors += 1
            logger.warning("%s feed failed: %s", source, error)
    try:
        feed = feedparser.parse("https://weworkremotely.com/categories/remote-programming-jobs.rss")
        if getattr(feed, "bozo", False) and not feed.entries:
            raise ValueError(str(getattr(feed, "bozo_exception", "invalid RSS")))
        jobs.extend(normalize_remote_rss(feed.entries, "weworkremotely"))
    except Exception as error:
        errors += 1
        logger.warning("weworkremotely feed failed: %s", error)
    return (jobs, errors) if return_errors else jobs


def parse_google_careers(html: str) -> list[dict]:
    """Parse the server-rendered official Google Careers result cards."""
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    seen = set()
    for link in soup.select('a[href^="jobs/results/"]'):
        card = link.find_parent("div", class_="sMn82b")
        if not card:
            continue
        title_node = card.select_one("h3.QJPWVe")
        location_node = card.select_one("span.r0wTof")
        url = urljoin(GOOGLE_CAREERS_URL, link.get("href", ""))
        if not title_node or url in seen:
            continue
        seen.add(url)
        jobs.append(normalize_job(
            title=title_node.get_text(" ", strip=True), company="Google", url=url,
            description=card.get_text(" ", strip=True), source="google-careers",
            date_posted=None,
            location=location_node.get_text(" ", strip=True) if location_node else "India",
            is_remote=False,
        ))
    return jobs


def scrape_google_careers(return_errors: bool = False):
    try:
        response = requests.get(
            GOOGLE_CAREERS_URL,
            params={"location": "India", "q": "Software Engineer"},
            headers=_HEADERS, timeout=25,
        )
        response.raise_for_status()
        result = (parse_google_careers(response.text), 0)
    except Exception as error:
        logger.warning("Google Careers failed: %s", error)
        result = ([], 1)
    return result if return_errors else result[0]


def _walk_jsonld(value):
    if isinstance(value, list):
        for item in value:
            yield from _walk_jsonld(item)
    elif isinstance(value, dict):
        if value.get("@type") == "JobPosting":
            yield value
        for item in value.values():
            yield from _walk_jsonld(item)


def scrape_published_recruiter_boards(boards: list[dict], return_errors: bool = False):
    """Read standards-based JobPosting JSON-LD from published recruiter pages."""
    jobs: list[dict] = []
    errors = 0
    for board in boards:
        try:
            response = requests.get(board["url"], headers=_HEADERS, timeout=25)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            for script in soup.select('script[type="application/ld+json"]'):
                try:
                    payload = json.loads(script.string or script.get_text())
                except (json.JSONDecodeError, TypeError):
                    continue
                for item in _walk_jsonld(payload):
                    organization = item.get("hiringOrganization") or {}
                    location = item.get("jobLocation") or item.get("applicantLocationRequirements") or ""
                    jobs.append(normalize_job(
                        title=item.get("title"), company=organization.get("name") or board["name"],
                        url=item.get("url") or board["url"], description=_text(item.get("description", "")),
                        source=board["slug"], date_posted=item.get("datePosted"),
                        location=json.dumps(location) if not isinstance(location, str) else location,
                        is_remote=item.get("jobLocationType") == "TELECOMMUTE",
                    ))
        except Exception as error:
            errors += 1
            logger.warning("%s recruiter board failed: %s", board["name"], error)
    return (jobs, errors) if return_errors else jobs
