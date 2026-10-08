"""CLI: run the pipeline over documents and write results for the dashboard.

    python scripts/run_pipeline.py --input data/synthetic/corpus.jsonl --out data/results/s.jsonl
    python scripts/run_pipeline.py --input path/to/notes/ --out data/results/notes.jsonl

--input is a corpus JSONL (one {"document_id", "text"} per line) or a folder
of .txt and .pdf files. Each output line holds one processed document: the
de-identified text, the summary, entities with spans and codes, review items,
and the data source it ran under.

The surrogate map is not written. It reverses de-identification, so it is
the one output that must be encrypted under the client's key or discarded
(FR-4); this batch tool discards it. A file that fails ingestion is reported
and skipped rather than stopping the batch.

Where this fits: the start of a batch run. Each input goes through
`pipeline/stages/ingest.py`, then `pipeline/run.py` (de-identify, extract,
code). The output JSONL is what `export_demo_data.py`, `publish_results.py`
and `eval/sepsis_br_check.py` read.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# Allow running as a plain script without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sihha.config import get_settings  # noqa: E402
from sihha.domain import Document  # noqa: E402
from sihha.pipeline.run import Pipeline  # noqa: E402
from sihha.pipeline.stages.ingest import IngestError, from_pdf, from_text  # noqa: E402


def read_documents(source: Path):
    """Yield (document_id, Document or IngestError)."""
    if source.is_dir():
        for path in sorted(source.iterdir()):
            reader = {".txt": from_text, ".pdf": from_pdf}.get(path.suffix.lower())
            if reader is None:
                continue
            try:
                yield path.stem, reader(path.stem, path.read_bytes())
            except IngestError as exc:
                yield path.stem, exc
        return
    with source.open(encoding="utf-8") as fh:
        for line in fh:
            record = json.loads(line)
            document_id = record["document_id"]
            try:
                yield document_id, from_text(document_id, record["text"].encode("utf-8"))
            except IngestError as exc:
                yield document_id, exc


def serialise(document: Document, data_source: str) -> dict:
    """One processed document as a plain dict, ready to write as a JSON line."""
    return {
        "document_id": document.document_id,
        # The export decides what may go public from this stamp, not from the
        # shell it happens to run in.
        "data_source": data_source,
        "text": document.text,
        "summary": document.summary,
        "entities": [
            {**asdict(e), "span": asdict(e.span)} for e in document.entities
        ],
        "phi_spans": [
            {"start": p.span.start, "end": p.span.end, "category": p.category.value}
            for p in document.phi_spans
        ],
        "review_items": [asdict(r) for r in document.review_items],
        "processing_seconds": document.metadata.get("processing_seconds"),
    }


def main() -> int:
    """Run every input document through the pipeline and write the results file."""
    # Step 1: read the command-line options.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--index", type=Path, default=Path("data/vocab/codes.sqlite"))
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    if not args.input.exists():
        print(f"input not found: {args.input}", file=sys.stderr)
        return 2
    # Step 2: build the pipeline. This is where a missing salt or a disallowed
    # model endpoint stops the run, before any document is read.
    settings = get_settings()
    pipeline = Pipeline.build(settings, args.index)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    # Written beside the target and moved over it only once the batch is done,
    # so a run that dies part-way leaves the previous results intact (and its
    # own partial output in <out>.partial to inspect).
    partial = args.out.with_name(args.out.name + ".partial")
    processed = rejected = 0
    # Step 3: ingest each document, run it through the pipeline, and write one
    # JSON line per document; a file that failed ingestion is counted and skipped.
    with partial.open("w", encoding="utf-8") as out:
        for document_id, item in read_documents(args.input):
            if args.limit is not None and processed + rejected >= args.limit:
                break
            if isinstance(item, IngestError):
                rejected += 1
                print(f"  rejected {document_id}: {item}", file=sys.stderr)
                continue
            result, _surrogate_map = pipeline.run(item)  # map discarded (FR-4)
            out.write(json.dumps(serialise(result, settings.data_source.value), default=str) + "\n")
            processed += 1
            print(
                f"  {document_id}: {len(result.entities)} entities, "
                f"{len(result.review_items)} for review, {result.metadata['processing_seconds']}s",
                file=sys.stderr,
            )
    # Step 4: the batch finished, so the results replace the previous file.
    partial.replace(args.out)

    print(f"Wrote {processed} documents to {args.out} ({rejected} rejected)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
