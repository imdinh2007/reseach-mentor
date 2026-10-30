from __future__ import annotations

import io
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from mentor.config import load_config
from mentor.files.extract import UploadError, extract_text
from mentor.files.markdown import markdown_to_plain, to_markdown


def config(max_chars=40000):
    base = load_config()
    return replace(base, context=replace(base.context, max_upload_chars=max_chars))


def docx_bytes():
    doc = Document()
    doc.add_paragraph("My Paper", style="Title")
    doc.add_heading("Background", level=1)
    para = doc.add_paragraph()
    para.add_run("bold").bold = True
    para.add_run("bold").bold = True
    para.add_run(" ")
    para.add_run("italic").italic = True
    doc.add_paragraph("Item", style="List Bullet")
    doc.add_paragraph("Nested", style="List Bullet 2")
    doc.add_paragraph("Numbered", style="List Number")
    table = doc.add_table(rows=3, cols=3)
    table.cell(0, 0).text = "Name"
    table.cell(0, 2).text = "Value"
    table.cell(1, 0).text = "A|B"
    table.cell(1, 2).text = "one\ntwo"
    # Last row is fully empty and the middle column remains empty.
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def tiny_pdf(pages=1, font_data=True):
    writer = PdfWriter()
    for index in range(pages):
        page = writer.add_blank_page(width=240, height=240)
        fonts = DictionaryObject()
        for ref, basefont in (("/F1", "/Helvetica"), ("/F2", "/Helvetica-Bold")):
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject(basefont),
            })
            fonts[NameObject(ref)] = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        if font_data:
            content = (
                "BT /F1 18 Tf 20 210 Td (A Clear Title) Tj "
                "0 -28 Td /F2 10 Tf (1 Introduction) Tj /F1 10 Tf "
                f"0 -18 Td (The body sentence remains on section {chr(65 + index)}.) Tj "
                "0 -18 Td (Journal header repeated) Tj "
                f"0 -18 Td (Page {index + 1} of {pages}) Tj ET"
            )
        else:
            content = "BT /F1 10 Tf 20 210 Td (Plain fallback sentence.) Tj ET"
        stream.set_data(content.encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_docx_structure_compact_tables_and_plain_copy():
    result = to_markdown("paper.docx", docx_bytes(), config())
    assert result.text.startswith("# My Paper\n\n## Background")
    assert "**boldbold** *italic*" in result.text
    assert "- Item\n  - Nested\n\n1. Numbered" in result.text
    assert "| Name | Value |\n| --- | --- |\n| A\\|B | one<br>two |" in result.text
    assert "|  |" not in result.text
    assert markdown_to_plain("## Heading\n\n- **A\\|B**") == "Heading\n\nA|B"


def test_html_semantic_content_nested_lists_and_tables():
    source = """<header>Chrome header</header><main><h1>Title <span>with span</span></h1>
    <p>Keep <strong>this</strong> text.</p><ul><li>One<ul><li>Nested</li></ul></li></ul>
    <table><tr><th>A</th><th>B</th></tr><tr><td>x</td><td>y</td></tr></table>
    <script>bad()</script></main><footer>Chrome footer</footer>"""
    result = to_markdown("page.html", source.encode(), config())
    assert "# Title with span" in result.text
    assert "Keep **this** text." in result.text
    assert "- One\n  - Nested" in result.text
    assert "| A | B |\n| --- | --- |\n| x | y |" in result.text
    assert "Chrome" not in result.text and "bad()" not in result.text


def test_docx_hyperlink_keeps_visible_text_only():
    doc = Document()
    paragraph = doc.add_paragraph("Read ")
    rel = paragraph.part.relate_to("https://example.test/page", RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rel)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "the article"
    run.append(text)
    link.append(run)
    paragraph._p.append(link)
    buffer = io.BytesIO()
    doc.save(buffer)
    result = to_markdown("links.docx", buffer.getvalue(), config())
    assert result.text == "Read the article"
    assert "example.test" not in result.text


def test_pdf_font_headings_repeated_chrome_and_fallback():
    result = to_markdown("paper.pdf", tiny_pdf(3), config())
    assert "# A Clear Title" in result.text
    assert "## 1 Introduction" in result.text
    assert "Journal header repeated" not in result.text
    assert "Page 1 of 3" not in result.text
    assert "The body sentence remains" in result.text
    assert result.stats["markdown_chars"] < result.stats["source_chars"]
    assert all(f"section {letter}" in result.text for letter in "ABC")
    fallback = to_markdown("plain.pdf", tiny_pdf(font_data=False), config())
    assert "Plain fallback sentence." in fallback.text


def test_pdf_plain_text_is_preserved_and_visitor_only_supplies_font_map(monkeypatch):
    from mentor.files import markdown

    class FakePage:
        def extract_text(self, visitor_text=None):
            plain = "1.INTRODUCTION\nsatisfaction [13] and quality"
            if visitor_text:
                font = {"/BaseFont": "/Helvetica-Bold"}
                visitor_text("1.INTRODUCTION", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
                visitor_text("s", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
                visitor_text("atisfaction", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
                visitor_text("[13]", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
                visitor_text("and", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
                visitor_text("quality", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0), font, 10)
            return plain

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: FakeReader())
    result = to_markdown("spacing.pdf", b"%PDF-fake", config())
    assert "## 1. INTRODUCTION" in result.text
    assert "satisfaction [13] and quality" in result.text
    assert "s atisfaction" not in result.text


def test_pdf_page_join_number_spacing_and_article_date_removal():
    from mentor.files.markdown import _drop_article_dates, _join_pdf_pages

    assert _join_pdf_pages(["During the COVID -19 pandemic,", "for instance, countries acted."]) == (
        "During the COVID -19 pandemic, for instance, countries acted."
    )
    assert _join_pdf_pages(["A complete sentence.", "Next paragraph starts."]) == (
        "A complete sentence.\n\nNext paragraph starts."
    )
    assert _join_pdf_pages(["## 2.3.Method", "## 3.METHOD"]) == "## 2.3.Method\n\n## 3.METHOD"
    assert _drop_article_dates("Revised Jul 14, 2025 Accepted Sep 30, 2025 Online learning has") == (
        "Revised Jul 14, 2025 Accepted Sep 30, 2025 Online learning has"
    )


def test_pdf_numbered_depth_front_matter_and_credit_lines(monkeypatch):
    from mentor.files import markdown

    class FakePage:
        def extract_text(self, visitor_text=None):
            lines = [
                ("Paper title", 18, "/Helvetica-Bold"),
                ("Ngo Hai Quynh, Nguyen Thanh Hoai", 10, "/Helvetica"),
                ("Faculty of Digital Economy, Danang City, Vietnam", 9, "/Helvetica"),
                ("Article Info", 10, "/Helvetica-Bold"),
                ("ABSTRACT", 10, "/Helvetica-Bold"),
                ("Online learning has become useful for students.", 9, "/Helvetica"),
                ("1.INTRODUCTION", 10, "/Helvetica-Bold"),
                ("2.1. Background", 10, "/Helvetica-Bold"),
                ("2.1.3. Details", 10, "/Helvetica-Bold"),
                ("3. END", 10, "/Helvetica-Bold"),
                ("C : Conceptualization", 10, "/Helvetica-Bold"),
            ]
            if visitor_text:
                for line, size, font_name in lines:
                    visitor_text(line, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0),
                                 {"/BaseFont": font_name}, size)
            return "\n".join(line for line, _size, _font in lines)

    class FakeReader:
        is_encrypted = False
        pages = [FakePage()]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: FakeReader())
    result = to_markdown("outline.pdf", b"%PDF-fake", config())
    assert "# Paper title" in result.text
    assert "## ABSTRACT" in result.text
    assert "## 1. INTRODUCTION" in result.text
    assert "### 2.1. Background" in result.text
    assert "#### 2.1.3. Details" in result.text
    assert "### 3. END" in result.text
    assert "Online learning has become useful" in result.text
    assert "Ngo Hai Quynh" not in result.text
    assert "Faculty of Digital Economy" not in result.text
    assert "## C : Conceptualization" not in result.text
    assert "C : Conceptualization" in result.text


def test_drop_references_default_and_opt_in():
    source = (
        "# Title\n\n## Body\n\nKeep this paragraph.\n\n## References\n\n[1] A reference."
        "\n\n## Biographies of authors\n\nAuthor biography."
    )
    default = to_markdown("article.md", source.encode(), config())
    dropped = to_markdown("article.md", source.encode(), config(), drop_references=True)
    assert "[1] A reference." in default.text and "Author biography." in default.text
    assert "[1] A reference." not in dropped.text and "Author biography." not in dropped.text
    assert "Keep this paragraph." in dropped.text
    assert default.stats["references_percent"] > 0
    assert dropped.stats["references_dropped"] == 1


def test_cli_drop_references_flag_and_summary(tmp_path):
    source = tmp_path / "article.md"
    source.write_text(
        "# Title\n\n## Body\n\nKeep this text.\n\n## References\n\n[1] A reference.",
        encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[1] / "scripts" / "to_markdown.py"
    full = subprocess.run(
        [sys.executable, str(script), str(source), "--stdout"], capture_output=True, text=True
    )
    dropped = subprocess.run(
        [sys.executable, str(script), str(source), "--stdout", "--drop-references"],
        capture_output=True,
        text=True,
    )
    assert "[1] A reference." in full.stdout
    assert "references ≈" in full.stderr and "use --drop-references" in full.stderr
    assert "[1] A reference." not in dropped.stdout
    assert "references dropped" in dropped.stderr


def test_compact_docx_table_saves_against_padded_pipe_output():
    doc = Document()
    table = doc.add_table(rows=3, cols=3)
    values = [["Name", "Description", "Value"], ["A", "A short entry", "1"],
              ["B", "Another short entry", "2"]]
    for row_index, row in enumerate(values):
        for column_index, value in enumerate(row):
            table.cell(row_index, column_index).text = value
    buffer = io.BytesIO()
    doc.save(buffer)
    result = to_markdown("table.docx", buffer.getvalue(), config())
    widths = [max(len(row[column]) for row in values) for column in range(3)]
    padded = ["| " + " | ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)) + " |"
              for row in values]
    padded.insert(1, "| " + " | ".join("-" * width for width in widths) + " |")
    legacy_chars = len("\n".join(padded))
    assert result.stats["markdown_chars"] < legacy_chars
    assert all(value in result.text for row in values for value in row)


def test_text_normalisation_and_block_truncation():
    text = "A ﬁle\u00ad\u200b\x01\nengage-\nment and self-\ndetermination."
    converted = to_markdown("draft.txt", text.encode(), config())
    assert converted.text == "A file\nengagement and self-\ndetermination."
    md = to_markdown("draft.md", b"# Title\n\nParagraph stays.", config())
    assert md.text == "# Title\n\nParagraph stays."
    table = "# Title\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\nAfter table."
    result = to_markdown("in.md", table.encode(), config(32))
    assert result.text == "# Title"
    assert result.stats["truncated"] == 1


def test_extract_text_returns_markdown_and_legacy_session_format():
    draft = extract_text("x.md", b"# Heading\n\nBody text", config())
    assert draft.text.startswith("# Heading") and draft.format == "markdown"
    assert type(draft).from_dict({"filename": "x", "kind": "txt", "text": "x", "char_count": 1,
                                  "word_count": 1, "truncated": False, "page_limited": False,
                                  "sha256": "x"}).format == "markdown"


def test_reference_html_outline_uses_converted_markdown_headings(monkeypatch):
    from mentor.scholar import fulltext
    from mentor.scholar.base import Paper
    from mentor.scholar.structure import structure_for

    source = (
        "<article><h1>Paper title</h1><h2>Introduction</h2>"
        "<p>Our findings fill an important research gap.</p>"
    )
    source += "<h2>Methods</h2><p>We surveyed students.</p></article>"
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *_: fulltext.FullText("html", source))
    paper = Paper("key", "Paper title", 2026, abstract="A short abstract.")
    structure = structure_for(paper, config(), object())
    assert any(section["title"] == "Introduction" for section in structure.sections)
    assert structure.methods == "one section, ≈0 words"


def test_bad_and_encrypted_pdf_are_safe_errors():
    with pytest.raises(UploadError, match="upload.error.unreadable"):
        to_markdown("bad.pdf", b"%PDF-garbage", config())
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt("password")
    stream = io.BytesIO()
    writer.write(stream)
    with pytest.raises(UploadError) as caught:
        to_markdown("locked.pdf", stream.getvalue(), config())
    assert caught.value.message_key == "upload.error.encrypted"


def test_cli_write_refusal_stdout_and_bad_file(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("A sentence.", encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts" / "to_markdown.py"
    run = subprocess.run([sys.executable, str(script), str(source)], capture_output=True, text=True)
    assert run.returncode == 0 and (tmp_path / "source.md").read_text().strip() == "A sentence."
    assert "chars" in run.stdout and "tokens" in run.stdout
    refused = subprocess.run([sys.executable, str(script), str(source)], capture_output=True, text=True)
    assert refused.returncode == 1 and "--force" in refused.stderr
    stdout = subprocess.run(
        [sys.executable, str(script), str(source), "--stdout"], capture_output=True, text=True
    )
    assert stdout.returncode == 0 and "A sentence." in stdout.stdout
    bad = subprocess.run(
        [sys.executable, str(script), str(tmp_path / "bad.pdf")], capture_output=True, text=True
    )
    assert bad.returncode == 1 and "no such file" in bad.stderr.lower()


def test_cli_defaults_to_full_markdown_and_reports_explicit_truncation(tmp_path):
    source = tmp_path / "long.txt"
    source.write_text("A sentence. " * 20, encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts" / "to_markdown.py"
    full = subprocess.run(
        [sys.executable, str(script), str(source), "--stdout"], capture_output=True, text=True
    )
    assert full.returncode == 0 and "truncated at" not in full.stderr
    assert full.stdout.count("A sentence.") == 20
    capped = subprocess.run(
        [sys.executable, str(script), str(source), "--stdout", "--max-chars", "30"],
        capture_output=True,
        text=True,
    )
    assert capped.returncode == 0 and "truncated at 30 chars" in capped.stderr


def test_metadata_affiliation_and_repeated_lines_are_conservative(monkeypatch):
    from mentor.files import markdown

    class FakePage:
        def __init__(self, page):
            self.page = page

        def extract_text(self, visitor_text=None):
            text = ", DOI: 10.1234/example  1172\nPaper title\n"
            if self.page == 0:
                text += "University of Example\nParticipants received weekly feedback.\n"
                text += " ISSN: 2089-9823 [31] Citation text.\n"
            text += "1 Introduction\n"
            text += "Body text remains on first page.\n" if self.page == 0 else f"Other page {self.page}.\n"
            text += ("Repeated body phrase.\n" * 3 if self.page == 0 else f"Page body {self.page}.\n")
            text += "Received Jan 4, 2020\n"
            if visitor_text:
                for line, size, font in [
                    ("Paper title", 18, "/Helvetica-Bold"),
                    ("Introduction", 12, "/Helvetica-Bold"),
                ]:
                    visitor_text(line, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0),
                                 {"/BaseFont": font}, size)
            return text

    class FakeReader:
        is_encrypted = False
        pages = [FakePage(0), FakePage(1), FakePage(2)]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: FakeReader())
    result = to_markdown("safe.pdf", b"%PDF-fake", config())
    assert "Participants received weekly feedback." in result.text
    assert "Body text remains on first page." in result.text
    assert "Repeated body phrase." in result.text
    assert "Received Jan 4, 2020" not in result.text
    assert "ISSN: 2089-9823 [31] Citation text." in result.text
    assert "10.1234/example" not in result.text and "1172" not in result.text


def test_html_rowgroups_text_breaks_and_list_indices():
    source = ("<main><div>Plain one<br>plain two</div><table><thead><tr><th>A<br>B</th>"
              "<th>N</th></tr></thead><tbody><tr><td>x</td><td>1</td></tr></tbody>"
              "</table><ol> whitespace <li>First</li> text <li>Second</li></ol></main>")
    result = to_markdown("groups.html", source.encode(), config())
    assert "Plain one<br>plain two" in result.text
    assert "| A<br>B | N |\n| --- | --- |\n| x | 1 |" in result.text
    assert "1. First\n2. Second" in result.text


def test_math_text_in_docx_order_and_plain_markdown_conversion():
    doc = Document()
    paragraph = doc.add_paragraph("The result is ")
    math = OxmlElement("m:oMath")
    node = OxmlElement("m:r")
    value = OxmlElement("m:t")
    value.text = "x=2"
    node.append(value)
    math.append(node)
    paragraph._p.append(math)
    paragraph.add_run(".")
    buffer = io.BytesIO()
    doc.save(buffer)
    assert "The result is x=2." in to_markdown("math.docx", buffer.getvalue(), config()).text
    assert markdown_to_plain("__Important__ _results_ [link](https://e.test) `code`") == (
        "Important results link code"
    )


def test_hyphenation_compounds_backmatter_prefix_and_atomic_markdown_blocks():
    from mentor.files.extract import _pdf_paragraphs
    from mentor.files.markdown import _drop_backmatter, _truncate

    assert _pdf_paragraphs("state-of-the-\nart and self-\ndetermination") == (
        "state-of-the-art and self-determination"
    )
    assert "engagement" in to_markdown("x.txt", b"engage-\nment", config()).text
    trimmed, _ = _truncate("```py\nfirst\n\nsecond\n```\n\nAfter", 10)
    assert "```" not in trimmed and "first" not in trimmed
    trimmed, _ = _truncate("1. a very long first list item\n2. next", 10)
    assert trimmed == ""
    dropped, _ = _drop_backmatter("## 6. References\n\nCited work\n\n## 7. Appendix\n\nKeep")
    assert "Cited work" not in dropped and "## 7. Appendix" in dropped and "Keep" in dropped


def test_picker_skips_heading_table_and_fenced_code():
    from mentor.files.extract import split_paragraphs
    from mentor.files.markdown import iter_blocks

    blocks = split_paragraphs(
        "# Heading\n\nProse one.\n\n| A |\n| --- |\n| x |\n\n```py\nx=1\n\nprint(x)\n```\n\nProse two."
    )
    assert [block for block in blocks if iter_blocks(block)[0].kind in {"paragraph", "quote"}] == [
        "Prose one.", "Prose two."
    ]


def test_shared_scanner_tracks_fence_character_and_opening_length():
    from mentor.files.markdown import _drop_backmatter, _truncate, iter_blocks

    source = "~~~~python\n```\n# References\n~~~~~\n\n# References\n\nCited work\n\n# Appendix\nKeep"
    blocks = iter_blocks(source)
    assert [block.kind for block in blocks] == ["fence", "heading", "paragraph", "heading", "paragraph"]
    dropped, _ = _drop_backmatter(source)
    assert "# References" in dropped and "Cited work" not in dropped and "# Appendix" in dropped
    truncated, changed = _truncate("~~~\nline\n\ninside\n~~~\n\nAfter", 12)
    assert changed and "inside" not in truncated


def test_fence_close_requires_only_the_opening_delimiter_character():
    from mentor.files.markdown import _drop_backmatter, iter_blocks

    source = "````python\n`~~~\n# References\nstill code\n````\n\nProse stays."
    blocks = iter_blocks(source)
    assert [block.kind for block in blocks] == ["fence", "paragraph"]
    dropped, _ = _drop_backmatter(source)
    assert "# References" in dropped and "still code" in dropped and "Prose stays." in dropped


def test_pdf_metadata_removal_is_whole_line_and_keeps_following_prose(monkeypatch):
    from mentor.files import markdown

    class Page:
        def extract_text(self, visitor_text=None):
            lines = [
                "Paper title", "Corresponding author: Alice Smith", "", "An unlabelled abstract remains.",
                "Keywords: school, learning", "Additional prose after the keyword line.",
                "The policy was revised Jan 4, 2020 after consultation.",
            ]
            if visitor_text:
                for line, size, font in [
                    ("Paper title", 18, "/Helvetica-Bold"),
                    ("An unlabelled abstract remains.", 10, "/Helvetica"),
                ]:
                    visitor_text(line, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 0),
                                 {"/BaseFont": font}, size)
            return "\n".join(lines)

    class Reader:
        is_encrypted = False
        pages = [Page()]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: Reader())
    result = to_markdown("metadata.pdf", b"%PDF-fake", config())
    assert "Corresponding author" not in result.text
    assert "An unlabelled abstract remains." in result.text
    assert "Additional prose after the keyword line." in result.text
    assert "The policy was revised Jan 4, 2020 after consultation." in result.text


def test_pdf_repeated_running_headers_are_removed_before_page_join(monkeypatch):
    from mentor.files import markdown

    class Page:
        mediabox = type("Box", (), {"height": 842})()

        def __init__(self, number):
            self.number = number

        def extract_text(self, visitor_text=None):
            odd = self.number % 2 == 1
            if odd:
                header = (
                    "J Edu & Learn ISSN: 2089-9823 \n\n"
                    "Technology’s influence in online learning (Ngo Hai Quynh)"
                )
            else:
                header = " ISSN: 2089-9823\nJ Edu & Learn, Vol. 20, No. 2, May 2026: 1172-1184"
            body = (
                "symbolic meanings and the sentence continues across" if self.number == 1 else
                "the page break and remains readable." if self.number == 2 else
                f"Ordinary body paragraph on page {self.number}."
            )
            footer = f"{1173 + self.number}" if not odd else ""
            text = f"{header}\n{footer}\n{body}"
            if self.number == 1:
                text = text.replace(body, "J Edu & Learn\n" + body)
            if visitor_text:
                font = {"/BaseFont": "/Helvetica"}
                visitor_text("J Edu & Learn", (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 800), font, 10)
                visitor_text("ISSN: 2089-9823 ", (1, 0, 0, 1, 0, 0),
                             (1, 0, 0, 1, 0, 800), font, 10)
                visitor_text("J Edu & Learn, Vol. 20, No. 2, May 2026: 1172-1184",
                             (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 800), font, 10)
                visitor_text(str(1173 + self.number), (1, 0, 0, 1, 0, 0),
                             (1, 0, 0, 1, 0, 20), font, 10)
                visitor_text("(Ngo Hai Quynh)", (1, 0, 0, 1, 0, 0),
                             (1, 0, 0, 1, 0, 800), font, 10)
                visitor_text(body, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 500), font, 10)
            return text

    class Reader:
        is_encrypted = False
        pages = [Page(index) for index in range(1, 7)]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: Reader())
    result = to_markdown("headers.pdf", b"%PDF-fake", config())
    assert "ISSN: 2089-9823" not in result.text
    assert "1172-1184" not in result.text
    assert "(Ngo Hai Quynh)" not in result.text
    assert not any(str(number) in result.text for number in range(1174, 1180))
    assert "" not in result.text
    assert (
        "symbolic meanings and the sentence continues across the page break and remains readable."
        in result.text
    )
    assert result.text.count("J Edu & Learn") == 1  # The identical body line is in the page middle.


def test_styled_pdf_removes_band_duplicate_by_trailing_position(monkeypatch):
    from mentor.files import markdown

    class Page:
        mediabox = type("Box", (), {"height": 100})()

        def extract_text(self, visitor_text=None):
            if visitor_text:
                for line, y in [("Opening sentence.", 50), ("Edge label", 50),
                                ("Middle text.", 50), ("Edge label", 98)]:
                    visitor_text(line, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, y),
                                 {"/BaseFont": "/Helvetica"}, 10)
            return "Opening sentence.\nEdge label\nMiddle text.\nEdge label"

    class Reader:
        is_encrypted = False
        pages = [Page()]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: Reader())
    result = to_markdown("duplicate.pdf", b"%PDF-fake", config())
    assert result.text.count("Edge label") == 1
    assert "Opening sentence." in result.text and "Middle text." in result.text


def test_student_upload_removes_only_recognized_metadata_lines():
    result = to_markdown(
        "student.md",
        b"# Student title\n\nAlice Smith, Bob Jones\n\nCorresponding author: Alice Smith\n\n"
        b"An unlabelled abstract stays here.\n\nKeywords: learning\nProse after keywords stays.",
        config(),
    )
    assert "Alice Smith, Bob Jones" in result.text
    assert "Corresponding author" in result.text
    assert "An unlabelled abstract stays here." in result.text
    assert "Prose after keywords stays." in result.text


def test_markdown_upload_feedback_parts_keep_tables_and_code_intact():
    from mentor.files.extract import split_paragraphs, split_parts

    text = "| A | B |\n| --- | --- |\n| x | y |\n\n~~~py\n# References\n\nprint(1)\n~~~"
    paragraphs = split_paragraphs(text)
    parts = split_parts(paragraphs, 100)
    rebuilt = "\n\n".join(part.text for part in parts)
    assert "| A | B |\n| --- | --- |\n| x | y |" in rebuilt
    assert "~~~py\n# References\n\nprint(1)\n~~~" in rebuilt


def test_structure_quality_gate_uses_abstract_fallback_and_keeps_valid_outline(monkeypatch):
    from mentor.scholar import fulltext
    from mentor.scholar.base import Paper
    from mentor.scholar.structure import structure_for

    paper = Paper("key", "Paper title", 2026, abstract="Background: This study examines a topic.")
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *_: fulltext.FullText(
        "html", "<article><h2>Introduction</h2><p>Intro prose.</p></article>"
    ))
    fallback = structure_for(paper, config(), object())
    assert fallback.level == "abstract" and fallback.note == "full text could not be outlined"
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *_: fulltext.FullText(
        "html", "<article><h2>Introduction</h2><p>Intro prose.</p>"
        "<h2>Methods</h2><p>We surveyed participants.</p></article>"
    ))
    full = structure_for(paper, config(), object())
    assert full.level == "full" and not full.note


def test_sparse_pdf_outline_fallback_respects_fulltext_page_cap(monkeypatch):
    from mentor.files import markdown
    from mentor.scholar import fulltext, structure
    from mentor.scholar.base import Paper

    calls = []

    class Page:
        def __init__(self, number):
            self.number = number

        def extract_text(self, visitor_text=None):
            calls.append(self.number)
            return f"Ordinary prose on page {self.number} with enough words to remain prose."

    class Reader:
        is_encrypted = False
        pages = [Page(1), Page(2), Page(3)]

    monkeypatch.setattr(markdown, "PdfReader", lambda *_: Reader())
    monkeypatch.setattr(structure, "PdfReader", lambda *_: Reader())
    base = config()
    cfg = replace(base, scholar=replace(base.scholar, fulltext_max_pages=1))
    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *_: fulltext.FullText("pdf", b"%PDF-fake"))
    structure.structure_for(Paper("key", "Paper title", 2026, abstract="An abstract."), cfg, object())
    assert calls == [1, 1]


def test_docx_adjacent_bold_runs_keep_boundary_space():
    doc = Document()
    paragraph = doc.add_paragraph()
    paragraph.add_run("key").bold = True
    paragraph.add_run(" result").bold = True
    buffer = io.BytesIO()
    doc.save(buffer)
    assert "**key result**" in to_markdown("bold.docx", buffer.getvalue(), config()).text


def test_html_inline_formatting_preserves_sibling_whitespace():
    result = to_markdown(
        "inline.html", b"<main><p>Keep <b>this </b>word.</p>"
        b"<section>We <strong>observed</strong> effects.</section></main>", config()
    )
    assert "Keep **this** word." in result.text
    assert "We **observed** effects." in result.text
    separated = to_markdown(
        "siblings.html", b"<main><strong>one</strong> <em>two</em></main>", config()
    )
    assert separated.text == "**one** *two*"


def test_math_text_inside_docx_table_cells_is_preserved():
    doc = Document()
    paragraph = doc.add_table(rows=1, cols=1).cell(0, 0).paragraphs[0]
    paragraph.add_run("The result is ")
    math = OxmlElement("m:oMath")
    node = OxmlElement("m:r")
    value = OxmlElement("m:t")
    value.text = "x=2"
    node.append(value)
    math.append(node)
    paragraph._p.append(math)
    paragraph.add_run(".")
    buffer = io.BytesIO()
    doc.save(buffer)
    assert "| The result is x=2. |" in to_markdown("cell-math.docx", buffer.getvalue(), config()).text


def test_page_boundary_hyphenation_uses_shared_compound_rule():
    from mentor.files.markdown import _join_pdf_pages

    assert _join_pdf_pages(["We engage-", "ment in the process."]) == "We engagement in the process."
    assert _join_pdf_pages(["Supports self-", "determination in class."]) == (
        "Supports self-determination in class."
    )


def test_pdf_metadata_filter_is_front_matter_only_and_skips_structural_blocks():
    from mentor.files.markdown import _strip_pdf_metadata

    text = (
        "# Paper title\n\nUniversity of Example\n\n## Introduction\n\n"
        "We recruited university students\nfor interviews.\n\n"
        "| School | Sample |\n| --- | --- |\n| University | 20 |"
    )
    filtered = _strip_pdf_metadata(text)
    assert "University of Example" not in filtered
    assert "We recruited university students\nfor interviews." in filtered
    assert "| School | Sample |" in filtered and "| University | 20 |" in filtered


def test_styled_pdf_keeps_metadata_looking_body_line_after_introduction(monkeypatch):
    from mentor.files import markdown

    class Page:
        def extract_text(self, visitor_text=None):
            if visitor_text:
                for line, size, font in [
                    ("Paper title", 18, "/Helvetica-Bold"),
                    ("1 Introduction", 12, "/Helvetica-Bold"),
                ]:
                    visitor_text(line, (1, 0, 0, 1, 0, 0), (1, 0, 0, 1, 0, 500),
                                 {"/BaseFont": font}, size)
            return "Paper title\nIntroduction\nUniversity of Example\nBody remains."

    class Reader:
        is_encrypted = False
        pages = [Page()]

    monkeypatch.setattr(markdown, "PdfReader", lambda _stream: Reader())
    result = to_markdown("body.pdf", b"%PDF-fake", config())
    assert "## Introduction" in result.text
    assert "University of Example" in result.text


def test_html_bare_inline_siblings_remain_one_copyable_sentence_and_br_becomes_break():
    result = to_markdown("inline.html", b"<main>We <strong>observed</strong> effects.</main>", config())
    assert result.text == "We **observed** effects."
    assert markdown_to_plain(result.text) == "We observed effects."
    broken = to_markdown("br.html", b"<p>First<br>second.</p>", config())
    assert markdown_to_plain(broken.text) == "First\nsecond."


def test_indented_list_continuations_stay_in_their_parent_item():
    from mentor.files.extract import split_paragraphs
    from mentor.files.markdown import iter_blocks

    blocks = split_paragraphs("- Complete item\n  with its continuation\n- Next item")
    assert len(blocks) == 1
    assert iter_blocks(blocks[0])[0].kind == "list"
    assert blocks[0] == "- Complete item\n  with its continuation\n- Next item"


def test_blank_line_indented_list_continuation_stays_in_picker_block():
    from mentor.files.extract import split_paragraphs
    from mentor.files.markdown import iter_blocks

    converted = to_markdown(
        "continuation.md", b"- First paragraph.\n\n  Continuation.", config()
    ).text
    blocks = split_paragraphs(converted)
    assert len(blocks) == 1
    assert blocks[0] == "- First paragraph.\n\n  Continuation."
    assert iter_blocks(blocks[0])[0].kind == "list"


def test_nested_docx_tables_in_cells_keep_nested_text_in_order():
    doc = Document()
    cell = doc.add_table(rows=1, cols=1).cell(0, 0)
    cell.paragraphs[0].text = "Outer cell"
    nested = cell.add_table(rows=1, cols=2)
    nested.cell(0, 0).text = "Nested A"
    nested.cell(0, 1).text = "Nested B"
    buffer = io.BytesIO()
    doc.save(buffer)
    converted = to_markdown("nested.docx", buffer.getvalue(), config()).text
    assert "Outer cell<br>Nested A<br>Nested B" in converted


def test_plain_copy_preserves_intraword_underscores():
    assert markdown_to_plain("p_value and q_value") == "p_value and q_value"
    assert markdown_to_plain("_emphasis_ and __strong__") == "emphasis and strong"


def test_structure_markdown_abstract_title_and_empty_sections():
    from mentor.scholar.structure import parse_markdown

    outline = parse_markdown(
        "# The Full Paper Title\n\n# The Full Paper Title\n\n## Abstract\n\nAbstract words."
        "\n\n## Introduction\n\nIntro prose.\n\n## Methods\n\n## Results\n\nResults prose.",
        "The Full Paper Title",
    )
    assert [section.title for section in outline.sections] == ["Introduction", "Results"]
    assert all(section.title != "Abstract" for section in outline.sections)


def test_explicit_docx_numbering_reads_abstract_level_format():
    doc = Document()
    paragraph = doc.add_paragraph("Explicitly numbered")
    numbering = doc.part.numbering_part.element
    decimal_abstract = next(
        abstract for abstract in numbering.findall(qn("w:abstractNum"))
        if any(
            level.find(qn("w:numFmt")) is not None
            and level.find(qn("w:numFmt")).get(qn("w:val")) == "decimal"
            for level in abstract.findall(qn("w:lvl"))
        )
    )
    abstract_id = decimal_abstract.get(qn("w:abstractNumId"))
    num_id = str(max(int(node.get(qn("w:numId"))) for node in numbering.findall(qn("w:num"))) + 1)
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), num_id)
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), abstract_id)
    num.append(abstract_ref)
    numbering.append(num)
    numpr = OxmlElement("w:numPr")
    id_node = OxmlElement("w:numId")
    id_node.set(qn("w:val"), num_id)
    numpr.append(id_node)
    paragraph._p.get_or_add_pPr().append(numpr)
    buffer = io.BytesIO()
    doc.save(buffer)
    assert "1. Explicitly numbered" in to_markdown("number.docx", buffer.getvalue(), config()).text


def test_structure_pdf_uses_line_heuristic_when_markdown_outline_is_sparse(monkeypatch):
    from types import SimpleNamespace

    from mentor.scholar import fulltext, structure
    from mentor.scholar.base import Paper

    class Page:
        def extract_text(self):
            return (
                "1 Introduction\nIntro prose.\n2 Results\nResults prose.\n"
                "3 Discussion\nDiscussion prose."
            )

    class Reader:
        pages = [Page()]

    monkeypatch.setattr(fulltext, "fetch_fulltext", lambda *_: fulltext.FullText("pdf", b"%PDF-fake"))
    monkeypatch.setattr(
        "mentor.files.markdown.to_markdown",
        lambda *args, **kwargs: SimpleNamespace(
            text="# Title\n\n## Introduction\n\nOnly one section text."
        ),
    )
    monkeypatch.setattr(structure, "PdfReader", lambda _stream: Reader())
    paper = Paper("key", "Title", 2026, abstract="Abstract")
    result = structure.structure_for(paper, config(), object())
    assert {item["title"] for item in result.sections} >= {"Introduction", "Results", "Discussion"}
