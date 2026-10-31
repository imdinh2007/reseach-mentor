"""OpenAlex works search adapter."""

from __future__ import annotations

import re

import httpx

from mentor.scholar.base import (
    Paper,
    clean_authors,
    clean_query,
    http_get,
    normalise_doi,
    safe_search,
    usable_url,
    user_agent,
)

NAME = "OpenAlex"


def _abstract(index):
    if not isinstance(index, dict):
        return ""
    words = {}
    for word, positions in index.items():
        for pos in positions:
            words[pos] = word
    return " ".join(words[i] for i in sorted(words))[:2000]


@safe_search(NAME)
def search(client: httpx.Client, query: str, cfg, *, from_year: int, api_key: str = "") -> list[Paper]:
    headers = {"User-Agent": user_agent(cfg)}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    params = {
        "filter": (
            f"title_and_abstract.search:{clean_query(query)},is_oa:true,"
            f"from_publication_date:{from_year}-01-01,type:article|review"
        ),
        "per_page": cfg.scholar.per_source_limit,
        "select": (
            "id,doi,title,publication_year,cited_by_count,open_access,best_oa_location,"
            "primary_location,abstract_inverted_index,type,ids,authorships"
        ),
    }
    if cfg.scholar.contact_email:
        params["mailto"] = cfg.scholar.contact_email
    data = http_get(client, "https://api.openalex.org/works", params=params, headers=headers, source=NAME)
    papers = []
    for item in data.get("results", []) if isinstance(data, dict) else []:
        oa = item.get("open_access", {}) or {}
        loc = item.get("best_oa_location", {}) or {}
        link = loc.get("pdf_url") or loc.get("landing_page_url") or ""
        if oa.get("is_oa") is not True or not usable_url(link):
            continue
        year = item.get("publication_year")
        if isinstance(year, int) and year < from_year:
            continue
        source = (item.get("primary_location") or {}).get("source") or {}
        ids = item.get("ids") or {}
        pmcid_value = str(ids.get("pmcid") or "")
        pmcid_match = re.search(r"(?:PMC)?\d+", pmcid_value, re.I)
        pmcid = pmcid_match.group(0).upper() if pmcid_match else ""
        if pmcid and not pmcid.startswith("PMC"):
            pmcid = "PMC" + pmcid
        if not pmcid:
            location = item.get("primary_location") or {}
            match = re.search(
                r"(?:ncbi\.nlm\.nih\.gov/pmc/articles/|pmc\.ncbi\.nlm\.nih\.gov/articles/)"
                r"(PMC)?(\d+)",
                " ".join((link, str(location.get("landing_page_url") or ""))),
                re.I,
            )
            pmcid = f"PMC{match.group(2)}" if match else ""
        fulltext_url = loc.get("pdf_url") or loc.get("landing_page_url") or ""
        papers.append(
            Paper(
                item.get("id") or normalise_doi(item.get("doi")),
                item.get("title", ""),
                year,
                source.get("display_name", ""),
                tuple(source.get("issn") or ()),
                normalise_doi(item.get("doi")),
                pmcid=pmcid,
                citations=item.get("cited_by_count"),
                link=link,
                fulltext_url=fulltext_url,
                fulltext_kind="pdf" if loc.get("pdf_url") else "html" if fulltext_url else "",
                license=loc.get("license") or "",
                abstract=_abstract(item.get("abstract_inverted_index")),
                sources=(NAME,),
                authors=clean_authors(
                    [
                        a.get("author", {}).get("display_name")
                        for a in item.get("authorships", [])
                        if isinstance(a, dict)
                    ]
                ),
            )
        )
    return papers
