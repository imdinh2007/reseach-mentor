"""Local full-text parsers and compact structural analysis."""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from pypdf import PdfReader
from pypdf.errors import PdfReadError, PdfStreamError, PyPdfError

from mentor.files.extract import UploadError

BACK = {
    "references",
    "bibliography",
    "acknowledgements",
    "acknowledgments",
    "acknowledgement",
    "acknowledgment",
    "funding",
    "conflict of interest",
    "data availability",
    "footnotes",
    "appendix",
    "author contributions",
    "ethics", "generative ai", "publisher's note", "supplementary",
    "associated data", "author contribution", "conflicts of interest",
    "competing interests", "abbreviations", "biographies of authors", "declarations",
    "additional information", "rights and permissions", "about this article", "article history",
    "author information", "credit author contributions", "credit taxonomy",
}
BACK_TYPES = {
    "ack", "acknowledgments", "acknowledgements", "fn-group", "ref-list", "supplementary-material",
    "data-availability", "coi-statement", "ethics", "funding", "author-contributions", "author-notes",
    "competing-interests", "conflicts-of-interest", "appendix", "abbreviations", "biographies",
}
ROLE_WORDS = {
    "introduction": ("introduction", "intro"),
    "background": ("background",),
    "literature review": ("literature review", "related work"),
    "methods": ("method", "materials", "design", "participants", "procedure"),
    "results": ("result", "findings"),
    "discussion": ("discussion",),
    "conclusion": ("conclusion", "implications"),
}


@dataclass
class Section:
    title: str
    level: int = 1
    words: int = 0
    paragraphs: list[str] | None = None
    citations: int = 0
    has_list: bool = False
    paragraph_citations: list[int] | None = None


@dataclass
class Outline:
    sections: list[Section]
    back_matter: list[str] | None = None


@dataclass
class Structure:
    level: str
    sections: list[dict[str, object]]
    intro_moves: str = ""
    methods: str = ""
    contribution: str = "not found"
    back_matter: list[str] | None = None
    note: str = ""


def _tag(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _words(text):
    return len(re.findall(r"\b[\w'-]+\b", text))


def _back(title):
    low = title.casefold().strip()
    return any(word in low for word in BACK)


def _text(node):
    return " ".join("".join(node.itertext()).split())


def parse_jats(data: bytes) -> Outline:
    root = ET.fromstring(data)
    sections, back = [], []
    body = next((node for node in root.iter() if _tag(node.tag) == "body"), root)
    leading = []
    for child in list(body):
        if _tag(child.tag) == "sec":
            break
        if _tag(child.tag) == "p":
            leading.append(child)
    if leading:
        paras = [_text(p) for p in leading]
        citations = sum(len(p.findall('.//{*}xref[@ref-type="bibr"]')) for p in leading)
        paragraph_citations = [
            len(p.findall('.//{*}xref[@ref-type="bibr"]')) for p in leading
        ]
        sections.append(
            Section(
                "Introduction", 1, sum(_words(p) for p in paras), paras, citations,
                paragraph_citations=paragraph_citations,
            )
        )

    def visit(sec, level=1):
        title_node = next((c for c in list(sec) if _tag(c.tag) == "title"), None)
        title = " ".join("".join(title_node.itertext()).split()) if title_node is not None else ""
        sec_type = next((v for k, v in sec.attrib.items() if _tag(k) == "sec-type"), "").casefold()
        if _tag(sec.tag) == "back" or sec_type in BACK_TYPES or _back(title):
            back.append(title or sec_type or "Back matter")
            return
        # Include paragraphs inside lists, but leave nested sections to their own visit.
        ps = []
        has_list = False

        def collect_content(node):
            nonlocal has_list
            for child in list(node):
                tag = _tag(child.tag)
                if tag == "sec":
                    continue
                if tag == "list":
                    has_list = True
                if tag == "p":
                    ps.append(child)
                else:
                    collect_content(child)

        collect_content(sec)
        paras = [_text(p) for p in ps]
        citations = sum(len(p.findall('.//{*}xref[@ref-type="bibr"]')) for p in ps)
        section = None
        if title:
            section = Section(title, level, sum(_words(p) for p in paras), paras, citations,
                              has_list,
                              [len(p.findall('.//{*}xref[@ref-type="bibr"]')) for p in ps])
            sections.append(section)
        elif sections:
            section = sections[-1]
            sections[-1].paragraphs.extend(paras)
            sections[-1].words += sum(_words(p) for p in paras)
            sections[-1].citations += citations
            section.paragraph_citations = section.paragraph_citations or []
            section.paragraph_citations.extend(
                len(p.findall('.//{*}xref[@ref-type="bibr"]')) for p in ps
            )
            section.has_list = section.has_list or has_list
        elif paras:
            section = Section("Introduction", 1, sum(_words(p) for p in paras), paras, citations)
            sections.append(section)
        for sub in (x for x in list(sec) if _tag(x.tag) == "sec"):
            visit(sub, level + 1)
        for child in list(sec):
            if _tag(child.tag) in {"ack", "ref-list", "fn-group"}:
                back.append(_tag(child.tag))

    for back_node in (node for node in root.iter() if _tag(node.tag) == "back"):
        titles = [n for n in back_node.iter() if _tag(n.tag) == "title"]
        back.extend(_text(title)[:80] for title in titles)
        if not titles:
            back.append("Back matter")
    for sec in (x for x in list(body) if _tag(x.tag) == "sec"):
        visit(sec)
    for child in list(body):
        if _tag(child.tag) in {"ack", "ref-list", "fn-group"}:
            back.append(_text(child)[:80] or _tag(child.tag))
    _aggregate_descendant_words(sections)
    return Outline(sections, back)


class _HTMLText(HTMLParser):
    CHROME = {
        "author information", "ethics declarations", "additional information",
        "rights and permissions", "about this article",
    }

    def __init__(self, prefer_main=False):
        super().__init__()
        self.prefer_main = prefer_main
        self.sections = []
        self.current = None
        self.skip = 0
        self.in_p = False
        self.buffer = []
        self.heading_depth = 0
        self.heading_buffer = []
        self.heading_level = 2
        self.content_depth = 0
        self.boundary_tags = []
        self.content_seen = False
        self.back_matter = []
        self.stopped = False

    def handle_starttag(self, tag, attrs):
        if self.stopped:
            return
        attrs = dict(attrs)
        if tag in {"main", "article"} or attrs.get("role") == "main":
            self.content_seen = True
            self.content_depth += 1
            self.boundary_tags.append(tag)
        inside_boundary = tag in {"main", "article"} or attrs.get("role") == "main"
        if self.prefer_main and not self.content_depth and not inside_boundary:
            return
        if tag in {"script", "style", "nav", "header", "footer", "aside", "form"}:
            self.skip += 1
        if self.skip:
            return
        classes = attrs.get("class", "")
        if (
            tag in {"h1", "h2", "h3", "h4"}
            or "ltx_title_section" in classes
            or "ltx_title_subsection" in classes
        ):
            self.flush()
            self.heading_depth = 1
            self.heading_buffer = []
            if "ltx_title_subsubsection" in classes:
                self.heading_level = 3
            elif "ltx_title_subsection" in classes:
                self.heading_level = 2
            else:
                self.heading_level = 1 if tag in {"h1", "h2"} or "section" in classes else 2
            self.current = None
        elif tag == "p" or "ltx_p" in classes:
            self.in_p = True
            self.buffer = []

    def handle_endtag(self, tag):
        if tag in self.boundary_tags:
            self.boundary_tags.remove(tag)
            self.content_depth -= 1
        if self.prefer_main and not self.content_depth and tag not in {"main", "article"}:
            return
        if tag in {"h1", "h2", "h3", "h4"} and self.heading_depth:
            title = " ".join("".join(self.heading_buffer).split())
            title = re.sub(r"^\d+(?:\.\d+)*\s*", "", title).strip()
            self.heading_depth = 0
            if title:
                if _back(title) or title.casefold() == "abstract":
                    self.current = None
                    if _back(title):
                        self.back_matter.append(title)
                        self.stopped = True
                elif tag == "h1":
                    # Generic page title and document title are not article sections.
                    self.current = None
                else:
                    self.current = Section(title, self.heading_level, 0, [])
                    self.sections.append(self.current)
        if tag in {"script", "style", "nav", "header", "footer", "aside", "form"} and self.skip:
            self.skip -= 1
        if tag == "p":
            self.flush()
            self.in_p = False

    def handle_data(self, data):
        if self.skip:
            return
        if self.heading_depth:
            self.heading_buffer.append(data)
        elif self.in_p:
            self.buffer.append(data)

    def flush(self):
        if self.current and self.buffer:
            text = " ".join("".join(self.buffer).split())
            self.current.paragraphs.append(text)
            self.current.words += _words(text)
            self.buffer = []


def parse_html(text: str) -> Outline:
    has_main = bool(re.search(r"<(?:main|article)\b|role\s*=\s*['\"]main['\"]", text, re.I))
    parser = _HTMLText(prefer_main=has_main)
    parser.feed(text)
    parser.flush()
    sections = [s for s in parser.sections if s.title.strip() and not _back(s.title)]
    for section in sections:
        section.title = " ".join(section.title.split())
    _aggregate_descendant_words(sections)
    return Outline(sections, parser.back_matter)


def _aggregate_descendant_words(sections):
    """Include nested subsection words in each section's approximate length."""
    for index, section in enumerate(sections):
        end = index + 1
        while end < len(sections) and sections[end].level > section.level:
            end += 1
        section.words += sum(child.words for child in sections[index + 1 : end])


def parse_pdf_text(text: str) -> Outline:
    sections, back = [], []
    pattern = re.compile(r"^(?:(\d+(?:\.\d+)*|[IVX]+)\.?\s+)?([A-Za-z][A-Za-z &'()/,-]{1,75})$")
    role_line = re.compile(r"^[A-Z]\s*:\s*[A-Z]", re.I)
    known = {word for values in ROLE_WORDS.values() for word in values}
    pending_title = None
    pending_level = 1
    active = False
    current = None
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        match = pattern.match(line)
        numbered = bool(match and match.group(1))
        candidate = match.group(2).strip() if match else line
        is_heading = bool(match or candidate.casefold().strip(" .") in known)
        is_heading = (
            is_heading
            and len(candidate.split()) <= 10
            and not line.endswith(":")
            and not role_line.match(line)
        )
        if is_heading:
            if current and not current.paragraphs:
                sections.remove(current)
            title = candidate
            if _back(title):
                back.append(title)
                break
            if title.casefold() == "abstract":
                pending_title = None
                continue
            if not active:
                if _role(title) in {"introduction", "background"} or numbered and match.group(1) == "1":
                    active = True
                else:
                    pending_title = None
                    continue
            pending_title = title
            pending_level = (
                match.group(1).count(".") + 1
                if numbered and match and match.group(1)[0].isdigit()
                else 1
            )
            current = None
            continue
        if pending_title:
            current = Section(pending_title, pending_level, 0, [])
            sections.append(current)
            pending_title = None
        if active and current and line:
            current.paragraphs.append(line)
            current.words += _words(line)
    _aggregate_descendant_words(sections)
    return Outline(sections, back)


def parse_markdown(text: str, title: str = "") -> Outline:
    """Read an outline from converter headings while retaining paragraph text."""
    sections = []
    back = []
    current = None
    active = False
    has_document_title = False
    saw_heading = False
    paper_title = title
    title_words = {word.casefold() for word in re.findall(r"[\w'-]+", paper_title) if len(word) > 2}
    from mentor.files.markdown import iter_blocks

    for item in iter_blocks(text):
        block = item.text
        heading = re.match(r"^(#{1,6})\s+(.+)$", block.strip()) if item.kind == "heading" else None
        if heading:
            saw_heading = True
            title = heading.group(2).strip()
            heading_words = {word.casefold() for word in re.findall(r"[\w'-]+", title) if len(word) > 2}
            if title_words and heading_words and len(heading_words & title_words) / len(title_words) >= .8:
                # Repeated paper titles are running heads, regardless of Markdown level.
                has_document_title = True
                continue
            if title.casefold().strip(" .") == "abstract":
                current = None
                active = False
                continue
            if _back(title):
                back.append(title)
                active = False
                continue
            level = len(heading.group(1))
            if not sections and level == 1 and _role(title) not in {"introduction", "background"}:
                has_document_title = True
                current = None
                continue
            if _role(title) in {"introduction", "background"} or not sections:
                active = True
            current = Section(title, max(1, level - int(has_document_title)), 0, []) if active else None
            if current:
                sections.append(current)
            continue
        paragraph = " ".join(block.split())
        if current and paragraph and not paragraph.startswith(("|", "```", "- ", "1. ")):
            current.paragraphs.append(paragraph)
            current.words += _words(paragraph)
        elif not sections and paragraph and not saw_heading:
            active = True
            current = Section("Introduction", 1, _words(paragraph), [paragraph])
            sections.append(current)
    sections = [
        section for index, section in enumerate(sections)
        if section.words > 0 or any(child.level > section.level for child in sections[index + 1:])
    ]
    _aggregate_descendant_words(sections)
    return Outline(sections, back)


def _role(title):
    lower = title.casefold()
    return next((role for role, words in ROLE_WORDS.items() if any(word in lower for word in words)), "other")


def _intro(section):
    if not section or not section.paragraphs:
        return ""
    labels = []
    citations = section.paragraph_citations or []
    for i, paragraph in enumerate(section.paragraphs, 1):
        labels.append((_classify(paragraph, citations[i - 1] if i <= len(citations) else None), i))
    return _format_runs(labels, "¶")


def _contains(text, cues):
    return any(re.search(r"\b" + re.escape(cue) + r"\b", text, re.I) for cue in cues)


def _classify(paragraph, known_citations=None):
    aim = ("this study", "this paper", "the present study", "this article", "we aim", "aims to",
           "the purpose", "the aim", "we propose", "we investigate")
    gap = ("however", "little is known", "remains unclear", "few studies", "limited research", "lack of",
           "gap", "has not been", "unexplored", "understudied", "yet to be")
    contribution = ("contribution", "contributes", "contributed", "novel", "first to", "our findings")
    text = paragraph.casefold()
    if _contains(text, aim):
        return "aim"
    gap_found = [m.start() for cue in gap for m in re.finditer(r"\b" + re.escape(cue) + r"\b", text)]
    citation_count = (known_citations or 0) + len(
        re.findall(r"\(\w+(?: et al\.)?[, ]+\d{4}\)|\[\d+(?:[,-]\d+)*\]", paragraph)
    )
    if gap_found and (max(gap_found) >= len(text) * 0.4 or not citation_count):
        return "gap"
    if _contains(text, contribution):
        return "contribution"
    if citation_count >= max(1, _words(paragraph) * 0.02):
        return "prior work"
    return "context"


def _format_runs(labels, unit):
    runs = []
    for label, i in labels:
        if runs and runs[-1][0] == label:
            runs[-1][2] = i
        else:
            runs.append([label, i, i])
    shown = runs[:7]
    text = " → ".join(f"{label} ({unit}{start}{'–' + str(end) if end > start else ''})"
                      for label, start, end in shown)
    if len(runs) > 7:
        text += " → …"
    return text


def analyse(outline: Outline | None, abstract: str) -> Structure:
    if outline and outline.sections:
        top = [s for s in outline.sections if s.level == 1] or outline.sections
        details = [
            {"title": s.title[:80], "words": round(s.words / 50) * 50, "role": _role(s.title)} for s in top
        ]
        intro = next((s for s in outline.sections if _role(s.title) == "introduction"), None)
        method = next((s for s in outline.sections if _role(s.title) == "methods"), None)
        subs = []
        if method:
            method_index = outline.sections.index(method)
            for section in outline.sections[method_index + 1 :]:
                if section.level <= method.level:
                    break
                subs.append(section.title)
                if len(subs) == 8:
                    break
        methods = (
            "; ".join(subs)
            if subs
            else (f"one section, ≈{round(method.words / 50) * 50} words" if method else "not found")
        )
        contribution = "not found"
        if intro:
            contribution_paragraphs = [
                paragraph
                for paragraph in intro.paragraphs or []
                if any(
                    cue in paragraph.casefold() for cue in ("contribut", "novel", "first to", "our findings")
                )
            ]
            if contribution_paragraphs:
                paragraph = contribution_paragraphs[-1].casefold()
                is_list = intro.has_list or bool(
                    re.search(r"\(\d+\)|\([ivx]+\)|\bfirst\b.*\bsecond\b", paragraph)
                )
                form = "as a list" if is_list else "in prose"
                contribution = f"end of introduction, {form}"
        if contribution == "not found":
            for role in ("discussion", "conclusion"):
                section = next((s for s in outline.sections if _role(s.title) == role), None)
                if not section:
                    continue
                paragraphs = [
                    p.casefold()
                    for p in section.paragraphs or []
                    if _contains(p, ("contribution", "contributes", "novel", "first to", "our findings"))
                ]
                if paragraphs:
                    is_list = section.has_list or bool(
                        re.search(r"\(\d+\)|\([ivx]+\)|\bfirst\b.*\bsecond\b", paragraphs[-1])
                    )
                    form = "as a list" if is_list else "in prose"
                    contribution = f"end of {role}, {form}"
                    break
        return Structure("full", details, _intro(intro), methods, contribution,
                         list(outline.back_matter or []))
    sentences = re.split(r"(?<=[.!?])\s+", abstract[:2000])
    moves = []
    abstract_sections = []
    for i, sentence in enumerate(sentences, 1):
        labelled = re.match(
            r"\s*(background|aim|purpose|methods?|results?|conclusions?)\s*:\s*", sentence, re.I
        )
        label = labelled.group(1).casefold() if labelled else ""
        structured_aim = label in {"aim", "purpose"}
        role = "aim" if structured_aim else _classify(sentence)
        moves.append((role, i))
        if label:
            title = {
                "method": "Methods",
                "methods": "Methods",
                "result": "Results",
                "results": "Results",
                "conclusions": "Conclusions",
            }.get(label, label.title())
            content = sentence[labelled.end() :].strip()
            abstract_sections.append(
                {"title": title, "words": round(_words(content) / 50) * 50, "role": _role(title)}
            )
    return Structure(
        "abstract",
        abstract_sections,
        _format_runs(moves, "s"),
        "not available from abstract",
        "not found",
        [],
    )


def summarise(structure: Structure, limit: int) -> str:
    if structure.level == "abstract":
        parts = [f"{s['title'][:80]} {s['words']} words" for s in structure.sections]
        breakdown = "Sections: " + " · ".join(parts) + ". " if parts else ""
        text = (
            "Abstract only (full text unavailable): "
            + breakdown
            + "Intro moves: "
            + (structure.intro_moves or "not identified")
            + "."
        )
    else:
        parts = [f"{s['title'][:80]} {s['words']} words" for s in structure.sections]
        text = (
            "Sections (≈words): "
            + " · ".join(parts)
            + ". Intro moves: "
            + (structure.intro_moves or "not identified")
            + ". Methods: "
            + structure.methods
            + ". Contribution: "
            + structure.contribution
            + "."
        )
    if structure.note:
        text += " " + structure.note + "."
    return text[: max(0, limit)]


def structure_for(paper, cfg, client) -> Structure:
    """Fetch full text on demand, parse it locally, then analyse without retaining source text."""
    from mentor.scholar.fulltext import fetch_fulltext

    full = fetch_fulltext(paper, cfg, client)
    outline = None
    try:
        if full and full.kind == "jats":
            data = full.data if isinstance(full.data, bytes) else full.data.encode("utf-8")
            outline = parse_jats(data)
        elif full and full.kind == "arxiv":
            text = full.data.decode("utf-8") if isinstance(full.data, bytes) else full.data
            outline = parse_html(text)
        elif full and full.kind in {"pdf", "html"}:
            from dataclasses import replace

            from mentor.files.markdown import to_markdown

            raw = full.data if isinstance(full.data, bytes) else full.data.encode("utf-8")
            conversion_cfg = replace(
                cfg,
                upload=replace(
                    cfg.upload,
                    max_bytes=max(cfg.upload.max_bytes, len(raw)),
                    max_pdf_pages=cfg.scholar.fulltext_max_pages,
                ),
            )
            if full.kind == "pdf":
                markdown = to_markdown("reference.pdf", raw, conversion_cfg).text
                outline = parse_markdown(markdown, paper.title)
                if len(outline.sections) < 3:
                    reader = PdfReader(BytesIO(raw))
                    plain_text = "\n".join(
                        page.extract_text() or ""
                        for page in reader.pages[:cfg.scholar.fulltext_max_pages]
                    )
                    plain_outline = parse_pdf_text(plain_text)
                    markdown_roles = {_role(section.title) for section in outline.sections}
                    plain_roles = {_role(section.title) for section in plain_outline.sections}
                    if len(plain_roles & set(ROLE_WORDS)) > len(markdown_roles & set(ROLE_WORDS)):
                        outline = plain_outline
            else:
                outline = parse_markdown(to_markdown("reference.html", raw, conversion_cfg).text,
                                         paper.title)
    except (
        UploadError,
        PyPdfError,
        PdfReadError,
        PdfStreamError,
        DefusedXmlException,
        ET.ParseError,
        UnicodeError,
        ValueError,
    ):
        outline = None
    if outline and outline.sections:
        roles = {_role(section.title) for section in outline.sections if section.words > 0}
        has_intro = "introduction" in roles or "background" in roles
        has_body = bool(roles & {"methods", "results", "discussion"})
        if not (has_intro and has_body):
            fallback = analyse(None, paper.abstract)
            fallback.note = "full text could not be outlined"
            return fallback
    return analyse(outline, paper.abstract)
