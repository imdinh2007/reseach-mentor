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

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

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
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    if not lines:
        return ""
    typical = sorted(map(len, lines))[len(lines) // 2]
    output = lines[0]
    previous_line = lines[0]
    for line in lines[1:]:
        if previous_line.endswith("-") and line and line[0].islower():
            output = output[:-1] + line
        elif previous_line.endswith((".", "?", "!", ":")) and len(previous_line) < typical * 0.72:
            output += "\n\n" + line
        else:
            output += " " + line
        previous_line = line
    return output


def _read_pdf(data: bytes, cfg: AppConfig) -> tuple[str, bool]:
    if not data.startswith(b"%PDF-"):
        raise UploadError("upload.error.unreadable")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise UploadError("upload.error.encrypted")
            except UploadError:
                raise
            except Exception:
                raise UploadError("upload.error.encrypted") from None
        limited = len(reader.pages) > cfg.upload.max_pdf_pages
        page_count = min(len(reader.pages), cfg.upload.max_pdf_pages)
        pages = [_pdf_paragraphs(reader.pages[i].extract_text() or "") for i in range(page_count)]
        return "\n\n".join(page for page in pages if page), limited
    except UploadError:
        raise
    except Exception:
        raise UploadError("upload.error.unreadable") from None


def _read_docx(data: bytes, cfg: AppConfig) -> str:
    try:
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise UploadError("upload.error.unreadable")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if sum(entry.file_size for entry in entries) > cfg.upload.max_docx_unzipped_bytes or any(
                entry.compress_size and entry.file_size / entry.compress_size > 100 for entry in entries
            ):
                limit_mb = str((cfg.upload.max_docx_unzipped_bytes + 999_999) // 1_000_000)
                raise UploadError("upload.error.too_large", {"limit_mb": limit_mb})
        document = Document(io.BytesIO(data))
        blocks: list[str] = []
        for child in document.element.body.iterchildren():
            if child.tag.endswith("}p"):
                blocks.append(Paragraph(child, document).text)
            elif child.tag.endswith("}tbl"):
                table = Table(child, document)
                for row in table.rows:
                    blocks.append("\t".join(cell.text for cell in row.cells))
        return "\n\n".join(blocks)
    except UploadError:
        raise
    except Exception:
        raise UploadError("upload.error.unreadable") from None


def extract_text(
    filename: str, data: bytes, cfg: AppConfig, *, max_chars: int | None = None
) -> ExtractedDraft:
    """Extract one supported document without exposing parser errors or document bytes."""
    suffix = PurePath(filename.lower()).suffix
    if suffix not in {".txt", ".pdf", ".docx"}:
        raise UploadError("upload.error.unsupported")
    if not data:
        raise UploadError("upload.error.empty")
    if len(data) > cfg.upload.max_bytes:
        limit_mb = str((cfg.upload.max_bytes + 999_999) // 1_000_000)
        raise UploadError("upload.error.too_large", {"limit_mb": limit_mb})
    page_limited = False
    if suffix == ".txt":
        text = _read_txt(data)
    elif suffix == ".pdf":
        text, page_limited = _read_pdf(data, cfg)
    else:
        text = _read_docx(data, cfg)
    text = _normalise(text)
    if not text:
        raise UploadError("upload.error.no_text")
    truncated = False
    # Most uploads are context drafts; callers handling local-only data can
    # supply their own bounded extraction limit without changing that path.
    limit = cfg.context.max_upload_chars if max_chars is None else max_chars
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("max_chars must be a positive integer")
    if len(text) > limit:
        boundary = text.rfind("\n\n", 0, limit + 1)
        cut = boundary if boundary > 0 else limit
        text = text[:cut].rstrip()
        truncated = True
    return ExtractedDraft(
        filename=_display_name(filename), kind=suffix[1:], text=text,
        char_count=len(text), word_count=len(text.split()), truncated=truncated,
        page_limited=page_limited, sha256=hashlib.sha256(data).hexdigest(),
    )


def split_paragraphs(text: str) -> list[str]:
    """Return non-empty paragraphs split on one or more blank lines."""
    return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]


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


def split_parts(paragraphs: list[str], part_chars: int) -> list[DraftPart]:
    """Greedily group paragraphs into bounded, numbered feedback parts."""
    expanded: list[tuple[int, str]] = []
    for number, paragraph in enumerate(paragraphs, 1):
        expanded.extend((number, piece) for piece in _split_long_paragraph(paragraph, part_chars))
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
