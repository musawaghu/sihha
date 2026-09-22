"""Tests for ingestion: input sanitisation and clear rejection (FR-1, FR-2)."""

from __future__ import annotations

import pytest

from sihha.pipeline.stages.ingest import (
    MAX_BYTES,
    MAX_CHARS,
    IngestError,
    from_pdf,
    from_text,
    sanitise,
)


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF with a text layer, built by hand with a valid xref."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n".encode()
    out += f"startxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# --- Sanitisation --------------------------------------------------------------


def test_line_endings_are_unified():
    assert sanitise("a\r\nb\rc\n") == "a\nb\nc"


def test_invisible_characters_are_removed():
    """Zero-width and bidi-override characters can hide text from a reviewer
    while the model still reads it."""
    zero_width, bidi_override, bidi_isolate = chr(0x200B), chr(0x202E), chr(0x2066)
    hidden = f"Plan:{zero_width} discharge{bidi_override} home{bidi_isolate} today\x00\x07"
    assert sanitise(hidden) == "Plan: discharge home today"


def test_tabs_and_newlines_survive():
    assert sanitise("Meds:\n\tfurosemide") == "Meds:\n\tfurosemide"


def test_pdf_ligatures_are_unpacked():
    """NFKC turns the "fi" ligature back into two letters, so "fi" searches work."""
    assert sanitise(chr(0xFB01) + "brillation") == "fibrillation"


# --- Rejection ---------------------------------------------------------------


def test_text_document_is_built_from_utf8_bytes():
    byte_order_mark = chr(0xFEFF)
    document = from_text("d1", f"{byte_order_mark}Discharge summary\r\n".encode())
    assert document.text == "Discharge summary"
    assert document.source_format == "text"


def test_invalid_utf8_is_rejected_not_guessed():
    with pytest.raises(IngestError, match="UTF-8"):
        from_text("d1", b"\xff\xfe\x00binary")


def test_empty_document_is_rejected():
    with pytest.raises(IngestError, match="empty"):
        from_text("d1", f"  \n{chr(0x200B)}\n ".encode())


def test_oversized_document_is_rejected():
    with pytest.raises(IngestError, match="limit"):
        from_text("d1", b"a" * (MAX_CHARS + 1))


def test_pdf_text_layer_is_extracted():
    document = from_pdf("d1", _pdf("Discharged on furosemide 40 mg daily"))
    assert "furosemide 40 mg daily" in document.text
    assert document.source_format == "pdf"


def test_non_pdf_is_rejected():
    with pytest.raises(IngestError, match="not a PDF"):
        from_pdf("d1", b"<html>not a pdf</html>")


def test_damaged_pdf_is_rejected():
    with pytest.raises(IngestError):
        from_pdf("d1", b"%PDF-1.4\n garbage with no objects")


@pytest.mark.parametrize(
    "data",
    [
        b"%PDF-1.4 1 0 obj << /Type /Catalog /Pages 9 0 R >> endobj trailer << /Root 1 0 R >>",
        b"%PDF-1.7 " + bytes(range(256)) * 4,
    ],
)
def test_any_pdf_parser_failure_is_a_clean_rejection(data):
    """pypdf raises many exception types; none may escape and stop a batch."""
    with pytest.raises(IngestError):
        from_pdf("d1", data)


def test_oversized_file_is_rejected_before_parsing():
    with pytest.raises(IngestError, match="bytes"):
        from_pdf("d1", b"%PDF-" + b"0" * MAX_BYTES)
