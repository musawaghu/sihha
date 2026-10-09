"""CLI: build the code lookup index from the public ICD-10-CM and RxNorm files.

    python scripts/build_code_index.py \\
        --icd10cm data/vocab/icd10cm_order_2026.txt \\
        --rxnorm data/vocab/RXNCONSO.RRF \\
        --out data/vocab/codes.sqlite

Sources, both free:

* ICD-10-CM: CMS "Code Descriptions in Tabular Order" zip for the fiscal year,
  https://www.cms.gov/medicare/coding-billing/icd-10-codes -- use the
  `icd10cm_order_<year>.txt` inside.
* RxNorm: NLM "Current Prescribable Content" (no UMLS licence needed),
  https://www.nlm.nih.gov/research/umls/rxnorm/docs/rxnormfiles.html -- use
  `rrf/RXNCONSO.RRF` inside.

Output lands under data/, which is gitignored.

Where this fits: a one-time setup step. The index it writes is opened by
`pipeline/run.py` (through `sihha/coding/lookup.py`) on every run, and by the
eval harnesses.
"""

from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

# Allow running as a plain script without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.coding.lookup import (  # noqa: E402
    CodeIndex,
    load_icd10cm_order_file,
    load_rxnorm_ingredients,
)


def main() -> int:
    """Read both public code files and write the SQLite index."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--icd10cm", type=Path, default=Path("data/vocab/icd10cm_order_2026.txt"))
    parser.add_argument("--rxnorm", type=Path, default=Path("data/vocab/RXNCONSO.RRF"))
    parser.add_argument("--out", type=Path, default=Path("data/vocab/codes.sqlite"))
    args = parser.parse_args()

    for source in (args.icd10cm, args.rxnorm):
        if not source.exists():
            print(f"source file not found: {source} (see this script's docstring)", file=sys.stderr)
            return 2

    # Parse each source file into CodeEntry records, then write them all to one index.
    icd = list(load_icd10cm_order_file(args.icd10cm))
    rx = list(load_rxnorm_ingredients(args.rxnorm))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    index = CodeIndex.build(args.out, itertools.chain(icd, rx))

    print(f"Wrote {args.out}")
    print(f"  ICD-10-CM categories: {len(icd)}")
    print(f"  RxNorm ingredients:   {len(rx)}")
    print(f"  lexicon terms:        {len(index.lexicon)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
