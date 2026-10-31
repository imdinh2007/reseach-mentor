"""Run all free scholarly sources, deduplicate, and rank the OA results."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from hashlib import sha256

import httpx

from mentor.scholar import arxiv, core, doaj, europepmc, openalex, semantic_scholar
from mentor.scholar.base import Paper, SourceError, clean_query, normalise_title, usable_url, user_agent
from mentor.scholar.ranking import rank

SOURCES = (openalex, core, doaj, semantic_scholar, arxiv, europepmc)


def search_cache_key(query: str, from_year: int, keys: dict[str, str]) -> str:
    """Share one cache key across the references card and stage 1 gap finder."""
    material = f"{clean_query(query).casefold()}|{from_year}|" + "|".join(
        f"{name}:{bool(value)}" for name, value in sorted(keys.items())
    )
    return sha256(material.encode()).hexdigest()


class _CountingClient:
    """Count source and venue requests while delegating to the shared HTTP client."""

    def __init__(self, client):
        self.client = client
        self.count = 0
        self.lock = threading.Lock()

    def _count(self):
        with self.lock:
            self.count += 1

    def get(self, *args, **kwargs):
        self._count()
        return self.client.get(*args, **kwargs)

    def stream(self, *args, **kwargs):
        self._count()
        return self.client.stream(*args, **kwargs)


@dataclass
class SourceStatus:
    count: int = 0
    error: str = ""


@dataclass
class SearchResult:
    papers: list[Paper]
    statuses: dict[str, SourceStatus]


def _merge(old, new):
    old.sources = tuple(sorted(set(old.sources) | set(new.sources)))
    if (new.citations or 0) > (old.citations or 0):
        old.citations = new.citations
    if old.is_preprint and not new.is_preprint and new.venue:
        old.venue, old.is_preprint = new.venue, False
    preference = {"jats": 5, "arxiv": 4, "pdf": 3, "html": 2, "": 0}
    old_rank = preference.get(old.fulltext_kind, 0)
    new_rank = preference.get(new.fulltext_kind, 0)
    tie_break_new = new_rank == old_rank and (
        (bool(new.fulltext_url) and not old.fulltext_url)
        or (
            bool(new.fulltext_url) == bool(old.fulltext_url)
            and (new.fulltext_url, new.link) < (old.fulltext_url, old.link)
        )
    )
    use_new_copy = new_rank > old_rank or tie_break_new
    old_copy = (old.link, old.fulltext_url, old.fulltext_kind, old.license)
    new_copy = (new.link, new.fulltext_url, new.fulltext_kind, new.license)
    if use_new_copy:
        old.link, old.fulltext_url, old.fulltext_kind, old.license = new_copy
    elif not old.link:
        old.link, old.fulltext_url, old.fulltext_kind, old.license = new_copy
    else:
        old.link, old.fulltext_url, old.fulltext_kind, old.license = old_copy
    old.doi = old.doi or new.doi
    old.authors = old.authors or new.authors
    old.arxiv_id = old.arxiv_id or new.arxiv_id
    old.pmcid = old.pmcid or new.pmcid
    old.issns = tuple(sorted(set(old.issns) | set(new.issns)))
    if not old.abstract:
        old.abstract = new.abstract
    if new.title.casefold() < old.title.casefold():
        old.title = new.title
    if (
        not old.is_preprint
        and not new.is_preprint
        and new.venue
        and (not old.venue or new.venue.casefold() < old.venue.casefold())
    ):
        old.venue = new.venue
    return old


def search_all(
    query: str, cfg, *, keys: dict[str, str], today: date, client: httpx.Client | None = None
) -> SearchResult:
    owned = client is None
    client = client or httpx.Client(timeout=cfg.scholar.timeout_seconds, follow_redirects=False)
    counted_client = _CountingClient(client)
    statuses = {source.NAME: SourceStatus() for source in SOURCES}
    from_year = today.year - cfg.scholar.recent_years
    api_keys = {
        "OpenAlex": keys.get("openalex", ""),
        "CORE": keys.get("core", ""),
        "Semantic Scholar": keys.get("semantic_scholar", ""),
    }
    results = []
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {
                pool.submit(
                    source.search,
                    counted_client,
                    query,
                    cfg,
                    from_year=from_year,
                    api_key=api_keys.get(source.NAME, ""),
                ): source
                for source in SOURCES
            }
            for future in as_completed(futures):
                source = futures[future]
                try:
                    papers = future.result()
                    statuses[source.NAME] = SourceStatus(count=len(papers))
                    results.extend(papers)
                except SourceError as exc:
                    statuses[source.NAME] = SourceStatus(error=exc.kind)
                except Exception:
                    statuses[source.NAME] = SourceStatus(error="bad_response")
        papers_in = [p for p in results if usable_url(p.link) and p.title.strip()]
        parents = list(range(len(papers_in)))

        def root(index):
            while parents[index] != index:
                parents[index] = parents[parents[index]]
                index = parents[index]
            return index

        owners = {}
        for index, paper in enumerate(papers_in):
            identities = [
                ("doi", paper.doi.casefold()) if paper.doi else None,
                ("arxiv", paper.arxiv_id.casefold()) if paper.arxiv_id else None,
                ("pmcid", paper.pmcid.casefold()) if paper.pmcid else None,
                ("title", normalise_title(paper.title), paper.year) if paper.year else None,
            ]
            for identity in (identity for identity in identities if identity):
                if identity in owners:
                    parents[root(index)] = root(owners[identity])
                else:
                    owners[identity] = index
        merged = {}
        for index, paper in enumerate(papers_in):
            key = root(index)
            merged[key] = _merge(merged[key], paper) if key in merged else paper
        for paper in merged.values():
            stable_id = (
                paper.doi
                or paper.arxiv_id
                or paper.pmcid
                or (f"{normalise_title(paper.title)}:{paper.year or ''}")
            )
            kind = "doi" if paper.doi else "arxiv" if paper.arxiv_id else "pmcid" if paper.pmcid else "title"
            paper.key = f"{kind}:{stable_id.casefold()}"
        # The venue lookup is intentionally optional; search remains useful if it fails.
        if statuses[openalex.NAME].error == "" and statuses[openalex.NAME].count and counted_client.count < 7:
            issns = sorted({issn for p in merged.values() for issn in p.issns})[:50]
            if issns:
                try:
                    response = counted_client.get(
                        "https://api.openalex.org/sources",
                        params={
                            "filter": "issn:" + "|".join(issns),
                            "per_page": 50,
                            "select": "issn,display_name,summary_stats,is_in_doaj",
                        },
                        headers={"User-Agent": user_agent(cfg)},
                    )
                    if response.status_code < 400:
                        for item in response.json().get("results", []):
                            impact = (item.get("summary_stats") or {}).get("2yr_mean_citedness")
                            if impact is not None:
                                for paper in merged.values():
                                    if set(paper.issns) & set(item.get("issn", [])):
                                        paper.venue_impact = float(impact)
                except Exception:
                    pass
        papers = rank(list(merged.values()), query, today=today, recent_years=cfg.scholar.recent_years)
        return SearchResult(papers[: cfg.scholar.max_results], statuses)
    finally:
        if owned:
            client.close()
