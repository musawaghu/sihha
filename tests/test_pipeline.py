"""End-to-end pipeline tests with a fake model and a small code index.

The load-bearing test is `test_no_original_phi_reaches_the_model`. Every
other safeguard -- the endpoint gate, the DUA settings -- limits *where* text
goes. This asserts *what* text goes: whatever the model is sent, across both
calls, contains none of the identifiers de-identification removed.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from sihha.coding.assign import SelectionOutput
from sihha.coding.lookup import ICD10CM, RXNORM, CodeEntry, CodeIndex
from sihha.config import Settings
from sihha.domain import AssertionStatus, Document, EntityType
from sihha.pipeline.run import Pipeline
from sihha.pipeline.stages.extract import ConditionMention, ExtractionOutput, MedicationMention
from tests.fakes import FakeClient

pytestmark = pytest.mark.filterwarnings("ignore")

PHI = ["Nadia Thornbury", "6088743", "955-84-4578", "(617) 555-0143", "Emeka Villanueva"]
# A surname-first name, checked word by word: half of it leaking is still a leak.
SURNAME_FIRST = ["Vlarnthorpe", "Zzyrmqx"]

NOTE = (
    "Patient Name: Nadia Thornbury\n"
    "MRN: 6088743\n"
    "SSN: 955-84-4578\n"
    "Next of Kin: Vlarnthorpe, Zzyrmqx\n"
    "Phone: (617) 555-0143\n\n"
    "HOSPITAL COURSE\n"
    "Admitted with congestive heart failure. Reviewed by Dr. Emeka Villanueva.\n\n"
    "DISCHARGE MEDICATIONS\n"
    "1. furosemide 40 mg PO daily\n"
)

EXTRACTION = ExtractionOutput(
    medications=[
        MedicationMention(quote="furosemide", name="furosemide", dosage="40 mg",
                          frequency="daily", route="PO", assertion=AssertionStatus.PRESENT)
    ],
    conditions=[
        ConditionMention(quote="congestive heart failure", name="congestive heart failure",
                         assertion=AssertionStatus.PRESENT)
    ],
    lab_findings=[],
    summary="Admitted with congestive heart failure; discharged on furosemide.",
)


@pytest.fixture(scope="module")
def index_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("codes") / "codes.sqlite"
    CodeIndex.build(
        path,
        [
            CodeEntry(RXNORM, "4603", "furosemide", ("furosemide",)),
            CodeEntry(ICD10CM, "I50", "Heart failure",
                      ("Heart failure", "Heart failure, unspecified")),
            CodeEntry(ICD10CM, "I11", "Hypertensive heart disease",
                      ("Hypertensive heart disease with heart failure",)),
        ],
    )
    return path


@pytest.fixture(scope="module")
def client():
    return FakeClient({ExtractionOutput: EXTRACTION,
                       SelectionOutput: SelectionOutput(selections=[{"item": 1, "code": "I50"}])})


@pytest.fixture(scope="module")
def result(index_path, client):
    pipeline = Pipeline.build(Settings(), index_path, client=client)
    document = Document("doc-1", NOTE, "text", datetime(2026, 9, 21))
    return pipeline.run(document), document


def test_no_original_phi_reaches_the_model(result, client):
    _ = result
    assert client.prompts, "the model was never called"
    for system, user in client.prompts:
        for value in PHI + SURNAME_FIRST:
            assert value not in system and value not in user, f"{value!r} was sent to the model"


def test_entities_point_into_the_redacted_text(result):
    (processed, _), _ = result
    assert len(processed.entities) == 2
    for entity in processed.entities:
        assert processed.text[entity.span.start : entity.span.end] == entity.span.text


def test_entities_are_coded(result):
    (processed, _), _ = result
    codes = {e.entity_type: e.concept_code for e in processed.entities}
    assert codes == {EntityType.MEDICATION: "4603", EntityType.CONDITION: "I50"}


def test_surrogate_map_is_returned_not_kept(result):
    """FR-4: the caller encrypts or discards it; the document never carries it."""
    (processed, surrogate_map), _ = result
    assert set(surrogate_map.values()) >= set(PHI)
    assert "Nadia Thornbury" not in repr(processed)


def test_processing_time_is_recorded_without_touching_the_input(result):
    (processed, _), original = result
    assert processed.metadata["processing_seconds"] >= 0
    assert original.metadata == {}
    assert original.text == NOTE
