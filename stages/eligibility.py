"""Candidate job eligibility policy shared by discovery and scoring."""

from dataclasses import dataclass
import re

from stages.job_facts import JobFacts, PREFERRED_INDIA_CITIES, extract_job_facts


_REMOTE_TERMS = (
    "remote", "work from home", "wfh", "anywhere", "fully remote",
    "remote-first", "remote first",
)
_FULLY_REMOTE_TERMS = (
    "fully remote", "100% remote", "remote-first", "remote first",
    "work from anywhere", "remote (anywhere)", "remote, anywhere",
)
_HYBRID_TERMS = ("hybrid",)
_ONSITE_TERMS = ("onsite", "on-site", "on site", "in office", "in-office")
_INDIA_TERMS = (
    "india", "indian", "bengaluru", "bangalore", "mumbai", "pune",
    "hyderabad", "chennai", "delhi", "noida", "gurugram", "gurgaon",
    "kolkata", "ahmedabad",
)
_RESTRICTED_REMOTE_RE = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\bus[- ]?only\b", r"\bu\.s\.?\s*only\b", r"\busa[- ]?only\b",
    r"\bus[- ]based\b", r"\bu\.s\.[- ]based\b", r"\busa[- ]based\b",
    r"\blocated in the (us|usa|united states)\b",
    r"\bauthori[sz]ed to work in the (us|usa|united states)\b",
    r"\bus work authori[sz]ation\b", r"\bus citizen(ship)?\b",
    r"\bgreen card\b", r"\bw2 only\b", r"\bwithin the united states\b",
    r"\b(eu|europe|uk|emea|north america|americas|latam|canada) only\b",
    r"\bmust be (based|located) in(?!.{0,40}(india|apac|asia))",
    r"\bremote[ ,(-]+\(?(usa?|u\.s\.?|united states|north america|canada|europe|uk|emea|latam)\)?(\b|$)",
))


def _has_allowed_remote_scope(text: str) -> bool:
    return bool(re.search(
        r"\b(remote.{0,35}(worldwide|anywhere|globally|global|apac|asia|india)"
        r"|(worldwide|global|apac|asia|india).{0,35}remote|work from anywhere)\b",
        text, re.IGNORECASE,
    ))


@dataclass(frozen=True)
class EligibilityDecision:
    eligible: bool
    reason: str
    lane: str = "Apply now"
    facts: JobFacts | None = None


@dataclass(frozen=True)
class CandidateEligibilityPolicy:
    home_country: str = "India"
    allow_worldwide_remote: bool = True
    allow_india_remote: bool = True
    allow_india_hybrid: bool = True
    allow_india_onsite: bool = False
    keep_unknown_remote_board_locations: bool = True

    @classmethod
    def from_profile(cls, profile: dict | None) -> "CandidateEligibilityPolicy":
        preferences = (profile or {}).get("job_preferences") or {}
        return cls(
            home_country=str(preferences.get("home_country", "India")),
            allow_worldwide_remote=bool(preferences.get("allow_worldwide_remote", True)),
            allow_india_remote=bool(preferences.get("allow_india_remote", True)),
            allow_india_hybrid=bool(preferences.get("allow_india_hybrid", True)),
            allow_india_onsite=bool(preferences.get("allow_india_onsite", False)),
            keep_unknown_remote_board_locations=bool(
                preferences.get("keep_unknown_remote_board_locations", True)
            ),
        )

    def evaluate(self, job: dict) -> EligibilityDecision:
        """Return one explainable eligibility decision for a normalized job."""
        facts = extract_job_facts(job)
        location = (job.get("location") or "").lower().strip()
        title = (job.get("title") or "").lower()
        description = (job.get("description") or "")[:1200].lower()
        text = f"{location} {title} {description}"
        is_india = facts.country == "India" or bool(re.search(
            r"\b(india|indian|bengaluru|bangalore|mumbai|pune|hyderabad|chennai|delhi|noida|gurugram|gurgaon|kolkata|ahmedabad)\b",
            text, re.IGNORECASE,
        ))
        is_fully_remote = any(term in text for term in _FULLY_REMOTE_TERMS)

        for pattern in _RESTRICTED_REMOTE_RE:
            match = pattern.search(text)
            if match:
                return EligibilityDecision(
                    False, f"restricted_remote:{match.group(0)[:30]}", facts=facts
                )

        if facts.remote_scope == "restricted":
            return EligibilityDecision(False, "restricted_remote", facts=facts)

        junior_title = re.search(
            r"\b(junior|intern(?:ship)?|entry[ -]?level|early career|graduate|fresh grad|sde\s*(?:1|i)|software engineer\s*i)\b",
            title, re.IGNORECASE,
        )
        if junior_title and facts.salary_min_annual is None:
            return EligibilityDecision(False, "junior_requires_disclosed_compensation", facts=facts)

        def compensation_decision(scope: str) -> EligibilityDecision:
            if facts.salary_min_annual is not None:
                if scope.startswith("foreign"):
                    if facts.salary_currency != "USD" or facts.salary_min_annual < 50_000:
                        return EligibilityDecision(False, "foreign_salary_below_50k_usd", facts=facts)
                elif facts.salary_currency == "INR" and facts.salary_min_annual < 3_000_000:
                    return EligibilityDecision(False, "india_salary_below_30_lpa", facts=facts)
            if facts.salary_min_annual is not None:
                return EligibilityDecision(True, f"{scope}_compensation", facts=facts)
            if facts.experience_min_years is not None:
                if facts.experience_min_years > 3:
                    return EligibilityDecision(True, f"{scope}_experienced", facts=facts)
                return EligibilityDecision(False, "junior_without_disclosed_compensation", facts=facts)
            return EligibilityDecision(True, f"{scope}_facts_unknown", lane="Review", facts=facts)

        is_preferred_city = facts.city in PREFERRED_INDIA_CITIES
        if is_india and facts.work_arrangement in {"office", "onsite", "hybrid"}:
            if facts.work_arrangement == "hybrid" and not self.allow_india_hybrid:
                return EligibilityDecision(False, "india_hybrid_disabled", facts=facts)
            if is_preferred_city:
                decision = compensation_decision("preferred_india_city")
                if decision.eligible and decision.reason.startswith("preferred_india_city_"):
                    return EligibilityDecision(True, "preferred_india_city", decision.lane, facts)
                return decision
            if facts.salary_currency == "INR" and (facts.salary_min_annual or 0) >= 5_000_000:
                return EligibilityDecision(True, "other_india_city_50_lpa", facts=facts)
            return EligibilityDecision(False, "other_india_city_requires_50_lpa", facts=facts)

        is_hybrid = any(term in text for term in _HYBRID_TERMS)
        if is_hybrid and not is_fully_remote:
            if is_india and self.allow_india_hybrid:
                return EligibilityDecision(True, "india_hybrid")
            if is_india:
                return EligibilityDecision(False, "india_hybrid_disabled")
            return EligibilityDecision(False, "hybrid_outside_india")

        is_onsite = any(term in text for term in _ONSITE_TERMS)
        if is_onsite and not is_fully_remote:
            if is_india and self.allow_india_onsite:
                return EligibilityDecision(True, "india_onsite")
            return EligibilityDecision(False, "onsite_only")

        generic_remote_locations = {
            "", "remote", "worldwide", "remote worldwide", "global", "global remote",
            "anywhere", "apac", "remote apac", "asia", "remote asia",
        }
        allowed_scope_text = _has_allowed_remote_scope(text)
        normalized_location = re.sub(r"[^a-z]+", " ", location).strip()
        explicit_foreign_location = (
            bool(location)
            and not is_india
            and location not in generic_remote_locations
            and normalized_location not in generic_remote_locations
        )
        if explicit_foreign_location and not allowed_scope_text:
            return EligibilityDecision(False, f"foreign_location:{location[:40]}", facts=facts)

        source = str(job.get("source") or "").rsplit("•", 1)[-1].strip().lower()
        if not location and source in {"linkedin", "indeed", "google"} and not allowed_scope_text:
            return EligibilityDecision(False, f"unverified_location:{source}", facts=facts)

        has_remote_signal = bool(job.get("is_remote")) or any(
            term in text for term in _REMOTE_TERMS
        )
        if has_remote_signal:
            if is_india and self.allow_india_remote:
                decision = compensation_decision("india_remote")
                return decision
            if self.allow_worldwide_remote:
                return compensation_decision("foreign_remote")
            return EligibilityDecision(False, "remote_disabled")

        if not location and self.keep_unknown_remote_board_locations:
            decision = compensation_decision("location_unknown")
            return EligibilityDecision(decision.eligible, decision.reason, "Review", facts)

        return EligibilityDecision(False, f"no_remote_signal:{location[:40]}")

    def prompt_rules(self) -> str:
        """Render the same hard policy as concise scoring instructions."""
        rules = [
            "The candidate lives in India.",
            "Worldwide remote roles workable from India are eligible.",
            "Remote roles within India are eligible.",
            "Roles requiring foreign work authorization, citizenship, or residency are not eligible.",
            "Onsite and office roles in Bengaluru, Hyderabad, and Pune are eligible.",
            "Other India cities require explicitly disclosed compensation of at least INR 50 LPA.",
            "Disclosed India compensation below INR 30 LPA and foreign compensation below USD 50,000 are ineligible.",
        ]
        if self.allow_india_hybrid:
            rules.append("Hybrid roles within India are eligible.")
        else:
            rules.append("Hybrid roles, including within India, are not eligible.")
        if self.keep_unknown_remote_board_locations:
            rules.append(
                "If location is unstated on a remote-jobs board, treat it as remote unless the description says otherwise."
            )
        return " ".join(rules)
