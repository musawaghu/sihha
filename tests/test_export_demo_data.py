"""The public export: the one step that writes what anyone on the internet reads.

`preview.json` and `cohort.json` are served by the live site. Two things must
hold: nothing but synthetic text is ever exported, and a bad input leaves the
published files exactly as they were rather than half updated.
"""

from __future__ import annotations

import json
import random
import sys

import pytest

from scripts import export_demo_data
from sihha.config import get_settings
from tests.test_readmission import _corpus, _row

pytestmark = pytest.mark.filterwarnings("ignore")

DOCUMENT = {
    "document_id": "doc-1",
    "text": "AAAA AAAA\n\nBBBB CCCC",
    "summary": "A summary.",
    "entities": [
        {"entity_type": "condition", "span": {"start": 0, "end": 4, "text": "AAAA"}},
        {"entity_type": "condition", "span": {"start": 11, "end": 15, "text": "BBBB"}},
    ],
    "phi_spans": [
        {"start": 5, "end": 9, "category": "name"},
        {"start": 11, "end": 15, "category": "name"},
    ],
    "review_items": [],
    "processing_seconds": 1.5,
}


@pytest.fixture(autouse=True)
def fresh_settings():
    # get_settings is cached, so an environment change needs a fresh read.
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def paths(tmp_path):
    """Inputs for a run that would succeed, and where its three outputs go."""
    rng = random.Random(7)
    rows = [
        _row(
            patient_nbr=str(patient),
            number_inpatient=(inpatient := rng.randint(0, 4)),
            time_in_hospital=rng.randint(1, 12),
            diag_1=rng.choice(["428", "250.83", "486", "820"]),
            readmitted="<30" if inpatient >= 3 and rng.random() < 0.8 else "NO",
        )
        for patient in range(150)
    ]
    results = tmp_path / "results.jsonl"
    results.write_text(json.dumps(DOCUMENT) + "\n", encoding="utf-8")
    return {
        "results": results,
        "data": _corpus(tmp_path, rows),
        "out": tmp_path / "demo.json",
        "preview": tmp_path / "preview.json",
        "cohort": tmp_path / "cohort.json",
    }


def export(monkeypatch, paths) -> int:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "export_demo_data.py",
            "--results", str(paths["results"]),
            "--data", str(paths["data"]),
            "--out", str(paths["out"]),
            "--preview-out", str(paths["preview"]),
            "--cohort-out", str(paths["cohort"]),
            "--examples", "3",
        ],
    )
    return export_demo_data.main()


def test_refuses_anything_but_synthetic_text(monkeypatch, paths, capsys):
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "n2c2")
    paths["preview"].write_text("published", encoding="utf-8")

    assert export(monkeypatch, paths) == 2
    assert "refusing to export a n2c2 corpus" in capsys.readouterr().out
    assert paths["preview"].read_text(encoding="utf-8") == "published"
    assert not paths["out"].exists()
    assert not paths["cohort"].exists()


def test_refuses_a_record_stamped_as_real_data_whatever_the_shell_says(
    monkeypatch, paths, capsys
):
    # An n2c2 batch, exported later from a fresh shell that says synthetic.
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "synthetic")
    records = [{**DOCUMENT, "data_source": "synthetic"},
               {**DOCUMENT, "document_id": "doc-2", "data_source": "n2c2"}]
    paths["results"].write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    paths["preview"].write_text("published", encoding="utf-8")

    assert export(monkeypatch, paths) == 2
    assert "doc-2 is n2c2 data" in capsys.readouterr().out
    assert paths["preview"].read_text(encoding="utf-8") == "published"
    assert not paths["out"].exists()
    assert not paths["cohort"].exists()


def test_preview_keeps_only_the_spans_inside_the_cut():
    # 14 characters would end mid-word, so the cut falls back to the section
    # break at 9, and the spans past it go with the text they pointed into.
    landing = export_demo_data.preview(DOCUMENT, characters=14)

    assert landing["text"] == "AAAA AAAA"
    assert landing["entities"] == [DOCUMENT["entities"][0]]
    assert landing["phi_spans"] == [DOCUMENT["phi_spans"][0]]


def test_the_public_files_carry_the_preview_and_the_cohort_but_no_documents(
    monkeypatch, paths
):
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "synthetic")

    assert export(monkeypatch, paths) == 0

    preview = json.loads(paths["preview"].read_text(encoding="utf-8"))
    cohort = json.loads(paths["cohort"].read_text(encoding="utf-8"))
    bundle = json.loads(paths["out"].read_text(encoding="utf-8"))
    assert preview["document"]["text"] == "AAAA AAAA\n\nBBBB CCCC"
    assert preview["provenance"]["corpus"] == "1 synthetic notes"
    assert set(cohort) == {
        "generated_at", "source", "auroc", "pr_auc", "positive_rate",
        "encounters_scored", "drivers", "cohort",
    }
    assert len(cohort["cohort"]) == 3
    assert bundle["documents"] == [DOCUMENT]


def test_an_empty_results_file_changes_no_published_file(monkeypatch, paths):
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "synthetic")
    paths["results"].write_text("", encoding="utf-8")
    for name in ("out", "preview", "cohort"):
        paths[name].write_text("published", encoding="utf-8")

    assert export(monkeypatch, paths) == 2
    for name in ("out", "preview", "cohort"):
        assert paths[name].read_text(encoding="utf-8") == "published"
