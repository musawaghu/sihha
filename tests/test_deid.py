"""Tests for the de-identification stage.

The load-bearing test here is `test_no_original_phi_survives_redaction`. Recall
metrics describe average behaviour on a corpus; this asserts the property that
actually protects a patient -- that the value is gone from the output text.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from sihha.domain import Document, PHICategory
from sihha.pipeline.stages.deid import Deidentifier

# Constructing the engine loads a spaCy model, so it is built once per session.
pytestmark = pytest.mark.filterwarnings("ignore")


@pytest.fixture(scope="module")
def deidentifier() -> Deidentifier:
    return Deidentifier()


@pytest.fixture
def document() -> Document:
    text = (
        "Patient Name: Nadia Thornbury\n"
        "MRN: 6088743\n"
        "SSN: 955-84-4578\n"
        "Phone: (617) 555-0143\n"
        "Fax: 781-555-0201\n"
        "Email: n.thornbury@example-health.org\n"
        "Address: 289 Cedar Hill Road\n"
        "Insurance ID: BC400742608\n\n"
        "The patient was reviewed by Dr. Emeka Villanueva. "
        "Telemetry used device SN503274795.\n"
    )
    return Document(
        document_id="test-1",
        text=text,
        source_format="text",
        ingested_at=datetime(2026, 8, 10),
    )


# --- The safety property ---------------------------------------------------


def test_no_original_phi_survives_redaction(deidentifier, document):
    """Every detected value must be absent from the redacted text.

    A partial redaction is a leak: removing "Villanueva" while leaving "Emeka"
    still identifies the person to anyone with a staff directory.
    """
    original_spans = deidentifier.detect(document.text)
    redacted, _ = deidentifier.deidentify(document)

    for phi in original_spans:
        assert phi.span.text not in redacted.text, (
            f"{phi.category.value} value {phi.span.text!r} survived redaction"
        )


@pytest.mark.parametrize(
    "value",
    [
        "Nadia Thornbury",
        "6088743",
        "955-84-4578",
        "n.thornbury@example-health.org",
        "BC400742608",
        "SN503274795",
        "Emeka Villanueva",
    ],
)
def test_specific_identifiers_are_removed(deidentifier, document, value):
    redacted, _ = deidentifier.deidentify(document)
    assert value not in redacted.text


def test_original_document_is_not_mutated(deidentifier, document):
    """De-identification returns a copy; the caller's document is untouched."""
    before = document.text
    deidentifier.deidentify(document)
    assert document.text == before


# --- Offsets ---------------------------------------------------------------


def test_returned_spans_point_at_the_redacted_text(deidentifier, document):
    """Offsets must describe the document that exists after this stage.

    Downstream stages and the dashboard read these offsets. If they still
    referred to the original text, every span would be shifted by the
    accumulated length difference between values and their surrogates.
    """
    redacted, _ = deidentifier.deidentify(document)
    for phi in redacted.phi_spans:
        assert redacted.text[phi.span.start : phi.span.end] == phi.span.text


def test_detected_spans_point_at_the_original_text(deidentifier, document):
    for phi in deidentifier.detect(document.text):
        assert document.text[phi.span.start : phi.span.end] == phi.span.text


def test_detected_spans_do_not_overlap(deidentifier, document):
    spans = sorted(deidentifier.detect(document.text), key=lambda p: p.span.start)
    for earlier, later in zip(spans, spans[1:], strict=False):
        assert earlier.span.end <= later.span.start


# --- Surrogates ------------------------------------------------------------


def test_surrogates_are_stable_for_the_same_value(deidentifier):
    """Cross-document linkage depends on one identifier mapping to one token."""
    doc_a = Document("a", "MRN: 6088743\n", "text", datetime(2026, 8, 10))
    doc_b = Document("b", "MRN: 6088743\n", "text", datetime(2026, 8, 11))

    redacted_a, map_a = deidentifier.deidentify(doc_a)
    redacted_b, map_b = deidentifier.deidentify(doc_b)

    assert redacted_a.text == redacted_b.text
    assert map_a == map_b


def test_surrogates_differ_between_salts():
    """Two clients must not derive the same token for the same identifier."""
    doc = Document("a", "MRN: 6088743\n", "text", datetime(2026, 8, 10))
    a, _ = Deidentifier(salt="client-a").deidentify(doc)
    b, _ = Deidentifier(salt="client-b").deidentify(doc)
    assert a.text != b.text


def test_surrogate_map_recovers_original_values(deidentifier, document):
    """The map is what makes redaction reversible for the client (FR-4)."""
    redacted, surrogate_map = deidentifier.deidentify(document)
    restored = redacted.text
    for surrogate, original in surrogate_map.items():
        restored = restored.replace(surrogate, original)
    assert restored == document.text


def test_surrogate_does_not_leak_the_original_value(deidentifier, document):
    """The token itself must reveal nothing -- recovery goes through the map."""
    _, surrogate_map = deidentifier.deidentify(document)
    for surrogate, original in surrogate_map.items():
        assert original not in surrogate


# --- Detection behaviour ---------------------------------------------------


def test_fax_is_distinguished_from_phone_by_context(deidentifier, document):
    """Presidio cannot tell them apart -- they are the same pattern."""
    categories = {
        p.span.text: p.category
        for p in deidentifier.detect(document.text)
    }
    assert categories.get("781-555-0201") is PHICategory.FAX
    assert categories.get("(617) 555-0143") is PHICategory.PHONE


def test_identifiers_are_redacted_to_token_boundaries(deidentifier):
    """A redaction stopping mid-token leaves a readable fragment."""
    doc = Document("a", "Insurance ID: BC400742608\n", "text", datetime(2026, 8, 10))
    redacted, _ = doc and deidentifier.deidentify(doc)
    assert "08" not in redacted.text.replace("[", "").replace("]", "")


def test_labelled_field_value_is_redacted_even_when_unrecognisable(deidentifier):
    """The label is evidence independent of whether a model knows the value."""
    doc = Document(
        "a",
        "Patient Name: Zzyrmqx Vlarnthorpe\n",
        "text",
        datetime(2026, 8, 10),
    )
    redacted, _ = deidentifier.deidentify(doc)
    assert "Zzyrmqx" not in redacted.text
    assert "Vlarnthorpe" not in redacted.text


def test_titled_name_in_prose_is_redacted(deidentifier):
    doc = Document(
        "a",
        "Reviewed by Dr. Qwintal Brackenmoor prior to discharge.\n",
        "text",
        datetime(2026, 8, 10),
    )
    redacted, _ = deidentifier.deidentify(doc)
    assert "Qwintal" not in redacted.text
    assert "Brackenmoor" not in redacted.text


def test_clinical_content_is_preserved(deidentifier):
    """Over-redaction is preferred, but not at the cost of the diagnosis.

    If de-identification removed the clinical narrative, every downstream
    stage would have nothing to extract.
    """
    doc = Document(
        "a",
        "Patient Name: Nadia Thornbury\n\n"
        "Discharged on furosemide 40 mg PO daily for congestive heart failure. "
        "No evidence of pneumonia.\n",
        "text",
        datetime(2026, 8, 10),
    )
    redacted, _ = deidentifier.deidentify(doc)
    for term in ("furosemide", "40 mg", "congestive heart failure", "pneumonia"):
        assert term in redacted.text
