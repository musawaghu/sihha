"""Why do real notes overrun llm_max_tokens? Runs on the VM; prints numbers only.

For each note ID given: de-identify it exactly as the pipeline does, send the
pipeline's own extraction prompt and schema, but with the largest output budget
the 16,384-token context allows, then measure the raw output. Nothing from the
note or the output is printed: only token counts, mention counts per list,
repetition statistics and how many quotes can be found in the note.

    .venv/bin/python diagnose.py ids.txt

Written against the single-call extractor (main at 390ce5e): it imports
`ExtractionOutput`, which the per-list extractor replaced. Kept for the record of
the numbers it produced; run it from a checkout of that commit.
"""

import json
import re
import secrets
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

sys.path.insert(0, "src")
from sihha.coding.lookup import CodeIndex  # noqa: E402
from sihha.pipeline.stages.deid import Deidentifier  # noqa: E402
from sihha.pipeline.stages.extract import (  # noqa: E402
    SYSTEM_PROMPT,
    ExtractionOutput,
    _user_prompt,
)
from sihha.pipeline.stages.ingest import from_text  # noqa: E402

CONTEXT = 16384  # num_ctx in deploy/medgemma/Modelfile
OLD_BUDGET = 8192  # llm_max_tokens in the run
QUOTE = re.compile(r'"quote"\s*:\s*"((?:[^"\\]|\\.)*)"')
LISTS = ("medications", "conditions", "lab_findings")
http = httpx.Client(base_url="http://localhost:11434/v1", timeout=900)


def chat(user: str, max_tokens: int) -> dict:
    body = {
        "model": "sihha-medgemma",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
        "temperature": 0.0,
        "max_tokens": max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "ExtractionOutput",
                "schema": ExtractionOutput.model_json_schema(),
            },
        },
    }
    response = http.post("chat/completions", json=body)
    response.raise_for_status()
    return response.json()


def located(quote: str, text: str, folded: str) -> bool:
    """The pipeline's grounding: exact, or after relaxing case and whitespace."""
    return quote in text or " ".join(quote.lower().split()) in folded


def segments(raw: str) -> dict[str, str]:
    """Split the raw (possibly truncated) JSON into its three lists, by key position."""
    keys = [(raw.find(f'"{name}"'), name) for name in (*LISTS, "summary")]
    keys = sorted((pos, name) for pos, name in keys if pos >= 0)
    return {
        name: raw[pos : (keys[i + 1][0] if i + 1 < len(keys) else len(raw))]
        for i, (pos, name) in enumerate(keys)
        if name in LISTS
    }


def longest_run(items: list[str]) -> int:
    best = run = 0
    for i, item in enumerate(items):
        run = run + 1 if i and item == items[i - 1] else 1
        best = max(best, run)
    return best


def main() -> int:
    ids = Path(sys.argv[1]).read_text().split()
    corpus = {}
    for line in Path("data/sepsis_br/corpus.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["document_id"] in ids:
            corpus[record["document_id"]] = record["text"]
    deidentifier = Deidentifier(
        salt=secrets.token_hex(32), drug_names=CodeIndex(Path("data/vocab/codes.sqlite")).drug_names
    )

    for doc_id in ids:
        redacted, _ = deidentifier.deidentify(from_text(doc_id, corpus[doc_id].encode("utf-8")))
        text = redacted.text
        folded = " ".join(text.lower().split())
        user = _user_prompt(text)
        prompt_tokens = chat(user, 1)["usage"]["prompt_tokens"]
        budget = CONTEXT - prompt_tokens - 64
        started = time.perf_counter()
        reply = chat(user, budget)
        seconds = time.perf_counter() - started
        raw = reply["choices"][0]["message"]["content"]
        finish = reply["choices"][0].get("finish_reason")
        completion = reply["usage"]["completion_tokens"]
        # Where the old 8,192-token budget would have cut, by share of output characters.
        cut = int(len(raw) * min(1.0, OLD_BUDGET / completion)) if completion else len(raw)

        print(
            f"\n{doc_id}: note {len(corpus[doc_id])} chars, prompt {prompt_tokens} tok, "
            f"budget {budget}, finish={finish}, output {completion} tok, {seconds:.0f}s"
        )
        for name, segment in segments(raw).items():
            quotes = QUOTE.findall(segment)
            if not quotes:
                print(f"  {name:<12} 0 mentions")
                continue
            counts = Counter(quotes)
            tail = quotes[-50:]
            found = sum(located(q, text, folded) for q in quotes)
            print(
                f"  {name:<12} {len(quotes):>3} mentions, {len(counts):>3} distinct, "
                f"top quote x{counts.most_common(1)[0][1]}, "
                f"longest identical run {longest_run(quotes)}, "
                f"last-50 distinct {len(set(tail))}/{len(tail)}, "
                f"found in note {found}/{len(quotes)}"
            )
        at_cut = segments(raw[:cut])
        where = next((n for n in reversed(LISTS) if n in at_cut), "none")
        print(
            f"  at {OLD_BUDGET} tokens it was in '{where}' with "
            + ", ".join(f"{n} {len(QUOTE.findall(s))}" for n, s in at_cut.items())
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
