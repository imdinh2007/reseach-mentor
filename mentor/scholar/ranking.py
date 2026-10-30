"""Deterministic local relevance and quality ranking (no model calls)."""

from __future__ import annotations

import math
import re
from datetime import date

from mentor.scholar.base import Paper

WEIGHT_RELEVANCE = 0.40
WEIGHT_CITATIONS = 0.30
WEIGHT_VENUE = 0.20
WEIGHT_RECENCY = 0.10
STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "into", "using", "study", "paper"}


def _terms(text):
    return {
        word[:-1] if word.endswith("s") and len(word) > 4 else word
        for word in re.findall(r"[\w'-]+", text.casefold())
        if len(word) >= 3 and word not in STOPWORDS
    }


def relevance(paper: Paper, query: str) -> float:
    terms = _terms(query)
    if not terms:
        return 0.0
    title = _terms(paper.title)
    abstract = _terms(paper.abstract)
    return min(
        1.0,
        sum((2 if term in title else 0) + (1 if term in abstract else 0) for term in terms)
        / (3 * len(terms)),
    )


def _citation_signal(paper: Paper, today: date) -> float:
    age_years = max(1, today.year - (paper.year or today.year))
    return math.log1p((paper.citations or 0) / age_years)


def _venue_signal(paper: Paper) -> float:
    if paper.is_preprint:
        return 0.0
    if paper.venue_impact is None:
        return 0.3
    return min(1, math.log1p(paper.venue_impact) / math.log1p(10))


def rank(papers: list[Paper], query: str, *, today: date, recent_years: int) -> list[Paper]:
    eligible = [paper for paper in papers if relevance(paper, query) > 0]
    if not eligible:
        return []
    cite_raw = {id(p): _citation_signal(p, today) for p in eligible}
    maximum = max(cite_raw.values(), default=0) or 1

    def score(p):
        age = max(0, today.year - (p.year or today.year))
        venue = _venue_signal(p)
        recency = min(1, max(0, 1 - age / (recent_years + 1)))
        return (
            WEIGHT_RELEVANCE * relevance(p, query)
            + WEIGHT_CITATIONS * cite_raw[id(p)] / maximum
            + WEIGHT_VENUE * venue
            + WEIGHT_RECENCY * recency
        )

    return sorted(
        eligible,
        key=lambda p: (-score(p), -(p.citations or 0), p.title.casefold(), p.key.casefold()),
    )
