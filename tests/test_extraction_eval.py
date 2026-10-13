"""Tests for the extraction eval's scoring, which runs without a model.

If the scorer maps offsets wrongly or matches too generously, the F1 that
decides whether to fine-tune measures nothing -- and would look plausible
while doing so.
"""

from __future__ import annotations

from eval.extraction_eval import (
    Predicted,
    TypeScore,
    Unlocated,
    count_unlocated,
    gated_absent_quotes,
    gold_code,
    score_document,
    to_original,
    unlocated_quote,
)
from sihha.domain import (
    AssertionStatus,
    ClinicalEntity,
    EntityType,
    PHICategory,
    PHISpan,
    Span,
)
from sihha.pipeline.stages.extract import ConditionMention, _ground


def _entity(start, text, entity_type=EntityType.CONDITION, assertion=AssertionStatus.PRESENT,
            code=None) -> ClinicalEntity:
    return ClinicalEntity(
        span=Span(start, start + len(text), text),
        entity_type=entity_type,
        assertion=assertion,
        confidence=1.0,
        concept_code=code,
    )


def _gold(start, text, entity_type="condition", assertion="present", code=None, vocab="ICD10CM"):
    return {"start": start, "end": start + len(text), "text": text, "entity_type": entity_type,
            "assertion": assertion, "concept_code": code, "vocabulary_id": vocab}


# --- Offset mapping ----------------------------------------------------------

ORIGINAL = "Name: Nadia Thornbury. CHF noted."
#           surrogate "Omar Osei" is 6 characters shorter than "Nadia Thornbury"
REDACTED = "Name: Omar Osei. CHF noted."


def test_entity_after_a_shorter_surrogate_maps_back_to_the_original():
    placed = [PHISpan(Span(6, 15, "Omar Osei"), PHICategory.NAME, surrogate="Omar Osei")]
    chf = _entity(REDACTED.index("CHF"), "CHF")
    (mapped,) = to_original([chf], placed, {"Omar Osei": "Nadia Thornbury"})
    assert ORIGINAL[mapped.start : mapped.end] == "CHF"


def test_entity_inside_a_surrogate_has_no_original_position():
    """The model extracted part of a fake value; that is a false positive."""
    placed = [PHISpan(Span(6, 15, "Omar Osei"), PHICategory.NAME, surrogate="Omar Osei")]
    (mapped,) = to_original([_entity(6, "Omar")], placed, {"Omar Osei": "Nadia Thornbury"})
    assert mapped.start is None


def test_icd_gold_codes_compare_at_category_level():
    assert gold_code(_gold(0, "x", code="I50.23")) == "I50"
    assert gold_code(_gold(0, "x", code="4603", vocab="RxNorm")) == "4603"
    assert gold_code(_gold(0, "x")) is None


# --- Matching and scoring ----------------------------------------------------


def _score(golds, preds):
    scores = {EntityType.MEDICATION: TypeScore(), EntityType.CONDITION: TypeScore()}
    predicted = [Predicted(p, p.span.start, p.span.end) for p in preds]
    score_document(golds, predicted, scores)
    return scores[EntityType.CONDITION]


def test_overlapping_spans_match_leniently():
    """"heart failure" inside gold "congestive heart failure" is a hit."""
    s = _score([_gold(0, "congestive heart failure")], [_entity(11, "heart failure")])
    assert (s.matched, s.precision, s.recall) == (1, 1.0, 1.0)


def test_matching_is_one_to_one():
    """Two predictions over one gold entity: one hit, one false positive."""
    s = _score([_gold(0, "pneumonia")], [_entity(0, "pneumonia"), _entity(0, "pneumo")])
    assert (s.matched, s.predicted, s.gold) == (1, 2, 1)
    assert s.precision == 0.5


def test_type_mismatch_is_not_a_match():
    s = _score([_gold(0, "warfarin")], [_entity(0, "warfarin", EntityType.MEDICATION)])
    assert s.matched == 0 and s.recall == 0.0


def test_assertion_and_code_are_scored_separately_from_finding():
    golds = [
        _gold(0, "pneumonia", assertion="negated", code="J18.9"),
        _gold(20, "sepsis", assertion="present", code="A41.9"),
    ]
    preds = [
        _entity(0, "pneumonia", assertion=AssertionStatus.PRESENT, code="J18"),
        _entity(20, "sepsis", assertion=AssertionStatus.PRESENT, code="A02"),
    ]
    s = _score(golds, preds)
    assert s.f1 == 1.0
    assert s.assertion_correct == 1
    assert (s.code_correct, s.gold_coded) == (1, 2)


def test_unmappable_prediction_counts_as_spurious():
    scores = {EntityType.MEDICATION: TypeScore(), EntityType.CONDITION: TypeScore()}
    score_document([], [Predicted(_entity(0, "Omar"), None, None)], scores)
    s = scores[EntityType.CONDITION]
    assert (s.predicted, s.matched) == (1, 0)
    assert s.examples_spurious == ["'Omar'"]


# --- Unlocated quotes ----------------------------------------------------------


def _mentions(*quotes):
    return [
        ConditionMention(quote=q, name=q, assertion=AssertionStatus.PRESENT) for q in quotes
    ]


def test_the_quote_reads_back_out_of_the_extractors_review_detail():
    """The eval parses extract.py's wording, so the two must not drift apart."""
    _, review = _ground("CHF noted.", EntityType.CONDITION, _mentions("patient's \"sepsis\""))
    assert unlocated_quote(review[0].detail) == ("condition", "patient's \"sepsis\"")


def test_unlocated_quotes_split_into_surplus_repeats_and_absent_ones():
    text = "CHF noted. Echo shows reduced EF."
    _, review = _ground(text, EntityType.CONDITION, _mentions("CHF", "CHF", "sepsis"))
    unlocated = Unlocated()
    count_unlocated(text, review, unlocated)
    assert unlocated.in_note == {"condition": 1}  # the second "CHF": the note has one
    assert unlocated.not_in_note == {"condition": 1}
    assert unlocated.examples_not_in_note == ["'sepsis' (condition)"]


def test_the_traceability_gate_counts_only_medications_and_conditions():
    """The 2026-10-12 run's counts: 226 invented lab quotes do not count."""
    scores = {EntityType.MEDICATION: TypeScore(predicted=1013),
              EntityType.CONDITION: TypeScore(predicted=1698)}
    unlocated = Unlocated()
    unlocated.in_note.update({"lab_finding": 28, "medication": 2})
    unlocated.not_in_note.update({"lab_finding": 226, "condition": 1})
    assert gated_absent_quotes(scores, unlocated) == (1, 2714)


def test_a_long_quote_cut_mid_word_in_the_detail_still_counts_as_in_the_note():
    """The detail keeps 80 characters; a word split by the cut must not read as absent."""
    phrase = "chronic obstructive pulmonary disease with acute exacerbation requiring admission"
    text = f"History: {phrase}. {phrase}."
    _, review = _ground(text, EntityType.CONDITION, _mentions(phrase, phrase, phrase))
    unlocated = Unlocated()
    count_unlocated(text, review, unlocated)
    assert unlocated.in_note == {"condition": 1}
    assert unlocated.not_in_note == {}
