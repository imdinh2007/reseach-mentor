"""Extract bounded draft text locally before any model call."""

from __future__ import annotations

import hashlib
import io
import re
import unicodedata
import zipfile
from dataclasses import asdict, dataclass
from pathlib import PurePath
from typing import Any

from mentor.config import AppConfig


class UploadError(Exception):
    """A safe upload error with a translation key and formatting parameters."""

    def __init__(self, message_key: str, params: dict[str, str] | None = None):
        self.message_key = message_key
        self.params = params or {}
        super().__init__(message_key)


@dataclass(frozen=True)
class ExtractedDraft:
    filename: str
    kind: str
    text: str
    char_count: int
    word_count: int
    truncated: bool
    page_limited: bool
    sha256: str
    format: str = "markdown"

    def to_dict(self) -> dict[str, Any]:
        """Make a plain dictionary for Streamlit session storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ExtractedDraft:
        """Restore an extracted draft from its session dictionary."""
        return cls(**value)


@dataclass(frozen=True)
class DraftPart:
    index: int
    first_paragraph: int
    last_paragraph: int
    text: str


def _display_name(filename: str) -> str:
    name = PurePath(filename.replace("\\", "/")).name
    name = "".join(char for char in name if unicodedata.category(char) not in {"Cc", "Cf"})
    return name[:120] or "draft"


def _normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(char for char in text if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf"})
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return unicodedata.normalize("NFC", text).strip()


def _read_txt(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    if "\x00" in text:
        raise UploadError("upload.error.unreadable")
    return text


def _pdf_paragraphs(page_text: str) -> str:
    """Join extracted PDF lines and keep short, punctuated paragraph endings."""
    page_text = _dehyphenate_line_breaks(page_text)
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    if not lines:
        return ""
    typical = sorted(map(len, lines))[len(lines) // 2]
    output = lines[0]
    previous_line = lines[0]
    for line in lines[1:]:
        if previous_line.endswith("-") and line and line[0].isupper():
            output += line
        elif previous_line.endswith("-") and line and line[0].islower():
            left = previous_line[:-1].split()[-1].casefold()
            prior = previous_line[:-1].casefold()
            keep = left in {"self", "cross", "long", "well", "evidence", "decision"} or bool(
                re.search(r"\b[a-z]+(?:-[a-z]+)+$", prior)
            )
            output = output + line if keep else output[:-1] + line
        elif previous_line.endswith((".", "?", "!", ":")) and len(previous_line) < typical * 0.72:
            output += "\n\n" + line
        else:
            output += " " + line
        previous_line = line
    return output


def _dehyphenate_line_breaks(text: str) -> str:
    """Join line-end word breaks while keeping established compound hyphens."""
    keep = {"self", "cross", "long", "well", "evidence", "decision"}
    pattern = re.compile(r"\b([a-z]+)-[ \t]*\n[ \t]*([a-z])")

    def replace(match):
        prefix = text[max(0, match.start() - 40):match.start()]
        return match.group(0) if match.group(1) in keep or re.search(
            r"[a-z]+(?:-[a-z]+)*-$", prefix
        ) else match.group(1) + match.group(2)

    return pattern.sub(replace, text)


def _check_docx_archive(data: bytes, cfg: AppConfig) -> None:
    """Reject malformed or over-expanded DOCX archives before parsing their XML."""
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise UploadError("upload.error.unreadable")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > cfg.upload.max_docx_unzipped_bytes or any(
            entry.compress_size and entry.file_size / entry.compress_size > 100 for entry in entries
        ):
            limit_mb = str((cfg.upload.max_docx_unzipped_bytes + 999_999) // 1_000_000)
            raise UploadError("upload.error.too_large", {"limit_mb": limit_mb})


def extract_text(filename: str, data: bytes, cfg: AppConfig) -> ExtractedDraft:
    """Convert one supported document without exposing parser errors or document bytes."""
    from mentor.files.markdown import to_markdown

    result = to_markdown(filename, data, cfg, max_chars=cfg.context.max_upload_chars)
    text = result.text
    suffix = PurePath(filename.lower()).suffix
    return ExtractedDraft(
        filename=_display_name(filename), kind=suffix[1:], text=text,
        char_count=len(text), word_count=len(text.split()),
        truncated=bool(result.stats.get("truncated", 0)),
        page_limited=result.page_limited, sha256=hashlib.sha256(data).hexdigest(),
    )


def split_paragraphs(text: str) -> list[str]:
    """Return all Markdown blocks for feedback parts and previews."""
    from mentor.files.markdown import iter_blocks

    return [block.text for block in iter_blocks(text) if block.text]


def _split_long_paragraph(paragraph: str, cap: int) -> list[str]:
    chunks: list[str] = []
    remaining = paragraph.strip()
    while len(remaining) > cap:
        window = remaining[:cap + 1]
        sentence_ends = [match.end() for match in re.finditer(r"[.!?](?:[\"')\]]*)\s+", window)]
        cut = sentence_ends[-1] if sentence_ends else window.rfind(" ")
        if cut <= 0:
            cut = cap
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _split_list(block: str, cap: int) -> list[str]:
    """Keep complete list items together, splitting only an oversized item as prose."""
    items: list[str] = []
    for line in block.splitlines():
        if re.match(r"^\s*(?:[-+*]\s+|\d+[.)]\s+)", line) and items:
            items.append("\n" + line)
        elif items:
            items[-1] += "\n" + line
        else:
            items.append(line)
    chunks: list[str] = []
    current = ""
    for item in items:
        item = item.lstrip("\n")
        marker = re.match(r"^(\s*(?:[-+*]\s+|\d+[.)]\s+))(.*)$", item, re.S)
        if len(item) > cap and marker:
            if current:
                chunks.append(current)
                current = ""
            content_chunks = _split_long_paragraph(marker.group(2), max(1, cap - len(marker.group(1))))
            chunks.extend(marker.group(1) + part for part in content_chunks)
            continue
        candidate = current + ("\n" if current else "") + item
        if current and len(candidate) > cap:
            chunks.append(current)
            current = item
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def _split_table(block: str, cap: int) -> list[str]:
    """Split an oversized pipe table at row boundaries and repeat its header."""
    lines = block.splitlines()
    if len(lines) < 3:
        return _split_long_paragraph(block, cap)
    header = lines[:2]
    chunks = []
    current = header[:]
    for row in lines[2:]:
        candidate = "\n".join(current + [row])
        if len(row) + len("\n".join(header)) + 1 > cap:
            if len(current) > 2:
                chunks.append("\n".join(current))
                current = header[:]
            cells = row.strip().strip("|").split("|")
            cells = [cell.strip() for cell in cells]
            # Divide available space between cells, then repeat the table header for each continuation row.
            cell_cap = max(1, (cap - len("\n".join(header)) - len(cells) - 4) // max(1, len(cells)))
            while True:
                split_cells = [_split_long_paragraph(cell, cell_cap) for cell in cells]
                count = max(map(len, split_cells), default=1)
                rows = ["| " + " | ".join(
                    parts[part_index] if part_index < len(parts) else "" for parts in split_cells
                ) + " |" for part_index in range(count)]
                if all(len("\n".join(header + [continuation])) <= cap for continuation in rows):
                    break
                if cell_cap <= 1:
                    break
                cell_cap -= 1
            for continuation in rows:
                chunks.append("\n".join(header + [continuation]))
            continue
        if len(candidate) > cap and len(current) > 2:
            chunks.append("\n".join(current))
            current = header + [row]
        else:
            current.append(row)
        if len("\n".join(current)) > cap:
            chunks.append("\n".join(current))
            current = header[:]
    if len(current) > 2:
        chunks.append("\n".join(current))
    return chunks


def _split_fence(block: str, cap: int) -> list[str]:
    """Keep oversized code fences balanced while splitting their content under the cap."""
    lines = block.splitlines()
    if len(lines) < 2:
        return _split_long_paragraph(block, cap)
    opening, closing = lines[0], lines[-1]
    overhead = len(opening) + len(closing) + 2
    if overhead >= cap:
        opening, closing = "```", "```"
        overhead = 8
    if overhead >= cap:
        return _split_long_paragraph("\n".join(lines[1:-1]), cap)
    content_cap = cap - overhead
    content_lines = []
    for line in lines[1:-1]:
        content_lines.extend(_split_long_paragraph(line, content_cap) if len(line) > content_cap else [line])
    chunks = []
    current = ""
    for line in content_lines:
        candidate = current + ("\n" if current else "") + line
        if current and len(candidate) > content_cap:
            chunks.append(f"{opening}\n{current}\n{closing}")
            current = line
        else:
            current = candidate
    if current or not chunks:
        chunks.append(f"{opening}\n{current}\n{closing}")
    return chunks


def split_parts(paragraphs: list[str], part_chars: int) -> list[DraftPart]:
    """Greedily group paragraphs into bounded, numbered feedback parts."""
    from mentor.files.markdown import iter_blocks

    expanded: list[tuple[int, str]] = []
    for number, paragraph in enumerate(paragraphs, 1):
        scanned = iter_blocks(paragraph)
        kind = scanned[0].kind if scanned else "paragraph"
        if kind == "list":
            pieces = _split_list(paragraph, part_chars)
        elif kind == "table":
            pieces = _split_table(paragraph, part_chars)
        elif kind == "fence" and len(paragraph) > part_chars:
            pieces = _split_fence(paragraph, part_chars)
        elif len(paragraph) > part_chars:
            pieces = _split_long_paragraph(paragraph, part_chars)
        else:
            pieces = [paragraph]
        expanded.extend((number, piece) for piece in pieces)
    groups: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    size = 0
    for entry in expanded:
        extra = len(entry[1]) + (2 if current else 0)
        if current and size + extra > part_chars:
            groups.append(current)
            current, size = [], 0
            extra = len(entry[1])
        current.append(entry)
        size += extra
    if current:
        groups.append(current)
    return [DraftPart(i, group[0][0], group[-1][0], "\n\n".join(text for _, text in group))
            for i, group in enumerate(groups, 1)]
