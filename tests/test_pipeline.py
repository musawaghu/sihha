"""End-to-end pipeline tests with a fake model and a small code index.

The load-bearing test is `test_no_original_phi_reaches_the_model`. Every
other safeguard -- the endpoint gate, the DUA settings -- limits *where* text
goes. This asserts *what* text goes: whatever the model is sent, across both
calls, contains none of the identifiers de-identification removed.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from scripts import export_demo_data, run_pipeline
from sihha.coding.assign import SelectionOutput
from sihha.coding.lookup import ICD10CM, RXNORM, CodeEntry, CodeIndex
from sihha.config import DataSource, Settings, get_settings
from sihha.domain import AssertionStatus, Document, EntityType
from sihha.pipeline.run import Pipeline
from sihha.pipeline.stages.extract import (
    ConditionMention,
    ConditionsOutput,
    LabFindingsOutput,
    MedicationMention,
    MedicationsOutput,
    SummaryOutput,
)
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

# What the faked model returns for each extraction call: one per list, then the summary.
EXTRACTION = {
    MedicationsOutput: MedicationsOutput(medications=[
        MedicationMention(quote="furosemide", name="furosemide", dosage="40 mg",
                          frequency="daily", route="PO", assertion=AssertionStatus.PRESENT)
    ]),
    ConditionsOutput: ConditionsOutput(conditions=[
        ConditionMention(quote="congestive heart failure", name="congestive heart failure",
                         assertion=AssertionStatus.PRESENT)
    ]),
    LabFindingsOutput: LabFindingsOutput(lab_findings=[]),
    SummaryOutput: SummaryOutput(
        summary="Admitted with congestive heart failure; discharged on furosemide."
    ),
}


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
    return FakeClient({**EXTRACTION,
                       SelectionOutput: SelectionOutput(selections=[{"item": 1, "code": "I50"}])})


@pytest.fixture(scope="module")
def result(index_path, client):
    pipeline = Pipeline.build(Settings(), index_path, client=client)
    document = Document("doc-1", NOTE, "text", datetime(2026, 9, 21))
    return pipeline.run(document), document


def test_the_pipeline_will_not_build_for_real_data_on_the_public_salt(
    monkeypatch, index_path, client
):
    monkeypatch.delenv("SIHHA_DEID_SALT", raising=False)
    settings = Settings(data_source=DataSource.N2C2, _env_file=None)
    with pytest.raises(ValueError, match="SIHHA_DEID_SALT"):
        Pipeline.build(settings, index_path, client=client)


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


# --- The batch writer (scripts/run_pipeline.py) ------------------------------
# Its output is what the export publishes, so what it writes is tested, not
# just what the pipeline returns in memory.

RECORD_KEYS = {
    "document_id", "data_source", "text", "summary", "entities", "phi_spans",
    "review_items", "processing_seconds",
}


def test_a_written_record_carries_no_original_phi_and_its_spans_line_up(result):
    (processed, surrogate_map), _ = result
    line = json.dumps(run_pipeline.serialise(processed, "synthetic"), default=str)

    for value in PHI + SURNAME_FIRST:
        assert value not in line, f"{value!r} was written to the results"
    record = json.loads(line)
    assert set(record) == RECORD_KEYS
    for entity in record["entities"]:
        span = entity["span"]
        assert record["text"][span["start"] : span["end"]] == span["text"]
    for phi in record["phi_spans"]:
        assert record["text"][phi["start"] : phi["end"]] in surrogate_map
    # The export reads these records: pin the contract between the two scripts.
    assert record["text"].startswith(export_demo_data.preview(record, 80)["text"])


def _run_batch(monkeypatch, index_path, client, corpus, out) -> int:
    build = Pipeline.build
    monkeypatch.setattr(
        Pipeline, "build", lambda settings, _index: build(settings, index_path, client=client)
    )
    monkeypatch.setattr(sys, "argv", ["run_pipeline.py", "--input", str(corpus), "--out", str(out)])
    return run_pipeline.main()


def _corpus(tmp_path: Path, records: list[dict]) -> Path:
    path = tmp_path / "corpus.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def test_the_batch_skips_and_counts_a_document_it_cannot_read(
    monkeypatch, tmp_path, index_path, client, capsys
):
    corpus = _corpus(
        tmp_path,
        [
            {"document_id": "a", "text": NOTE},
            {"document_id": "b", "text": "   "},
            {"document_id": "c", "text": NOTE},
        ],
    )
    out = tmp_path / "results.jsonl"

    assert _run_batch(monkeypatch, index_path, client, corpus, out) == 0
    written = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["document_id"] for r in written] == ["a", "c"]
    printed = capsys.readouterr().out
    assert "Wrote 2 documents" in printed
    assert "(1 rejected)" in printed


def test_every_record_is_stamped_with_the_source_it_was_run_under(
    monkeypatch, tmp_path, index_path, client
):
    # The export decides what may go public from this stamp, not from
    # whichever shell it happens to run in.
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "n2c2")
    monkeypatch.setenv("SIHHA_DEID_SALT", "a-private-salt")
    get_settings.cache_clear()
    corpus = _corpus(tmp_path, [{"document_id": "a", "text": NOTE}])
    out = tmp_path / "results.jsonl"
    try:
        assert _run_batch(monkeypatch, index_path, client, corpus, out) == 0
    finally:
        get_settings.cache_clear()
    written = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["data_source"] for r in written] == ["n2c2"]


def test_a_malformed_record_leaves_the_previous_results_intact(
    monkeypatch, tmp_path, index_path, client
):
    corpus = _corpus(tmp_path, [{"document_id": "a", "text": NOTE}, {"document_id": "d"}])
    out = tmp_path / "results.jsonl"
    out.write_text("previous run\n", encoding="utf-8")

    with pytest.raises(KeyError):
        _run_batch(monkeypatch, index_path, client, corpus, out)
    assert out.read_text(encoding="utf-8") == "previous run\n"
