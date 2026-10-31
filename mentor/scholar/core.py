"""CORE v3 open-access works adapter."""

from __future__ import annotations

import httpx

from mentor.scholar.base import (
    Paper,
    SourceError,
    clean_authors,
    clean_query,
    http_get,
    normalise_doi,
    safe_search,
    usable_url,
    user_agent,
)

NAME = "CORE"


@safe_search(NAME)
def search(client: httpx.Client, query: str, cfg, *, from_year: int, api_key: str = "") -> list[Paper]:
    if not api_key:
        raise SourceError(NAME, "needs_key")
    data = http_get(
        client,
        "https://api.core.ac.uk/v3/search/works",
        params={"q": clean_query(query), "limit": cfg.scholar.per_source_limit},
        headers={"Authorization": f"Bearer {api_key}", "User-Agent": user_agent(cfg)},
        source=NAME,
    )
    papers = []
    for item in data.get("results", []) if isinstance(data, dict) else []:
        try:
            year = int(item["yearPublished"]) if item.get("yearPublished") else None
        except (TypeError, ValueError):
            year = None
        links = item.get("links", []) or []
        link = item.get("downloadUrl") or next(
            (x.get("url") for x in links if x.get("type", "").lower() in {"download", "display"}), ""
        )
        if not item.get("title") or not usable_url(link) or (year and year < from_year):
            continue
        journal = (item.get("journals") or [{}])[0]
        papers.append(
            Paper(
                str(item.get("id") or normalise_doi(item.get("doi"))),
                item["title"],
                year,
                journal.get("title", ""),
                doi=normalise_doi(item.get("doi")),
                citations=item.get("citationCount"),
                link=link,
                fulltext_url=link,
                fulltext_kind="pdf",
                abstract=(item.get("abstract") or "")[:2000],
                sources=(NAME,),
                authors=clean_authors(item.get("authors", [])),
            )
        )
    return papers
