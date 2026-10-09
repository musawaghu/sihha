"""Code assignment: retrieve candidates, let the model select (FR-9, FR-10, FR-11).

    entity -> index.search -> top-5 candidates -> model picks one or none
                                                      |
                             not among the candidates, or none -> review

The model never writes a code. It returns the code of one candidate it was
shown, and anything else -- a code it invented, a candidate from another
item, a malformed string -- fails validation and goes to review. That check
is stronger than confirming the code exists: a real code for the wrong
condition passes an existence check, but not "was this offered for this
mention".

Nothing the extraction model wrote is put in front of the selection model.
The prompt carries the mention's text *as it appears in the note* and the
candidates' descriptions from the reference list. The extractor's normalised
name only drives the search, which reduces it to bare words first.

One call per document, not per entity: a discharge summary has dozens of
entities, and per-entity calls would multiply latency by that count.

Where this fits: step 3 of `pipeline/run.py`, after extraction. Candidates
come from `coding/lookup.py`; the model call goes through `llm/client.py`.
The coded `Document` is the pipeline's final output.
"""

from __future__ import annotations

from dataclasses import replace

from pydantic import BaseModel, ConfigDict, Field

from sihha.coding.lookup import ICD10CM, RXNORM, Candidate, CodeIndex
from sihha.domain import ClinicalEntity, Document, EntityType, ReviewItem, ReviewReason
from sihha.llm.client import JSONCompleter, LLMError

_VOCABULARY = {EntityType.MEDICATION: RXNORM, EntityType.CONDITION: ICD10CM}
_CANDIDATES = 5


# The model's reply: for each numbered item, the code it picked, or null.
# `#` comments, not docstrings: Pydantic would copy a docstring into the
# schema that is sent to the model.
class _Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: int = Field(ge=0)
    code: str | None = Field(max_length=20)


class SelectionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selections: list[_Selection] = Field(max_length=500)


SYSTEM_PROMPT = """\
You assign standard medical codes to mentions from a clinical note.

Each item gives a mention exactly as written in the note, followed by candidate \
codes from a reference list. For each item, choose the one candidate that means \
the same thing as the mention. If none of them does, choose null.

Choose only codes listed under that item. Never write a code that is not listed.

Return JSON: {"selections": [{"item": <item number>, "code": "<code>" or null}]}, \
one entry per item.
"""


class CodeAssigner:
    """Gives each medication an RxNorm code and each condition an ICD-10-CM code."""

    def __init__(self, index: CodeIndex, client: JSONCompleter) -> None:
        self._index = index
        self._client = client

    def assign(self, document: Document) -> Document:
        """Return a copy of `document` with codes on its medications and conditions."""
        # Mentions with the same text and search share one item, so a drug
        # listed in the course and again at discharge is asked about once.
        items: list[tuple[str, str, list[Candidate]]] = []  # (vocabulary, mention, candidates)
        item_of: dict[int, int] = {}  # entity position -> item number
        seen: dict[tuple[str, str, str], int] = {}

        # Step 1: look up the 5 closest codes for each distinct mention.
        for position, entity in enumerate(document.entities):
            vocabulary = _VOCABULARY.get(entity.entity_type)
            if vocabulary is None:
                continue  # lab findings are not coded in MVP
            mention = " ".join(entity.span.text.split())
            query = entity.normalized_name or mention
            key = (vocabulary, mention.lower(), query.lower())
            if key not in seen:
                seen[key] = len(items)
                candidates = self._index.search(vocabulary, query, _CANDIDATES)
                items.append((vocabulary, mention, candidates))
            item_of[position] = seen[key]

        # Step 2: pick one code per mention (one model call for the whole document).
        chosen, failure = self._select(items)

        # Step 3: copy each chosen code onto its entities; the rest go to review as uncoded.
        entities: list[ClinicalEntity] = []
        review: list[ReviewItem] = []
        for position, entity in enumerate(document.entities):
            if position not in item_of:
                entities.append(entity)
                continue
            vocabulary, mention, candidates = items[item_of[position]]
            code = chosen.get(item_of[position])
            if code is None:
                reason = failure or (
                    "no candidate codes found" if not candidates else "no candidate fits"
                )
                review.append(
                    ReviewItem(
                        ReviewReason.UNCODED,
                        f"{entity.entity_type.value} {mention!r}: {reason}",
                    )
                )
                entities.append(entity)
                continue
            entities.append(replace(entity, concept_code=code, vocabulary_id=vocabulary))

        return replace(
            document, entities=entities, review_items=[*document.review_items, *review]
        )

    def _select(
        self, items: list[tuple[str, str, list[Candidate]]]
    ) -> tuple[dict[int, str], str | None]:
        """Chosen code per item number, plus a failure reason if the call failed."""
        chosen: dict[int, str] = {}
        ask: list[int] = []
        for number, (_, mention, candidates) in enumerate(items):
            if not candidates:
                continue
            # A candidate named exactly like the mention needs no model call --
            # "furosemide" is RxNorm ingredient "furosemide".
            exact = [c for c in candidates if c.title.lower() == mention.lower()]
            if exact:
                chosen[number] = exact[0].code
            else:
                ask.append(number)

        if not ask:
            return chosen, None
        # Ask the model about the rest, then keep only codes that were offered for that item.
        try:
            output = self._client.complete_json(
                SYSTEM_PROMPT, _user_prompt(items, ask), SelectionOutput
            )
        except LLMError as exc:
            return chosen, f"code selection failed: {exc}"

        for selection in output.selections:
            if selection.item not in ask or selection.code is None:
                continue
            offered = {c.code for c in items[selection.item][2]}
            if selection.code in offered:
                chosen[selection.item] = selection.code
        return chosen, None


def _user_prompt(items: list[tuple[str, str, list[Candidate]]], ask: list[int]) -> str:
    """The numbered list of mentions, each with its candidate codes, for the selection call."""
    lines: list[str] = []
    for number in ask:
        _, mention, candidates = items[number]
        # The mention is note text; newlines are already collapsed, so it
        # cannot forge an "Item" line of its own.
        lines.append(f'Item {number}: "{mention}"')
        for candidate in candidates:
            detail = (
                candidate.title
                if candidate.matched == candidate.title
                else f"{candidate.title} (includes: {candidate.matched})"
            )
            lines.append(f"  {candidate.code}: {detail}")
        lines.append("")
    return "\n".join(lines)
