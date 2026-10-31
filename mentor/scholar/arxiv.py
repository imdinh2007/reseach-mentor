"""arXiv Atom search adapter."""

from __future__ import annotations

import re

import httpx
from defusedxml import ElementTree as ET

from mentor.scholar.base import (
    Paper,
    RateGate,
    SourceError,
    clean_authors,
    clean_query,
    safe_search,
    usable_url,
    user_agent,
)

NAME = "arXiv"
RATE_GATE = RateGate(3.0)
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}


@safe_search(NAME)
def search(client: httpx.Client, query: str, cfg, *, from_year: int, api_key: str = "") -> list[Paper]:
    def make_request():
        return client.get(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": f"all:{clean_query(query)}",
                "max_results": cfg.scholar.per_source_limit,
                "sortBy": "relevance",
            },
            headers={"User-Agent": user_agent(cfg)},
        )

    try:
        response = RATE_GATE.request(make_request)
    except httpx.TimeoutException as exc:
        raise SourceError(NAME, "timeout") from exc
    except httpx.RequestError as exc:
        raise SourceError(NAME, "http") from exc
    if response.status_code == 429:
        raise SourceError(NAME, "rate_limited")
    if response.status_code >= 400:
        raise SourceError(NAME, "http")
    try:
        root = ET.fromstring(response.content)
    except Exception as exc:
        raise SourceError(NAME, "bad_response") from exc
    papers = []
    for entry in root.findall("a:entry", NS):
        title = " ".join((entry.findtext("a:title", default="", namespaces=NS)).split())
        ident = entry.findtext("a:id", default="", namespaces=NS)
        arxiv_id = re.sub(r".*?/abs/", "", ident).split("v")[0]
        published = entry.findtext("a:published", default="", namespaces=NS)
        try:
            year = int(published[:4])
        except ValueError:
            year = None
        link = f"https://arxiv.org/abs/{arxiv_id}"
        if not title or not usable_url(link) or (year and year < from_year):
            continue
        papers.append(
            Paper(
                arxiv_id,
                title,
                year,
                "arXiv",
                arxiv_id=arxiv_id,
                link=link,
                fulltext_url=f"https://arxiv.org/html/{arxiv_id}",
                fulltext_kind="arxiv",
                license="arXiv — see license on the abstract page",
                is_preprint=True,
                abstract=(entry.findtext("a:summary", default="", namespaces=NS).strip())[:2000],
                sources=(NAME,),
                authors=clean_authors([node.text or "" for node in entry.findall("a:author/a:name", NS)]),
            )
        )
    return papers
