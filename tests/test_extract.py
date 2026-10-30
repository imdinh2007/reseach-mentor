import zipfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import mentor.files.markdown as markdown_module
from mentor.config import load_config
from mentor.files.extract import UploadError, extract_text, split_paragraphs, split_parts


def cfg(tmp_path: Path):
    base = load_config()
    return replace(base, context=replace(base.context, max_upload_chars=24),
                   upload=replace(base.upload, max_bytes=100, max_pdf_pages=1,
                                  max_docx_unzipped_bytes=100_000, feedback_part_chars=12))


def test_txt_decoding_caps_and_display_name(tmp_path):
    config = cfg(tmp_path)
    result = extract_text("/tmp/a.txt", b"First paragraph.\n\nSecond paragraph is long.", config)
    assert result.filename == "a.txt"
    assert result.truncated
    assert result.text == "First paragraph."
    bom = extract_text("a.txt", b"\xef\xbb\xbfHello", replace_config(config, 100))
    assert bom.text == "Hello"
    utf16 = extract_text("a.txt", "Hello".encode("utf-16"), replace_config(config, 100))
    assert utf16.text == "Hello"
    legacy = extract_text("a.txt", "caf\xe9".encode("cp1252"), replace_config(config, 100))
    assert "café" in legacy.text


def replace_config(config, max_chars):
    return replace(
        config, context=replace(config.context, max_upload_chars=max_chars),
        upload=replace(config.upload, max_bytes=10_000_000, max_docx_unzipped_bytes=60_000_000),
    )


def test_empty_unsupported_large_and_nul():
    config = cfg(Path("."))
    for filename, content, key in [("a.txt", b"", "upload.error.empty"),
                                   ("a.doc", b"x", "upload.error.unsupported"),
                                   ("a.txt", b"x" * 101, "upload.error.too_large"),
                                   ("a.txt", b"a\x00b", "upload.error.unreadable")]:
        with pytest.raises(UploadError) as caught:
            extract_text(filename, content, config)
        assert caught.value.message_key == key


def test_pdf_size_cap_runs_before_pdf_parser(monkeypatch):
    config = cfg(Path("."))
    called = []
    monkeypatch.setattr(markdown_module, "PdfReader", lambda *_: called.append(True))
    with pytest.raises(UploadError) as caught:
        extract_text("large.pdf", b"%PDF-" + b"x" * 101, config)
    assert caught.value.message_key == "upload.error.too_large"
    assert called == []


def test_docx_order_and_bad_file():
    document = Document()
    document.add_heading("Heading", 1)
    document.add_paragraph("First paragraph.")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Table text"
    document.add_paragraph("Last paragraph.")
    buffer = BytesIO()
    document.save(buffer)
    result = extract_text("draft.docx", buffer.getvalue(), replace_config(cfg(Path(".")), 1000))
    assert result.text.index("First paragraph") < result.text.index("Table text")
    assert result.text.index("Table text") < result.text.index("Last paragraph")
    with pytest.raises(UploadError, match="upload.error.unreadable"):
        extract_text("bad.docx", b"broken", cfg(Path(".")))
    tiny_guard = replace(
        replace_config(cfg(Path(".")), 1000),
        upload=replace(replace_config(cfg(Path(".")), 1000).upload, max_docx_unzipped_bytes=1),
    )
    with pytest.raises(UploadError) as caught:
        extract_text("bomb.docx", buffer.getvalue(), tiny_guard)
    assert caught.value.message_key == "upload.error.too_large"


def test_docx_high_compression_ratio_is_rejected_before_parser(monkeypatch):
    archive_data = BytesIO()
    with zipfile.ZipFile(archive_data, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "0" * 20_000)
    config = replace_config(cfg(Path(".")), 1000)
    called = []
    monkeypatch.setattr(markdown_module, "Document", lambda *_: called.append(True))
    with pytest.raises(UploadError) as caught:
        extract_text("compressed.docx", archive_data.getvalue(), config)
    assert caught.value.message_key == "upload.error.too_large"
    assert called == []


def make_text_pdf(page_count=1, body="Page {number} text."):
    writer = PdfWriter()
    for number in range(page_count):
        page = writer.add_blank_page(width=200, height=200)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        stream = DecodedStreamObject()
        content = body.format(number=number + 1).replace("\n", ") Tj T* (")
        stream.set_data(f"BT /F1 12 Tf 20 150 Td ({content}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_blank_encrypted_and_page_cap():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buffer = BytesIO()
    writer.write(buffer)
    with pytest.raises(UploadError) as caught:
        extract_text("blank.pdf", buffer.getvalue(), replace_config(cfg(Path(".")), 1000))
    assert caught.value.message_key == "upload.error.no_text"

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_blank_page(width=100, height=100)
    buffer = BytesIO()
    writer.write(buffer)
    # No text is extracted, but the page cap is applied before the no-text check.
    with pytest.raises(UploadError):
        extract_text("pages.pdf", buffer.getvalue(), replace_config(cfg(Path(".")), 1000))

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.encrypt("pw")
    buffer = BytesIO()
    writer.write(buffer)
    with pytest.raises(UploadError) as caught:
        extract_text("locked.pdf", buffer.getvalue(), replace_config(cfg(Path(".")), 1000))
    assert caught.value.message_key == "upload.error.encrypted"


def test_pdf_text_and_page_limit():
    config = replace_config(cfg(Path(".")), 1000)
    single = extract_text("text.pdf", make_text_pdf(), config)
    assert "Page 1 text." in single.text
    two_pages = extract_text("text.pdf", make_text_pdf(2), config)
    assert two_pages.page_limited
    assert "Page 2" not in two_pages.text


def test_uppercase_hyphenated_pdf_line_continuations_keep_hyphen():
    from mentor.files.extract import _pdf_paragraphs
    from mentor.files.markdown import _join_pdf_pages

    assert _pdf_paragraphs("self-\nDetermination") == "self-Determination"
    assert _join_pdf_pages(["self-", "Determination theory applies."]) == (
        "self-Determination theory applies."
    )


def test_multiline_pdf_preserves_short_punctuated_paragraph_break(monkeypatch):
    config = replace_config(cfg(Path(".")), 1000)
    body = (
        "This is a wrapped opening line with enough words to establish the typical length.\n"
        "Short ending.\nFollowing text continues as a separate paragraph after that ending."
    )
    class Page:
        def extract_text(self):
            return body

    class Reader:
        is_encrypted = False
        pages = [Page()]

    monkeypatch.setattr(markdown_module, "PdfReader", lambda *_: Reader())
    result = extract_text("paragraphs.pdf", b"%PDF-test", config)
    assert (
        "This is a wrapped opening line with enough words to establish the typical length. "
        "Short ending.\n\nFollowing text continues"
    ) in result.text


def test_paragraph_splitting_and_parts_are_bounded():
    paragraphs = split_paragraphs(" one \n\n two\n\n\nthree ")
    assert paragraphs == ["one", "two", "three"]
    parts = split_parts(["one two three four five six seven", "short"], 12)
    assert parts and all(len(part.text) <= 12 for part in parts)
    assert parts[0].first_paragraph == 1


def test_large_lists_are_partitioned_under_feedback_cap():
    text = "\n".join(f"{number}. Verified item {number} remains complete." for number in range(200))
    parts = split_parts([text], 6000)
    assert len(parts) > 1
    assert all(len(part.text) <= 6000 for part in parts)
    rebuilt = "\n".join(part.text for part in parts)
    assert all(f"Verified item {number} remains complete." in rebuilt for number in range(200))


def test_oversized_list_items_and_tables_are_split_without_exceeding_cap():
    list_text = "- First sentence is complete. Second sentence is also complete."
    list_parts = split_parts([list_text], 36)
    assert all(len(part.text) <= 36 for part in list_parts)
    assert "First sentence is complete." in " ".join(part.text for part in list_parts)
    assert "Second sentence is also complete." in " ".join(part.text for part in list_parts)
    table = "| Name | Value |\n| --- | --- |\n" + "\n".join(
        f"| row {number} | value {number} |" for number in range(8)
    )
    table_parts = split_parts([table], 55)
    assert all(len(part.text) <= 55 for part in table_parts)
    assert all("| Name | Value |\n| --- | --- |" in part.text for part in table_parts)


def test_oversized_single_table_row_splits_at_words_and_repeats_header():
    table = "| Header |\n| --- |\n| " + "word " * 1300 + "|"
    parts = split_parts([table], 6000)
    assert len(parts) > 1
    assert all(len(part.text) <= 6000 for part in parts)
    assert all("| Header |\n| --- |" in part.text for part in parts)
    assert sum(part.text.count("word") for part in parts) == 1300


def test_oversized_code_fences_are_rebalanced_under_feedback_cap():
    code = "~~~python\nfirst line\nsecond line\nthird line\n~~~"
    parts = split_parts([code], 25)
    assert len(parts) > 1
    assert all(len(part.text) <= 25 for part in parts)
    assert all(part.text.startswith("~~~python") and part.text.endswith("~~~") for part in parts)
    assert all(line in "\n".join(part.text for part in parts) for line in
               ("first line", "second line", "third line"))


def test_corrupt_parser_errors_are_safe_and_have_no_exception_details(monkeypatch):
    config = replace_config(cfg(Path(".")), 1000)
    with pytest.raises(UploadError) as caught:
        extract_text("bad.pdf", b"%PDF-this is not a PDF", config)
    assert caught.value.message_key == "upload.error.unreadable"
    assert str(caught.value) == "upload.error.unreadable"

    # This valid ZIP passes the DOCX preflight and reaches the parser failure handler.
    payload_buffer = BytesIO()
    with zipfile.ZipFile(payload_buffer, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")

    def sensitive_parser_error(_):
        raise RuntimeError("private student content and /home/student/draft.docx")

    monkeypatch.setattr(markdown_module, "Document", sensitive_parser_error)
    with pytest.raises(UploadError) as caught:
        extract_text("bad.docx", payload_buffer.getvalue(), config)
    assert caught.value.message_key == "upload.error.unreadable"
    assert str(caught.value) == "upload.error.unreadable"
    assert "private student content" not in str(caught.value)
