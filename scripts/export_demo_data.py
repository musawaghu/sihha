"""CLI: bundle pipeline output and risk-model output into one file for the dashboard.

    python scripts/export_demo_data.py --results data/results/demo.jsonl

Produces `frontend/public/demo.json`: processed documents on one side, the
readmission model on the other.

The two halves come from different corpora and the file says so, because they
are not one flow yet. The pipeline reads notes and emits ICD-10; the risk
model reads the structured ICD-9 features of UCI Diabetes 130. Bridging them
needs the condition-group crosswalk, so until that exists the dashboard shows
a real document and a real scored encounter side by side, never one implied to
produce the other.

Synthetic notes only. A public demo may not serve n2c2, Indiana or client
text, so this script refuses any other data source.

Where this fits: the bridge from a pipeline run to the website. It reads the
results JSONL from `run_pipeline.py`, trains and scores the risk model with
`sihha/ml/readmission.py`, and writes three files to `frontend/public/`:
`preview.json` (the landing page's example note) and `cohort.json` (the risk
cohort), which `Landing.jsx` fetches, plus `demo.json`, the full bundle, which
is gitignored and kept for local checks. `build_bundle()` is shared with
`publish_results.py`, which sends the same bundle to the private dashboard.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.config import get_settings  # noqa: E402
from sihha.ml.readmission import (  # noqa: E402
    attributions,
    evaluate,
    explain_encounter,
    load_dataset,
    split,
    train,
)

# Column names as a clinician would read them. Presentation only -- the model
# and its tests speak the corpus's own names.
_READABLE = {
    "number_inpatient": "Prior inpatient admissions",
    "discharge_disposition_id": "Discharge disposition",
    "diag_1_group": "Primary diagnosis group",
    "diag_2_group": "Secondary diagnosis group",
    "diag_3_group": "Third diagnosis group",
    "number_diagnoses": "Number of diagnoses",
    "medical_specialty": "Admitting specialty",
    "diabetesMed": "On diabetes medication",
    "num_medications": "Medications given",
    "num_lab_procedures": "Lab procedures",
    "num_procedures": "Procedures",
    "time_in_hospital": "Days in hospital",
    "number_outpatient": "Prior outpatient visits",
    "number_emergency": "Prior emergency visits",
    "age": "Age band",
    "race": "Race",
    "gender": "Gender",
    "admission_type_id": "Admission type",
    "admission_source_id": "Admission source",
    "max_glu_serum": "Glucose serum test",
    "A1Cresult": "A1c result",
    "change": "Medication changed",
    "insulin": "Insulin",
    "metformin": "Metformin",
}

# Discharge disposition ids the dashboard would otherwise show as bare
# numbers. From IDS_mapping.csv, shortened.
_DISPOSITION = {
    "1": "Discharged home",
    "2": "Transferred to another hospital",
    "3": "Transferred to a skilled nursing facility",
    "4": "Transferred to an intermediate care facility",
    "5": "Transferred to another inpatient institution",
    "6": "Home with home health service",
    "7": "Left against medical advice",
    "8": "Home under care of a home IV provider",
    "18": "Not mapped",
    "22": "Transferred to rehabilitation",
    "25": "Not billed",
}


def readable(feature: str, value: object) -> str:
    """The value as a person would read it, not as the corpus stores it."""
    text = str(value)
    if feature == "discharge_disposition_id":
        return _DISPOSITION.get(text, f"Disposition {text}")
    if feature == "diabetesMed" or feature == "change":
        return {"Yes": "Yes", "No": "No", "Ch": "Changed"}.get(text, text)
    if text == "?":
        return "Not recorded"
    return text


def risk_section(data_path: Path, seed: int, examples: int) -> dict:
    """Train the risk model and return its scores, top drivers and an example cohort."""
    # Step 1: train on the training patients, score the held-out ones.
    dataset = load_dataset(data_path)
    train_set, test_set = split(dataset, seed=seed)
    model = train(train_set, seed=seed)
    scores = evaluate(model, test_set)
    predicted = model.predict(test_set)

    # A cohort spread across the whole range of scores, shown highest first --
    # a triage list is only honest if the quiet admissions are in it too.
    # Evenly spaced percentiles rather than the top N, which would imply the
    # model finds a ward full of high-risk patients.
    # Step 2: pick the example admissions to show.
    order = predicted.argsort()
    last = len(order) - 1
    positions = [int(order[round(i * last / (examples - 1))]) for i in range(examples)]
    positions.sort(key=lambda p: -predicted[p])

    # Step 3: everything the cohort table and its explanations display.
    return {
        "source": "UCI Diabetes 130-US Hospitals (CC BY 4.0), held-out patients",
        "auroc": round(scores.auroc, 3),
        "pr_auc": round(scores.pr_auc, 3),
        "positive_rate": round(scores.positive_rate, 3),
        "encounters_scored": scores.encounters,
        "drivers": [
            {"feature": _READABLE.get(name, name), "mean_abs_shap": round(float(value), 4)}
            for name, value in attributions(model, test_set, seed=seed).head(8).items()
        ],
        "cohort": [
            {
                "label": f"Admission {index + 1:02d}",
                # The columns a triage row is scanned by, straight from the
                # encounter: no invented patient names, no invented identifiers.
                "summary": {
                    "diagnosis": str(test_set.features["diag_1_group"].iloc[position]).title(),
                    # The corpus writes age bands as "[60-70)".
                    "age": str(test_set.features["age"].iloc[position])
                    .strip("[)")
                    .replace("-", "–"),
                    "days": int(test_set.features["time_in_hospital"].iloc[position]),
                    "prior_admissions": int(test_set.features["number_inpatient"].iloc[position]),
                    "disposition": readable(
                        "discharge_disposition_id",
                        test_set.features["discharge_disposition_id"].iloc[position],
                    ),
                },
                "probability": round(float(predicted[position]), 4),
                "readmitted": bool(test_set.labels.iloc[position]),
                "contributions": [
                    {
                        "feature": _READABLE.get(row.feature, row.feature),
                        "value": readable(row.feature, row.value),
                        "contribution": round(float(row.contribution), 4),
                    }
                    for row in explain_encounter(model, test_set, position)
                    .head(5)
                    .itertuples()
                ],
            }
            for index, position in enumerate(positions)
        ],
    }


def preview(document: dict, characters: int) -> dict:
    """One short document for the public landing page.

    The landing page is served to anyone; the dashboard is not. Trimming here
    keeps the public payload small and means the full batch does not have to
    be published to show what the pipeline does.
    """
    text = document["text"][:characters]
    cut = text.rfind("\n\n")  # end on a section break, not mid-sentence
    if cut > characters // 2:
        text = text[:cut]

    return {
        "document_id": document["document_id"],
        "text": text,
        "summary": document["summary"],
        "entities": [e for e in document["entities"] if e["span"]["end"] <= len(text)],
        "phi_spans": [p for p in document["phi_spans"] if p["end"] <= len(text)],
        "processing_seconds": document["processing_seconds"],
    }


def build_bundle(
    documents: list[dict], data: Path, *, corpus: str, model: str, seed: int, examples: int
) -> dict:
    """The dashboard's bundle: processed documents beside the scored risk cohort.

    Shared with scripts/publish_results.py, which sends the same bundle to the
    private dashboard; this script writes it locally for the public pages.
    """
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        # The dashboard footer states what produced the page: this system is
        # meant to be auditable, so a screenshot has to carry its own origin.
        "provenance": {
            "model": model,
            "corpus": corpus,
            "risk_corpus": "UCI Diabetes 130 (CC BY 4.0)",
        },
        "documents": documents,
        "risk": risk_section(data, seed, examples),
    }


def main() -> int:
    """Check the results are synthetic, then write the website's data files."""
    # Step 1: read the command-line options.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("data/results/demo.jsonl"))
    parser.add_argument("--data", type=Path, default=Path("data/diabetic_data.csv"))
    parser.add_argument("--out", type=Path, default=Path("frontend/public/demo.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--examples", type=int, default=10)
    parser.add_argument("--model", default="MedGemma 1.5 4B (Q8)")
    parser.add_argument("--preview-out", type=Path, default=Path("frontend/public/preview.json"))
    parser.add_argument("--cohort-out", type=Path, default=Path("frontend/public/cohort.json"))
    parser.add_argument("--preview-chars", type=int, default=1100)
    args = parser.parse_args()

    # Step 2: refuse anything but synthetic data, by the shell setting and by
    # each record's stamp.
    source = get_settings().data_source.value
    if source != "synthetic":
        print(f"refusing to export a {source} corpus: a demo serves synthetic text only")
        return 2

    for path in (args.results, args.data):
        if not path.exists():
            print(f"not found: {path}", file=sys.stderr)
            return 2

    documents = [json.loads(line) for line in args.results.read_text(encoding="utf-8").splitlines()]
    if not documents:
        print(f"no documents in {args.results}", file=sys.stderr)
        return 2
    # run_pipeline.py stamps each record with the source it ran under, so a
    # batch over real data can't go out through a shell that says synthetic.
    # Records from before the stamp existed rely on the shell check above.
    for document in documents:
        stamped = document.get("data_source", "synthetic")
        if stamped != "synthetic":
            print(
                f"refusing to export: {document['document_id']} is {stamped} data, "
                "and a demo serves synthetic text only"
            )
            return 2

    # Step 3: build the full bundle, then cut the two public files from it.
    bundle = build_bundle(
        documents, args.data, corpus=f"{len(documents)} synthetic notes",
        model=args.model, seed=args.seed, examples=args.examples,
    )
    landing = {
        "generated_at": bundle["generated_at"],
        "provenance": bundle["provenance"],
        "document": preview(documents[0], args.preview_chars),
    }
    # The cohort is model output over a public dataset, so it can be served to
    # anyone. It travels separately from the documents, which stay behind the
    # sign-in that does not exist yet.
    cohort = {
        "generated_at": bundle["generated_at"],
        **{k: bundle["risk"][k] for k in ("source", "auroc", "pr_auc", "positive_rate",
                                          "encounters_scored", "drivers", "cohort")},
    }

    # Nothing is written until all three are built: a failure above leaves the
    # published files as they were, never one updated and two stale.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    kb = args.out.stat().st_size / 1024
    print(f"wrote {args.out} — {len(documents)} documents, {kb:.0f} KB")

    args.preview_out.write_text(json.dumps(landing, indent=1), encoding="utf-8")
    print(f"wrote {args.preview_out} — {args.preview_out.stat().st_size / 1024:.0f} KB")

    args.cohort_out.write_text(json.dumps(cohort, indent=1), encoding="utf-8")
    print(f"wrote {args.cohort_out} — {args.cohort_out.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
