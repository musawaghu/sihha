"""CLI: generate a synthetic discharge summary corpus with gold annotations.

    python scripts/synth/generate_discharge_summaries.py --count 200 --out data/synthetic

Writes one JSONL file (text plus gold annotations, for the eval harnesses) and,
with --emit-text, individual .txt files for eyeballing and for exercising the
ingestion stage end to end.

Output lands under data/, which is gitignored. Synthetic data is not sensitive,
but keeping all corpora under one ignored path means a stray `git add -A` can
never commit clinical text regardless of which corpus is in the working tree.

Where this fits: the start of every synthetic measurement. The notes come
from `sihha/synth/generator.py`; the corpus.jsonl written here is the input
to `run_pipeline.py` and to the eval harnesses, which score against its gold.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running as a plain script without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from sihha.domain import AnnotatedDocument, PHICategory  # noqa: E402
from sihha.synth.generator import generate_corpus  # noqa: E402


def serialize(doc: AnnotatedDocument) -> dict:
    """One generated note and its gold annotations as a plain dict, for one JSON line."""
    return {
        "document_id": doc.document_id,
        "text": doc.text,
        "gold_phi": [
            {
                "start": p.span.start,
                "end": p.span.end,
                "text": p.span.text,
                "category": p.category.value,
            }
            for p in (doc.gold_phi or [])
        ],
        "gold_entities": [
            {
                "start": e.span.start,
                "end": e.span.end,
                "text": e.span.text,
                "entity_type": e.entity_type.value,
                "assertion": e.assertion.value,
                "dosage": e.dosage,
                "frequency": e.frequency,
                "route": e.route,
                "concept_code": e.concept_code,
                "vocabulary_id": e.vocabulary_id,
            }
            for e in (doc.gold_entities or [])
        ],
    }


def main() -> int:
    """Generate the corpus, write it, and check all 18 PHI categories appear."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100, help="documents to generate")
    parser.add_argument("--seed", type=int, default=0, help="RNG seed (keep fixed for eval)")
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--emit-text", action="store_true", help="also write per-document .txt")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    corpus = generate_corpus(args.count, seed=args.seed)

    jsonl_path = args.out / "corpus.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for doc in corpus:
            fh.write(json.dumps(serialize(doc)) + "\n")

    if args.emit_text:
        text_dir = args.out / "text"
        text_dir.mkdir(exist_ok=True)
        for doc in corpus:
            (text_dir / f"{doc.document_id}.txt").write_text(doc.text, encoding="utf-8")

    phi_total = sum(len(d.gold_phi or []) for d in corpus)
    ent_total = sum(len(d.gold_entities or []) for d in corpus)
    categories = {p.category.value for d in corpus for p in (d.gold_phi or [])}

    print(f"Wrote {len(corpus)} documents to {jsonl_path}")
    print(f"  gold PHI spans:      {phi_total}")
    print(f"  gold entities:       {ent_total}")
    print(f"  PHI categories seen: {len(categories)}/18")
    if len(categories) < len(PHICategory):
        missing = {c.value for c in PHICategory} - categories
        print(f"  MISSING categories:  {sorted(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
