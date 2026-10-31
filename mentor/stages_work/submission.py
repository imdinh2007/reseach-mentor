"""Local submission preparation helpers and plain-text export builders."""

from __future__ import annotations

import re
from collections import Counter
from urllib.parse import quote

from mentor.stages_work.citations import _author_cites, _numeric
from mentor.stages_work.diagnostics import diagnose
from mentor.stages_work.drafting import count_words
from mentor.stages_work.revision import response_table_markdown as _response_table_markdown
from mentor.textsafe import markdown_escape

PREPRINTS = {
    "arxiv",
    "biorxiv",
    "medrxiv",
    "ssrn",
    "research square",
    "preprints.org",
    "osf preprints",
    "psyarxiv",
    "socarxiv",
    "edarxiv",
    "zenodo",
}


def response_table_markdown(rows):
    """Keep the reviewer response exporter available from the submission helpers."""
    return _response_table_markdown(rows)


def _norm(s):
    return " ".join(re.sub(r"[.,;:]+$", "", re.sub(r"^the\s+", "", " ".join(s.casefold().split()))).split())


def _title_key(value):
    return " ".join(re.sub(r"[^\w\s]", "", str(value).casefold()).split())


def _paper_value(paper, key, default=""):
    return paper.get(key, default) if isinstance(paper, dict) else getattr(paper, key, default)


def count_venues(papers):
    seen = {}
    grouped = {}
    for paper in papers:
        doi = str(_paper_value(paper, "doi") or "").casefold().strip()
        title = _title_key(_paper_value(paper, "title") or "")
        identity = ("doi", doi) if doi else ("title", title)
        if not title:
            continue
        venue = str(_paper_value(paper, "venue") or "").strip()
        if not venue:
            continue
        key = _norm(venue)
        issns = _paper_value(paper, "issns", []) or []
        if isinstance(issns, str):
            issns = [issns]
        if identity in seen:
            prior = grouped.get(seen[identity])
            if prior:
                prior["issns"].update(x for x in issns if isinstance(x, str) and x)
            continue
        seen[identity] = key
        row = grouped.setdefault(
            key, {"spellings": Counter(), "issns": set(), "titles": [], "preprint": key in PREPRINTS}
        )
        row["spellings"][venue] += 1
        row["issns"].update(x for x in issns if isinstance(x, str) and x)
        if len(row["titles"]) < 3:
            row["titles"].append(str(_paper_value(paper, "title")))
    result = []
    for key, row in grouped.items():
        result.append(
            {
                "key": key,
                "name": row["spellings"].most_common(1)[0][0],
                "count": sum(row["spellings"].values()),
                "issns": sorted(row["issns"]),
                "examples": row["titles"],
                "preprint": row["preprint"],
                "sjr": "https://www.scimagojr.com/journalsearch.php?q="
                + quote(sorted(row["issns"])[0] if row["issns"] else row["spellings"].most_common(1)[0][0]),
            }
        )
    return sorted(result, key=lambda x: (x["preprint"], -x["count"], x["name"].casefold()))


def check_abstract(text, word_limit=250, structured=False):
    if not text.strip():
        return {"words": 0, "issues": []}
    words = count_words(text)
    issues = []
    if words > word_limit:
        issues.append({"level": "error", "id": "word_limit", "count": words - word_limit})
    if structured:
        for label, pat in (
            ("Background", r"background|introduction|objective|aim|purpose"),
            ("Methods", r"methods|design"),
            ("Results", r"results|findings"),
            ("Conclusion", r"conclusions?|implications"),
        ):
            if not re.search(rf"(?im)(?:\b(?:{pat})s?\s*:|^\s*(?:{pat})s?\s*$)", text):
                issues.append({"level": "error", "id": "missing_label", "label": label.casefold()})
    else:
        for label, pat in (
            ("purpose", r"aim|purpose|objective|we sought"),
            ("method", r"method|design|participants|data were"),
            ("result", r"result|finding|showed|found"),
            ("conclusion", r"conclude|suggest|implication"),
        ):
            if not re.search(pat, text, re.I):
                issues.append({"level": "info", "id": "missing_cue", "move": label})
    if _author_cites(text) or _numeric(text):
        issues.append({"level": "error", "id": "citations"})
    diag = diagnose(text)
    issues.extend(
        {"level": "error", "id": "abbreviation", "term": a} for a in diag["undefined_abbreviations"]
    )
    return {"words": words, "issues": issues}


def check_title(text):
    if not text.strip():
        return []
    issues = []
    n = count_words(text)
    if n > 20:
        issues.append({"id": "many_words"})
    issues.extend({"id": "abbreviation", "term": x} for x in diagnose(text)["undefined_abbreviations"])
    if text.rstrip().endswith("."):
        issues.append({"id": "full_stop"})
    return issues


def keyword_candidates(text, title="", n=10):
    stopwords = {
            "the",
            "and",
            "for",
            "with",
            "from",
            "that",
            "this",
            "were",
            "was",
            "are",
            "has",
            "have",
            "into",
            "their",
            "these",
            "those",
        }
    tokenized_sentences = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        tokenized_sentences.append(
            [
                word.casefold()
                for word in re.findall(r"[A-Za-zÀ-ž]+", sentence)
            ]
        )
    tokens = [
        word
        for sentence in tokenized_sentences
        for word in sentence
        if len(word) > 2 and word not in stopwords
    ]
    counts = Counter(tokens)
    bigrams = Counter(
        " ".join(sentence[i : i + 2])
        for sentence in tokenized_sentences
        for i in range(len(sentence) - 1)
        if all(word not in stopwords and len(word) > 2 for word in sentence[i : i + 2])
    )
    ranked = sorted(
        [(k, v) for k, v in counts.items()] + list(bigrams.items()),
        key=lambda x: (-x[1], tokens.index(x[0].split()[0])),
    )[:n]
    title_words = set(re.findall(r"\w+", title.casefold()))
    return [
        {"text": word, "count": freq, "repeats_title": all(w in title_words for w in word.split())}
        for word, freq in ranked
    ]


def cover_letter_text(fields):
    def val(key, label):
        return str(fields.get(key) or f"[{label}]").strip()

    manuscript = val("manuscript_title", "manuscript title")
    journal = val("journal", "journal")
    checks = (
        f"The manuscript is not under consideration elsewhere: "
        f"{('Yes' if fields.get('not_elsewhere') else '[please confirm]')}. "
        f"All authors approved: {('Yes' if fields.get('authors_approved') else '[please confirm]')}. "
        f"Conflicts declared: {('Yes' if fields.get('conflicts_declared') else '[please confirm]')}."
    )
    author = val("corresponding_author", "corresponding author")
    return (
        f"Dear {val('editor_name', 'editor name')},\n\n"
        f"We submit {manuscript} for consideration in {journal} as a "
        f"{val('article_type', 'article type')}.\n\n"
        f"{val('contribution', 'main finding or contribution')}\n\n"
        f"{val('why_journal', 'why this journal')}\n\n{checks}\n\n"
        f"Corresponding author: {author}\n\nSincerely,\n{author}\n"
    )


def cover_letter_markdown(fields):
    """Build the same English letter while escaping all student-provided Markdown."""
    escaped = {
        key: markdown_escape(value) if isinstance(value, str) else value for key, value in fields.items()
    }
    return cover_letter_text(escaped)


def credit_statement(authors):
    rows = []
    for author in authors:
        roles = author.get("roles", [])
        name = str(author.get("name", "")).strip()
        if name and roles:
            rows.append(f"{name}: {', '.join(roles)}.")
    return " ".join(rows)


def submission_markdown(work, *args):
    stage = work.get("submission", work) if isinstance(work, dict) else {}
    journal = stage.get("journal", {})
    abstract = stage.get("abstract", "")
    fit_checks = journal.get("checks", {})
    import json
    from pathlib import Path

    data_dir = Path(__file__).resolve().parents[2] / "data/stages"
    fit_definitions = json.loads((data_dir / "journal_fit.json").read_text(encoding="utf-8"))
    declaration_definitions = json.loads((data_dir / "declarations.json").read_text(encoding="utf-8"))
    abstract_result = check_abstract(
        abstract, stage.get("abstract_word_limit", 250), stage.get("structured", False)
    )
    cover = stage.get("cover", {})
    cover_fields = (
        "editor_name",
        "journal",
        "manuscript_title",
        "article_type",
        "contribution",
        "why_journal",
        "corresponding_author",
    )
    cover_ready = all(
        isinstance(cover.get(field), str) and cover[field].strip() for field in cover_fields
    ) and all(
        cover.get(field) is True for field in ("not_elsewhere", "authors_approved", "conflicts_declared")
    )
    outline = work.get("outline", {}) if isinstance(work, dict) else {}
    tracker = work.get("drafting", {}).get("tracker", {}) if isinstance(work, dict) else {}
    outline_words = sum(row.get("target_words", 0) for row in outline.get("sections", []))
    current_words = sum(row.get("current_words", 0) for row in tracker.values())
    lines = [
        "# Submission package checklist",
        "",
        f"- Target journal: {markdown_escape(journal.get('name', ''))}",
        f"- ISSN: {markdown_escape(journal.get('issn', ''))}",
        f"- Reference style: {markdown_escape(journal.get('reference_style', 'unknown'))}",
        f"- Access: {markdown_escape(journal.get('access', 'unknown'))}",
        *[
            f"- Fit check {markdown_escape(key)}: {'✓' if value else '✗'}"
            for key, value in ((item["id"], fit_checks.get(item["id"], False)) for item in fit_definitions)
        ],
        f"- Journal word limit: {journal.get('word_limit', 'not set')}",
        f"- Outline target words: {outline_words or 'not set'}",
        f"- Current tracked words: {current_words or 'not set'}",
        f"- Abstract words: {count_words(abstract)}",
        f"- Abstract issues: {len(abstract_result['issues'])}",
        f"- Title: {markdown_escape(stage.get('title', ''))}",
        f"- Keywords: {markdown_escape(', '.join(stage.get('keywords', [])))}",
        f"- Cover letter ready: {'yes' if cover_ready else 'no'}",
        "",
        "## Declarations",
    ]
    declaration_rows = {row.get("id"): row for row in stage.get("declarations", []) if isinstance(row, dict)}
    for definition in declaration_definitions:
        row = declaration_rows.get(definition["id"], {})
        lines.append(f"- {markdown_escape(definition['id'])}: {markdown_escape(row.get('status', 'todo'))}")
    lines.extend(["", "## CRediT statement", markdown_escape(credit_statement(stage.get("authors", [])))])
    return "\n".join(lines)
