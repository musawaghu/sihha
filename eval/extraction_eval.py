"""Extraction evaluation: entity F1, assertion and code accuracy (FR-6, FR-7, FR-9, FR-10).

    python eval/extraction_eval.py --corpus data/synthetic/corpus.jsonl --limit 50

Needs SIHHA_LLM_ENDPOINT pointing at a MedGemma server, and the code index
from scripts/build_code_index.py. This is the step that decides whether
fine-tuning is needed at all: zero-shot F1 below the gate, after prompt
iteration, is the trigger.

What runs is what production runs: de-identify, then extract and code the
redacted text. Predicted spans are mapped back to the original text to be
scored against gold. `--no-deid` skips de-identification (safe on synthetic
text only) to show how much of any gap de-ID over-redaction causes.

Matching is lenient: a prediction matches a gold entity of the same type when
their spans overlap, one to one. Exact-boundary scoring would penalise
"metoprolol" against gold "metoprolol succinate", which is the same drug.

Reported separately, because they are different failures:

* **F1**                - was the mention found at all. The gate applies here.
* **assertion accuracy** - of found conditions, was negated/historical/etc. right.
* **code accuracy**      - of found entities, was the code right (ICD-10 by
                           3-character category, RxNorm by ingredient).
* **retriever recall@5** - was the right code among the candidates the model
                           chose from. Low recall means fix retrieval; high
                           recall with low code accuracy means fix selection.
* **unlocated quotes**   - quotes that found no place in the note, split into
                           ones the note does contain but the model listed
                           more often than they occur, and ones not in it.

Synthetic scores are self-graded -- the generator and this pipeline share an
author. n2c2 2018 (medications) and i2b2 2010 (conditions) are the gate.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.coding.assign import CodeAssigner  # noqa: E402
from sihha.coding.lookup import ICD10CM, RXNORM, CodeIndex  # noqa: E402
from sihha.config import get_settings  # noqa: E402
from sihha.domain import (  # noqa: E402
    ClinicalEntity,
    Document,
    EntityType,
    PHISpan,
    ReviewItem,
    ReviewReason,
)
from sihha.llm.client import MedGemmaClient  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402
from sihha.pipeline.stages.extract import Extractor, locate  # noqa: E402

# Only these types have gold annotations in the synthetic corpus. Lab findings
# have no public gold source yet, so they are counted, not scored.
GATED = (EntityType.MEDICATION, EntityType.CONDITION)
_VOCABULARY = {EntityType.MEDICATION: RXNORM, EntityType.CONDITION: ICD10CM}

# How extract.py words an unlocated quote's review item:
# "<entity type> quote not found in note: '<the quote, up to 80 characters>'".
_UNLOCATED_DETAIL = re.compile(r"^(\w+) quote not found in note: (.+)$", re.DOTALL)
_DETAIL_QUOTE_CHARS = 80


@dataclass
class TypeScore:
    gold: int = 0
    predicted: int = 0
    matched: int = 0
    assertion_correct: int = 0
    gold_coded: int = 0  # matched pairs where gold carries a code
    code_correct: int = 0
    retrieval_hits: int = 0
    examples_missed: list[str] = field(default_factory=list)
    examples_spurious: list[str] = field(default_factory=list)

    @property
    def precision(self) -> float:
        return self.matched / self.predicted if self.predicted else 0.0

    @property
    def recall(self) -> float:
        return self.matched / self.gold if self.gold else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


@dataclass(frozen=True, slots=True)
class Predicted:
    """A predicted entity in original-text coordinates; span None if unmappable."""

    entity: ClinicalEntity
    start: int | None
    end: int | None


def to_original(
    entities: list[ClinicalEntity], placed: list[PHISpan], surrogate_map: dict[str, str]
) -> list[Predicted]:
    """Map entity spans on redacted text back onto the original text.

    Each surrogate shifted everything after it by the length difference
    between fake and original. An entity inside a surrogate has no original
    position -- the model extracted a fake value -- and maps to None, which
    scores as a false positive.
    """
    ordered = sorted(placed, key=lambda p: p.span.start)
    mapped: list[Predicted] = []
    for entity in entities:
        start, end = entity.span.start, entity.span.end
        delta = 0
        inside = False
        for phi in ordered:
            if phi.span.start < end and start < phi.span.end:
                inside = True
                break
            if phi.span.end <= start:
                delta += len(surrogate_map[phi.surrogate]) - len(phi.span.text)
        if inside:
            mapped.append(Predicted(entity, None, None))
        else:
            mapped.append(Predicted(entity, start + delta, end + delta))
    return mapped


def gold_code(gold: dict) -> str | None:
    """Gold code at the granularity the pipeline assigns."""
    code = gold.get("concept_code")
    if not code:
        return None
    if gold.get("vocabulary_id") == ICD10CM:
        return code.replace(".", "")[:3]
    return code


def score_document(
    gold_entities: list[dict],
    predicted: list[Predicted],
    scores: dict[EntityType, TypeScore],
    index: CodeIndex | None = None,
) -> None:
    """Add one document's results to `scores`. Pure apart from the index lookups."""
    for entity_type in GATED:
        score = scores[entity_type]
        golds = sorted(
            (g for g in gold_entities if g["entity_type"] == entity_type.value),
            key=lambda g: g["start"],
        )
        preds = [p for p in predicted if p.entity.entity_type is entity_type]
        score.gold += len(golds)
        score.predicted += len(preds)

        unmatched = [p for p in preds if p.start is not None]
        for gold in golds:
            overlapping = [
                p for p in unmatched if p.start < gold["end"] and gold["start"] < p.end
            ]
            if not overlapping:
                if len(score.examples_missed) < 5:
                    score.examples_missed.append(repr(gold["text"]))
                continue
            best = max(
                overlapping,
                key=lambda p: min(p.end, gold["end"]) - max(p.start, gold["start"]),
            )
            unmatched.remove(best)
            score.matched += 1
            if best.entity.assertion.value == gold["assertion"]:
                score.assertion_correct += 1

            expected = gold_code(gold)
            if expected is None:
                continue
            score.gold_coded += 1
            if best.entity.concept_code == expected:
                score.code_correct += 1
            if index is not None:
                query = best.entity.normalized_name or best.entity.span.text
                offered = {c.code for c in index.search(_VOCABULARY[entity_type], query)}
                score.retrieval_hits += expected in offered

        for spurious in unmatched + [p for p in preds if p.start is None]:
            if len(score.examples_spurious) < 5:
                score.examples_spurious.append(repr(spurious.entity.span.text))


@dataclass
class Unlocated:
    """Quotes that found no place in their note, counted per list and by kind."""

    # The note contains the quote, but the model listed it more often than it
    # occurs, so earlier mentions had already claimed every occurrence.
    in_note: Counter[str] = field(default_factory=Counter)
    # The note does not contain the quote at all.
    not_in_note: Counter[str] = field(default_factory=Counter)
    examples_not_in_note: list[str] = field(default_factory=list)


def unlocated_quote(detail: str) -> tuple[str, str]:
    """The entity type and quote in an unlocated-span review item's detail."""
    match = _UNLOCATED_DETAIL.match(detail)
    if match is None:
        raise ValueError(f"not an unlocated-span detail: {detail!r}")
    return match.group(1), ast.literal_eval(match.group(2))


def count_unlocated(text: str, items: list[ReviewItem], unlocated: Unlocated) -> None:
    """Add one document's unlocated quotes to `unlocated`, split by kind.

    `text` is the text the model read. A quote `locate` finds there once
    nothing is claimed failed only because every occurrence was taken. The
    detail keeps a quote's first 80 characters, so a long one is judged by
    its start, less the word the cut may have split.
    """
    for item in items:
        if item.reason is not ReviewReason.UNLOCATED_SPAN:
            continue
        entity_type, quote = unlocated_quote(item.detail)
        if len(quote) >= _DETAIL_QUOTE_CHARS and " " in quote.strip():
            quote = quote.strip().rsplit(maxsplit=1)[0]
        if locate(text, quote, 0, set()) is not None:
            unlocated.in_note[entity_type] += 1
        else:
            unlocated.not_in_note[entity_type] += 1
            if len(unlocated.examples_not_in_note) < 10:
                unlocated.examples_not_in_note.append(f"{quote!r} ({entity_type})")


def gated_absent_quotes(
    scores: dict[EntityType, TypeScore], unlocated: Unlocated
) -> tuple[int, int]:
    """Medication and condition quotes not in their note, and all quotes in those lists.

    Lab findings are left out: they have no gold, and on synthetic notes, which
    report no labs, the model invents whole test panels (2026-10-12 run).
    """
    absent = sum(unlocated.not_in_note[t.value] for t in GATED)
    quotes = sum(
        scores[t].predicted + unlocated.in_note[t.value] + unlocated.not_in_note[t.value]
        for t in GATED
    )
    return absent, quotes


def report(scores: dict[EntityType, TypeScore], gate: float) -> bool:
    header = (
        f"{'Type':<12}{'Gold':>6}{'Pred':>6}{'Match':>7}{'P':>7}{'R':>7}{'F1':>7}"
        f"{'Assert':>8}{'Code':>7}{'Ret@5':>7}"
    )
    print(header)
    print("-" * len(header))
    passed = True
    for entity_type in GATED:
        s = scores[entity_type]
        assertion = s.assertion_correct / s.matched if s.matched else 0.0
        code = s.code_correct / s.gold_coded if s.gold_coded else 0.0
        retrieval = s.retrieval_hits / s.gold_coded if s.gold_coded else 0.0
        flag = "" if s.f1 >= gate else "  <-- BELOW GATE"
        passed &= s.f1 >= gate
        print(
            f"{entity_type.value:<12}{s.gold:>6}{s.predicted:>6}{s.matched:>7}"
            f"{s.precision:>7.3f}{s.recall:>7.3f}{s.f1:>7.3f}"
            f"{assertion:>8.3f}{code:>7.3f}{retrieval:>7.3f}{flag}"
        )
    for entity_type in GATED:
        s = scores[entity_type]
        if s.examples_missed or s.examples_spurious:
            print(f"\n  {entity_type.value}")
            for example in s.examples_missed:
                print(f"    missed   {example}")
            for example in s.examples_spurious:
                print(f"    spurious {example}")
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("data/synthetic/corpus.jsonl"))
    parser.add_argument("--index", type=Path, default=Path("data/vocab/codes.sqlite"))
    parser.add_argument("--limit", type=int, default=None, help="evaluate first N documents")
    parser.add_argument("--no-deid", action="store_true", help="skip de-ID (synthetic only)")
    args = parser.parse_args()

    settings = get_settings()
    if args.no_deid and settings.data_source.value != "synthetic":
        print("--no-deid is only allowed on synthetic data", file=sys.stderr)
        return 2
    for path, hint in (
        (args.corpus, "generate one with scripts/synth/generate_discharge_summaries.py"),
        (args.index, "build it with scripts/build_code_index.py"),
    ):
        if not path.exists():
            print(f"not found: {path} -- {hint}", file=sys.stderr)
            return 2

    index = CodeIndex(args.index)
    client = MedGemmaClient(settings)
    deidentifier = None if args.no_deid else Deidentifier(drug_names=index.drug_names)
    extractor = Extractor(
        client, lexicon=index.lexicon, frequency_penalty=settings.extraction_frequency_penalty
    )
    assigner = CodeAssigner(index, client)

    scores = {t: TypeScore() for t in GATED}
    reviews: Counter[str] = Counter()
    unlocated = Unlocated()
    lab_findings = 0
    seconds: list[float] = []

    with args.corpus.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh):
            if args.limit is not None and line_no >= args.limit:
                break
            record = json.loads(line)
            document = Document(
                record["document_id"], record["text"], "text", datetime.now(UTC)
            )

            started = datetime.now(UTC)
            if deidentifier is None:
                redacted, surrogate_map = document, {}
            else:
                redacted, surrogate_map = deidentifier.deidentify(document)
            result = assigner.assign(extractor.extract(redacted))
            seconds.append((datetime.now(UTC) - started).total_seconds())

            predicted = to_original(result.entities, redacted.phi_spans, surrogate_map)
            score_document(record["gold_entities"], predicted, scores, index)
            reviews.update(item.reason.value for item in result.review_items)
            count_unlocated(result.text, result.review_items, unlocated)
            lab_findings += sum(e.entity_type is EntityType.LAB_FINDING for e in result.entities)
            print(f"  {record['document_id']}  {seconds[-1]:.1f}s", file=sys.stderr)

    passed = report(scores, settings.extraction_f1_gate)

    print(f"\nDocuments:        {len(seconds)}")
    if seconds:
        ordered = sorted(seconds)
        p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
        print(f"Seconds per doc:  median {statistics.median(ordered):.1f}, p95 {p95:.1f}")
    print(f"Lab findings:     {lab_findings} (no gold; not scored)")
    print(f"Review items:     {dict(reviews) or 'none'}")
    in_note, not_in_note = unlocated.in_note, unlocated.not_in_note
    print(f"Unlocated quotes: {in_note.total() + not_in_note.total()}")
    print(f"  in the note, listed more often than it occurs: {in_note.total()} {dict(in_note)}")
    print(f"  not in the note: {not_in_note.total()} {dict(not_in_note)}")
    for example in unlocated.examples_not_in_note:
        print(f"    {example}")
    absent, quotes = gated_absent_quotes(scores, unlocated)
    absent_rate = absent / quotes if quotes else 0.0
    traced = absent_rate <= settings.extraction_unlocated_gate
    print(
        f"  medication and condition quotes not in the note: {absent} of {quotes} "
        f"({absent_rate:.2%}; gate {settings.extraction_unlocated_gate:.0%})"
    )
    print(f"De-identified:    {'no (--no-deid)' if deidentifier is None else 'yes'}")
    print("\nNOTE: synthetic F1 is a development signal. n2c2 2018 and i2b2 2010 are the gate.")

    if not traced:
        print(
            f"\nFAIL: more than {settings.extraction_unlocated_gate:.0%} of medication and "
            "condition quotes are not in their note."
        )
    if not passed:
        print(f"\nFAIL: extraction F1 below the {settings.extraction_f1_gate} gate.")
    if not (passed and traced):
        return 1
    print(f"\nPASS: extraction F1 meets the {settings.extraction_f1_gate} gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
