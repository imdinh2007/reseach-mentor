"""DOAJ article search adapter."""

from __future__ import annotations

from urllib.parse import quote

import httpx

from mentor.scholar.base import (
    Paper,
    RateGate,
    clean_authors,
    clean_query,
    http_get,
    normalise_doi,
    safe_search,
    usable_url,
    user_agent,
)

NAME = "DOAJ"
RATE_GATE = RateGate(0.5)


@safe_search(NAME)
def search(client: httpx.Client, query: str, cfg, *, from_year: int, api_key: str = "") -> list[Paper]:
    url = "https://doaj.org/api/search/articles/" + quote(clean_query(query), safe="")
    data = RATE_GATE.request(
        lambda: http_get(
            client,
            url,
            params={"pageSize": cfg.scholar.per_source_limit},
            headers={"User-Agent": user_agent(cfg)},
            source=NAME,
        )
    )
    papers = []
    for item in data.get("results", []) if isinstance(data, dict) else []:
        bib = item.get("bibjson", {}) or {}
        year = _year(bib.get("year"))
        link = next((x.get("url", "") for x in bib.get("link", []) if x.get("type") == "fulltext"), "")
        if not bib.get("title") or not usable_url(link) or (year and year < from_year):
            continue
        ids = bib.get("identifier", [])
        doi = next((x.get("id") for x in ids if x.get("type") == "doi"), "")
        journal = bib.get("journal", {}) or {}
        papers.append(
            Paper(
                normalise_doi(doi) or bib["title"],
                bib["title"],
                year,
                journal.get("title", ""),
                tuple(journal.get("issns", []) or []),
                normalise_doi(doi),
                link=link,
                fulltext_url=link,
                fulltext_kind="html",
                license="Open access (DOAJ journal) — check license on the page",
                abstract=(bib.get("abstract") or "")[:2000],
                sources=(NAME,),
                authors=clean_authors([a.get("name") for a in bib.get("author", []) if isinstance(a, dict)]),
            )
        )
    return papers


def _year(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
