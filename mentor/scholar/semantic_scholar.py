"""Semantic Scholar graph search adapter."""

from __future__ import annotations

import math
import re
import time

import httpx

from mentor.scholar.base import (
    Paper,
    SourceError,
    clean_authors,
    clean_query,
    normalise_doi,
    safe_search,
    usable_url,
    user_agent,
)

NAME = "Semantic Scholar"


@safe_search(NAME)
def search(
    client: httpx.Client,
    query: str,
    cfg,
    *,
    from_year: int,
    api_key: str = "",
    sleep=time.sleep,
) -> list[Paper]:
    headers = {"User-Agent": user_agent(cfg)}
    if api_key:
        headers["x-api-key"] = api_key
    params = {
        "query": clean_query(query),
        "limit": cfg.scholar.per_source_limit,
        "year": f"{from_year}-",
        "openAccessPdf": "",
        "fields": (
            "title,year,citationCount,venue,externalIds,openAccessPdf,url,isOpenAccess,journal,abstract,authors"
        ),
    }
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    try:
        response = client.get(url, params=params, headers=headers)
        if response.status_code == 429:
            try:
                raw_retry_after = response.headers.get("Retry-After")
                retry_after = float(raw_retry_after) if raw_retry_after is not None else -1
            except ValueError:
                retry_after = -1
            if 0 <= retry_after <= 3 and math.isfinite(retry_after):
                sleep(retry_after)
                response = client.get(url, params=params, headers=headers)
        if response.status_code == 429:
            raise SourceError(NAME, "rate_limited")
        if response.status_code >= 400:
            raise SourceError(NAME, "http")
        data = response.json()
    except SourceError:
        raise
    except httpx.TimeoutException as error:
        raise SourceError(NAME, "timeout") from error
    except httpx.RequestError as error:
        raise SourceError(NAME, "http") from error
    except ValueError as error:
        raise SourceError(NAME, "bad_response") from error
    papers = []
    for item in data.get("data", []) if isinstance(data, dict) else []:
        pdf = item.get("openAccessPdf") or {}
        year = item.get("year")
        if not item.get("title") or not usable_url(pdf.get("url", "")) or (year and year < from_year):
            continue
        ids = item.get("externalIds") or {}
        arxiv_id = str(ids.get("ArXiv") or "")
        pmcid_value = str(ids.get("PubMedCentral") or ids.get("PMCID") or "")
        pmcid_match = re.search(r"(?:PMC)?\d+", pmcid_value, re.I)
        pmcid = pmcid_match.group(0).upper() if pmcid_match else ""
        if pmcid and not pmcid.startswith("PMC"):
            pmcid = "PMC" + pmcid
        papers.append(
            Paper(
                str(ids.get("CorpusId") or item["title"]),
                item["title"],
                year,
                item.get("venue", ""),
                doi=normalise_doi(ids.get("DOI")),
                arxiv_id=arxiv_id,
                pmcid=pmcid,
                citations=item.get("citationCount"),
                link=pdf["url"],
                fulltext_url=pdf["url"],
                fulltext_kind="pdf",
                license=pdf.get("license") or "",
                abstract=(item.get("abstract") or "")[:2000],
                sources=(NAME,),
                is_preprint=bool(arxiv_id),
                authors=clean_authors(item.get("authors", [])),
            )
        )
    return papers
