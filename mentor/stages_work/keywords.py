"""Local keyword and database query builders."""

from __future__ import annotations

import re


def _clean_terms(concepts: list[dict]) -> list[list[str]]:
    groups = []
    seen_global: set[str] = set()
    for concept in concepts:
        synonyms = concept.get("synonyms", [])
        values = [
            concept.get("main", ""),
            *(item.get("text", "") if isinstance(item, dict) else item for item in synonyms),
        ]
        terms = []
        for value in values:
            if not isinstance(value, str):
                continue
            term = " ".join(value.replace('"', "").split())
            if not term or term.casefold() in seen_global:
                continue
            seen_global.add(term.casefold())
            terms.append(f'"{term}"' if re.search(r"[\s-]", term) else term)
        if terms:
            groups.append(terms)
    return groups


def build_query(concepts: list[dict], syntax: str) -> str:
    """Build a database-specific Boolean query."""
    strip_wild = syntax in {"openalex", "scholar"}
    prepared = concepts
    if strip_wild:
        prepared = [
            {
                "main": str(item.get("main", "")).replace("*", ""),
                "synonyms": [
                    {"text": str(value.get("text", "")).replace("*", "")}
                    if isinstance(value, dict)
                    else str(value).replace("*", "")
                    for value in item.get("synonyms", [])
                ],
            }
            for item in concepts
            if isinstance(item, dict)
        ]
    groups = _clean_terms(prepared)
    rendered = [
        "(" + " OR ".join(term.replace("*", "") if strip_wild else term for term in group) + ")"
        if len(group) > 1
        else (group[0].replace("*", "") if strip_wild else group[0])
        for group in groups
    ]
    body = " AND ".join(rendered)
    if syntax == "scopus":
        query = f"TITLE-ABS-KEY({body})" if body else ""
    elif syntax == "wos":
        query = f"TS=({body})" if body else ""
    elif syntax == "scholar":
        query = " ".join(rendered)
    elif syntax == "openalex":
        query = body
    else:
        raise ValueError("unknown query syntax")
    return query


def simple_query(concepts: list[dict]) -> str:
    """Join distinct main terms for the app's own literature search."""
    return " ".join(
        dict.fromkeys(
            term
            for c in concepts
            if isinstance(c, dict)
            if (term := " ".join(str(c.get("main", "")).replace("*", "").split()))
        )
    )
