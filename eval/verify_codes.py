"""Verify the codes in synth/clinical.py against the real code index.

    python eval/verify_codes.py --index data/vocab/codes.sqlite

The synthetic corpus carries gold codes, and the extraction eval scores code
accuracy against them. A wrong gold code would score a correct assignment as
an error, so every one is checked here: each ICD-10-CM code's 3-character
category must exist, and each RxNorm code must be the active ingredient whose
name matches the medication.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.coding.lookup import ICD10CM, RXNORM, CodeIndex  # noqa: E402
from sihha.synth.clinical import CONDITIONS, MEDICATIONS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=Path("data/vocab/codes.sqlite"))
    args = parser.parse_args()
    if not args.index.exists():
        print(f"not found: {args.index} -- build it with scripts/build_code_index.py",
              file=sys.stderr)
        return 2
    index = CodeIndex(args.index)

    problems: list[str] = []
    for condition in CONDITIONS:
        category = condition.icd10_code.replace(".", "")[:3]
        title = index.title(ICD10CM, category)
        if title is None:
            problems.append(f"{condition.name}: ICD-10-CM category {category} does not exist")
        else:
            print(f"ok  {condition.icd10_code:<8} {condition.name}  ->  {category} {title}")

    for medication in MEDICATIONS:
        title = index.title(RXNORM, medication.rxnorm_code)
        if title is None:
            problems.append(
                f"{medication.name}: RXCUI {medication.rxnorm_code} is not an active ingredient"
            )
        # "metoprolol succinate" is coded at ingredient level, "metoprolol".
        elif not medication.name.lower().startswith(title.lower()):
            problems.append(
                f"{medication.name}: RXCUI {medication.rxnorm_code} is {title!r}"
            )
        else:
            print(f"ok  {medication.rxnorm_code:<8} {medication.name}  ->  {title}")

    if problems:
        print("\nFAIL:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"\nPASS: {len(CONDITIONS)} conditions and {len(MEDICATIONS)} medications verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
