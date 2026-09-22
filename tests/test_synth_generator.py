"""Tests for the synthetic corpus generator.

The offset-integrity tests here are the foundation of every downstream
evaluation. If a gold span's offsets do not match its text, the de-ID recall
and extraction F1 numbers are measuring nothing, and they will look plausible
while doing so. These run first and fail loudly.
"""

from __future__ import annotations

import pytest

from sihha.domain import AssertionStatus, EntityType, PHICategory
from sihha.synth.generator import DischargeSummaryGenerator, generate_corpus

CORPUS_SIZE = 40


@pytest.fixture(scope="module")
def corpus():
    return generate_corpus(CORPUS_SIZE, seed=1234)


# --- Offset integrity ------------------------------------------------------


def test_phi_span_offsets_match_text(corpus):
    for doc in corpus:
        for phi in doc.gold_phi:
            assert doc.text[phi.span.start : phi.span.end] == phi.span.text, (
                f"{doc.document_id}: PHI span {phi.category.value} at "
                f"[{phi.span.start}, {phi.span.end}) claims {phi.span.text!r} "
                f"but text holds {doc.text[phi.span.start : phi.span.end]!r}"
            )


def test_entity_span_offsets_match_text(corpus):
    for doc in corpus:
        for entity in doc.gold_entities:
            assert doc.text[entity.span.start : entity.span.end] == entity.span.text, (
                f"{doc.document_id}: entity span at "
                f"[{entity.span.start}, {entity.span.end}) claims "
                f"{entity.span.text!r} but text holds "
                f"{doc.text[entity.span.start : entity.span.end]!r}"
            )


def test_phi_spans_do_not_overlap(corpus):
    """Overlapping gold PHI would make recall ambiguous to compute."""
    for doc in corpus:
        ordered = sorted(doc.gold_phi, key=lambda p: p.span.start)
        for earlier, later in zip(ordered, ordered[1:], strict=False):
            assert earlier.span.end <= later.span.start, (
                f"{doc.document_id}: {earlier.category.value} overlaps "
                f"{later.category.value}"
            )


def test_entity_spans_do_not_overlap(corpus):
    for doc in corpus:
        ordered = sorted(doc.gold_entities, key=lambda e: e.span.start)
        for earlier, later in zip(ordered, ordered[1:], strict=False):
            assert earlier.span.end <= later.span.start


def test_phi_and_entity_spans_do_not_overlap(corpus):
    """A span cannot be both PHI and a clinical entity.

    If they overlapped, de-identification would redact text that extraction
    then needs -- a real pipeline ordering bug, so the corpus must not contain
    the case by construction.
    """
    for doc in corpus:
        for phi in doc.gold_phi:
            for entity in doc.gold_entities:
                assert not phi.span.overlaps(entity.span), (
                    f"{doc.document_id}: PHI {phi.category.value} overlaps "
                    f"entity {entity.span.text!r}"
                )


# --- Coverage --------------------------------------------------------------


def test_all_eighteen_phi_categories_present(corpus):
    """De-ID recall must be reportable per category, so all 18 must appear.

    A category absent from the corpus reports as vacuously perfect.
    """
    seen = {phi.category for doc in corpus for phi in doc.gold_phi}
    missing = set(PHICategory) - seen
    assert not missing, f"categories absent from corpus: {sorted(c.value for c in missing)}"


def test_all_assertion_statuses_present(corpus):
    """FR-7 correctness depends on non-present assertions being well represented."""
    seen = {e.assertion for doc in corpus for e in doc.gold_entities}
    missing = set(AssertionStatus) - seen
    assert not missing, f"assertions absent: {sorted(a.value for a in missing)}"


def test_both_entity_types_present(corpus):
    # Lab findings are not generated yet, so they have no synthetic gold.
    seen = {e.entity_type for doc in corpus for e in doc.gold_entities}
    assert seen == {EntityType.MEDICATION, EntityType.CONDITION}


def test_negated_entities_are_not_clinically_positive(corpus):
    """The property that gates OMOP persistence."""
    for doc in corpus:
        for entity in doc.gold_entities:
            if entity.assertion is AssertionStatus.PRESENT:
                assert entity.is_clinically_positive
            else:
                assert not entity.is_clinically_positive


def test_meaningful_share_of_entities_are_non_present(corpus):
    """Guards against the negation cases becoming vestigial.

    If a later edit reduced non-present assertions to a handful, extraction F1
    would stay high while FR-7 went untested.
    """
    entities = [e for doc in corpus for e in doc.gold_entities]
    non_present = [e for e in entities if e.assertion is not AssertionStatus.PRESENT]
    assert len(non_present) / len(entities) > 0.20


def test_medications_carry_dosage_and_frequency(corpus):
    """FR-6 requires dosage and frequency where present."""
    meds = [
        e
        for doc in corpus
        for e in doc.gold_entities
        if e.entity_type is EntityType.MEDICATION
    ]
    assert meds
    assert all(m.dosage and m.frequency for m in meds)


def test_entities_carry_expected_vocabulary(corpus):
    for doc in corpus:
        for entity in doc.gold_entities:
            expected = "RxNorm" if entity.entity_type is EntityType.MEDICATION else "ICD10CM"
            assert entity.vocabulary_id == expected
            assert entity.concept_code


# --- Reproducibility -------------------------------------------------------


def test_generation_is_deterministic_for_a_seed():
    """Eval runs must be reproducible, or metric changes cannot be attributed."""
    a = DischargeSummaryGenerator(seed=99).generate("doc-1")
    b = DischargeSummaryGenerator(seed=99).generate("doc-1")
    assert a.text == b.text
    assert [p.span for p in a.gold_phi] == [p.span for p in b.gold_phi]


def test_different_seeds_produce_different_documents():
    a = DischargeSummaryGenerator(seed=1).generate("doc-1")
    b = DischargeSummaryGenerator(seed=2).generate("doc-1")
    assert a.text != b.text


# --- Realism ---------------------------------------------------------------


def test_surrogate_formats_vary(corpus):
    """Format-monoculture inflates de-ID recall.

    A system tested only on `617-555-0143` will report a recall it cannot
    reproduce on `(617) 555-0143`.
    """
    dates = [p.span.text for doc in corpus for p in doc.gold_phi if p.category is PHICategory.DATE]
    slash = sum("/" in d for d in dates)
    dash = sum("-" in d for d in dates)
    written = sum(any(c.isalpha() for c in d) for d in dates)
    assert slash and dash and written, "date surrogates should span multiple formats"

    phones = [
        p.span.text for doc in corpus for p in doc.gold_phi if p.category is PHICategory.PHONE
    ]
    assert any("(" in p for p in phones) and any(not p.startswith("(") for p in phones)


def test_sentences_in_narrative_sections_start_capitalised(corpus):
    """Guards the ConText sentence-scoping assumption.

    medspaCy scopes negation within sentences and spaCy's segmenter leans on
    capitalisation. Lowercase sentence starts would make the FR-7 evaluation
    measure segmentation rather than assertion logic.
    """
    for doc in corpus:
        section = doc.text.split("HISTORY OF PRESENT ILLNESS\n")[1].split("\n\n")[0]
        sentences = [s.strip() for s in section.split(". ") if s.strip()]
        for sentence in sentences:
            assert sentence[0].isupper() or sentence[0].isdigit(), (
                f"{doc.document_id}: HPI sentence starts lowercase: {sentence[:60]!r}"
            )
