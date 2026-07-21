"""Human-facing Web2/Web3 classification for grouping job rows."""

import re


WEB3_SOURCES = {
    "web3career", "cryptocurrencyjobs", "jobstash", "plexus",
    "recruitblock", "proof-of-talent",
}
WEB3_COMPANIES = {
    "alchemy", "consensys", "fireblocks", "offchain labs", "ledger",
    "eigen labs", "op labs", "optimism", "cow swap", "cow dao", "dfns",
    "wintermute", "blockstream", "flow", "arkham", "etherealize",
    "category labs", "lista protocol", "debridge", "vdex",
}
_WEB3_TERMS = re.compile(
    r"\b(blockchain|web3|crypto|solidity|smart contracts?|evm|ethereum|defi|"
    r"rollups?|layer[ -]?2|mev|on-chain|cross-chain|protocol security)\b",
    re.IGNORECASE,
)


def raw_source(source: str) -> str:
    return str(source or "").rsplit("•", 1)[-1].strip().lower()


def industry_track(job: dict) -> str:
    source = raw_source(job.get("source", ""))
    company = str(job.get("company") or "").strip().lower()
    text = f"{job.get('title', '')} {job.get('description', '')} {company}"
    if job.get("role_family") == "blockchain":
        return "Web3"
    if source in WEB3_SOURCES or company in WEB3_COMPANIES or _WEB3_TERMS.search(text):
        return "Web3"
    return "Web2"


def source_label(job: dict) -> str:
    source = raw_source(job.get("source", ""))
    return f"{industry_track(job)} • {source}"
