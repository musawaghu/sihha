"""Ingestion stage (FR-1, FR-2): bytes in, a clean `Document` out.

Every document enters here, so this is where input is sanitised:

* decoded strictly as UTF-8 -- a file that is not text is rejected, not guessed;
* Unicode normalised (NFKC), which also unpacks PDF ligatures (U+FB01 "fi");
* control and format characters removed. Zero-width and bidi-override
  characters render as nothing, so they can hide text from a human reviewer
  while the model still reads it -- a known prompt-injection vector;
* line endings unified, so offsets mean the same thing on every platform;
* size-capped, since a model call and a de-ID pass scale with length.

The sanitised text is the canonical text: de-identification offsets, entity
spans and dashboard highlights all index into it.

CCD/C-CDA XML (FR-1) is not handled yet. It needs a hardened XML parser
(defusedxml) before it can accept client files.

Where this fits: the first stage. `scripts/run_pipeline.py` calls
`from_text` or `from_pdf` for each input file or corpus line, and hands the
resulting `Document` to `pipeline/run.py`. A file that fails here raises
`IngestError` and is skipped; it never reaches de-identification.
"""

from __future__ import annotations

import io
import unicodedata
from datetime import UTC, datetime

from pypdf import PdfReader

from sihha.domain import Document

# Discharge summaries run 2-20k characters; ten times the long end leaves room
# for unusual notes while stopping a runaway file.
MAX_CHARS = 200_000
# Checked before parsing, so an oversized file costs nothing to reject.
MAX_BYTES = 20_000_000

_KEEP = {"\n", "\t"}


class IngestError(ValueError):
    """The file was rejected (FR-2). The message says why and is safe to show."""


def from_text(document_id: str, data: bytes) -> Document:
    """Turn the raw bytes of a plain-text note into a sanitised `Document`."""
    _check_size(data)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise IngestError("file is not valid UTF-8 text") from None
    return _document(document_id, text, "text")


def from_pdf(document_id: str, data: bytes) -> Document:
    """Pull the text layer out of a PDF and turn it into a sanitised `Document`."""
    _check_size(data)
    # Every real PDF starts with this marker; checking it first rejects a
    # mislabelled file before the parser ever sees it.
    if not data.startswith(b"%PDF-"):
        raise IngestError("file is not a PDF")
    try:
        reader = PdfReader(io.BytesIO(data))
        encrypted = reader.is_encrypted
        pages = [] if encrypted else [page.extract_text() or "" for page in reader.pages]
    except Exception:
        # pypdf raises many exception types on malformed input. Every one
        # means the same thing here, and none may stop a batch.
        raise IngestError("PDF is damaged and could not be read") from None
    if encrypted:
        raise IngestError("PDF is encrypted; upload an unlocked copy")
    text = "\n\n".join(pages)
    if not text.strip():
        raise IngestError("PDF has no text layer; scanned images need OCR, which is not supported")
    return _document(document_id, text, "pdf")


def sanitise(text: str) -> str:
    """The canonical form of a document's text. See the module docstring."""
    text = unicodedata.normalize("NFKC", text.replace("\r\n", "\n").replace("\r", "\n"))
    return "".join(
        ch for ch in text if ch in _KEEP or unicodedata.category(ch) not in ("Cc", "Cf")
    ).strip()


def _check_size(data: bytes) -> None:
    """Reject a file over `MAX_BYTES` before any parsing work is done on it."""
    if len(data) > MAX_BYTES:
        raise IngestError(f"file is {len(data):,} bytes; the limit is {MAX_BYTES:,}")


def _document(document_id: str, raw: str, source_format: str) -> Document:
    """Sanitise decoded text, apply the empty and length checks, and wrap it in a `Document`."""
    text = sanitise(raw)
    if not text:
        raise IngestError("document is empty")
    if len(text) > MAX_CHARS:
        raise IngestError(f"document is {len(text):,} characters; the limit is {MAX_CHARS:,}")
    return Document(
        document_id=document_id,
        text=text,
        source_format=source_format,
        ingested_at=datetime.now(UTC),
    )
