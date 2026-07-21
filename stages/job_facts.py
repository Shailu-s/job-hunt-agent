"""Deterministic extraction of facts used by job eligibility and ranking."""

from dataclasses import dataclass
import re


PREFERRED_INDIA_CITIES = ("bengaluru", "bangalore", "hyderabad", "pune")
INDIA_LOCATIONS = PREFERRED_INDIA_CITIES + (
    "india", "mumbai", "chennai", "delhi", "noida", "gurugram",
    "gurgaon", "kolkata", "ahmedabad",
)
SALARY_NUMBER_PATTERN = r"\d[\d,]*(?:\.\d+)?"


@dataclass(frozen=True)
class JobFacts:
    city: str
    country: str
    work_arrangement: str
    remote_scope: str
    employment_type: str
    experience_min_years: float | None
    experience_max_years: float | None
    salary_currency: str
    salary_period: str
    salary_min: float | None
    salary_max: float | None
    salary_min_annual: float | None
    salary_max_annual: float | None
    evidence: tuple[str, ...]

    def to_record(self) -> dict:
        return {
            "city": self.city,
            "country": self.country,
            "work_arrangement": self.work_arrangement,
            "remote_scope": self.remote_scope,
            "employment_type": self.employment_type,
            "experience_min_years": self.experience_min_years,
            "experience_max_years": self.experience_max_years,
            "salary_currency": self.salary_currency,
            "salary_period": self.salary_period,
            "salary_min": self.salary_min,
            "salary_max": self.salary_max,
            "salary_min_annual": self.salary_min_annual,
            "salary_max_annual": self.salary_max_annual,
            "fact_evidence": list(self.evidence),
        }


def _number(value: str) -> float:
    return float(value.replace(",", ""))


def _range(match, first: int = 1, second: int = 2) -> tuple[float, float]:
    low = _number(match.group(first))
    high = _number(match.group(second)) if match.group(second) else low
    return min(low, high), max(low, high)


def _salary(text: str) -> tuple[str, str, float | None, float | None, float | None, float | None, list[str]]:
    evidence: list[str] = []
    inr = re.search(
        rf"(?:₹|\binr\b|\brs\.?\s*)(?:\s*)({SALARY_NUMBER_PATTERN})(?:\s*(?:-|–|to)\s*(?:₹|inr|rs\.?)?\s*({SALARY_NUMBER_PATTERN}))?\s*(lpa|lakh|lakhs)\b",
        text, re.IGNORECASE,
    )
    if inr:
        low, high = _range(inr)
        evidence.append(inr.group(0))
        return "INR", "year", low, high, low * 100_000, high * 100_000, evidence

    usd = re.search(
        rf"(?:\busd\s*|\$\s*)({SALARY_NUMBER_PATTERN})\s*([kK])?(?:\s*(?:-|–|to)\s*(?:usd\s*|\$\s*)?({SALARY_NUMBER_PATTERN})\s*([kK])?)?\s*(?:/|per\s*)?(year|yr|annual|annum|hour|hr|month|mo)?",
        text, re.IGNORECASE,
    )
    if usd:
        low = _number(usd.group(1)) * (1000 if usd.group(2) else 1)
        high = _number(usd.group(3)) * (1000 if usd.group(4) else 1) if usd.group(3) else low
        period_word = (usd.group(5) or "year").lower()
        period = "hour" if period_word in {"hour", "hr"} else "month" if period_word in {"month", "mo"} else "year"
        factor = 2080 if period == "hour" else 12 if period == "month" else 1
        evidence.append(usd.group(0))
        return "USD", period, low, high, low * factor, high * factor, evidence

    return "", "", None, None, None, None, evidence


def _experience(text: str) -> tuple[float | None, float | None, list[str]]:
    patterns = (
        r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:\+\s*)?years?",
        r"(?:at least|min(?:imum)?(?: of)?|over|more than)\s*(\d+(?:\.\d+)?)\s*years?",
        r"(\d+(?:\.\d+)?)\s*\+\s*years?",
        r"(\d+(?:\.\d+)?)\s*years?\s+(?:of\s+)?(?:professional\s+)?experience",
    )
    for index, pattern in enumerate(patterns):
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        low = float(match.group(1))
        high = float(match.group(2)) if index == 0 else None
        if index == 1 and match.group(0).lower().startswith(("over", "more than")):
            low += 0.1
        return low, high, [match.group(0)]
    return None, None, []


def extract_job_facts(job: dict) -> JobFacts:
    """Extract auditable facts without deciding whether the job is suitable."""
    location = str(job.get("location") or "").strip()
    description = str(job.get("description") or "")
    title = str(job.get("title") or "")
    text = f"{location} {title} {description}"
    lower = text.lower()

    city = next((city for city in PREFERRED_INDIA_CITIES if city in location.lower()), "")
    if not city:
        city = next((city for city in INDIA_LOCATIONS if city != "india" and city in location.lower()), "")
    country = "India" if (
        bool(re.search(
            r"\b(india|bengaluru|bangalore|mumbai|pune|hyderabad|chennai|delhi|noida|gurugram|gurgaon|kolkata|ahmedabad)\b",
            location, re.IGNORECASE,
        ))
        or bool(re.search(r"(?:^|,)\s*IN\s*$", location, re.IGNORECASE))
    ) else ""

    fully_remote = any(term in lower for term in ("fully remote", "100% remote", "remote-first", "work from anywhere", "remote worldwide", "remote - worldwide"))
    hybrid = "hybrid" in lower and not fully_remote
    onsite = any(term in lower for term in ("onsite", "on-site", "on site", "in-office", "in office")) and not fully_remote
    remote = bool(job.get("is_remote")) or "remote" in lower or "work from home" in lower
    arrangement = "hybrid" if hybrid else "onsite" if onsite else "remote" if remote else "office" if location else "unknown"

    restricted = bool(re.search(r"\b(us|usa|u\.s\.|uk|eu|emea|canada|north america)[ -]?only\b|must be (?:based|located) in the (?:us|usa|united states)|remote\s*[-,(]\s*(?:us|usa|united states|canada|uk|eu|emea)\b", lower))
    worldwide = any(term in lower for term in ("worldwide", "anywhere", "work from anywhere", "global remote", "remote globally"))
    remote_scope = "restricted" if restricted else "worldwide" if worldwide else "india" if country == "India" and remote else "unknown"

    employment = "contract" if re.search(r"\b(contract|contractor|freelance)\b", lower) else "full-time" if re.search(r"\bfull[ -]?time\b", lower) else "unknown"
    exp_min, exp_max, exp_evidence = _experience(text)
    currency, period, salary_min, salary_max, annual_min, annual_max, salary_evidence = _salary(text)

    return JobFacts(
        city=city,
        country=country,
        work_arrangement=arrangement,
        remote_scope=remote_scope,
        employment_type=employment,
        experience_min_years=exp_min,
        experience_max_years=exp_max,
        salary_currency=currency,
        salary_period=period,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_min_annual=annual_min,
        salary_max_annual=annual_max,
        evidence=tuple(exp_evidence + salary_evidence),
    )
