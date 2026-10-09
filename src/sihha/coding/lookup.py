"""Code lookup: ICD-10-CM and RxNorm descriptions in a SQLite FTS5 index.

Codes are retrieved, not generated. A model asked to write an ICD-10 code from
memory produces valid-looking codes that are wrong (same-family Gemma-2-9b-it
scored 7.2% exact match generating directly, 26.4% with retrieval), and an
existence check cannot catch a real code attached to the wrong condition. So
this index proposes candidates, the model only chooses among them, and the
choice is checked against what was offered (see `assign.py`).

What is indexed:

* ICD-10-CM, CMS order file. Only 3-character categories (`I50`) are
  returned -- enough for risk features, and ~1,900 choices instead of ~74,000.
  Every code's description is still searchable under its category, because
  the words clinicians use often live in the children: "hyperlipidemia" is in
  E78.5's description, not in E78's title.
* RxNorm ingredients (TTY=IN) from the Current Prescribable Content subset,
  which needs no UMLS licence. Ingredient level on purpose: the risk model
  wants "metoprolol", not one of its forty branded strengths.

Lexical search with Porter stemming, no embeddings. Abbreviations ("CHF")
will not match; the extraction stage normalises them first. Escalate to
synonym tables or embeddings only if `recall@5` in the extraction eval shows
the retriever is the bottleneck.

Where this fits: `scripts/build_code_index.py` builds the index file
(`data/vocab/codes.sqlite`) once from the public CMS and RxNorm downloads.
At run time `pipeline/run.py` opens it, `assign.py` calls `search()`,
`deid.py` gets `drug_names`, and `extract.py` gets `lexicon`.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

ICD10CM = "ICD10CM"
RXNORM = "RxNorm"

# Raw matches fetched before collapsing to distinct codes. One category can
# own dozens of matching descriptions (A41 has every organism-specific sepsis).
_RAW_MATCHES = 200

# Lexicon terms: the text before the first comma of a description, kept when
# it is at most this many words. "Hyperlipidemia, unspecified" -> "hyperlipidemia".
_LEXICON_MAX_WORDS = 3
_LEXICON_SKIP_PREFIXES = ("other ", "unspecified ")
# Ingredients and headings that are everyday words in a summary: "blood
# pressure", "a fall at home". Flagging them would bury real findings in noise.
_LEXICON_STOPWORDS = frozenset({"water", "air", "blood", "fall"})
_LEXICON_MIN_LETTERS = 3

# Shortest ingredient name the de-ID drug guard will trust. Below this the
# names are mostly elements ("tin", "zinc") that no recognizer reads as PHI.
_DRUG_MIN_LETTERS = 4

_WORD = re.compile(r"[a-z0-9]+")

# Words that qualify a description without naming anything. Ignored when
# measuring how much of a description a query covers, so "Sepsis, unspecified
# organism" counts as fully covered by "sepsis".
_FILLER = frozenset(
    {"unspecified", "organism", "site", "not", "specified", "other",
     "of", "the", "and", "in", "to", "due", "nos"}
)


@dataclass(frozen=True, slots=True)
class CodeEntry:
    """One code as indexed: its title plus every description searchable for it."""

    vocabulary: str
    code: str
    title: str
    descriptions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Candidate:
    """One code returned by `CodeIndex.search`, to be offered to the model."""

    code: str
    title: str
    # The description that matched, which may belong to a child code. Shown to
    # the model because it is often the clearer text ("Hyperlipidemia,
    # unspecified" under "Disorders of lipoprotein metabolism...").
    matched: str


class CodeIndex:
    """Read-only lookup over a built index file."""

    def __init__(self, path: Path) -> None:
        """Open the index file read-only, or say how to build it if it's missing."""
        if not path.exists():
            raise FileNotFoundError(
                f"code index not found at {path}; build it with scripts/build_code_index.py"
            )
        self._db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)

    @classmethod
    def build(cls, path: Path, entries: Iterable[CodeEntry]) -> CodeIndex:
        """Write a fresh index to `path` and open it."""
        path.unlink(missing_ok=True)
        db = sqlite3.connect(path)
        # Two tables: `codes` holds one row per code and its title; `terms` is a
        # full-text index with one row per searchable description.
        with db:
            db.execute(
                "CREATE TABLE codes (vocabulary TEXT, code TEXT, title TEXT,"
                " PRIMARY KEY (vocabulary, code))"
            )
            db.execute(
                "CREATE VIRTUAL TABLE terms USING fts5("
                "vocabulary UNINDEXED, code UNINDEXED, description,"
                " tokenize = 'porter unicode61')"
            )
            for entry in entries:
                db.execute(
                    "INSERT INTO codes VALUES (?, ?, ?)",
                    (entry.vocabulary, entry.code, entry.title),
                )
                db.executemany(
                    "INSERT INTO terms VALUES (?, ?, ?)",
                    [(entry.vocabulary, entry.code, d) for d in entry.descriptions],
                )
        db.close()
        return cls(path)

    def search(self, vocabulary: str, query: str, limit: int = 5) -> list[Candidate]:
        """The `limit` best-matching distinct codes for `query`.

        `query` is model output derived from a note, so it never reaches FTS5
        syntax: it is reduced to bare words, each quoted as a literal term.
        Operators like NEAR, AND or column filters cannot be expressed.
        """
        # Step 1: turn the query into an OR of quoted words, and fetch up to 200
        # matching descriptions in full-text (BM25) order.
        words = _WORD.findall(query.lower())
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in dict.fromkeys(words))

        rows = self._db.execute(
            "SELECT terms.code, terms.description, codes.title FROM terms"
            " JOIN codes ON codes.vocabulary = terms.vocabulary AND codes.code = terms.code"
            " WHERE terms MATCH ? AND terms.vocabulary = ?"
            " ORDER BY rank LIMIT ?",
            (match, vocabulary, _RAW_MATCHES),
        )

        # Step 2: re-rank by coverage and keep the best `limit` distinct codes.
        # BM25 alone favours short, specific descriptions: "sepsis" ranks
        # "Salmonella sepsis" above "Sepsis, unspecified organism", which is
        # the right code when the note says only "sepsis". So each code is
        # scored by its best description's coverage -- the share of its
        # meaningful words the query contains -- with BM25 order breaking ties.
        query_words = set(words) - _FILLER
        best: dict[str, tuple[float, int, Candidate]] = {}
        for position, (code, description, title) in enumerate(rows):
            described = set(_WORD.findall(description.lower())) - _FILLER
            coverage = len(described & query_words) / len(described) if described else 0.0
            if code not in best or coverage > best[code][0]:
                first = best[code][1] if code in best else position
                best[code] = (coverage, first, Candidate(code, title, description))

        ranked = sorted(best.values(), key=lambda b: (-b[0], b[1]))
        return [candidate for _, _, candidate in ranked[:limit]]

    def title(self, vocabulary: str, code: str) -> str | None:
        """The official title of `code`, or None if the index doesn't have it."""
        row = self._db.execute(
            "SELECT title FROM codes WHERE vocabulary = ? AND code = ?", (vocabulary, code)
        ).fetchone()
        return row[0] if row else None

    @cached_property
    def lexicon(self) -> frozenset[str]:
        """Short medication and condition names, for the groundedness check."""
        terms: set[str] = set()
        for (description,) in self._db.execute("SELECT description FROM terms"):
            head = description.split(",")[0].strip().lower()
            if (
                len(head.split()) <= _LEXICON_MAX_WORDS
                and not head.startswith(_LEXICON_SKIP_PREFIXES)
                and head not in _LEXICON_STOPWORDS
                and sum(ch.isalpha() for ch in head) >= _LEXICON_MIN_LETTERS
            ):
                terms.add(head)
        return frozenset(terms)

    @cached_property
    def drug_names(self) -> frozenset[str]:
        """RxNorm ingredient names, lower-cased, for the de-ID drug guard."""
        return frozenset(
            name
            for (title,) in self._db.execute(
                "SELECT title FROM codes WHERE vocabulary = ?", (RXNORM,)
            )
            if (name := title.strip().lower())
            and sum(ch.isalpha() for ch in name) >= _DRUG_MIN_LETTERS
        )


# --- Loaders for the public source files --------------------------------------


def load_icd10cm_order_file(path: Path) -> Iterator[CodeEntry]:
    """3-character categories from the CMS `icd10cm_order_<year>.txt`.

    Fixed-width: order number [0:5], code [6:13], billable flag [14], short
    description [16:76], long description [77:]. Codes carry no dot.
    """
    titles: dict[str, str] = {}
    descriptions: dict[str, list[str]] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            code = line[6:13].strip()
            long_description = line[77:].strip()
            if len(code) < 3 or not long_description:
                continue
            category = code[:3]
            if len(code) == 3:
                titles[category] = long_description
            descriptions.setdefault(category, []).append(long_description)

    for category, title in titles.items():
        yield CodeEntry(ICD10CM, category, title, tuple(descriptions[category]))


def load_rxnorm_ingredients(path: Path) -> Iterator[CodeEntry]:
    """Active RxNorm ingredients (SAB=RXNORM, TTY=IN) from `RXNCONSO.RRF`.

    Pipe-delimited: RXCUI [0], SAB [11], TTY [12], STR [14], SUPPRESS [16].
    """
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            fields = line.split("|")
            if fields[11] == "RXNORM" and fields[12] == "IN" and fields[16] == "N":
                yield CodeEntry(RXNORM, fields[0], fields[14], (fields[14],))
