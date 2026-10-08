"""Measure three fixes for the extraction loops. Runs on the VM; prints numbers only.

    .venv/bin/python experiment.py diag_ids.txt baseline prompt penalty guard

Every variant sees identical inputs: the same real notes de-identified with one
fixed salt, and the first 20 synthetic notes. Only the variant changes.

* baseline  today's prompt, settings and client
* prompt    "If something is mentioned twice, list it twice" -> list it once
* penalty   frequency_penalty 0.3 on every extraction call
* guard     stream the output; at the first run of repeated quotes, stop and
            keep what parsed (later lists are lost)

Extraction only (no code assignment): the loops are an extraction failure.
Synthetic notes are scored against gold, mention by mention as
eval/extraction_eval.py does, plus a distinct-concept recall, because the
"prompt" variant drops repeats on purpose. Real notes have no gold: failures,
loop statistics, located entities and quotes not found in the note.

Written against the single-call extractor (main at 390ce5e): it imports
`ExtractionOutput`, which the per-list extractor replaced. Kept for the record of
the numbers it produced; run it from a checkout of that commit.
"""

import json
import re
import secrets
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, "src")
sys.path.insert(0, ".")

import sihha.pipeline.stages.extract as extract_module  # noqa: E402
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
from sihha.llm import client as client_module  # noqa: E402
from sihha.llm.client import LLMError, MedGemmaClient  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402
from sihha.pipeline.stages.extract import ExtractionOutput, Extractor  # noqa: E402

ORIGINAL_PROMPT = extract_module.SYSTEM_PROMPT
TWICE = "If something is mentioned twice, list it twice."
ONCE = "If something is mentioned more than once, list it once, where it first appears."
assert TWICE in ORIGINAL_PROMPT
QUOTE = re.compile(r'"quote"\s*:\s*"((?:[^"\\]|\\.)*)"')
LISTS = ("medications", "conditions", "lab_findings")
GUARD_WINDOW = 8  # the last 8 quotes in a list with at most 2 distinct values is a loop

CALLS: list[dict] = []  # per extraction call: numbers only
STATE = {"variant": "baseline"}


def segments(raw: str) -> dict[str, str]:
    keys = sorted((raw.find(f'"{n}"'), n) for n in (*LISTS, "summary") if raw.find(f'"{n}"') >= 0)
    return {
        n: raw[p : (keys[i + 1][0] if i + 1 < len(keys) else len(raw))]
        for i, (p, n) in enumerate(keys)
        if n in LISTS
    }


def longest_run(items: list[str]) -> int:
    best = run = 0
    for i, item in enumerate(items):
        run = run + 1 if i and item == items[i - 1] else 1
        best = max(best, run)
    return best


def raw_stats(raw: str) -> dict:
    out = {}
    for name, segment in segments(raw).items():
        quotes = QUOTE.findall(segment)
        out[name] = (len(quotes), len(set(quotes)), longest_run(quotes))
    return out


def looped(stats: dict) -> bool:
    return any(run >= 5 or (n >= 30 and distinct <= 0.3 * n) for n, distinct, run in stats.values())


def body_for(self, system: str, user: str, schema) -> dict:
    body = {
        "model": self._settings.llm_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": self._settings.llm_temperature,
        "max_tokens": self._settings.llm_max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
        },
    }
    if STATE["variant"] == "penalty" and schema is ExtractionOutput:
        body["frequency_penalty"] = 0.3
    return body


def patched_chat(self, system: str, user: str, schema) -> str:
    """The client's request, plus a record of what came back (numbers only)."""
    response = self._http.post("chat/completions", json=body_for(self, system, user, schema))
    if response.is_error:
        raise LLMError(f"inference server rejected the request: HTTP {response.status_code}")
    data = response.json()
    choice = data["choices"][0]
    content = choice["message"]["content"]
    if schema is ExtractionOutput:
        CALLS.append(
            {
                "finish": choice.get("finish_reason"),
                "tokens": data.get("usage", {}).get("completion_tokens"),
                "stats": raw_stats(content or ""),
            }
        )
    if choice.get("finish_reason") == "length":
        raise LLMError("output hit llm_max_tokens before finishing; raise the budget")
    return content


def salvage(content: str, starts: list[int], keep_through: int, current: str) -> str:
    """Close the JSON after mention `keep_through` of the current list."""
    cut = starts[keep_through + 1] if keep_through + 1 < len(starts) else len(content)
    head = content[:cut].rstrip()
    head = head[: head.rfind("}") + 1]  # end of the last complete mention
    later = LISTS[LISTS.index(current) + 1 :]
    return head + "]" + "".join(f', "{n}": []' for n in later) + ', "summary": ""}'


def guarded_complete_json(self, system: str, user: str, schema):
    if schema is not ExtractionOutput:
        return ORIGINAL_COMPLETE_JSON(self, system, user, schema)
    body = body_for(self, system, user, schema) | {"stream": True}
    content, finish, chunks, fired = "", None, 0, None
    with self._http.stream("POST", "chat/completions", json=body) as response:
        for line in response.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            choice = json.loads(line[6:])["choices"][0]
            content += choice.get("delta", {}).get("content") or ""
            finish = choice.get("finish_reason") or finish
            chunks += 1
            if chunks % 16:
                continue
            present = [n for n in LISTS if f'"{n}"' in content]
            if not present:
                continue
            current = present[-1]
            segment_start = content.find(f'"{current}"')
            matches = list(QUOTE.finditer(content, segment_start))
            quotes = [m.group(1) for m in matches]
            if len(quotes) >= GUARD_WINDOW and len(set(quotes[-GUARD_WINDOW:])) <= 2:
                starts = [content.rfind("{", segment_start, m.start()) for m in matches]
                # Walk back to where the repeating run began, and keep one copy
                # of each quote in it.
                looping = set(quotes[-GUARD_WINDOW:])
                first = len(quotes) - GUARD_WINDOW
                while first > 0 and quotes[first - 1] in looping:
                    first -= 1
                content = salvage(content, starts, first + len(looping) - 1, current)
                fired = current
                break
    CALLS.append(
        {
            "finish": "guard" if fired else finish,
            "tokens": chunks,
            "stats": raw_stats(content),
            "guard": fired,
        }
    )
    if not fired and finish == "length":
        raise LLMError("output hit llm_max_tokens before finishing; raise the budget")
    try:
        return client_module._parse(content, schema)
    except Exception as exc:
        raise LLMError(f"guard salvage did not parse ({type(exc).__name__})") from None


ORIGINAL_COMPLETE_JSON = MedGemmaClient.complete_json
MedGemmaClient._chat = patched_chat


def use(variant: str) -> None:
    STATE["variant"] = variant
    extract_module.SYSTEM_PROMPT = (
        ORIGINAL_PROMPT.replace(TWICE, ONCE) if variant == "prompt" else ORIGINAL_PROMPT
    )
    MedGemmaClient.complete_json = (
        guarded_complete_json if variant == "guard" else ORIGINAL_COMPLETE_JSON
    )


def synthetic(extractor, deidentifier, records) -> str:
    scores = {t: TypeScore() for t in GATED}
    concepts = Counter()
    failed, seconds = 0, []
    for record in records:
        document = Document(record["document_id"], record["text"], "text", datetime.now(UTC))
        started = time.perf_counter()
        redacted, surrogate_map = deidentifier.deidentify(document)
        result = extractor.extract(redacted)
        seconds.append(time.perf_counter() - started)
        failed += any(i.reason.value == "extraction_failed" for i in result.review_items)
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
    parts = []
    for entity_type in GATED:
        s, name = scores[entity_type], entity_type.value
        parts.append(
            f"{name} P {s.precision:.3f} R {s.recall:.3f} F1 {s.f1:.3f} "
            f"concept-R {concepts[name + ' found'] / max(1, concepts[name + ' gold']):.3f}"
        )
    return (
        f"  synthetic {len(records)}: "
        + " | ".join(parts)
        + f" | failed {failed} | median {statistics.median(seconds):.1f}s"
    )


def real(extractor, deidentifier, notes) -> list[str]:
    lines, totals = [], Counter()
    for doc_id, text in notes:
        redacted, _ = deidentifier.deidentify(Document(doc_id, text, "text", datetime.now(UTC)))
        before = len(CALLS)
        started = time.perf_counter()
        result = extractor.extract(redacted)
        seconds = time.perf_counter() - started
        call = CALLS[-1] if len(CALLS) > before else {"finish": "?", "tokens": 0, "stats": {}}
        failed = [i.detail for i in result.review_items if i.reason.value == "extraction_failed"]
        unlocated = sum(i.reason.value == "unlocated_span" for i in result.review_items)
        distinct = len({(e.entity_type.value, e.span.text.lower()) for e in result.entities})
        loop = looped(call["stats"])
        totals["failed"] += bool(failed)
        totals["looped"] += loop
        totals["guard"] += call.get("guard") is not None
        totals["located"] += len(result.entities)
        totals["distinct"] += distinct
        totals["unlocated"] += unlocated
        totals["seconds"] += seconds
        lists = " ".join(f"{n[:4]} {c}/{d}/{r}" for n, (c, d, r) in call["stats"].items())
        lines.append(
            f"    {doc_id}: finish={call['finish']} tok={call['tokens']} {lists} "
            f"loop={'Y' if loop else 'n'} located={len(result.entities)} distinct={distinct} "
            f"unlocated={unlocated} {seconds:.0f}s{' FAILED' if failed else ''}"
        )
    n = len(notes)
    lines.insert(
        0,
        f"  real {n}: failed {totals['failed']}, looped {totals['looped']}, guard fired "
        f"{totals['guard']}, located {totals['located'] / n:.1f}/note (distinct "
        f"{totals['distinct'] / n:.1f}), unlocated {totals['unlocated']}, "
        f"{totals['seconds'] / 60:.0f} min",
    )
    return lines


def main() -> int:
    ids = Path(sys.argv[1]).read_text().split()
    variants = sys.argv[2:]
    settings = get_settings()
    index = CodeIndex(Path("data/vocab/codes.sqlite"))
    extractor = Extractor(MedGemmaClient(settings), lexicon=index.lexicon)
    synthetic_deid = Deidentifier(drug_names=index.drug_names)  # the eval's own setup
    real_deid = Deidentifier(
        salt=secrets.token_hex(32), drug_names=index.drug_names
    )  # fixed for every variant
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
    notes = [(doc_id, corpus[doc_id]) for doc_id in ids]

    for variant in variants:
        use(variant)
        print(f"\n== {variant}", flush=True)
        print(synthetic(extractor, synthetic_deid, records), flush=True)
        for line in real(extractor, real_deid, notes):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
