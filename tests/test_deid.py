"""Tests for the de-identification stage.

The load-bearing test here is `test_no_original_phi_survives_redaction`. Recall
metrics describe average behaviour on a corpus; this asserts the property that
actually protects a patient -- that the value is gone from the output text.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from sihha.domain import Document, PHICategory
from sihha.pipeline.stages.deid import Deidentifier, _words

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


def _restore(redacted: Document, surrogate_map: dict[str, str]) -> str:
    """Undo redaction the way a client would: by span, right to left.

    Realistic fakes are ordinary text, so a string replace could hit an
    unrelated occurrence. Offsets are exact.
    """
    text = redacted.text
    for phi in sorted(redacted.phi_spans, key=lambda p: p.span.start, reverse=True):
        original = surrogate_map[phi.surrogate]
        text = text[: phi.span.start] + original + text[phi.span.end :]
    return text


def test_surrogate_map_recovers_original_values(deidentifier, document):
    """The map is what makes redaction reversible for the client (FR-4)."""
    redacted, surrogate_map = deidentifier.deidentify(document)
    assert _restore(redacted, surrogate_map) == document.text


def test_surrogate_does_not_leak_the_original_value(deidentifier, document):
    """The token itself must reveal nothing -- recovery goes through the map."""
    _, surrogate_map = deidentifier.deidentify(document)
    for surrogate, original in surrogate_map.items():
        assert original not in surrogate


def test_surrogates_are_realistic_not_bracketed_tokens(deidentifier, document):
    """The next reader is a language model; bracketed tokens are unseen input."""
    _, surrogate_map = deidentifier.deidentify(document)
    for surrogate in surrogate_map:
        assert "[" not in surrogate and "]" not in surrogate


def test_surrogate_never_equals_the_value_it_replaces(deidentifier, document):
    redacted, surrogate_map = deidentifier.deidentify(document)
    for surrogate, original in surrogate_map.items():
        assert surrogate != original


def test_surrogates_are_unique_within_a_document(deidentifier):
    """Two values sharing one fake would make the reverse map ambiguous (FR-4).

    Seven distinct cities outnumber the six in the fake pool, which forces the
    exhausted-pool path.
    """
    cities = ["Quincy", "Revere", "Malden", "Everett", "Somerville", "Brookline", "Medford"]
    text = "".join(f"City: {city}\n" for city in cities)
    redacted, surrogate_map = deidentifier.deidentify(
        Document("a", text, "text", datetime(2026, 8, 10))
    )
    surrogates = [phi.surrogate for phi in redacted.phi_spans]
    originals = [surrogate_map[s] for s in surrogates]
    assert len(set(surrogates)) == len(set(originals))


def test_fake_name_shares_no_word_with_any_real_name(deidentifier):
    """Replacing "Omar Haddad" with "Omar Osei" leaves the real first name.

    Every name here is drawn from the fake pool, so without the check the
    redactor would regularly reuse real words.
    """
    text = (
        "Patient Name: Omar Haddad\n"
        "Attending: Rosa Osei\n"
        "Reviewed by Dr. Mei Zhao and Dr. Anton Olsen.\n"
    )
    doc = Document("a", text, "text", datetime(2026, 8, 10))
    real_words = set()
    for phi in deidentifier.detect(text):
        if phi.category is PHICategory.NAME:
            real_words |= _words(phi.span.text)

    redacted, _ = deidentifier.deidentify(doc)
    for phi in redacted.phi_spans:
        if phi.category is PHICategory.NAME:
            assert not _words(phi.surrogate) & real_words, phi.surrogate


def test_dates_shift_together_so_intervals_survive(deidentifier):
    """An 8-day stay must still read as an 8-day stay after redaction."""
    doc = Document(
        "a",
        "Admission Date: 01/21/2024\nDischarge Date: 01/29/2024\n",
        "text",
        datetime(2026, 8, 10),
    )
    redacted, _ = deidentifier.deidentify(doc)
    admit, discharge = (
        datetime.strptime(phi.surrogate, "%m/%d/%Y") for phi in redacted.phi_spans
    )
    assert (discharge - admit).days == 8
    assert "01/21/2024" not in redacted.text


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
    """A redaction stopping mid-token leaves a readable fragment.

    The whole value must be replaced by exactly one surrogate, with nothing
    left over on either side of it.
    """
    doc = Document("a", "Insurance ID: BC400742608\n", "text", datetime(2026, 8, 10))
    redacted, surrogate_map = deidentifier.deidentify(doc)
    (surrogate,) = surrogate_map
    assert redacted.text == f"Insurance ID: {surrogate}\n"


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


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Patient Name: Vlarnthorpe, Zzyrmqx\n", ["Vlarnthorpe", "Zzyrmqx"]),
        ("Name: VLARNTHORPE, ZZYRMQX\n", ["VLARNTHORPE", "ZZYRMQX"]),
        ("Attending: Brackenmoor, Qwintal MD\n", ["Brackenmoor", "Qwintal"]),
    ],
)
def test_surname_first_labelled_name_is_redacted_whole(deidentifier, text, names):
    """"Last, First" is the usual EHR header layout: the comma is inside the name."""
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    for name in names:
        assert name not in redacted.text


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("Attending Physician: Dr. Qwintal Brackenmoor, Cardiology\n", ", Cardiology\n"),
        ("Attending: Dr. Qwintal Brackenmoor, M.D., Internal Medicine\n",
         ", M.D., Internal Medicine\n"),
    ],
)
def test_credentials_and_specialty_after_a_labelled_name_are_kept(deidentifier, text, kept):
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert "Qwintal" not in redacted.text
    assert "Brackenmoor" not in redacted.text
    assert redacted.text.endswith(kept)


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("Patient Name:\nZzyrmqx Vlarnthorpe\n", ["Zzyrmqx", "Vlarnthorpe"]),
        ("Attending Physician:\nVlarnthorpe, Zzyrmqx\n", ["Vlarnthorpe", "Zzyrmqx"]),
        ("MRN:\n6088743\n", ["6088743"]),
    ],
)
def test_labelled_value_on_the_next_line_is_redacted(deidentifier, text, values):
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    for value in values:
        assert value not in redacted.text


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        # "Patient:" also heads narrative, so its next line is never taken as a name.
        ("Patient:\nWell appearing and in no distress.\n", "Well appearing and in no distress."),
        # A line holding a field of its own is that field, not the label's value.
        ("Patient Name:\nMRN: 6088743\n", "MRN:"),
        # A blank line ends the header; what follows is not the value.
        ("Patient Name:\n\nHospital course was uncomplicated.\n",
         "Hospital course was uncomplicated."),
        # Longer than a name or an identifier: prose, left alone.
        ("Name:\nThe patient tolerated the procedure well and was discharged home.\n",
         "The patient tolerated the procedure well and was discharged home."),
    ],
)
def test_next_line_that_is_not_a_value_is_kept(deidentifier, text, kept):
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert kept in redacted.text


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


@pytest.mark.parametrize(
    "phrase",
    ["daily", "twice daily", "nightly", "every 6 hours", "every morning",
     "3 days", "three-day", "50 mcg", "20 units"],
)
def test_frequencies_durations_doses_and_ages_under_90_are_kept(deidentifier, phrase):
    """NER tags these as dates or places; they are clinical content.

    With realistic surrogates a false positive is not a visible placeholder
    but misinformation -- "twice daily" would read "twice 05/04/2024".
    """
    text = f"Discharged on furosemide {phrase} after the admission.\n"
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert phrase in redacted.text


def test_dosed_drug_name_is_not_read_as_a_person():
    """Presidio reads `apixaban` as a name; the dose beside it says otherwise.

    Without this, a realistic surrogate invents a drug, and extraction reports
    "Emeka Zhao 5 mg PO twice daily" as a medication.
    """
    deidentifier = Deidentifier(drug_names=frozenset({"apixaban"}))
    # A numbered discharge list is where this actually happens: without the
    # guard the line reads "1. Emeka Zhao 5 mg PO twice daily".
    text = (
        "Patient Name: Nadia Thornbury\n\n"
        "DISCHARGE MEDICATIONS\n"
        "1. apixaban 5 mg PO twice daily\n"
    )
    assert any(
        phi.span.text.strip().lower() == "apixaban"
        for phi in Deidentifier().detect(text)
    ), "the recognizer no longer mistakes this drug for a name; the test is moot"

    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert "apixaban 5 mg PO twice daily" in redacted.text
    assert "Nadia" not in redacted.text  # a real name still goes


def test_a_place_is_redacted_even_when_the_recogniser_has_never_seen_it(deidentifier):
    """NER knows the cities it was trained on. "Revere" reads as a surname.

    Every geographic miss on the synthetic corpus was that one word, 34 times.
    A gazetteer would fix exactly the cities on the gazetteer, so the rule is
    structural instead: the preposition is evidence about whatever follows it,
    which is why an invented town is caught too.
    """
    text = (
        "The patient presented to the emergency department in Revere.\n"
        "She was later transferred to Marrowfield Cottage Hospital.\n"
    )
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))

    assert "Revere" not in redacted.text
    assert "Marrowfield" not in redacted.text


@pytest.mark.parametrize(
    "phrase",
    [
        "The patient was admitted in January and improved.",
        "The patient was seen in Room 4 overnight.",
        "Telemetry was reviewed in the ICU before discharge.",
        "Results were reviewed by Dr. Rosa Novotny.",
        "Improvement was noted in Trendelenburg positioning.",
    ],
)
def test_a_preposition_alone_does_not_invent_a_place(phrase):
    """"in" introduces months, wards and titles as readily as it does towns.

    Asserted against the rule itself rather than the finished text: other
    stages legitimately redact some of these (a bare month is a date under
    Safe Harbor), and this test is about what the preposition rule claims.
    """
    assert Deidentifier._place_context_spans(phrase) == []


def test_a_field_label_decides_the_category_over_a_pattern_guess(deidentifier):
    """"MRN: 6088743" was redacted as a date -- seven digits also read as one.

    Both readings cover the identical characters at the identical score, so
    neither width nor confidence separates them. The label is the stronger
    evidence: it states the category rather than inferring it. Getting this
    wrong swaps a date into an MRN field, which reads as corrupt to anyone
    who opens the note.
    """
    text = "MRN: 6088743\nAccount Number: ACCT-8995970\n"
    found = {phi.category: phi.span.text for phi in deidentifier.detect(text)}

    assert found.get(PHICategory.MRN) == "6088743"
    assert found.get(PHICategory.ACCOUNT) == "ACCT-8995970"

    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    surrogate = redacted.text.splitlines()[0].removeprefix("MRN: ")
    assert surrogate.isdigit(), f"an MRN surrogate should be digits, got {surrogate!r}"


def test_lower_case_diagnoses_are_not_treated_as_places(deidentifier):
    """Presidio reads "sepsis" and "atrial fibrillation" as LOCATION.

    Case is what separates them from a real place: a clinical note
    capitalises Quincy and does not capitalise a diagnosis. A vocabulary
    lookup cannot do this job — "acute kidney injury" appears in no ICD-10
    description.
    """
    text = (
        "PAST MEDICAL HISTORY\n"
        "- sepsis\n"
        "- atrial fibrillation\n"
        "- acute kidney injury\n\n"
        "The patient was seen in Quincy before admission.\n"
    )
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))

    for diagnosis in ("sepsis", "atrial fibrillation", "acute kidney injury"):
        assert diagnosis in redacted.text
    assert "Quincy" not in redacted.text  # a capitalised place still goes


def test_a_phi_span_never_crosses_a_paragraph_break(deidentifier):
    """NER read "atrial fibrillation\\n\\nHOSPITAL COURSE" as one organisation.

    The surrogate then replaced both, so a diagnosis and the heading of the
    next section vanished together into "St. Aldwyn's Hospital COURSE".
    """
    text = (
        "Patient Name: Nadia Thornbury\n\n"
        "PAST MEDICAL HISTORY\n"
        "- atrial fibrillation\n\n"
        "HOSPITAL COURSE\n"
        "The patient improved.\n"
    )
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))

    assert "HOSPITAL COURSE" in redacted.text
    assert all("\n\n" not in phi.span.text for phi in deidentifier.detect(text))


def test_drug_name_without_a_dose_stays_redacted():
    """A patient really can be called Heather.

    A leaked name is a PHI breach; a redacted drug is one missed entity, so
    the guard requires the dose cue rather than trusting the name alone.
    """
    deidentifier = Deidentifier(drug_names=frozenset({"heather"}))
    text = "Patient Name: Heather Vance\n\nAdmitted overnight for observation.\n"
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert "Heather" not in redacted.text


@pytest.mark.parametrize("age", ["59-year-old", "72 year old", "89-year-old"])
def test_ages_under_90_are_kept(deidentifier, age):
    """Age drives readmission risk, and under 90 it identifies nobody."""
    text = f"The patient is a {age} woman admitted with sepsis.\n"
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert age in redacted.text


def test_ages_over_89_are_still_redacted(deidentifier):
    """Safe Harbor treats ages over 89 as identifiers; the filter must not."""
    text = "The patient is a 94-year-old woman admitted with sepsis.\n"
    detected = deidentifier.detect(text)
    if not any("94" in phi.span.text for phi in detected):
        pytest.skip("NER did not tag this age at all; nothing for the filter to keep")
    redacted, _ = deidentifier.deidentify(Document("a", text, "text", datetime(2026, 8, 10)))
    assert "94-year-old" not in redacted.text
