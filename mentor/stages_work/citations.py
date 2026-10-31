"""Local citation/reference cross-checks. Results are hints for manual review."""

from __future__ import annotations

import re
import unicodedata

from mentor.stages_work.drafting import split_body_references

_YEAR = r"(?<!\w)((?:19|20)\d{2}[a-z]?|n\.d\.)(?!\w)"
_MAX_CITATION_NUMBER = 999
_MAX_ISSUES_SHOWN = 30


def _safe_int(token, max_digits=4):
    """Convert short numeric text safely; huge tokens are ignored by local checks."""
    if not isinstance(token, str) or not token.isdigit() or len(token) > max_digits:
        return None
    try:
        return int(token)
    except ValueError:
        return None


def _valid_author_phrase(value: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:(?:van|von|de|del|der|da|di|le|la|du)\s+)*"
            r"[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]{1,}(?:\s+(?:and\s+)?[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]{1,})*",
            value.strip(),
        )
    )


def _key(name):
    folded = unicodedata.normalize("NFKD", name)
    return "".join(c for c in folded if not unicodedata.combining(c) and c.isalpha()).casefold()


def _split(text):
    return split_body_references(text)


def _strip_locators(body):
    return re.sub(
        r",\s*(?:pp?|pages?|ch\.|para\.)\.?\s*\d+(?:\s*[-–—]\s*\d+)?",
        "",
        body,
        flags=re.I,
    )


def _parse_author_year(body):
    """Parse parenthetical author-year items once for keys, labels, and counts."""
    parsed = []
    body = _strip_locators(body)
    for group in re.finditer(r"\(([^()]{2,1000})\)", body):
        for item in group.group(1).split(";"):
            years = list(re.finditer(_YEAR, item, re.I))
            if not years:
                continue
            author = item[: years[0].start()].strip().strip(", ")
            author = re.sub(r"^\s*(?:e\.g\.,?\s*|see\s+)", "", author, flags=re.I)
            author = re.split(r"\s+(?:and|&)\s+|\s+et\s+al\.?$", author, maxsplit=1, flags=re.I)[0]
            if not _valid_author_phrase(author):
                continue
            for year in years:
                parsed.append((_key(author), year.group(1).lower(), f"{author} {year.group(1)}"))
    return parsed


def _author_cites(body, refs=""):
    # Page/chapter locators can look like publication years, so remove them first.
    body = _strip_locators(body)
    found = {(name, year) for name, year, _label in _parse_author_year(body)}
    pattern = (
        r"\(([^()]{2,1000})\)|\b((?:(?:van|von|de|del|der|da|di|le|la|du)\s+)*"
        r"[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*(?:\s+(?:van|von|de|del|der|da|di|le|la|du)\s+"
        r"[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*)?)"
        r"\s+(?:(?:and|&)\s+[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*\s+|et\s+al\.\s*)?"
        r"\(((?:19|20)\d{2}[a-z]?|n\.d\.)"
        r"(?:\s*,\s*(?:pp?\.\s*\d+(?:\s*[-–]\s*\d+)?|\d+))?\)"
    )
    coauthor_spans = []
    for m in re.finditer(pattern, body):
        if m.group(1):
            continue
        if _valid_author_phrase(m.group(2)):
            found.add((_key(m.group(2)), m.group(3).lower()))
            coauthor_spans.append(m.span())
    reference_keys = {name for name, _year in _author_refs(refs)}
    narrative_org = (
        r"\b([A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*(?:\s+[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*){0,5})"
        r"\s+\(((?:19|20)\d{2}[a-z]?|n\.d\.)\)"
    )
    for match in re.finditer(narrative_org, body):
        if any(start <= match.start() < end for start, end in coauthor_spans):
            continue
        name, year = match.group(1), match.group(2).lower()
        # Prefer the longest organisation phrase that is actually in the references.
        parts = name.split()
        matched = next(
            (_key(" ".join(parts[-size:])) for size in range(min(6, len(parts)), 0, -1)
             if _key(" ".join(parts[-size:])) in reference_keys),
            None,
        )
        if matched:
            found.discard((_key(parts[-1]), year))
            found.add((matched, year))
    return set(found)


def _author_refs(refs):
    result = set()
    for line in refs.splitlines():
        year = re.search(r"\(((?:19|20)\d{2}[a-z]?|n\.d\.)\)", line, re.I) or re.search(
            r"\b((?:19|20)\d{2})\b", line
        )
        if not year:
            continue
        # Organisation references end at the first sentence boundary; personal names at comma.
        comma = line.find(",")
        org_end = line.find(". ")
        paren_end = line.find(" (")
        boundary = min((x for x in (org_end, paren_end) if x >= 0), default=len(line))
        name = line[: min(comma if comma >= 0 else len(line), boundary)].strip().rstrip(".")
        if _valid_author_phrase(name):
            result.add((_key(name), year.group(1).lower()))
    return result


def _author_labels(body, refs=""):
    """Keep readable source spelling for issue lists while keys stay normalized."""
    labels = {}
    for name_key, year, label in _parse_author_year(body):
        labels[(name_key, year)] = label
    narrative = (
        r"\b((?:(?:van|von|de|del|der|da|di|le|la|du)\s+)?[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*"
        r"(?:\s+[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*){0,4})\s+\(((?:19|20)\d{2}[a-z]?|n\.d\.)"
    )
    for match in re.finditer(narrative, body):
        name, year = match.group(1), match.group(2).lower()
        if " and " in name.casefold() or " & " in name:
            name = re.split(r"\s+(?:and|&)\s+", name, maxsplit=1, flags=re.I)[0]
        if _valid_author_phrase(name):
            label_name = name
            parts = name.split()
            reference_names = {author for author, _ in _author_refs(refs)}
            matched = next(
                (" ".join(parts[-size:]) for size in range(len(parts), 0, -1)
                 if _key(" ".join(parts[-size:])) in reference_names),
                None,
            )
            if matched:
                label_name = matched
            labels[(_key(label_name), year)] = f"{label_name} {year}"
    for line in refs.splitlines():
        year = re.search(r"\(((?:19|20)\d{2}[a-z]?|n\.d\.)\)", line, re.I) or re.search(
            r"\b((?:19|20)\d{2})\b", line
        )
        if not year:
            continue
        comma = line.find(",")
        org_end = line.find(". ")
        paren_end = line.find(" (")
        boundary = min((pos for pos in (org_end, paren_end) if pos >= 0), default=len(line))
        name = line[: min(comma if comma >= 0 else len(line), boundary)].strip().rstrip(".")
        if _valid_author_phrase(name):
            labels[(_key(name), year.group(1).lower())] = f"{name} {year.group(1)}"
    return labels


def _author_match_count(body):
    """Count valid citation occurrences, keeping repeated citations in the count."""
    count = len(_parse_author_year(body))
    narrative = (
        r"\b(?:(?:van|von|de|del|der|da|di|le|la|du)\s+)?"
        r"[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*(?:\s+(?:and\s+)?[A-ZÀ-ÖØ-Þ][\wÀ-ž’'-]*){0,4}"
        r"\s+\(((?:19|20)\d{2}[a-z]?|n\.d\.)"
    )
    count += len(list(re.finditer(narrative, body)))
    return count


def _numeric(body):
    nums = []
    for m in re.finditer(r"\[([\d,;\s–-]+)\]", body):
        for part in re.split(r"[,;]", m.group(1)):
            part = part.strip()
            if not part:
                continue
            ends = re.split(r"[–-]", part)
            a = _safe_int(ends[0])
            b = _safe_int(ends[-1])
            if a is None or b is None:
                continue
            nums.extend(range(a, min(b, a + 199) + 1))
    return nums


def _numbered_refs(refs):
    result = set()
    for line in refs.splitlines():
        match = re.match(r"\s*(?:\[(\d+)\]|(\d+)[.)])", line)
        if match:
            value = match.group(1) or match.group(2)
            number = _safe_int(value)
            if number is not None:
                result.add(number)
    return result


def check_citations(text: str, style="auto", reference_text="") -> dict:
    body, refs = _split(text)
    if not refs:
        refs = reference_text
    author = _author_cites(body, refs)
    author_matches = _author_match_count(body)
    numeric = _numeric(body)
    numeric_matches = len(re.findall(r"\[[\d,;\s–-]+\]", body))
    chosen = (
        style
        if style in {"author-year", "numeric"}
        else ("author-year" if author_matches >= numeric_matches else "numeric")
    )
    if chosen == "author-year":
        listed = _author_refs(refs)
        cited = author
        listed_keys = {x[0] for x in listed}
        missing = sorted(cited - listed)
        mismatches = sorted(
            {(name, year) for name, year in cited if name in listed_keys and (name, year) not in listed}
        )
        mismatched_names = {name for name, _ in mismatches}
        unused = sorted(x for x in listed - cited if x[0] not in mismatched_names)
        missing = [x for x in missing if x not in mismatches]
        labels = _author_labels(body, refs)
        return {
            "style": chosen,
            "cited": len(cited),
            "listed": len(listed),
            "cited_not_listed": missing,
            "listed_not_cited": unused,
            "year_mismatches": mismatches,
            "display_labels": {f"{name}|{year}": label for (name, year), label in labels.items()},
            "order_ok": True,
        }
    listed = _numbered_refs(refs)
    cited = set(numeric)
    first = []
    for n in numeric:
        if n not in first:
            first.append(n)
    return {
        "style": chosen,
        "cited": len(cited),
        "listed": len(listed),
        "cited_not_listed": sorted(cited - listed),
        "listed_not_cited": sorted(listed - cited),
        "year_mismatches": [],
        "order_ok": first == sorted(first),
        **_bounded_gaps(first),
        "unusual_numbers": sorted({n for n in numeric if n > _MAX_CITATION_NUMBER}),
    }


def _bounded_gaps(numbers):
    """Return a short preview of missing ordinary citation numbers without huge ranges."""
    valid = {n for n in numbers if 0 < n <= _MAX_CITATION_NUMBER}
    if not valid:
        return {"gaps": [], "gaps_more": 0}
    maximum = max(valid)
    total = maximum - len(valid)
    items = []
    for number in range(1, maximum + 1):
        if number not in valid:
            if len(items) < _MAX_ISSUES_SHOWN:
                items.append(number)
    return {"gaps": items, "gaps_more": max(0, total - len(items))}
