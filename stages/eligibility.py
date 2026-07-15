"""Candidate job eligibility policy shared by discovery and scoring."""

from dataclasses import dataclass
import re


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


@dataclass(frozen=True)
class EligibilityDecision:
    eligible: bool
    reason: str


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
        location = (job.get("location") or "").lower().strip()
        title = (job.get("title") or "").lower()
        description = (job.get("description") or "")[:1200].lower()
        text = f"{location} {title} {description}"
        is_india = any(term in text for term in _INDIA_TERMS)
        is_fully_remote = any(term in text for term in _FULLY_REMOTE_TERMS)

        for pattern in _RESTRICTED_REMOTE_RE:
            match = pattern.search(text)
            if match:
                return EligibilityDecision(
                    False, f"restricted_remote:{match.group(0)[:30]}"
                )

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

        has_remote_signal = bool(job.get("is_remote")) or any(
            term in text for term in _REMOTE_TERMS
        )
        if has_remote_signal:
            if is_india and self.allow_india_remote:
                return EligibilityDecision(True, "india_remote")
            if self.allow_worldwide_remote:
                return EligibilityDecision(True, "remote")
            return EligibilityDecision(False, "remote_disabled")

        if not location and self.keep_unknown_remote_board_locations:
            return EligibilityDecision(True, "location_unknown")

        return EligibilityDecision(False, f"no_remote_signal:{location[:40]}")

    def prompt_rules(self) -> str:
        """Render the same hard policy as concise scoring instructions."""
        rules = [
            "The candidate lives in India.",
            "Worldwide remote roles workable from India are eligible.",
            "Remote roles within India are eligible.",
            "Roles requiring foreign work authorization, citizenship, or residency are not eligible.",
            "Onsite-only roles are not eligible.",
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
