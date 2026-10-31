"""Europe PMC open-access article search adapter."""

from __future__ import annotations

import httpx

from mentor.scholar.base import (
    Paper,
    clean_authors,
    clean_query,
    http_get,
    normalise_doi,
    safe_search,
    user_agent,
)

NAME = "Europe PMC"


@safe_search(NAME)
def search(client: httpx.Client, query: str, cfg, *, from_year: int, api_key: str = "") -> list[Paper]:
    this_year = __import__("datetime").date.today().year
    data = http_get(
        client,
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        params={
            "query": f"({clean_query(query)}) AND OPEN_ACCESS:y AND PUB_YEAR:[{from_year} TO {this_year}]",
            "resultType": "core",
            "format": "json",
            "pageSize": cfg.scholar.per_source_limit,
        },
        headers={"User-Agent": user_agent(cfg)},
        source=NAME,
    )
    papers = []
    for item in data.get("resultList", {}).get("result", []) if isinstance(data, dict) else []:
        year = _year(item.get("pubYear"))
        if item.get("isOpenAccess") != "Y" or not item.get("title") or (year and year < from_year):
            continue
        pmcid = item.get("pmcid", "")
        link = (
            f"https://europepmc.org/article/PMC/{pmcid}"
            if pmcid
            else f"https://europepmc.org/abstract/MED/{item.get('id', '')}"
        )
        journal = (item.get("journalInfo") or {}).get("journal") or {}
        papers.append(
            Paper(
                str(item.get("doi") or pmcid or item.get("id")),
                item["title"],
                year,
                journal.get("title", ""),
                tuple(filter(None, [journal.get("issn"), journal.get("essn")])),
                normalise_doi(item.get("doi")),
                pmcid=pmcid,
                citations=item.get("citedByCount"),
                link=link,
                fulltext_url=f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
                if pmcid
                else "",
                fulltext_kind="jats" if pmcid else "",
                license=item.get("license") or "",
                abstract=(item.get("abstractText") or "")[:2000],
                sources=(NAME,),
                authors=clean_authors((item.get("authorString") or "").split(",")),
            )
        )
    return papers


def _year(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
