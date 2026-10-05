"""The Brazilian sepsis set: its converter and its no-gold check.

The real notes never appear here. Every workbook and results file is built in
a temporary folder from invented text, and the check's one promise, that
stdout carries counts and never note text, is tested with a sentinel string.
"""

from __future__ import annotations

import json
import sys

import pytest
from openpyxl import Workbook

from eval import sepsis_br_check
from scripts import convert_sepsis_br

SENTINEL = "Zzyrmqx Vlarnthorpe"
NOTE = f"Patient Name: {SENTINEL}\nAdmitted with urosepsis, started on ceftriaxone.\n"


def _workbook(path, texts):
    """The Dataverse layout: a titled code sheet and a notes sheet with no ID column."""
    book = Workbook()
    codes = book.active
    codes.title = "ICD Codes"
    codes.append(["International Classification of Diseases 10a. revision, subcategory"])
    codes.append([None])
    codes.append(["CID Subcategory", "Subcat Description", "Translated Subcat Description"])
    codes.append(["A419", "Septicemia nao especificada", "Unspecified septicemia"])
    codes.append(["P360", "Septicemia do recem-nascido", "Septicemia of the newborn"])
    notes = book.create_sheet("annotated_dataset")
    notes.append(["discharge_summary", "outcome", "translated discharge_summary"])
    for text in texts:
        notes.append(["texto", "alta", text])
    book.save(path)
    return path


def test_the_converter_keeps_the_english_text_and_numbers_rows_by_position(tmp_path):
    xlsx = _workbook(tmp_path / "set.xlsx", ["first note", "", "third note"])

    records, codes, skipped = convert_sepsis_br.convert(xlsx)

    # An empty row is skipped but still uses up its number, so an ID always
    # points back to the same spreadsheet row.
    assert records == [
        {"document_id": "sepsis-br-001", "text": "first note"},
        {"document_id": "sepsis-br-003", "text": "third note"},
    ]
    assert codes == ["A419", "P360"]
    assert skipped == 1


def test_the_converter_names_the_column_it_could_not_find(tmp_path):
    book = Workbook()
    book.active.title = "ICD Codes"
    book.create_sheet("annotated_dataset").append(["discharge_summary"])
    book.save(tmp_path / "set.xlsx")

    with pytest.raises(ValueError, match="translated discharge_summary"):
        convert_sepsis_br.convert(tmp_path / "set.xlsx")


@pytest.mark.parametrize(
    "entity, expected",
    [
        ({"entity_type": "condition", "concept_code": "A41", "vocabulary_id": "ICD10CM",
          "normalized_name": "bacteremia", "span": {"text": "bacteremia"}}, (True, False)),
        ({"entity_type": "condition", "concept_code": None, "vocabulary_id": None,
          "normalized_name": "urosepsis", "span": {"text": "urosepsis"}}, (False, True)),
        ({"entity_type": "condition", "concept_code": "R65", "vocabulary_id": "ICD10CM",
          "normalized_name": "shock", "span": {"text": "septic shock"}}, (False, True)),
        ({"entity_type": "condition", "concept_code": "A41", "vocabulary_id": "ICD10CM",
          "normalized_name": "Septicemia", "span": {"text": "septicemia"}}, (True, True)),
        # "Aseptic" means sterile: the opposite finding.
        ({"entity_type": "condition", "concept_code": "G03", "vocabulary_id": "ICD10CM",
          "normalized_name": "aseptic meningitis", "span": {"text": "aseptic meningitis"}},
         (False, False)),
        # A medication is never a sepsis finding, whatever its name.
        ({"entity_type": "medication", "concept_code": "A41", "vocabulary_id": "RxNorm",
          "normalized_name": "sepsis kit", "span": {"text": "sepsis kit"}}, (False, False)),
    ],
    ids=["code", "urosepsis", "septic-shock", "both", "aseptic", "medication"],
)
def test_sepsis_is_matched_by_category_code_or_by_name(entity, expected):
    assert sepsis_br_check.sepsis_match(entity, {"A41", "P36"}) == expected


def test_the_check_prints_counts_and_never_note_text(tmp_path, monkeypatch, capsys):
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(json.dumps({"document_id": "sepsis-br-001", "text": NOTE}) + "\n",
                      encoding="utf-8")
    codes = tmp_path / "codes.txt"
    codes.write_text("A419\n", encoding="utf-8")
    results = tmp_path / "results.jsonl"
    results.write_text(json.dumps({
        "document_id": "sepsis-br-001", "data_source": "sepsis_br", "text": NOTE,
        "summary": f"{SENTINEL} had urosepsis.",
        "entities": [{"entity_type": "condition", "assertion": "present", "concept_code": "A41",
                      "vocabulary_id": "ICD10CM", "normalized_name": "Other sepsis",
                      "span": {"start": 0, "end": 9, "text": "urosepsis"}}],
        "phi_spans": [], "review_items": [{"reason": "uncoded", "detail": SENTINEL}],
        "processing_seconds": 12.5,
    }) + "\n", encoding="utf-8")
    examples = tmp_path / "results" / "deid.tsv"
    monkeypatch.setattr(sys, "argv", [
        "sepsis_br_check.py", "--corpus", str(corpus), "--codes", str(codes),
        "--results", str(results), "--index", str(tmp_path / "no-index.sqlite"),
        "--examples-out", str(examples),
    ])

    assert sepsis_br_check.main() == 0

    printed = capsys.readouterr().out
    assert SENTINEL not in printed and "urosepsis" not in printed
    assert "by code   present only: 1/1 (100%)" in printed
    assert "notes with at least one detection: 1/1 (100%)" in printed
    # The strings behind the de-ID counts are where a reviewer can find them.
    assert SENTINEL in examples.read_text(encoding="utf-8")
