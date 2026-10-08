"""30-day readmission risk from coded features (FR-13, FR-17).

Trains on UCI Diabetes 130-US Hospitals: 101,766 inpatient encounters from 130
US hospitals, 1999-2008, every one a diabetic admission. CC BY 4.0.

This model deliberately stays classical. The SLM reads text; this reads codes.
A generative score would be neither calibrated nor attributable, and SHAP needs
named feature dimensions to attribute to.

Three properties of the corpus decide how it must be handled, each of which
quietly inflates the score if ignored:

* **Patients recur.** 71,518 patients hold 101,766 encounters, so a random
  split by encounter trains and tests on the same person. Splitting is by
  patient.
* **Some encounters cannot be readmitted.** The patient died or went to
  hospice. Keeping them teaches the model that "discharged to hospice" means
  "no readmission", which is true and useless.
* **`readmitted` has three values.** `<30` is the target; `>30` and `NO` are
  both negatives, because a readmission at 40 days does not count against a
  30-day measure.

Diagnoses arrive as **ICD-9** here, while the extraction pipeline produces
ICD-10. ICD-9 is collapsed to nine condition groups -- see `icd9_group`.
Mapping ICD-10 onto the same groups is planned but not built yet; it is what
will make a model trained here usable on notes.

Where this fits: separate from the note pipeline -- nothing in
`pipeline/` calls it yet. `scripts/export_demo_data.py` trains and scores it
for the website's risk cohort, and `eval/model_eval.py` measures it against
the AUROC gate. Order of use: `load_dataset` -> `split` -> `train` ->
`evaluate`, then `attributions` and `explain_encounter` for the reasons.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

# Discharge dispositions where a 30-day readmission is impossible: expired
# (11, 19, 20, 21) and hospice (13, 14). IDS_mapping.csv holds the full list.
_NO_READMISSION_POSSIBLE = frozenset({"11", "13", "14", "19", "20", "21"})

# Counts and durations. All are complete in this corpus -- no imputation.
NUMERIC_FEATURES = (
    "time_in_hospital",
    "num_lab_procedures",
    "num_procedures",
    "num_medications",
    "number_outpatient",
    "number_emergency",
    "number_inpatient",
    "number_diagnoses",
)

# "?" is kept as its own level rather than imputed: a missing medical specialty
# is itself informative, and inventing a value would launder that away.
CATEGORICAL_FEATURES = (
    "race",
    "gender",
    "age",
    "admission_type_id",
    "admission_source_id",
    "discharge_disposition_id",
    "medical_specialty",
    "max_glu_serum",
    "A1Cresult",
    "change",
    "diabetesMed",
    "insulin",
    "metformin",
    "diag_1_group",
    "diag_2_group",
    "diag_3_group",
)

# Dropped on purpose: `weight` is 97% missing; `payer_code` is billing, not
# clinical, and would let insurance stand in for care; `encounter_id` and
# `patient_nbr` are identifiers. The other 21 drug columns are near-constant
# ("No" for almost every encounter) and only crowd the SHAP output -- insulin
# and metformin carry the signal, with `change` and `diabetesMed` summarising
# the rest.


@dataclass(frozen=True)
class Dataset:
    """Features, labels and the patient each row belongs to."""

    features: pd.DataFrame
    labels: pd.Series
    patients: pd.Series

    def __len__(self) -> int:
        """The number of encounters."""
        return len(self.labels)

    @property
    def positive_rate(self) -> float:
        """The share of encounters readmitted within 30 days."""
        return float(self.labels.mean())


@dataclass(frozen=True)
class RiskModel:
    """A fitted classifier and the one-hot columns it was trained on.

    The columns travel with the model because a batch that happens to contain
    no Trauma Center admission would otherwise produce a narrower matrix and
    silently misalign every feature after it.

    Categories are one-hot rather than passed to the learner as native
    categoricals. That costs ~0.003 AUROC and buys exact SHAP: with native
    categoricals the attributions do not reconstruct the model's own output
    (off by 3.7 in log-odds when measured), which would make the dashboard
    confidently wrong. Contributions are summed back per source feature, so
    explanations still read as "discharge_disposition_id", not as 25 dummies.
    """

    classifier: HistGradientBoostingClassifier
    columns: pd.Index

    def matrix(self, features: pd.DataFrame) -> pd.DataFrame:
        """One-hot `features`, aligned to the columns seen in training."""
        encoded = pd.get_dummies(features, columns=list(CATEGORICAL_FEATURES), dtype=np.float64)
        return encoded.reindex(columns=self.columns, fill_value=0.0)

    def predict(self, dataset: Dataset) -> np.ndarray:
        """Probability of readmission within 30 days, per encounter."""
        return self.classifier.predict_proba(self.matrix(dataset.features))[:, 1]


@dataclass(frozen=True)
class Scores:
    """How well a fitted model separates readmissions from the rest."""

    auroc: float
    pr_auc: float
    positive_rate: float
    encounters: int

    @property
    def lift(self) -> float:
        """PR-AUC over the positive rate: 1.0 means no better than guessing."""
        return self.pr_auc / self.positive_rate


def icd9_group(code: str) -> str:
    """Collapse an ICD-9 diagnosis to one of nine condition groups.

    The grouping is Strack et al. (2014), the paper that published this
    corpus, so results stay comparable to its baselines. V and E codes carry
    no numeric range and fall to "other".

    ICD-10 is meant to collapse to these same nine groups by its own category
    ranges, which will be the bridge between a model trained on this corpus and
    codes produced by the extraction pipeline. That grouping is not built yet.
    """
    try:
        number = float(code)
    except (TypeError, ValueError):
        return "other"  # "?", V-codes, E-codes

    if 250 <= number < 251:
        return "diabetes"
    if 390 <= number < 460 or int(number) == 785:
        return "circulatory"
    if 460 <= number < 520 or int(number) == 786:
        return "respiratory"
    if 520 <= number < 580 or int(number) == 787:
        return "digestive"
    if 580 <= number < 630 or int(number) == 788:
        return "genitourinary"
    if 140 <= number < 240:
        return "neoplasms"
    if 710 <= number < 740:
        return "musculoskeletal"
    if 800 <= number < 1000:
        return "injury"
    return "other"


def load_dataset(path: Path) -> Dataset:
    """Read `diabetic_data.csv` and build the modelling frame."""
    frame = pd.read_csv(path, dtype=str)

    # Step 1: drop encounters that could never be readmitted (death, hospice).
    keep = ~frame["discharge_disposition_id"].isin(_NO_READMISSION_POSSIBLE)
    frame = frame[keep].copy()

    # Step 2: collapse each diagnosis code to its condition group.
    for column in ("diag_1", "diag_2", "diag_3"):
        frame[f"{column}_group"] = frame[column].map(icd9_group)

    # Step 3: keep only the chosen features, typed as numbers or categories,
    # and label each encounter 1 if readmitted within 30 days.
    features = pd.DataFrame(index=frame.index)
    for column in NUMERIC_FEATURES:
        features[column] = pd.to_numeric(frame[column])
    for column in CATEGORICAL_FEATURES:
        features[column] = frame[column].astype("category")

    return Dataset(
        features=features,
        labels=(frame["readmitted"] == "<30").astype(int),
        patients=frame["patient_nbr"],
    )


def split(dataset: Dataset, *, test_size: float = 0.2, seed: int = 42) -> tuple[Dataset, Dataset]:
    """Hold out whole patients, never single encounters.

    A patient with three admissions would otherwise appear on both sides of
    the split, and the model would be scored on people it had already seen.
    """
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(splitter.split(dataset.features, groups=dataset.patients))
    return _subset(dataset, train_idx), _subset(dataset, test_idx)


def train(dataset: Dataset, *, seed: int = 42, max_iter: int = 300) -> RiskModel:
    """Fit the risk model on one-hot encoded features."""
    # Each category becomes its own 0/1 column ("age_[60-70)", "age_[70-80)", ...).
    encoded = pd.get_dummies(
        dataset.features, columns=list(CATEGORICAL_FEATURES), dtype=np.float64
    )
    # Gradient-boosted trees; 10% of the training rows are held back to decide
    # when adding trees stops helping.
    classifier = HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_iter=max_iter,
        early_stopping=True,
        validation_fraction=0.1,
        random_state=seed,
    )
    classifier.fit(encoded, dataset.labels)
    return RiskModel(classifier=classifier, columns=encoded.columns)


def evaluate(model: RiskModel, dataset: Dataset) -> Scores:
    """Score a fitted model on held-out encounters.

    AUROC is the gate. PR-AUC is reported beside it because positives are only
    ~11% of encounters, and AUROC flatters a model on imbalanced data.
    """
    predicted = model.predict(dataset)
    return Scores(
        auroc=float(roc_auc_score(dataset.labels, predicted)),
        pr_auc=float(average_precision_score(dataset.labels, predicted)),
        positive_rate=dataset.positive_rate,
        encounters=len(dataset),
    )


def attributions(
    model: RiskModel, dataset: Dataset, *, limit: int = 2000, seed: int = 42
) -> pd.Series:
    """Mean |SHAP| per source feature, largest first.

    Sampled because SHAP costs grow with rows and the ranking is stable well
    before the full test set is used.
    """
    import shap  # a heavy dependency, and only explanations need it

    sample = model.matrix(dataset.features).sample(
        min(limit, len(dataset)), random_state=seed
    )
    values = np.abs(shap.TreeExplainer(model.classifier).shap_values(sample))
    per_dummy = pd.Series(values.mean(axis=0), index=sample.columns)
    return per_dummy.groupby(_source_features(sample.columns)).sum().sort_values(ascending=False)


def explain_encounter(model: RiskModel, dataset: Dataset, position: int) -> pd.DataFrame:
    """Per-feature contribution for one encounter, as the dashboard shows it.

    SHAP values are additive in log-odds: the base value plus every
    contribution equals the model's own output for that encounter (FR-17).
    `evaluate`'s sibling test asserts that, because an attribution that does
    not reconstruct the score is decoration, not an explanation.
    """
    import shap

    row = model.matrix(dataset.features.iloc[[position]])
    values = shap.TreeExplainer(model.classifier).shap_values(row)[0]
    contributions = (
        pd.Series(values, index=row.columns).groupby(_source_features(row.columns)).sum()
    )
    readable = dataset.features.iloc[position]
    return pd.DataFrame(
        {
            "feature": contributions.index,
            "value": [readable[f] for f in contributions.index],
            "contribution": contributions.to_numpy(),
        }
    ).sort_values("contribution", key=abs, ascending=False, ignore_index=True)


def _source_features(columns: pd.Index) -> list[str]:
    """Map each one-hot column back to the feature it came from.

    `get_dummies` writes "<feature>_<level>", and levels can themselves hold
    underscores, so the longest matching prefix wins.
    """
    sources = []
    for column in columns:
        matches = [f for f in CATEGORICAL_FEATURES if column.startswith(f + "_")]
        sources.append(max(matches, key=len) if matches else column)
    return sources


def _subset(dataset: Dataset, positions: np.ndarray) -> Dataset:
    """The rows of `dataset` at `positions`, with features, labels and patients kept aligned."""
    return Dataset(
        features=dataset.features.iloc[positions],
        labels=dataset.labels.iloc[positions],
        patients=dataset.patients.iloc[positions],
    )
