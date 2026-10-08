"""CLI: turn the Brazilian sepsis discharge summaries into a pipeline corpus.

    python scripts/convert_sepsis_br.py --list-columns
    python scripts/convert_sepsis_br.py

The source is `anotated_dataset_v2.xlsx` (sic) from Harvard Dataverse,
doi:10.7910/DVN/GWNBQQ, CC0 1.0: 200 anonymised discharge summaries of sepsis
patients from Hospital das Clinicas, Ribeirao Preto, with the authors' English
translation. The notes are real patients' text, so the set is handled like
restricted data (DataSource.SEPSIS_BR): this script prints headers and counts,
never a note.

Writes, into --out-dir:
- corpus.jsonl: one {"document_id", "text"} per summary, the English text, in
  the format scripts/run_pipeline.py reads. The sheet has no ID column, so IDs
  come from row order (sepsis-br-001 is the first data row).
- selection_codes.txt: the ICD-10 subcategories the authors selected patients
  by (A419, P360, ...), one per line, for eval/sepsis_br_check.py.

Where this fits: run once after downloading the spreadsheet. Its corpus.jsonl
is the --input for `run_pipeline.py` with SIHHA_DATA_SOURCE=sepsis_br.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

from openpyxl import load_workbook

NOTES_SHEET = "annotated_dataset"
TEXT_COLUMN = "translated discharge_summary"
CODES_SHEET = "ICD Codes"
# The code sheet opens with a title and a header row; codes are the cells
# shaped like an ICD-10 subcategory written without its dot.
SUBCATEGORY = re.compile(r"[A-Z]\d{3}")


def list_columns(xlsx: Path) -> None:
    """Sheet names and header rows only: nothing below row 1 is read."""
    workbook = load_workbook(xlsx, read_only=True)
    for sheet in workbook.worksheets:
        header = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
        print(f"{sheet.title}: {sheet.max_row} rows")
        print(f"  {list(header)}")


def convert(xlsx: Path) -> tuple[list[dict], list[str], int]:
    """Return (corpus records, selection codes, empty notes skipped)."""
    workbook = load_workbook(xlsx, read_only=True)
    rows = workbook[NOTES_SHEET].iter_rows(values_only=True)
    header = list(next(rows))
    if TEXT_COLUMN not in header:
        raise ValueError(f"no {TEXT_COLUMN!r} column in {NOTES_SHEET!r}: found {header}")
    column = header.index(TEXT_COLUMN)

    records, skipped = [], 0
    for number, row in enumerate(rows, start=1):
        text = str(row[column] or "").strip()
        if not text:
            skipped += 1
            continue
        records.append({"document_id": f"sepsis-br-{number:03d}", "text": text})

    codes = [
        str(row[0]).strip()
        for row in workbook[CODES_SHEET].iter_rows(values_only=True)
        if row and row[0] and SUBCATEGORY.fullmatch(str(row[0]).strip())
    ]
    return records, codes, skipped


def main() -> int:
    """Convert the spreadsheet, or with --list-columns just show its headers."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--xlsx", type=Path, default=Path("data/sepsis_br/anotated_dataset_v2.xlsx")
    )
    parser.add_argument("--out-dir", type=Path, default=Path("data/sepsis_br"))
    parser.add_argument("--list-columns", action="store_true")
    args = parser.parse_args()

    if not args.xlsx.exists():
        print(f"not found: {args.xlsx}", file=sys.stderr)
        return 2
    if args.list_columns:
        list_columns(args.xlsx)
        return 0

    records, codes, skipped = convert(args.xlsx)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    corpus = args.out_dir / "corpus.jsonl"
    corpus.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
    )
    (args.out_dir / "selection_codes.txt").write_text(
        "".join(code + "\n" for code in codes), encoding="utf-8"
    )

    median = statistics.median(len(r["text"]) for r in records) if records else 0
    print(
        f"Wrote {len(records)} notes to {corpus} ({skipped} empty skipped, "
        f"median {median:.0f} characters) and {len(codes)} selection codes"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
