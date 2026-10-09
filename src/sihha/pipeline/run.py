"""The pipeline: de-identify, extract, code.

    Document -> Deidentifier -> Extractor -> CodeAssigner -> Document

Order is the safety property. De-identification runs first and returns a new
document; every later stage receives only that copy, so nothing after this
line of code can see the original text, and no clinical text reaches the
model before PHI is gone (FR-3).

The surrogate map is handed back to the caller rather than kept, because it
is the one object that reverses de-identification: it must be encrypted under
the client's key or discarded, never stored alongside the results (FR-4).

Where this fits: `scripts/run_pipeline.py` builds one `Pipeline` and calls
`run()` once per ingested document. The three stages live in
`stages/deid.py`, `stages/extract.py` and `coding/assign.py`; the eval
harnesses wire the same stages by hand so they can score each one.
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from sihha.coding.assign import CodeAssigner
from sihha.coding.lookup import CodeIndex
from sihha.config import Settings
from sihha.domain import Document
from sihha.llm.client import JSONCompleter, MedGemmaClient
from sihha.pipeline.stages.deid import Deidentifier
from sihha.pipeline.stages.extract import Extractor


class Pipeline:
    """The three processing stages, run in a fixed order on one document at a time."""

    def __init__(
        self, deidentifier: Deidentifier, extractor: Extractor, assigner: CodeAssigner
    ) -> None:
        self._deidentifier = deidentifier
        self._extractor = extractor
        self._assigner = assigner

    @classmethod
    def build(
        cls,
        settings: Settings,
        index_path: Path,
        *,
        client: JSONCompleter | None = None,
        salt: str | None = None,
    ) -> Pipeline:
        """Wire the stages from settings. `client` overrides the model, for tests.

        `salt` defaults to `settings.surrogate_salt`, which refuses to run real
        data on the public default. It is read first, so that refusal comes
        before anything connects to the model.
        """
        salt = settings.surrogate_salt if salt is None else salt
        # One code index and one model connection, shared by every stage that needs them.
        index = CodeIndex(index_path)
        model = client if client is not None else MedGemmaClient(settings)
        return cls(
            Deidentifier(salt=salt, drug_names=index.drug_names),
            Extractor(
                model, lexicon=index.lexicon,
                frequency_penalty=settings.extraction_frequency_penalty,
            ),
            CodeAssigner(index, model),
        )

    def run(self, document: Document) -> tuple[Document, dict[str, str]]:
        """Process one document. Returns the result and the surrogate map."""
        started = time.perf_counter()
        # Step 1: replace every identifier with a realistic stand-in. From here
        # on, only `redacted` exists; the original text is never passed further.
        redacted, surrogate_map = self._deidentifier.deidentify(document)
        # Step 2: the model lists medications, conditions and lab findings, each
        # tied to the exact words in the note, and writes a summary.
        extracted = self._extractor.extract(redacted)
        # Step 3: attach an RxNorm or ICD-10-CM code to each medication and condition.
        coded = self._assigner.assign(extracted)
        # Wall time per document, for the latency NFR. Measured, not estimated.
        # A new dict: stage copies share the caller's, which must not change.
        elapsed = round(time.perf_counter() - started, 3)
        coded = replace(coded, metadata={**coded.metadata, "processing_seconds": elapsed})
        return coded, surrogate_map
