"""Role taxonomy for deciding whether a published job belongs in the search."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class RoleDecision:
    eligible: bool
    family: str
    reason: str


_ACCEPTED_LANGUAGES = re.compile(
    r"\b(golang|go|python|node(?:\.js)?|typescript|javascript|rust|solidity)\b",
    re.IGNORECASE,
)
_SPECIALIST_LANGUAGE_TITLE = re.compile(
    r"\b(java|kotlin|scala|c#|\.net|php|ruby|rails|c\+\+)\b.*\b(engineer|developer|backend)\b|\b(engineer|developer|backend)\b.*\b(java|kotlin|scala|c#|\.net|php|ruby|rails|c\+\+)\b",
    re.IGNORECASE,
)
_NON_ENGINEERING_TITLE = re.compile(
    r"\b(trader|trading|sales|marketing|recruit(?:er|ing)?|talent|designer|product manager|product lead|project manager|account manager|account executive|customer success|customer support|technical support|support specialist|customer product engineer|client operations|business development|growth lead|finance|accounting|controller|investment operations|legal|compliance|analyst|researcher|solutions? architect|job guaranteed|training program)\b",
    re.IGNORECASE,
)
_MANAGEMENT_TITLE = re.compile(
    r"\b(manager|director|vice president|vp|head of|chief|cto|cio)\b",
    re.IGNORECASE,
)
_EXCLUDED_TECH_TITLE = re.compile(
    r"\b(devops|cloud (?:engineer|architect|platforms?|migration|infrastructure)|architect\s*[-–:]?\s*cloud|data engineer|data scientist|big data|machine learning|ml\b|ai(?:/ml)?\b|llm\b|front[ -]?end|fe\b|mobile|android|ios|flutter|react native|firmware|embedded|engineer in test|sdet|test automation|production engineer|service delivery|openshift|kubernetes|terraform)\b|\bsde\s*1\s*[-–:]\s*data\b",
    re.IGNORECASE,
)
_BLOCKCHAIN = re.compile(
    r"\b(blockchain|web3|solidity|smart contracts?|evm|ethereum|geth|defi|rollups?|layer[ -]?2|protocol engineer|p2p|libp2p|mev|indexer|cross-chain)\b",
    re.IGNORECASE,
)
_BACKEND = re.compile(
    r"\b(backend|back-end|server-side|apis?|microservices?|distributed systems?|database|grpc)\b",
    re.IGNORECASE,
)
_SOFTWARE_TITLE = re.compile(
    r"\b(software (?:development )?engineer|sde(?:\s*[123i]+)?|software developer|product engineer|systems engineer)\b",
    re.IGNORECASE,
)
_ENGINEERING_TITLE = re.compile(
    r"\b(engineer|engineering|developer|software|sde|protocol|core dev|programmer)\b",
    re.IGNORECASE,
)
_FULLSTACK = re.compile(r"\b(full[ -]?stack)\b", re.IGNORECASE)
_SRE = re.compile(r"\b(site reliability|sre)\b", re.IGNORECASE)
_SECURITY = re.compile(r"\b(security engineer|security developer|application security|smart contract security|protocol security)\b", re.IGNORECASE)
_OPS_HEAVY = re.compile(r"\b(terraform|incident response|pagerduty|cluster administration|on-call rotation|ci/cd|cloud infrastructure|network operations|firewall|zscaler|dlp)\b", re.IGNORECASE)
_SOFTWARE_HEAVY = re.compile(r"\b(develop|programming|build|code|software|control plane|distributed|backend|service|tooling)\b", re.IGNORECASE)
_SECURITY_EXCLUDED = re.compile(r"\b(soc|governance|compliance|network security|cloud security|devsecops|penetration tester)\b", re.IGNORECASE)


def classify_role(job: dict) -> RoleDecision:
    """Classify one job using title-first exclusions and evidence from its body."""
    title = str(job.get("title") or "")
    description = str(job.get("description") or "")[:2500]
    text = f"{title} {description}"

    if _NON_ENGINEERING_TITLE.search(title):
        return RoleDecision(False, "excluded", "non_engineering_title")
    if _MANAGEMENT_TITLE.search(title):
        return RoleDecision(False, "excluded", "management_title")
    if _SPECIALIST_LANGUAGE_TITLE.search(title):
        return RoleDecision(False, "excluded", "excluded_language_specialist")
    if _EXCLUDED_TECH_TITLE.search(title):
        return RoleDecision(False, "excluded", "excluded_technical_family")

    if _SRE.search(title):
        software = bool(_ACCEPTED_LANGUAGES.search(text) and _SOFTWARE_HEAVY.search(description))
        operations = len(_OPS_HEAVY.findall(description)) >= 2
        if software and not operations:
            return RoleDecision(True, "software_sre", "software_heavy_sre")
        return RoleDecision(False, "excluded", "operations_heavy_sre")

    if _SECURITY.search(title):
        if _SECURITY_EXCLUDED.search(text):
            return RoleDecision(False, "excluded", "excluded_security_family")
        if (_BLOCKCHAIN.search(text) or _ACCEPTED_LANGUAGES.search(text)) and _SOFTWARE_HEAVY.search(description):
            return RoleDecision(True, "software_security", "software_security")
        return RoleDecision(False, "excluded", "non_software_security")

    if re.search(r"\b(l2/l3|layer 2/3|network engineer|network support)\b", text, re.IGNORECASE) and not _BLOCKCHAIN.search(description):
        return RoleDecision(False, "excluded", "networking_not_blockchain")

    if _BLOCKCHAIN.search(title) or (
        _BLOCKCHAIN.search(description)
        and not _BACKEND.search(title)
        and _ENGINEERING_TITLE.search(title)
    ):
        return RoleDecision(True, "blockchain", "blockchain_engineering")

    if _FULLSTACK.search(title):
        if _BACKEND.search(description) and _ACCEPTED_LANGUAGES.search(text):
            return RoleDecision(True, "fullstack_backend", "fullstack_with_backend")
        return RoleDecision(False, "excluded", "fullstack_without_accepted_backend")

    if _BACKEND.search(title):
        if _SPECIALIST_LANGUAGE_TITLE.search(title):
            return RoleDecision(False, "excluded", "excluded_language_specialist")
        return RoleDecision(True, "backend", "backend_engineering")

    if re.search(r"\b(javascript|typescript)\b", title, re.IGNORECASE) and not (
        _BACKEND.search(description) or re.search(r"\bnode(?:\.js|js)?\b", text, re.IGNORECASE)
    ):
        return RoleDecision(False, "excluded", "javascript_without_backend_evidence")

    if _SOFTWARE_TITLE.search(title):
        return RoleDecision(True, "software_engineering", "language_flexible_software_role")

    if _ACCEPTED_LANGUAGES.search(title) and re.search(r"\b(engineer|developer)\b", title, re.IGNORECASE):
        return RoleDecision(True, "backend", "accepted_language_engineering")

    if re.search(r"\b(platform|distributed systems|database) engineer\b", title, re.IGNORECASE) and _ACCEPTED_LANGUAGES.search(text):
        return RoleDecision(True, "backend", "software_platform_engineering")

    return RoleDecision(False, "excluded", "no_supported_role_signal")
