"""Expansion of compact, traceable search-query families."""

import re


def expand_searches(config: dict) -> list[dict]:
    """Return concrete searches while preserving family and query provenance."""
    searches = [dict(search) for search in config.get("searches", [])]
    for group in config.get("search_matrix", []):
        for term in group.get("terms", []):
            query = {
                "term": term,
                "family": group["family"],
                "locations": [dict(location) for location in group.get("locations", [])],
                "sites": list(group.get("sites", ["linkedin", "indeed"])),
                "hours_old": group.get("hours_old", 72),
                "results_per_site": group.get("results_per_site", 8),
            }
            query["query_id"] = f"{group['family']}:{re.sub(r'[^a-z0-9]+', '-', term.lower()).strip('-')}"
            searches.append(query)
    return searches
