"""Readmission model: label definition, the patient-level split, and SHAP.

The corpus itself is not in the repo, so these build a small frame with the
same shape. What is tested is the handling that silently inflates AUROC when
it is wrong.
"""

from __future__ import annotations

import csv
import random

import pytest

from sihha.ml.readmission import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    attributions,
    evaluate,
    explain_encounter,
    icd9_group,
    load_dataset,
    split,
    train,
)

# Every column load_dataset reads, minus the three it derives itself.
_COLUMNS = (
    "patient_nbr",
    "readmitted",
    "diag_1",
    "diag_2",
    "diag_3",
    *NUMERIC_FEATURES,
    *(c for c in CATEGORICAL_FEATURES if not c.endswith("_group")),
)


def _row(**overrides) -> dict[str, str]:
    row = dict.fromkeys(_COLUMNS, "1")
    row.update(
        patient_nbr="100",
        readmitted="NO",
        diag_1="428",
        diag_2="250.83",
        diag_3="?",
        race="Caucasian",
        gender="Female",
        age="[70-80)",
        discharge_disposition_id="1",
        medical_specialty="?",
        max_glu_serum="None",
        A1Cresult="None",
        change="No",
        diabetesMed="Yes",
        insulin="Steady",
        metformin="No",
    )
    row.update({k: str(v) for k, v in overrides.items()})
    return row


def _corpus(tmp_path, rows):
    path = tmp_path / "diabetic_data.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.mark.parametrize(
    ("code", "group"),
    [
        ("250.83", "diabetes"),
        ("428", "circulatory"),
        ("786", "respiratory"),
        ("008", "other"),
        ("V57", "other"),  # no numeric range
        ("?", "other"),  # missing
        ("197", "neoplasms"),
        ("850", "injury"),
    ],
)
def test_icd9_codes_collapse_to_condition_groups(code, group):
    assert icd9_group(code) == group


def test_encounters_that_cannot_be_readmitted_are_dropped(tmp_path):
    """A patient who died cannot come back, and teaching that is worthless."""
    path = _corpus(
        tmp_path,
        [
            _row(patient_nbr="1", discharge_disposition_id="1"),
            _row(patient_nbr="2", discharge_disposition_id="11"),  # expired
            _row(patient_nbr="3", discharge_disposition_id="13"),  # hospice
        ],
    )
    dataset = load_dataset(path)
    assert len(dataset) == 1
    assert list(dataset.patients) == ["1"]


def test_only_readmission_within_thirty_days_is_positive(tmp_path):
    """A readmission at 40 days does not count against a 30-day measure."""
    path = _corpus(
        tmp_path,
        [
            _row(patient_nbr="1", readmitted="<30"),
            _row(patient_nbr="2", readmitted=">30"),
            _row(patient_nbr="3", readmitted="NO"),
        ],
    )
    assert list(load_dataset(path).labels) == [1, 0, 0]


def test_a_patient_never_lands_on_both_sides_of_the_split(tmp_path):
    """Splitting by encounter would score the model on people it trained on."""
    rows = []
    for patient in range(40):
        for _ in range(3):  # every patient has repeat admissions
            rows.append(_row(patient_nbr=str(patient), readmitted="<30" if patient % 3 else "NO"))
    dataset = load_dataset(_corpus(tmp_path, rows))
    train_set, test_set = split(dataset, test_size=0.3)

    assert not set(train_set.patients) & set(test_set.patients)
    assert len(train_set) + len(test_set) == len(dataset)


def _trained(tmp_path):
    rng = random.Random(7)
    rows = []
    for patient in range(150):
        inpatient = rng.randint(0, 4)
        rows.append(
            _row(
                patient_nbr=str(patient),
                number_inpatient=inpatient,
                time_in_hospital=rng.randint(1, 12),
                num_medications=rng.randint(1, 30),
                diag_1=rng.choice(["428", "250.83", "486", "820"]),
                # readmission correlates with prior admissions, so the model
                # has something real to find
                readmitted="<30" if inpatient >= 3 and rng.random() < 0.8 else "NO",
            )
        )
    dataset = load_dataset(_corpus(tmp_path, rows))
    return dataset, train(dataset, max_iter=25)


def test_shap_contributions_reconstruct_the_score(tmp_path):
    """An attribution that does not sum to the prediction is decoration.

    This is the check that caught passing pandas categoricals straight to the
    learner: the values looked plausible and were wrong by 3.7 in log-odds.
    """
    dataset, model = _trained(tmp_path)
    import shap

    rows = model.matrix(dataset.features.iloc[:20])
    explainer = shap.TreeExplainer(model.classifier)
    reconstructed = explainer.shap_values(rows).sum(axis=1) + explainer.expected_value
    assert reconstructed == pytest.approx(model.classifier.decision_function(rows), abs=1e-6)


def test_explanations_name_source_features_not_dummy_columns(tmp_path):
    """A clinician reads "diag_1_group", never "diag_1_group_circulatory"."""
    dataset, model = _trained(tmp_path)
    explained = explain_encounter(model, dataset, 0)

    assert set(explained["feature"]) <= set(NUMERIC_FEATURES) | set(CATEGORICAL_FEATURES)
    assert explained.loc[explained["feature"] == "diag_1_group", "value"].iloc[0] in {
        "circulatory",
        "diabetes",
        "respiratory",
        "injury",
    }
    assert set(attributions(model, dataset).index) <= set(explained["feature"])


def test_evaluate_reports_the_held_out_positive_rate(tmp_path):
    dataset, model = _trained(tmp_path)
    scores = evaluate(model, dataset)

    assert 0.0 <= scores.auroc <= 1.0
    assert scores.encounters == len(dataset)
    assert scores.positive_rate == pytest.approx(dataset.labels.mean())
