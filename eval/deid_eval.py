"""De-identification evaluation: recall per HIPAA category (FR-3).

    python eval/deid_eval.py --corpus data/synthetic/corpus.jsonl

Metric design
-------------
Recall is scored on **full character coverage**, not partial overlap. If the
gold span is "Nadia Thornbury" and the system redacts only "Nadia", the surname
survives into the output -- the patient is not de-identified. Counting that as
a hit, which naive overlap matching does, would report a recall the pipeline
has not earned.

Three outcomes per gold span, therefore:

* **covered**   - every character redacted. The only safe outcome.
* **partial**   - some characters redacted, some leaked. Reported separately
                  and counted as a miss, because it is one.
* **missed**    - nothing redacted.

Two recall numbers are reported:

* **span recall**     - fraction fully covered, regardless of label. This is
                        the privacy-relevant number and what the >=0.99 gate
                        applies to.
* **category recall** - fraction fully covered *and* correctly labelled. Lower
                        by construction; it matters for audit reporting
                        (FR-5), not for whether the patient is protected.

Results are reported per category and never only in aggregate. Seventeen
categories at 1.00 and one at 0.60 averages to ~0.98, which reads as near-pass
while an entire identifier class leaks.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.coding.lookup import CodeIndex  # noqa: E402
from sihha.config import Settings  # noqa: E402
from sihha.domain import PHICategory  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402


@dataclass
class CategoryScore:
    gold: int = 0
    covered: int = 0
    partial: int = 0
    missed: int = 0
    category_correct: int = 0
    # Kept for the error report -- a recall number without examples is not
    # actionable when you need to know *which* formats are being missed.
    examples_missed: list[str] = field(default_factory=list)

    @property
    def span_recall(self) -> float:
        return self.covered / self.gold if self.gold else 0.0

    @property
    def category_recall(self) -> float:
        return self.category_correct / self.gold if self.gold else 0.0


def _identifying_offsets(text: str, start: int, end: int) -> set[int]:
    """Offsets within [start, end) that carry identifying information.

    Punctuation and whitespace are excluded. A gold date span
    "January 21, 2024" that the system redacts as "January 21" + "2024",
    leaving ", " behind, has not leaked anything about the patient -- but a
    strict character-coverage check would score it a miss and understate
    recall. The same applies to the "(" in "(617) 555-0143".

    What must not leak is identifying *content*: digits and letters. Scoring
    those alone measures privacy rather than tokenisation style, and keeps the
    metric stable across n2c2's span conventions, which differ from ours.
    """
    return {i for i in range(start, end) if text[i].isalnum()}


def _coverage(
    text: str, gold_start: int, gold_end: int, predicted: list[tuple[int, int]]
) -> set[int]:
    """Identifying offsets of the gold span covered by any prediction."""
    covered: set[int] = set()
    for start, end in predicted:
        overlap_start = max(gold_start, start)
        overlap_end = min(gold_end, end)
        if overlap_start < overlap_end:
            covered.update(_identifying_offsets(text, overlap_start, overlap_end))
    return covered


def evaluate(
    corpus_path: Path,
    limit: int | None = None,
    drug_names: frozenset[str] = frozenset(),
) -> tuple[dict[PHICategory, CategoryScore], float, int, int, int]:
    deidentifier = Deidentifier(drug_names=drug_names)
    scores: dict[PHICategory, CategoryScore] = {c: CategoryScore() for c in PHICategory}

    false_positives = 0
    total_predicted = 0
    elapsed_total = 0.0
    doc_count = 0

    with corpus_path.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh):
            if limit is not None and line_no >= limit:
                break
            doc = json.loads(line)
            text: str = doc["text"]

            start_time = time.perf_counter()
            predicted = deidentifier.detect(text)
            elapsed_total += time.perf_counter() - start_time
            doc_count += 1

            pred_ranges = [(p.span.start, p.span.end) for p in predicted]
            total_predicted += len(predicted)

            for gold in doc["gold_phi"]:
                category = PHICategory(gold["category"])
                score = scores[category]
                score.gold += 1

                gold_start, gold_end = gold["start"], gold["end"]
                covered = _coverage(text, gold_start, gold_end, pred_ranges)
                needed = len(_identifying_offsets(text, gold_start, gold_end))

                if len(covered) == needed:
                    score.covered += 1
                    # Correct label if any prediction overlapping this gold
                    # span carries the right category.
                    if any(
                        p.category is category
                        and p.span.start < gold_end
                        and gold_start < p.span.end
                        for p in predicted
                    ):
                        score.category_correct += 1
                elif covered:
                    score.partial += 1
                    if len(score.examples_missed) < 5:
                        leaked = "".join(
                            c
                            for i, c in enumerate(text[gold_start:gold_end], start=gold_start)
                            if i not in covered
                        )
                        score.examples_missed.append(f"{gold['text']!r} -> leaked {leaked!r}")
                else:
                    score.missed += 1
                    if len(score.examples_missed) < 5:
                        score.examples_missed.append(repr(gold["text"]))

            # A prediction overlapping no gold span is over-redaction.
            gold_ranges = [(g["start"], g["end"]) for g in doc["gold_phi"]]
            for p in predicted:
                if not any(
                    p.span.start < g_end and g_start < p.span.end
                    for g_start, g_end in gold_ranges
                ):
                    false_positives += 1

    mean_latency = elapsed_total / doc_count if doc_count else 0.0
    return scores, mean_latency, false_positives, total_predicted, doc_count


def report(scores: dict, gate: float) -> bool:
    header = f"{'Category':<28}{'Gold':>6}{'Cov':>6}{'Part':>6}{'Miss':>6}{'SpanR':>8}{'CatR':>8}"
    print(header)
    print("-" * len(header))

    total_gold = total_covered = total_category = 0
    failures: list[tuple[PHICategory, CategoryScore]] = []

    for category in PHICategory:
        score = scores[category]
        if not score.gold:
            print(f"{category.value:<28}{'--- absent from corpus ---':>34}")
            continue

        total_gold += score.gold
        total_covered += score.covered
        total_category += score.category_correct

        flag = "" if score.span_recall >= gate else "  <-- BELOW GATE"
        print(
            f"{category.value:<28}{score.gold:>6}{score.covered:>6}"
            f"{score.partial:>6}{score.missed:>6}"
            f"{score.span_recall:>8.3f}{score.category_recall:>8.3f}{flag}"
        )
        if score.span_recall < gate:
            failures.append((category, score))

    print("-" * len(header))
    overall_span = total_covered / total_gold if total_gold else 0.0
    overall_cat = total_category / total_gold if total_gold else 0.0
    print(
        f"{'OVERALL':<28}{total_gold:>6}{total_covered:>6}{'':>6}{'':>6}"
        f"{overall_span:>8.3f}{overall_cat:>8.3f}"
    )

    if failures:
        print("\nCategories below gate, with missed examples:")
        for category, score in failures:
            print(f"\n  {category.value}  (span recall {score.span_recall:.3f})")
            for example in score.examples_missed:
                print(f"    - {example}")

    return not failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("data/synthetic/corpus.jsonl"))
    parser.add_argument("--limit", type=int, default=None, help="evaluate first N documents")
    parser.add_argument("--gate", type=float, default=None, help="overrides the settings gate")
    parser.add_argument("--index", type=Path, default=Path("data/vocab/codes.sqlite"))
    args = parser.parse_args()

    if not args.corpus.exists():
        print(f"corpus not found: {args.corpus}", file=sys.stderr)
        print("generate one with scripts/synth/generate_discharge_summaries.py", file=sys.stderr)
        return 2

    # The drug guard is part of detection, so recall has to be measured with it
    # on. Without the index it is off, and the run is not comparable.
    drug_names = CodeIndex(args.index).drug_names if args.index.exists() else frozenset()
    if not drug_names:
        print(f"no code index at {args.index}: drug guard off", file=sys.stderr)

    scores, latency, false_positives, total_predicted, docs = evaluate(
        args.corpus, args.limit, drug_names
    )
    gate = args.gate if args.gate is not None else Settings().deid_recall_gate
    passed = report(scores, gate)

    print(f"\nDocuments:          {docs}")
    print(f"Mean latency:       {latency * 1000:.0f} ms/doc")
    print(f"Predicted spans:    {total_predicted}")
    print(
        f"Over-redactions:    {false_positives} "
        f"({false_positives / total_predicted:.1%} of predictions)"
        if total_predicted
        else ""
    )
    print("\nNOTE: synthetic recall is a development signal. n2c2 is the benchmark.")

    if not passed:
        print(f"\nFAIL: one or more categories below the {gate} recall gate.")
        return 1
    print(f"\nPASS: all categories meet the {gate} recall gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
