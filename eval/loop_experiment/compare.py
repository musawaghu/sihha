"""Measure the extraction stage as it stands, on fixed inputs; numbers only.

    SIHHA_EXP_SALT=<hex> python eval/loop_experiment/compare.py ids.txt --json out.json
    python eval/loop_experiment/compare.py --gate old.json new.json

Run from the root of whichever checkout is being measured: it imports `src/`
and `eval/` from the working directory, so the same script measures the
single-call extractor (main at 390ce5e) and the per-list one, and their
numbers compare. Only the public `Extractor` is used.

Inputs never change between runs: the real notes listed in `ids.txt`, de-
identified with the salt in SIHHA_EXP_SALT, and the first 20 synthetic notes.
Synthetic notes are scored against gold by mention, as eval/extraction_eval.py
does, and by distinct concept. Real notes have no gold: notes with a failed
list, lists cut short, entities located per note and quotes not found.

`--gate` applies the bar agreed on 2026-10-06. The new code passes if at most
1 real note has a failed list, and its synthetic F1 and concept recall are
each within 0.03 of the old code's. The exit status is 0 on a pass.
"""

import inspect
import json
import os
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path[:0] = ["src", "."]

from eval.extraction_eval import (  # noqa: E402
    GATED,
    TypeScore,
    gold_code,
    score_document,
    to_original,
)
from sihha.coding.lookup import CodeIndex  # noqa: E402
from sihha.config import get_settings  # noqa: E402
from sihha.domain import Document  # noqa: E402
from sihha.llm.client import MedGemmaClient  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402
from sihha.pipeline.stages.extract import Extractor  # noqa: E402

GATE_MAX_FAILED_NOTES = 1
GATE_TOLERANCE = 0.03


def build_extractor(index: CodeIndex) -> Extractor:
    settings = get_settings()
    options = {}
    if "frequency_penalty" in inspect.signature(Extractor).parameters:
        options["frequency_penalty"] = settings.extraction_frequency_penalty
    return Extractor(MedGemmaClient(settings), lexicon=index.lexicon, **options)


def synthetic(extractor: Extractor, deidentifier: Deidentifier, records: list[dict]) -> dict:
    scores = {t: TypeScore() for t in GATED}
    concepts: Counter[str] = Counter()
    failed = partial = 0
    seconds = []
    for record in records:
        document = Document(record["document_id"], record["text"], "text", datetime.now(UTC))
        started = time.perf_counter()
        redacted, surrogate_map = deidentifier.deidentify(document)
        result = extractor.extract(redacted)
        seconds.append(time.perf_counter() - started)
        reasons = [i.reason.value for i in result.review_items]
        failed += "extraction_failed" in reasons
        partial += "extraction_partial" in reasons
        predicted = to_original(result.entities, redacted.phi_spans, surrogate_map)
        score_document(record["gold_entities"], predicted, scores)
        for entity_type in GATED:
            golds = [g for g in record["gold_entities"] if g["entity_type"] == entity_type.value]
            preds = [
                p for p in predicted if p.entity.entity_type is entity_type and p.start is not None
            ]
            wanted = {gold_code(g) or g["text"].lower() for g in golds}
            found = {
                gold_code(g) or g["text"].lower()
                for g in golds
                if any(p.start < g["end"] and g["start"] < p.end for p in preds)
            }
            concepts[f"{entity_type.value} gold"] += len(wanted)
            concepts[f"{entity_type.value} found"] += len(found)
    out = {
        "notes": len(records),
        "failed": failed,
        "partial": partial,
        "median_seconds": round(statistics.median(seconds), 1),
    }
    for entity_type in GATED:
        s, name = scores[entity_type], entity_type.value
        out[name] = {
            "precision": round(s.precision, 3),
            "recall": round(s.recall, 3),
            "f1": round(s.f1, 3),
            "concept_recall": round(
                concepts[name + " found"] / max(1, concepts[name + " gold"]), 3
            ),
        }
    return out


def _list_name(detail: str) -> str:
    name = detail.split(":")[0]
    return name if name in ("medications", "conditions", "lab_findings") else "document"


def real(extractor: Extractor, deidentifier: Deidentifier, notes: list[tuple[str, str]]) -> dict:
    per_note, totals = [], Counter()
    for doc_id, text in notes:
        redacted, _ = deidentifier.deidentify(Document(doc_id, text, "text", datetime.now(UTC)))
        started = time.perf_counter()
        result = extractor.extract(redacted)
        seconds = time.perf_counter() - started
        # The single-call extractor's failures name no list: the whole note failed.
        failed = [
            _list_name(i.detail)
            for i in result.review_items
            if i.reason.value == "extraction_failed" and not i.detail.startswith("summary:")
        ]
        cut = [
            i.detail.split(":")[0]
            for i in result.review_items
            if i.reason.value == "extraction_partial"
        ]
        unlocated = sum(i.reason.value == "unlocated_span" for i in result.review_items)
        distinct = len({(e.entity_type.value, e.span.text.lower()) for e in result.entities})
        totals["notes_failed"] += bool(failed)
        totals["lists_cut"] += len(cut)
        totals["located"] += len(result.entities)
        totals["distinct"] += distinct
        totals["unlocated"] += unlocated
        totals["seconds"] += seconds
        per_note.append(
            {
                "id": doc_id,
                "located": len(result.entities),
                "distinct": distinct,
                "unlocated": unlocated,
                "failed": failed,
                "cut": cut,
                "seconds": round(seconds),
            }
        )
    n = len(notes)
    return {
        "notes": n,
        "notes_failed": totals["notes_failed"],
        "lists_cut": totals["lists_cut"],
        "located_per_note": round(totals["located"] / n, 1),
        "distinct_per_note": round(totals["distinct"] / n, 1),
        "unlocated": totals["unlocated"],
        "minutes": round(totals["seconds"] / 60, 1),
        "per_note": per_note,
    }


def show(result: dict) -> None:
    syn, rl = result["synthetic"], result["real"]
    print(
        f"synthetic {syn['notes']}: failed {syn['failed']}, cut {syn['partial']}, "
        f"median {syn['median_seconds']}s"
    )
    for name in ("medication", "condition"):
        s = syn[name]
        print(
            f"  {name:<10} P {s['precision']:.3f} R {s['recall']:.3f} F1 {s['f1']:.3f} "
            f"concept-R {s['concept_recall']:.3f}"
        )
    print(
        f"real {rl['notes']}: notes with a failed list {rl['notes_failed']}, lists cut "
        f"{rl['lists_cut']}, located {rl['located_per_note']}/note (distinct "
        f"{rl['distinct_per_note']}), unlocated {rl['unlocated']}, {rl['minutes']} min"
    )
    for note in rl["per_note"]:
        print(
            f"  {note['id']}: located {note['located']} distinct {note['distinct']} "
            f"unlocated {note['unlocated']} failed {','.join(note['failed']) or '-'} "
            f"cut {','.join(note['cut']) or '-'} {note['seconds']}s"
        )


def gate(old: dict, new: dict) -> bool:
    checks = [
        (
            f"real notes with a failed list {new['real']['notes_failed']} "
            f"<= {GATE_MAX_FAILED_NOTES}",
            new["real"]["notes_failed"] <= GATE_MAX_FAILED_NOTES,
        )
    ]
    for name in ("medication", "condition"):
        for metric in ("f1", "concept_recall"):
            was, now = old["synthetic"][name][metric], new["synthetic"][name][metric]
            checks.append(
                (f"synthetic {name} {metric} {now:.3f} vs {was:.3f}", now >= was - GATE_TOLERANCE)
            )
    for label, ok in checks:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    passed = all(ok for _, ok in checks)
    print("GATE PASSED" if passed else "GATE FAILED")
    return passed


def main() -> int:
    if sys.argv[1] == "--gate":
        old, new = (json.loads(Path(p).read_text()) for p in sys.argv[2:4])
        return 0 if gate(old, new) else 1

    ids = Path(sys.argv[1]).read_text().split()
    out = Path(sys.argv[sys.argv.index("--json") + 1])
    salt = os.environ["SIHHA_EXP_SALT"]
    index = CodeIndex(Path("data/vocab/codes.sqlite"))
    extractor = build_extractor(index)
    records = [
        json.loads(line)
        for line in Path("data/synthetic/corpus.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[:20]
    ]
    corpus = {}
    for line in Path("data/sepsis_br/corpus.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        corpus[record["document_id"]] = record["text"]

    result = {
        # The eval's own setup: the default salt, as published synthetic numbers use.
        "synthetic": synthetic(extractor, Deidentifier(drug_names=index.drug_names), records),
        "real": real(
            extractor,
            Deidentifier(salt=salt, drug_names=index.drug_names),
            [(doc_id, corpus[doc_id]) for doc_id in ids],
        ),
    }
    out.write_text(json.dumps(result, indent=1))
    show(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
