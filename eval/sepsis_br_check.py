"""Real-text check on the Brazilian sepsis discharge summaries, which have no gold labels.

    python eval/sepsis_br_check.py                      # de-ID section only, no model run needed
    python eval/sepsis_br_check.py --results data/results/sepsis_br.jsonl
    python eval/sepsis_br_check.py --examples-out eval/results/sepsis_br_deid.tsv

The set (DataSource.SEPSIS_BR; scripts/convert_sepsis_br.py) has no entity or
PHI annotations, so nothing here is precision, recall or F1. It reports only
what needs no labels:

* **Run health**: documents written, review items by reason, latency.
* **Extraction volume**: mentions per note by type, the share coded, the
  assertion mix.
* **Sepsis found**, a silver signal. The authors selected every patient by an
  ICD-10 sepsis code (selection_codes.txt), for suspected *or* confirmed
  sepsis, so a note that never mentions it is possible. A note counts when a
  condition is coded into one of those codes' three-character categories
  (Sihha codes ICD-10-CM at category level), or is named "sepsis"/"septic".
  The two are reported apart, and so are present-only and any assertion.
* **De-ID on text that's already anonymised**: what Sihha's de-identifier still
  finds. Each hit is either an identifier the authors' anonymisation missed or
  an over-redaction. Telling them apart takes a person reading them.

The notes are real patients' text, so stdout carries counts only. The strings
behind the de-ID counts go to --examples-out, a file for a human reviewer that
belongs under the gitignored eval/results/.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.coding.lookup import CodeIndex  # noqa: E402
from sihha.domain import ReviewReason  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402

ENTITY_TYPES = ("condition", "medication", "lab_finding")


def names_sepsis(text: str) -> bool:
    """Whether a word in `text` names sepsis: "sepsis", "urosepsis", "septic
    shock", "septicemia", but not "aseptic" or "antiseptic", which mean sterile."""
    words = re.findall(r"[a-z]*sep(?:sis|tic)[a-z]*", text.lower())
    return any(not word.startswith(("asep", "antisep")) for word in words)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sepsis_match(entity: dict, categories: set[str]) -> tuple[bool, bool]:
    """(matched by code, matched by name) for one extracted entity."""
    if entity.get("entity_type") != "condition":
        return False, False
    code = (entity.get("concept_code") or "").replace(".", "").upper()
    by_code = entity.get("vocabulary_id") == "ICD10CM" and code[:3] in categories
    # The model's own name for the mention and the words it quoted; neither
    # comes from the code, so the two matches stay independent.
    names = (entity.get("normalized_name") or "", entity.get("span", {}).get("text") or "")
    by_name = any(names_sepsis(name) for name in names)
    return by_code, by_name


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else f"{part}/0"


def report_run(results: list[dict], corpus_ids: list[str], categories: set[str]) -> None:
    n = len(results)
    print(f"\n== Run health ({n} documents written, of {len(corpus_ids)} in the corpus)")
    missing = len(set(corpus_ids) - {r["document_id"] for r in results})
    print(f"  not written (rejected at ingest or not reached): {missing}")
    sources = Counter(r.get("data_source", "unstamped") for r in results)
    print(f"  data_source stamps: {dict(sources)}")
    reasons = Counter()
    documents_with = Counter()
    for record in results:
        seen = {item["reason"] for item in record["review_items"]}
        reasons.update(item["reason"] for item in record["review_items"])
        documents_with.update(seen)
    for reason in ReviewReason:
        print(
            f"  review: {reason.value:<20} {reasons[reason.value]:>5} items, "
            f"in {percent(documents_with[reason.value], n)} documents"
        )
    seconds = sorted(r["processing_seconds"] for r in results if r.get("processing_seconds"))
    if seconds:
        p90 = seconds[min(len(seconds) - 1, int(0.9 * len(seconds)))]
        print(
            f"  seconds per note: median {statistics.median(seconds):.1f}, "
            f"p90 {p90:.1f}, max {seconds[-1]:.1f}"
        )

    print("\n== Extraction volume (per written document)")
    assertions = Counter()
    for entity_type in ENTITY_TYPES:
        mentions = [e for r in results for e in r["entities"] if e["entity_type"] == entity_type]
        coded = sum(1 for e in mentions if e.get("concept_code"))
        mean = len(mentions) / n if n else 0
        print(f"  {entity_type:<12} {mean:5.1f} per note, coded {percent(coded, len(mentions))}")
        assertions.update(e.get("assertion") for e in mentions)
    print(f"  assertions: {dict(assertions.most_common())}")

    print("\n== Sepsis found (silver: suspected or confirmed sepsis cohort)")
    tallies = Counter()
    matched_categories = Counter()
    for record in results:
        found = Counter()
        for entity in record["entities"]:
            by_code, by_name = sepsis_match(entity, categories)
            present = entity.get("assertion") == "present"
            hits = (("code", by_code), ("name", by_name), ("either", by_code or by_name))
            for label, hit in hits:
                if hit:
                    found[f"{label} any"] += 1
                    found[f"{label} present"] += present
            if by_code:
                matched_categories[entity["concept_code"].replace(".", "")[:3]] += 1
        tallies.update(key for key, count in found.items() if count)
    for label in ("code", "name", "either"):
        print(
            f"  by {label:<6} present only: {percent(tallies[f'{label} present'], n):<16} "
            f"any assertion: {percent(tallies[f'{label} any'], n)}"
        )
    print(f"  matched categories (mentions): {dict(matched_categories.most_common())}")


def report_deid(corpus: list[dict], index: Path, examples_out: Path | None) -> None:
    drug_names = CodeIndex(index).drug_names if index.exists() else frozenset()
    deidentifier = Deidentifier(drug_names=drug_names)
    by_category = Counter()
    documents_hit = 0
    examples = []
    for record in corpus:
        spans = deidentifier.detect(record["text"])
        documents_hit += bool(spans)
        for span in spans:
            by_category[span.category.value] += 1
            examples.append((record["document_id"], span.category.value, span.span.text))

    print(f"\n== De-ID on already-anonymised text ({len(corpus)} notes)")
    print(f"  notes with at least one detection: {percent(documents_hit, len(corpus))}")
    print(f"  detections: {sum(by_category.values())}")
    for category, count in by_category.most_common():
        print(f"    {category:<28} {count:>5}")
    if examples_out is not None:
        examples_out.parent.mkdir(parents=True, exist_ok=True)
        examples_out.write_text(
            "".join(f"{doc}\t{category}\t{text}\n" for doc, category, text in examples),
            encoding="utf-8",
        )
        print(f"  the strings behind these counts: {examples_out} (for a human reviewer only)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("data/sepsis_br/corpus.jsonl"))
    parser.add_argument(
        "--codes", type=Path, default=Path("data/sepsis_br/selection_codes.txt")
    )
    parser.add_argument("--results", type=Path, default=None)
    parser.add_argument("--index", type=Path, default=Path("data/vocab/codes.sqlite"))
    parser.add_argument("--examples-out", type=Path, default=None)
    args = parser.parse_args()

    for path in (args.corpus, args.codes, args.results):
        if path is not None and not path.exists():
            print(f"not found: {path}", file=sys.stderr)
            return 2
    corpus = read_jsonl(args.corpus)
    categories = {code.strip()[:3] for code in args.codes.read_text(encoding="utf-8").split()}

    if args.results is not None:
        report_run(read_jsonl(args.results), [r["document_id"] for r in corpus], categories)
    report_deid(corpus, args.index, args.examples_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
