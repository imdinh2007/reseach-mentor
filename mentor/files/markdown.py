"""Compact local conversion of common documents to Markdown."""

from __future__ import annotations

import html
import io
import math
import re
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePath

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from pypdf import PdfReader

from mentor.config import AppConfig
from mentor.files.extract import (
    UploadError,
    _check_docx_archive,
    _dehyphenate_line_breaks,
    _pdf_paragraphs,
    _read_txt,
)

_LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}


@dataclass(frozen=True)
class MarkdownResult:
    text: str
    kind: str
    page_limited: bool
    stats: dict[str, int]


@dataclass(frozen=True)
class Block:
    """One structural Markdown block, with fences treated as indivisible content."""

    kind: str
    text: str


def iter_blocks(text: str) -> list[Block]:
    """Scan Markdown blocks once, tracking fence delimiter and opening length."""
    lines = text.splitlines()
    blocks: list[Block] = []
    current: list[str] = []
    kind = "paragraph"
    fence_char = ""
    fence_length = 0

    def flush():
        nonlocal current
        if current:
            blocks.append(Block(kind, "\n".join(current).strip()))
            current = []

    index = 0
    while index < len(lines):
        line = lines[index]
        fence = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence_char:
            current.append(line)
            closing = re.match(r"^\s*([`~]+)\s*$", line)
            if (closing and set(closing.group(1)) == {fence_char}
                    and len(closing.group(1)) >= fence_length):
                flush()
                fence_char = ""
                fence_length = 0
            index += 1
            continue
        if fence:
            flush()
            kind = "fence"
            current = [line]
            fence_char = fence.group(1)[0]
            fence_length = len(fence.group(1))
            index += 1
            continue
        if not line.strip():
            next_is_continuation = (
                kind == "list" and bool(current) and index + 1 < len(lines)
                and len(lines[index + 1]) - len(lines[index + 1].lstrip(" ")) >= 2
            )
            if next_is_continuation:
                current.append("")
                index += 1
                continue
            flush()
            index += 1
            continue
        heading = re.match(r"^\s{0,3}#{1,6}(?:\s|$)", line)
        list_item = re.match(r"^\s*(?:[-+*]\s+|\d+[.)]\s+)", line)
        continuation = kind == "list" and bool(current) and line[:1].isspace()
        if continuation and not list_item:
            current.append(line)
            index += 1
            continue
        table = line.lstrip().startswith("|")
        quote = line.lstrip().startswith(">")
        if heading:
            next_kind = "heading"
        elif list_item:
            next_kind = "list"
        elif table:
            next_kind = "table"
        else:
            next_kind = "quote" if quote else "paragraph"
        if next_kind != kind or next_kind in {"heading", "table"}:
            flush()
            kind = next_kind
        current.append(line)
        if next_kind == "table":
            while index + 1 < len(lines) and lines[index + 1].lstrip().startswith("|"):
                current.append(lines[index + 1])
                index += 1
            flush()
        elif next_kind == "heading":
            flush()
        index += 1
    flush()
    return blocks


def _clean(text: str) -> str:
    """Normalise Unicode and remove characters that waste tokens or break parsing."""
    text = unicodedata.normalize("NFC", text)
    text = text.translate(str.maketrans(_LIGATURES))
    text = text.replace("\u00ad", "")
    text = re.sub(r"[\ue000-\uf8ff]", "", text)
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", text)
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in {"Cc", "Cf"})
    text = re.sub(r"(?<=\S)[ \t]{2,}", " ", text)
    text = _dehyphenate_line_breaks(text)
    # Keep hyphenated compounds when the next line starts with a capital or is already hyphenated.
    text = re.sub(r"(?<=[a-z])-\n([A-Z][^\n]*|[^\n]*-[^\n]*)", r"-\n\1", text)
    text = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    text = re.sub(r"(?m)^#{1,6}\s*$\n?", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _table(rows: list[list[str]]) -> str:
    """Render a compact Markdown table after removing empty rows and columns."""
    cleaned = [[_clean(cell).replace("\n", "<br>").replace("|", r"\|") for cell in row] for row in rows]
    width = max((len(row) for row in cleaned), default=0)
    cleaned = [row + [""] * (width - len(row)) for row in cleaned]
    cleaned = [row for row in cleaned if any(cell for cell in row)]
    if not cleaned:
        return ""
    kept = [index for index in range(width) if any(row[index] for row in cleaned)]
    cleaned = [[row[index] for index in kept] for row in cleaned]
    if not cleaned or not kept:
        return ""
    header = cleaned[0]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in cleaned[1:])
    return "\n".join(lines)


def _runs(paragraph) -> str:
    raw_runs: list[tuple[str, bool, bool]] = []
    for child in paragraph._p.iterchildren():
        if child.tag == qn("w:r"):
            run = Run(child, paragraph)
            raw_runs.append((run.text, bool(run.bold), bool(run.italic)))
        elif child.tag == qn("w:hyperlink"):
            # Keep the link label in its original position; destination URLs are not copied.
            raw_runs.append(("".join(node.text or "" for node in child.iter(qn("w:t"))), False, False))
        elif child.tag.rsplit("}", 1)[-1] == "oMath" or child.tag.rsplit("}", 1)[-1] == "oMathPara":
            # Office Math stores readable equation text in m:t nodes; preserve its body position.
            value = "".join(node.text or "" for node in child.iter()
                            if node.tag.rsplit("}", 1)[-1] == "t")
            raw_runs.append((value, False, False))
    grouped: list[tuple[str, bool, bool]] = []
    for value, bold, italic in raw_runs:
        if grouped and grouped[-1][1:] == (bold, italic):
            previous, _, _ = grouped[-1]
            grouped[-1] = (previous + value, bold, italic)
        else:
            grouped.append((value, bold, italic))
    pieces = []
    for value, bold, italic in grouped:
        leading = value[:len(value) - len(value.lstrip())]
        trailing = value[len(value.rstrip()):]
        value = _clean(value.strip())
        if not value:
            pieces.append(" " if leading or trailing else "")
        elif bold and italic:
            pieces.append(leading + f"***{value}***" + trailing)
        elif bold:
            pieces.append(leading + f"**{value}**" + trailing)
        elif italic:
            pieces.append(leading + f"*{value}*" + trailing)
        else:
            pieces.append(leading + value + trailing)
    return re.sub(r" {2,}", " ", "".join(pieces)).strip()


def _join_blocks(blocks: list[str]) -> str:
    """Keep adjacent list items together while separating other blocks clearly."""
    result = []
    for block in blocks:
        if not block:
            continue
        current_list = re.match(r"^\s*(?:([-*+])\s+|(\d+)\.\s+)", block)
        previous_list = (
            re.match(r"^\s*(?:([-*+])\s+|(\d+)\.\s+)", result[-1]) if result else None
        )
        result.append(block)
        if current_list and previous_list and bool(current_list.group(2)) == bool(previous_list.group(2)):
            result[-2:] = [result[-2] + "\n" + result[-1]]
    return "\n\n".join(result)


def _docx_numbering(paragraph) -> tuple[str, int] | None:
    ppr = paragraph._p.pPr
    numpr = ppr.numPr if ppr is not None else None
    style = paragraph.style.name if paragraph.style else ""
    if numpr is None:
        if style.startswith("List Bullet"):
            match = re.search(r"(\d+)$", style)
            return "bullet", max(0, int(match.group(1)) - 1) if match else 0
        if style.startswith("List Number"):
            match = re.search(r"(\d+)$", style)
            return "number", max(0, int(match.group(1)) - 1) if match else 0
        return None
    ilvl = int(numpr.ilvl.val) if numpr.ilvl is not None else 0
    style_depth = re.search(r"(\d+)$", style)
    if style_depth:
        ilvl = max(ilvl, int(style_depth.group(1)) - 1)
    num_id = numpr.numId.val if numpr.numId is not None else None
    numbering = paragraph.part.numbering_part.element
    num = next((n for n in numbering.findall(qn("w:num"))
                if n.get(qn("w:numId")) == str(num_id)), None)
    abstract_ref = num.find(qn("w:abstractNumId")) if num is not None else None
    abstract_id = abstract_ref.get(qn("w:val")) if abstract_ref is not None else None
    abstract = next((n for n in numbering.findall(qn("w:abstractNum"))
                     if n.get(qn("w:abstractNumId")) == str(abstract_id)), None)
    level = (
        next(
            (n for n in abstract.findall(qn("w:lvl")) if n.get(qn("w:ilvl")) == str(ilvl)),
            None,
        )
        if abstract is not None else None
    )
    fmt = level.find(qn("w:numFmt")) if level is not None else None
    return ("number" if fmt is not None and fmt.get(qn("w:val")) != "bullet" else "bullet", ilvl)


def _cell_text(cell, document) -> str:
    """Read paragraphs and nested tables in the order they appear in a DOCX cell."""
    parts = []
    for child in cell._tc.iterchildren():
        if child.tag == qn("w:p"):
            value = _runs(Paragraph(child, document))
            if value:
                parts.append(value)
        elif child.tag == qn("w:tbl"):
            nested = Table(child, document)
            for row in nested.rows:
                for nested_cell in row.cells:
                    value = _cell_text(nested_cell, document)
                    if value:
                        parts.append(value)
    return "\n".join(parts)


def _docx(data: bytes, cfg: AppConfig) -> tuple[str, str]:
    _check_docx_archive(data, cfg)
    document = Document(io.BytesIO(data))
    blocks = []
    plain_blocks = []
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, document)
            content = _runs(paragraph)
            if not content:
                continue
            style = paragraph.style.name if paragraph.style else ""
            if style == "Title":
                blocks.append("# " + content)
            elif match := re.match(r"Heading (\d+)", style):
                blocks.append("#" * min(int(match.group(1)) + 1, 6) + " " + content)
            elif numbering := _docx_numbering(paragraph):
                kind, depth = numbering
                indent = "  " * max(0, depth)
                marker = "1. " if kind == "number" else "- "
                blocks.append(indent + marker + content)
            else:
                blocks.append(content)
            plain_blocks.append(re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", content))
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            rows = []
            seen = set()
            for row in table.rows:
                cells = []
                for cell in row.cells:
                    key = cell._tc
                    value = _cell_text(cell, document)
                    cells.append("" if key in seen else value)
                    seen.add(key)
                rows.append(cells)
            rendered = _table(rows)
            if rendered:
                blocks.append(rendered)
                plain_blocks.append("\n".join("\t".join(row) for row in rows))
    return _join_blocks(blocks), "\n\n".join(plain_blocks)


class _Node:
    def __init__(self, tag: str, attrs: dict[str, str] | None = None):
        self.tag, self.attrs, self.children = tag, attrs or {}, []


def _node_text(node: _Node | str) -> str:
    if isinstance(node, str):
        return node
    if node.tag == "br":
        return "<br>"
    return "".join(_node_text(child) for child in node.children)


class _HTMLTree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("root")
        self.stack = [self.root]
        self.skip = 0
        self.prefer = None
        self.found_main = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"main", "article"} or attrs.get("role") == "main":
            self.found_main = True
            if self.prefer is None:
                self.prefer = len(self.stack)
        if tag in {
            "script", "style", "nav", "header", "footer", "aside", "form", "svg", "noscript", "button"
        }:
            self.skip += 1
            return
        if self.skip:
            return
        node = _Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in {"br", "img", "meta", "link", "input", "hr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if self.skip:
            if tag in {
                "script", "style", "nav", "header", "footer", "aside", "form", "svg", "noscript", "button"
            }:
                self.skip -= 1
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if not self.skip:
            self.stack[-1].children.append(data)


def _html_inline(node: _Node | str) -> str:
    if isinstance(node, str):
        return html.unescape(node)
    if node.tag == "br":
        return "<br>"
    text = "".join(_html_inline(child) for child in node.children)
    if node.tag in {"strong", "b"} and text.strip():
        leading = text[:len(text) - len(text.lstrip())]
        trailing = text[len(text.rstrip()):]
        return leading + f"**{text.strip()}**" + trailing
    if node.tag in {"em", "i"} and text.strip():
        leading = text[:len(text) - len(text.lstrip())]
        trailing = text[len(text.rstrip()):]
        return leading + f"*{text.strip()}*" + trailing
    if node.tag == "a":
        href = node.attrs.get("href", "")
        visible = text.strip()
        return visible or (href if href.startswith("http") else "")
    return text


def _html_blocks(node: _Node, depth=0) -> list[str]:
    out = []
    bare = []
    for child in node.children:
        if isinstance(child, str):
            if child.strip() or bare:
                bare.append(child)
            continue
        if child.tag in {"strong", "b", "em", "i", "a", "br", "span", "code"}:
            bare.append(_html_inline(child))
            continue
        if bare:
            out.append(_clean("".join(bare)))
            bare = []
        tag = child.tag
        text = _clean(_html_inline(child))
        if tag in {f"h{i}" for i in range(1, 7)} and text:
            out.append("#" * int(tag[1]) + " " + text)
        elif tag in {"p", "figcaption", "caption"} and text:
            out.append(text)
        elif tag in {"ul", "ol"}:
            items = _html_list(child, depth, tag == "ol")
            if items:
                out.append("\n".join(items))
        elif tag == "blockquote":
            out.extend("> " + line for line in text.splitlines() if line)
        elif tag == "pre":
            out.append("```\n" + _clean(_node_text(child)) + "\n```")
        elif tag == "table":
            def rows_for(table):
                rows = []
                def walk(node):
                    for item in node.children:
                        if not isinstance(item, _Node):
                            continue
                        if item.tag == "table":
                            continue
                        if item.tag == "tr":
                            rows.append([_clean(_html_inline(cell)).replace("<br>", "<br>")
                                         for cell in item.children
                                         if isinstance(cell, _Node) and cell.tag in {"th", "td"}])
                        else:
                            walk(item)
                walk(table)
                return rows
            rows = rows_for(child)
            rendered = _table(rows)
            if rendered:
                out.append(rendered)
        elif tag not in {
            "script", "style", "nav", "header", "footer", "aside", "form", "svg", "noscript", "button"
        }:
            block_tags = {"p", "div", "section", "article", "main", "ul", "ol", "table", "pre",
                          "blockquote", *(f"h{i}" for i in range(1, 7))}
            def has_block_descendant(node, block_tags=block_tags):
                return any(
                    isinstance(item, _Node) and (
                        item.tag in block_tags or has_block_descendant(item)
                    ) for item in node.children
                )
            if not has_block_descendant(child) and _clean(_html_inline(child)):
                out.append(_clean(_html_inline(child)))
            else:
                out.extend(_html_blocks(child, depth))
    if bare:
        out.append(_clean("".join(bare)))
    return out


def _html_list(node: _Node, depth: int, ordered: bool) -> list[str]:
    out = []
    idx = 0
    for child in node.children:
        if not isinstance(child, _Node) or child.tag != "li":
            continue
        idx += 1
        own = "".join(
            _html_inline(item) for item in child.children
            if not isinstance(item, _Node) or item.tag not in {"ul", "ol"}
        )
        own = _clean(own)
        if own:
            out.append("  " * depth + (f"{idx}. " if ordered else "- ") + own)
        for nested in (
            item for item in child.children if isinstance(item, _Node) and item.tag in {"ul", "ol"}
        ):
            out.extend(_html_list(nested, depth + 1, nested.tag == "ol"))
    return out


def _read_html(source: str) -> str:
    parser = _HTMLTree()
    parser.feed(source)
    parser.close()
    root = parser.root
    if parser.found_main:
        # Prefer the first semantic content container and render only its subtree.
        def find(node):
            for child in node.children:
                if isinstance(child, _Node):
                    if child.tag in {"main", "article"} or child.attrs.get("role") == "main":
                        return child
                    found = find(child)
                    if found:
                        return found
            return None
        root = find(root) or root
    return "\n\n".join(_html_blocks(root))


def _drop_article_dates(text: str) -> str:
    """Remove complete article-history lines while preserving sentences containing dates."""
    date = r"(?:\w{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+\w{3,9}\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
    history = rf"(?:Received|Revised|Accepted|Published|Available\s+online)\s*:?\s*{date}"
    kept = [line for line in text.splitlines() if not re.fullmatch(
        rf"\s*{history}(?:\s+{history})*\s*", line, re.I
    )]
    return "\n".join(kept)


def _split_heading_edges(line: str, keys: set[str]) -> list[str]:
    """Split plain extraction where a mapped heading touches the start or end of a line."""
    pieces = [line.strip()]
    for key in sorted((key for key in keys if len(key) >= 8), key=len, reverse=True):
        next_pieces = []
        label = re.sub(r"\s+", " ", key).strip()
        for piece in pieces:
            folded = re.sub(r"\s+", "", piece).casefold()
            if folded.startswith(key) and len(folded) > len(key):
                match = re.match(r"\s*" + re.escape(label) + r"\b", piece, re.I)
                if match and len(piece[match.end():].strip()) >= 5:
                    next_pieces.extend([piece[:match.end()].strip(), piece[match.end():].strip()])
                    continue
            if folded.endswith(key) and len(folded) > len(key):
                match = re.search(r"(?<!\w)" + re.escape(label) + r"\s*$", piece, re.I)
                prefix = piece[:match.start()].strip() if match else ""
                if match and len(prefix) >= 5 and not re.fullmatch(r"\d+(?:\.\d+)*\.?", prefix):
                    next_pieces.extend([piece[:match.start()].strip(), piece[match.start():].strip()])
                    continue
            next_pieces.append(piece)
        pieces = [piece for piece in next_pieces if piece]
    return pieces


def _metadata_line(line: str) -> bool:
    """Match only complete publication-metadata lines; never strip phrases from prose."""
    value = line.strip()
    if not value:
        return False
    date = r"(?:\w{3,9}\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+\w{3,9}\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
    history = rf"(?:Received|Revised|Accepted|Published|Available\s+online)\s*:?[ \t]*{date}"
    if re.fullmatch(rf"{history}(?:[ \t]+{history})*", value, re.I):
        return True
    return bool(
        re.fullmatch(r"(?:keywords?|key\s*words?)\s*:\s*.*", value, re.I)
        or re.fullmatch(r"corresponding author\b.*", value, re.I)
        or re.fullmatch(r"(?:e-?mail|email)\s*:\s*\S+", value, re.I)
        or re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", value)
        or re.fullmatch(
            r"(?:ORCID\s*:?[ \t]*)?(?:https?://orcid\.org/)?\d{4}-\d{4}-\d{4}-\d{3}[\dX]",
            value, re.I,
        )
        or re.fullmatch(r"DOI\s*:\s*\S+", value, re.I)
        or re.fullmatch(r"10\.\d{4,9}/\S+", value, re.I)
        or _affiliation_line(value)
        or re.fullmatch(r"(?:article info|article history|journal homepage)", value, re.I)
        or re.fullmatch(
            r"Journal of Education and Learning \(EduLearn\) Vol\..*\bISSN:\s*[\w-]+,\s*"
            r"DOI:\s*\S+\s+\s+\d+\s+Journal homepage:", value, re.I,
        )
        or re.fullmatch(r"Journal of Education and Learning(?: \(EduLearn\))?", value, re.I)
        or re.fullmatch(r"Vol\.\s*\d+,\s*No\.\s*\d+,\s*[^.]+,\s*pp\.\s*[\d~–-]+", value, re.I)
        or re.fullmatch(r"ISSN:\s*[\w-]+,\s*DOI:\s*\S+(?:\s+\W\s+\d+)?", value, re.I)
        or re.fullmatch(r"Journal homepage:\s*https?://\S+", value, re.I)
        or re.fullmatch(r"Journal homepage:", value, re.I)
        or re.fullmatch(r"https?://edulearn\.intelektual\.org/?", value, re.I)
    )


def _author_name_line(value: str) -> bool:
    words = value.split()
    if not words or len(words) > 12 or not re.search(r",|\band\b", value, re.I):
        return False
    if re.search(r"\b(?:is|are|was|were|has|have|shows|show|found|find|suggests|suggest|examines|uses)\b",
                 value, re.I):
        return False
    names = re.findall(r"\b[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?\b", value)
    return len(names) >= 2 and len(names) >= len(words) * .55


def _affiliation_line(line: str) -> bool:
    """Match a standalone institution name, not prose that happens to mention one."""
    value = line.strip()
    organization = r"(?:University|Faculty|Department|Institute|School|College|Laboratory|Hospital)"
    return bool(
        re.fullmatch(rf"{organization}\s+(?:of|at)\s+[A-Z][\w .,&'’-]{{1,250}}", value)
        or re.fullmatch(rf"[A-Z][\w .,&'’-]{{1,150}},\s*{organization}\b[\w .,&'’-]*", value)
    )


def _strip_pdf_metadata(text: str) -> str:
    """Remove anchored metadata only from PDF front matter outside structural blocks."""
    kept = []
    author_expected = False
    in_front_matter = True
    for block in iter_blocks(text):
        if block.kind in {"fence", "table", "list"}:
            kept.append(block.text)
            continue
        if block.kind == "heading" and re.match(r"^#{1,6}\s+", block.text):
            if not re.match(r"^#\s+", block.text):
                in_front_matter = False
            kept.append(block.text)
            author_expected = in_front_matter and bool(re.match(r"^#\s+", block.text))
            continue
        lines = []
        for line in block.text.splitlines():
            if not line.strip():
                continue
            if in_front_matter and author_expected:
                author_expected = False
                if _author_name_line(line):
                    continue
            if not in_front_matter or not _metadata_line(line):
                lines.append(line)
        if lines:
            kept.append("\n".join(lines))
    return "\n\n".join(kept)


_BACKMATTER = re.compile(
    r"^(?:references|bibliography|works cited|literature cited|biographies of authors|about the authors)\b",
    re.I,
)


def _drop_backmatter(text: str) -> tuple[str, int]:
    """Remove references and author biographies, returning removed character count."""
    blocks = iter_blocks(text)
    kept: list[str] = []
    dropping = False
    removed = 0
    for block in blocks:
        heading = re.match(r"^#{1,6}\s+(.+)$", block.text) if block.kind == "heading" else None
        if heading:
            title = re.sub(r"^(?:\d+(?:\.\d+)*\.?|[IVXLCDM]+\.?)\s+", "", heading.group(1).strip(),
                           flags=re.I)
            if _BACKMATTER.match(title):
                dropping = True
            elif dropping:
                dropping = False
        if dropping:
            removed += len(block.text) + 2
        else:
            kept.append(block.text)
    return "\n\n".join(kept).strip(), removed


def _join_pdf_pages(pages: list[str]) -> str:
    """Join wrapped prose across page breaks while preserving structural blocks."""
    blocks: list[str] = []
    for page in pages:
        page_blocks = [block.strip() for block in re.split(r"\n\s*\n", page) if block.strip()]
        if blocks and page_blocks:
            previous = blocks[-1]
            following = page_blocks[0]
            previous_sentence_end = re.search(r"[.!?:”)]$", previous.rstrip())
            if (not previous.startswith(("#", "|", "```")) and not following.startswith(("#", "|", "```"))
                    and (not previous_sentence_end or previous.endswith("-"))):
                edge = previous.rstrip() + "\n" + following.lstrip()
                edge = _dehyphenate_line_breaks(edge)
                edge = edge.replace("-\n", "-")
                blocks[-1] = edge.replace("\n", " ")
                page_blocks.pop(0)
        blocks.extend(page_blocks)
    return "\n\n".join(blocks)


def _pdf_line_key(line: str) -> str:
    """Build a stable repeated-header key, ignoring page digits and private-use glyphs."""
    value = re.sub(r"[\ue000-\uf8ff]", "", line)
    return re.sub(r"\s+", "", re.sub(r"\d+", "#", value.strip())).casefold()


def _pdf_band_key(text: str) -> str:
    """Normalize positioned edge text for matching complete extracted lines."""
    return re.sub(r"\s+", "", re.sub(r"[\ue000-\uf8ff]", "", text)).casefold()


def _pdf_band_edge_indices(lines: list[str], band: str, protected_title: str = "") -> set[int]:
    """Return the leading and trailing line positions identified by positioned edge text."""
    normalized_band = _pdf_band_key(band)
    if not normalized_band:
        return set()
    normalized_title = _pdf_band_key(protected_title)

    def matches(line: str) -> bool:
        key = _pdf_band_key(line)
        is_protected_title = normalized_title and key.startswith(normalized_title)
        return bool(key and key in normalized_band and not is_protected_title)

    removed = set()
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
        elif matches(lines[index]):
            removed.add(index)
            index += 1
        else:
            break
    index = len(lines) - 1
    while index >= 0 and index not in removed:
        if not lines[index].strip():
            index -= 1
        elif matches(lines[index]):
            removed.add(index)
            index -= 1
        else:
            break
    return removed


def _trim_pdf_band_lines(lines: list[str], band: str, protected_title: str = "") -> list[str]:
    """Drop matching whole lines at either page edge, skipping blank lines."""
    removed = _pdf_band_edge_indices(lines, band, protected_title)
    return [line for index, line in enumerate(lines) if index not in removed]


def _pdf(data: bytes, cfg: AppConfig) -> tuple[str, bool, str]:
    if not data.startswith(b"%PDF-"):
        raise UploadError("upload.error.unreadable")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise UploadError("upload.error.encrypted")
        limited = len(reader.pages) > cfg.upload.max_pdf_pages
        page_entries = []
        plain_pages = []
        positioned_bands: list[str] = []
        has_font_data = False
        document_title = ""
        for page in reader.pages[:cfg.upload.max_pdf_pages]:
            font_map: dict[str, tuple[float, bool]] = {}
            edge_chunks: list[str] = []
            mediabox = getattr(page, "mediabox", None)
            page_height = float(mediabox.height) if mediabox is not None else 0
            def visitor(
                text, cm, tm, font, size, font_map=font_map,
                page_height=page_height, edge_chunks=edge_chunks,
            ):
                if not text:
                    return
                scale_tm = math.hypot(tm[0], tm[1]) or 1
                scale_cm = math.hypot(cm[0], cm[1]) or 1
                effective_size = float(size or 0) * scale_tm * scale_cm
                font_name = str(font.get("/BaseFont", "") if font else "").casefold()
                bold = any(part in font_name for part in ("bold", "black", "semibold"))
                for fragment in text.splitlines():
                    key = re.sub(r"\s+", "", fragment).casefold()
                    if key:
                        old_size, old_bold = font_map.get(key, (0.0, False))
                        font_map[key] = max(old_size, effective_size), old_bold or bold
                    y = tm[5] * cm[3] + cm[5]
                    if page_height and (y >= page_height * .92 or y <= page_height * .08):
                        edge_chunks.append(fragment)

            try:
                plain = page.extract_text(visitor_text=visitor) or ""
            except TypeError:
                font_map.clear()
                plain = page.extract_text() or ""
            plain_pages.append("\n".join(_clean(line) for line in plain.splitlines()))
            positioned_bands.append(_pdf_band_key("".join(edge_chunks)))
            if not font_map:
                page_entries.append(([(_pdf_paragraphs(plain), 0.0, False)], {}))
                continue
            has_font_data |= any(size > 0 for size, _bold in font_map.values())
            chars_by_size: dict[float, int] = {}
            for key, (size, _bold) in font_map.items():
                if size > 0:
                    chars_by_size[size] = chars_by_size.get(size, 0) + len(key)
            body = max(chars_by_size, key=chars_by_size.get) if chars_by_size else 0
            largest_font = max((size for size, _bold in font_map.values()), default=0)

            def lookup(
                line: str, font_map=font_map, body_size=body, largest_size=largest_font
            ) -> tuple[float, bool]:
                key = re.sub(r"\s+", "", line).casefold()
                if key in font_map:
                    return font_map[key]
                heading_text = re.sub(r"^(?:\d+(?:\.\d+)*\.?|[ivxlcdm]+\.?)", "", key)
                first_word = re.match(
                    r"^\s*(?:\d+(?:\.\d+)*\.?|[ivxlcdm]+\.?)\s*([A-Za-z]+)", line
                )
                if first_word:
                    word_key = first_word.group(1).casefold()
                    word_candidates = [(mapped, metadata) for mapped, metadata in font_map.items()
                                       if mapped.startswith(word_key)]
                    if word_candidates:
                        return min(word_candidates,
                                   key=lambda item: (not item[1][1], abs(len(item[0]) - len(word_key))))[1]
                if heading_text in font_map:
                    return font_map[heading_text]
                candidates = [(mapped, metadata) for mapped, metadata in font_map.items()
                              if len(mapped) >= 8 and (
                                  mapped.startswith(heading_text) or mapped.endswith(heading_text)
                              )]
                if candidates:
                    return min(candidates, key=lambda item: abs(len(item[0]) - len(heading_text)))[1]
                # A first title line can be longer than each visitor chunk, so use its bold lead key.
                title_leads = [(mapped, metadata) for mapped, metadata in font_map.items()
                               if len(mapped) >= 8 and key.startswith(mapped)
                               and metadata[0] == largest_size and metadata[1]]
                if title_leads:
                    return max(title_leads, key=lambda item: len(item[0]))[1]
                return body_size, False

            split_keys = {key for key, (size, _bold) in font_map.items() if size < largest_font}
            lines = []
            for raw_line in plain.splitlines():
                # Section numbers embedded by column extraction are reliable heading boundaries.
                raw_line = re.sub(r"\s+(?=\d+(?:\.\d+)*\.?\s+[A-Z])", "\n", raw_line)
                for section_line in raw_line.splitlines():
                    for line in _split_heading_edges(section_line.strip(), split_keys):
                        if line:
                            lines.append((line, *lookup(line)))
            first_page_largest = (
                max((size for _line, size, _bold in lines), default=0) if not page_entries else 0
            )
            if not page_entries and first_page_largest:
                document_title = " ".join(line for line, size, _bold in lines if size == first_page_largest)
            page_entries.append((lines, {"body": body, "largest": first_page_largest,
                                         "font_map": font_map, "lookup": lookup,
                                         "split_keys": split_keys}))

        # Filter raw page lines before heading conversion and before any page joining.
        plain_source = "\n\n".join(plain_pages)
        threshold = max(3, math.ceil(len(plain_pages) * .5))
        page_key_sets = [{_pdf_line_key(line) for line in page.splitlines() if _pdf_line_key(line)}
                         for page in plain_pages]
        key_pages: dict[str, set[int]] = {}
        for page_index, keys in enumerate(page_key_sets):
            for key in keys:
                key_pages.setdefault(key, set()).add(page_index)
        repeated_keys = {key for key, indices in key_pages.items() if len(indices) >= threshold}
        filtered_plain_pages = []
        for page_index, page in enumerate(plain_pages):
            protected_title = document_title if page_index == 0 else ""
            raw_lines = page.splitlines()
            removed_edge_indices = _pdf_band_edge_indices(
                raw_lines, positioned_bands[page_index], protected_title
            )
            edge_lines = [line for line_index, line in enumerate(raw_lines)
                          if line_index not in removed_edge_indices]
            kept_lines = [
                line for line in edge_lines
                if (
                    _pdf_line_key(line) not in repeated_keys
                    or page_index == 0 and document_title
                    and _pdf_band_key(line).startswith(_pdf_band_key(document_title))
                )
                and not re.fullmatch(
                    r"(?:[^\w]*)(?:page\s+)?\d+(?:\s+of\s+\d+)?[^\w]*", line, re.I
                )
            ]
            filtered_plain_pages.append("\n".join(kept_lines))
        plain_pages = filtered_plain_pages
        # Filter styled lines with the raw page keys before building page paragraphs.
        for index, (lines, meta) in enumerate(page_entries):
            removed_edge_indices = _pdf_band_edge_indices(
                [line for line, _size, _bold in lines], positioned_bands[index],
                document_title if index == 0 else "",
            )
            kept = []
            for line_index, (line, size, bold) in enumerate(lines):
                protected_first_heading = (
                    index == 0 and (bold or size > meta.get("body", 0) * 1.15)
                )
                if line_index in removed_edge_indices:
                    continue
                if _pdf_line_key(line) in repeated_keys and not protected_first_heading:
                    continue
                kept.append((line, size, bold))
            if index == 0 and meta.get("largest"):
                largest = meta["largest"]
                merged = []
                for entry in kept:
                    if entry[1] == largest and merged and merged[-1][1] == largest:
                        prior = merged.pop()
                        merged.append((prior[0] + " " + entry[0], largest, prior[2] or entry[2]))
                    else:
                        merged.append(entry)
                kept = merged
            page_entries[index] = (kept, meta)

        numbered_sizes: list[tuple[float, int]] = []
        for lines, meta in page_entries:
            for line, size, bold in lines:
                match = re.match(r"^(\d+(?:\.\d+)*\.?|[IVXLCDM]+\.?)(?=\s|[A-Za-z])", line)
                eligible = len(line.split()) <= 12 and not line.endswith((".", ":"))
                if match and eligible and ((meta.get("body", 0) and size >= meta["body"] * 1.15)
                                           or bold):
                    marker = match.group(1)
                    depth = min(len(marker.rstrip(".").split(".")) + 1, 6) if re.match(r"\d", marker) else 2
                    numbered_sizes.append((size, depth))

        pages = []
        last_depth = 1
        before_first_heading = True
        author_expected = False
        for page_index, (lines, meta) in enumerate(page_entries):
            output = []
            body = meta.get("body", 0)
            largest = meta.get("largest", 0)
            sizes = sorted({size for line, size, _bold in lines if size > body and size != largest},
                           reverse=True)
            for line, size, bold in lines:
                if not line.strip():
                    continue
                if author_expected:
                    author_expected = False
                    if _author_name_line(line):
                        continue
                if re.fullmatch(r"(?:[^\w]*\d{1,5}[^\w]*)", line.strip()):
                    continue
                is_title = page_index == 0 and largest and size == largest and size >= body * 1.3
                if is_title:
                    output.append("# " + line)
                    author_expected = True
                    continue
                if re.match(r"^\w{1,3}\s*:\s*[A-Z]", line):
                    is_heading = False
                else:
                    number_match = re.match(
                        r"^(\d+(?:\.\d+)*\.?|[IVXLCDM]+\.?)(?=\s|[A-Za-z])", line
                    )
                    numbered = bool(number_match)
                    upper = line.isupper() and any(char.isalpha() for char in line)
                    is_heading = len(line.split()) <= 12 and not line.endswith((".", ":")) and (
                        (body and size >= body * 1.15)
                        or (bold and numbered)
                        or (bold and size >= body * .95 and upper)
                    )
                if before_first_heading and not is_heading and _metadata_line(line):
                    continue
                if is_heading:
                    before_first_heading = False
                    if number_match:
                        marker = number_match.group(1)
                        line = re.sub(r"^(\d+(?:\.\d+)*\.?)(?=[A-Za-z])", r"\1 ", line)
                        depth = (
                            min(len(marker.rstrip(".").split(".")) + 1, 6)
                            if re.match(r"\d", marker) else 2
                        )
                    elif numbered_sizes:
                        nearest = min(numbered_sizes, key=lambda item: abs(item[0] - size))
                        depth = nearest[1]
                    else:
                        depth = min(2 + sizes.index(size), 6) if size in sizes else 2
                    if depth > last_depth + 1:
                        depth = last_depth + 1
                    elif depth < last_depth - 1:
                        depth = last_depth - 1
                    last_depth = depth
                    output.append("#" * depth + " " + line)
                else:
                    output.append(line)
            pages.append("\n".join(output))
        if not has_font_data:
            converted = _join_pdf_pages([_pdf_paragraphs(page) for page in plain_pages])
            return converted, limited, plain_source

        min_repeat = max(3, math.ceil(len(pages) * .5))
        counts: dict[str, int] = {}
        for page in pages:
            page_keys = {_pdf_line_key(line) for line in page.splitlines() if _pdf_line_key(line)}
            for key in page_keys:
                counts[key] = counts.get(key, 0) + 1
        repeated = {key for key, count in counts.items() if count >= min_repeat}
        cleaned = []
        for page_index, page in enumerate(pages):
            kept = []
            for raw_line in page.splitlines():
                line = raw_line
                key = _pdf_line_key(line)
                if (not line
                        or re.fullmatch(
                            r"(?:[^\w]*)(?:page\s+)?\d+(?:\s+of\s+\d+)?[^\w]*",
                            line.strip(), re.I,
                        )
                        or page_index > 0 and document_title and line.lstrip("# ").casefold().startswith(
                            document_title.casefold()
                        )
                        or key in repeated and (not line.startswith("#") or page_index > 0)):
                    continue
                kept.append(line)
            blocks = []
            pending = []
            for line in kept:
                if line.startswith("#"):
                    if pending:
                        blocks.append(_pdf_paragraphs("\n".join(pending)))
                        pending = []
                    blocks.append(line)
                else:
                    pending.append(line)
            if pending:
                blocks.append(_pdf_paragraphs("\n".join(pending)))
            cleaned.append("\n\n".join(block for block in blocks if block))
        return _join_pdf_pages(cleaned), limited, plain_source
    except UploadError:
        raise
    except Exception:
        raise UploadError("upload.error.unreadable") from None


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    blocks = [block.text for block in iter_blocks(text)]
    kept = []
    size = 0
    for block in blocks:
        addition = len(block) + (2 if kept else 0)
        if size + addition > limit:
            parsed = iter_blocks(block)
            atomic = bool(parsed and parsed[0].kind in {"table", "fence", "list"})
            if not kept and not atomic:
                return block[:limit].rstrip(), True
            break
        kept.append(block)
        size += addition
    return "\n\n".join(kept).rstrip(), True


def to_markdown(
    filename: str,
    data: bytes,
    cfg: AppConfig,
    max_chars: int | None = -1,
    drop_references: bool = False,
) -> MarkdownResult:
    """Convert one supported upload to compact Markdown with safe parser errors."""
    suffix = PurePath(filename.lower()).suffix
    if suffix not in {".txt", ".md", ".pdf", ".docx", ".html", ".htm"}:
        raise UploadError("upload.error.unsupported")
    if not data:
        raise UploadError("upload.error.empty")
    if len(data) > cfg.upload.max_bytes:
        mb = str((cfg.upload.max_bytes + 999_999) // 1_000_000)
        raise UploadError("upload.error.too_large", {"limit_mb": mb})
    limited = False
    try:
        if suffix in {".txt", ".md"}:
            source = _read_txt(data)
            text = source if suffix == ".md" else source
        elif suffix == ".docx":
            text, source = _docx(data, cfg)
        elif suffix in {".html", ".htm"}:
            source = data.decode("utf-8-sig", errors="replace")
            text = _read_html(source)
            source = markdown_to_plain(text)
        else:
            text, limited, source = _pdf(data, cfg)
        source = _clean(source)
        text = _clean(text)
        if suffix == ".pdf":
            text = _strip_pdf_metadata(text)
    except UploadError:
        raise
    except Exception:
        raise UploadError("upload.error.unreadable") from None
    reference_chars = 0
    full_markdown_chars = len(text)
    if drop_references:
        text, reference_chars = _drop_backmatter(text)
    else:
        _remaining, reference_chars = _drop_backmatter(text)
    if not text:
        raise UploadError("upload.error.no_text")
    # The default keeps upload behavior; callers such as the standalone CLI can request full output.
    limit = cfg.context.max_upload_chars if max_chars == -1 else max_chars
    truncated = False
    if limit is not None:
        text, truncated = _truncate(text, limit)
    if not text:
        raise UploadError("upload.error.no_text")
    # Stats describe the plain source extraction before Markdown and truncation.
    source_chars = len(source)
    return MarkdownResult(text, suffix[1:], limited, {
        "source_chars": source_chars,
        "markdown_chars": len(text),
        "approx_tokens": math.ceil(len(text) / 4),
        "truncated": int(truncated),
        "references_percent": round(reference_chars * 100 / max(1, full_markdown_chars)),
        "references_dropped": int(drop_references and reference_chars > 0),
    })


def markdown_to_plain(block: str) -> str:
    """Remove Markdown presentation markers before sending prose to writing checks."""
    plain_blocks = []
    for item in iter_blocks(block.strip()):
        text = item.text
        if item.kind == "fence":
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if len(lines) > 1 else ""
        text = re.sub(r"^#{1,6}\s+", "", text, flags=re.M)
        text = re.sub(r"^[ \t]*(?:[-*+]\s+|\d+[.)]\s+)", "", text, flags=re.M)
        text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        code_spans = []

        def protect_code(match, code_spans=code_spans):
            code_spans.append(match.group(2))
            return f"\x00CODE{len(code_spans) - 1}\x00"

        text = re.sub(r"(`+)(.*?)\1", protect_code, text, flags=re.S)
        text = re.sub(r"(?<!\\)(\*{1,3})(.+?)\1", r"\2", text, flags=re.S)
        text = re.sub(r"(?<![\w])(_{1,2})(?!\s)(.+?)(?<!\s)\1(?![\w])", r"\2", text, flags=re.S)
        text = re.sub(r"\\([\\*_{}\[\]()#+.!|>-])", r"\1", text)
        text = text.replace(r"\|", "|")
        text = re.sub(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$", "", text, flags=re.M)
        for index, value in enumerate(code_spans):
            text = text.replace(f"\x00CODE{index}\x00", value)
        plain_blocks.append(text)
    return "\n\n".join(item for item in plain_blocks if item)
