"""Hard qualification boundary applied before any AI ranking."""

from dataclasses import dataclass

from stages.eligibility import CandidateEligibilityPolicy, EligibilityDecision
from stages.roles import RoleDecision, classify_role


@dataclass(frozen=True)
class QualificationDecision:
    qualified: bool
    reason: str
    lane: str
    role: RoleDecision
    eligibility: EligibilityDecision | None


def qualify_job(job: dict, profile: dict | None = None) -> QualificationDecision:
    role = classify_role(job)
    if not role.eligible:
        return QualificationDecision(False, f"role:{role.reason}", "Skip", role, None)
    eligibility = CandidateEligibilityPolicy.from_profile(profile).evaluate(job)
    if not eligibility.eligible:
        return QualificationDecision(
            False, f"eligibility:{eligibility.reason}", "Skip", role, eligibility
        )
    return QualificationDecision(
        True, f"qualified:{role.family}", eligibility.lane, role, eligibility
    )
