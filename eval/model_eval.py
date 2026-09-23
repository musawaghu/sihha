"""Readmission model evaluation: AUROC against the gate, with SHAP attributions.

    python eval/model_eval.py --data data/diabetic_data.csv

Trains on UCI Diabetes 130-US Hospitals and scores held-out patients. The gate
is AUROC >= 0.66, set against the 0.667 XGBoost baseline published with the
corpus (Strack et al. 2014).

Two things make this number honest, and both cost accuracy:

* **The split is by patient, not encounter.** 16,773 patients have more than
  one admission. Splitting by encounter would show the model the same person
  in training and testing. Published baselines that do not say how they split
  are not comparable, and are probably optimistic.
* **Encounters that cannot be readmitted are dropped** -- the patient died or
  went to hospice. Keeping them inflates the score with a rule that is true
  but useless.

AUROC is the gate; PR-AUC is printed beside it because positives are ~11% of
encounters and AUROC is generous on imbalanced data.

This corpus is structured codes for diabetic inpatients from 1999-2008, so it
measures the risk model alone, never the notes-to-risk path end to end.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.config import Settings  # noqa: E402
from sihha.ml.readmission import (  # noqa: E402
    attributions,
    evaluate,
    explain_encounter,
    load_dataset,
    split,
    train,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/diabetic_data.csv"))
    parser.add_argument("--gate", type=float, default=None, help="overrides the settings gate")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.data.exists():
        print(f"dataset not found: {args.data}", file=sys.stderr)
        print(
            "download UCI Diabetes 130-US Hospitals and unzip diabetic_data.csv there",
            file=sys.stderr,
        )
        return 2

    gate = args.gate if args.gate is not None else Settings().readmission_auc_gate

    dataset = load_dataset(args.data)
    train_set, test_set = split(dataset, seed=args.seed)
    print(
        f"Encounters:       {len(dataset)} "
        f"({len(train_set)} train / {len(test_set)} test, split by patient)"
    )
    print(f"Readmitted <30d:  {dataset.positive_rate:.1%} of encounters")
    overlap = set(train_set.patients) & set(test_set.patients)
    print(f"Patients in both: {len(overlap)}")

    model = train(train_set, seed=args.seed)
    scores = evaluate(model, test_set)

    print(f"\nAUROC:            {scores.auroc:.3f}   (gate {gate})")
    print(f"PR-AUC:           {scores.pr_auc:.3f}   ({scores.lift:.1f}x the positive rate)")

    print("\nWhat drives the score (mean |SHAP|):")
    for feature, value in attributions(model, test_set, seed=args.seed).head(10).items():
        print(f"  {feature:26} {value:.4f}")

    print("\nOne encounter, as the dashboard would show it:")
    contributions = explain_encounter(model, test_set, 0)
    for row in contributions.head(6).itertuples():
        print(f"  {row.feature:26} {str(row.value):>22}  {row.contribution:+.3f}")

    print("\nNOTE: diabetic inpatients, 1999-2008, structured codes only. This")
    print("scores the risk model, not the notes-to-risk path end to end.")

    if scores.auroc < gate:
        print(f"\nFAIL: AUROC {scores.auroc:.3f} below the {gate} gate.")
        return 1
    print(f"\nPASS: AUROC {scores.auroc:.3f} meets the {gate} gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
