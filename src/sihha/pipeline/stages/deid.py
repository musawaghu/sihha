"""De-identification stage (FR-3, FR-4, FR-5).

Runs before every other stage. Nothing downstream should ever see the original
text -- `deidentify()` returns a new `Document` whose `text` is the redacted
version, and the mapping back to the originals is returned separately so it can
be encrypted under a client-held key rather than travelling with the document.

Two behaviours here are deliberate and worth understanding before tuning:

*Over-redaction is preferred.* PRD §9 lists missed PHI as the highest-risk
failure mode and specifies erring toward over-redaction in v1. The recognizers
therefore use broad patterns with low base scores, and `min_score` is set below
Presidio's default. Precision suffers; that is the intended trade.

*Category confusion is not a redaction failure.* If an MRN is caught but
labelled DATE_TIME, the patient is still protected -- the text is gone. The
category only matters for audit reporting. The eval harness reports both
`span recall` (did we catch it at all) and `category recall` (did we also label
it right), because conflating them would either overstate safety or understate
it.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace

from presidio_analyzer import AnalyzerEngine, RecognizerResult

from sihha.domain import Document, PHICategory, PHISpan, Span
from sihha.pipeline.stages.recognizers import custom_recognizers

# Presidio entity type -> HIPAA Safe Harbor category.
#
# Several map to a broader category than their name suggests, always in the
# safe direction: an ITIN is not literally an SSN but redacting it as one is
# correct behaviour, and a passport number is a Safe Harbor "other unique
# identifying number".
_ENTITY_TO_CATEGORY: dict[str, PHICategory] = {
    # Presidio built-ins
    "PERSON": PHICategory.NAME,
    "LOCATION": PHICategory.GEOGRAPHIC,
    "DATE_TIME": PHICategory.DATE,
    "PHONE_NUMBER": PHICategory.PHONE,
    "EMAIL_ADDRESS": PHICategory.EMAIL,
    "US_SSN": PHICategory.SSN,
    "US_ITIN": PHICategory.SSN,
    "URL": PHICategory.URL,
    "IP_ADDRESS": PHICategory.IP_ADDRESS,
    "MAC_ADDRESS": PHICategory.DEVICE_ID,
    "MEDICAL_LICENSE": PHICategory.LICENSE,
    "US_DRIVER_LICENSE": PHICategory.LICENSE,
    "US_PASSPORT": PHICategory.OTHER_UNIQUE_ID,
    "UK_NHS": PHICategory.OTHER_UNIQUE_ID,
    "US_BANK_NUMBER": PHICategory.ACCOUNT,
    "CREDIT_CARD": PHICategory.ACCOUNT,
    "IBAN_CODE": PHICategory.ACCOUNT,
    "CRYPTO": PHICategory.ACCOUNT,
    # Custom recognizers
    "MEDICAL_RECORD_NUMBER": PHICategory.MRN,
    "ACCOUNT_NUMBER": PHICategory.ACCOUNT,
    "HEALTH_PLAN_ID": PHICategory.HEALTH_PLAN_ID,
    "LICENSE_NUMBER": PHICategory.LICENSE,
    "VEHICLE_IDENTIFIER": PHICategory.VEHICLE_ID,
    "DEVICE_IDENTIFIER": PHICategory.DEVICE_ID,
    "OTHER_UNIQUE_ID": PHICategory.OTHER_UNIQUE_ID,
    "BIOMETRIC_IDENTIFIER": PHICategory.BIOMETRIC,
    "FACE_PHOTO": PHICategory.FACE_PHOTO,
    "FACILITY_NAME": PHICategory.GEOGRAPHIC,
    "STREET_ADDRESS": PHICategory.GEOGRAPHIC,
}

# NRP (nationality / religious / political affiliation) is intentionally absent:
# it is not a Safe Harbor identifier, and redacting it would strip clinically
# relevant context for no privacy gain.

# Trailing characters Presidio commonly absorbs into a match. Sentence-final
# punctuation on a URL is the frequent case; leaving it in shifts the span end
# and turns an exact-match hit into a miss during evaluation.
_TRIM_CHARS = " \t\n.,;:!?\"'"

# Parentheses are trimmed only when unmatched within the span. Stripping them
# unconditionally turns "(617) 555-0143" into "617) 555-0143", which leaves a
# stray "(" in the redacted output and makes the recorded span disagree with
# the identifier as written.
_PAREN_OPEN = "("
_PAREN_CLOSE = ")"

# Words that, appearing shortly before a phone-shaped match, mean it is a fax.
# Presidio cannot distinguish the two -- they are the same pattern -- so the
# label comes from context.
_FAX_CONTEXT = ("fax", "facsimile")
_FAX_LOOKBACK = 20

# Labelled header fields, e.g. "MRN: 6088743" or "Patient Name: Nadia Thornbury".
#
# Statistical NER misses individual names and places at a rate that a >=0.99
# recall gate cannot absorb -- a name it has not seen is simply not tagged. But
# a value sitting after "Patient Name:" is PHI regardless of whether a model
# recognises it, because the label says so. Reading the label is more reliable
# than recognising the value.
#
# This keys on document structure, not on any list of names or places, so it
# generalises to real discharge summaries rather than fitting the synthetic
# fixtures.
_FIELD_LABELS: dict[str, PHICategory] = {
    "patient name": PHICategory.NAME,
    "patient": PHICategory.NAME,
    "name": PHICategory.NAME,
    "attending physician": PHICategory.NAME,
    "attending": PHICategory.NAME,
    "physician": PHICategory.NAME,
    "provider": PHICategory.NAME,
    "referring provider": PHICategory.NAME,
    "surgeon": PHICategory.NAME,
    "next of kin": PHICategory.NAME,
    "emergency contact": PHICategory.NAME,
    "address": PHICategory.GEOGRAPHIC,
    "home address": PHICategory.GEOGRAPHIC,
    "city": PHICategory.GEOGRAPHIC,
    "zip": PHICategory.GEOGRAPHIC,
    "postal code": PHICategory.GEOGRAPHIC,
    "phone": PHICategory.PHONE,
    "telephone": PHICategory.PHONE,
    "mobile": PHICategory.PHONE,
    "cell": PHICategory.PHONE,
    "fax": PHICategory.FAX,
    "email": PHICategory.EMAIL,
    "e-mail": PHICategory.EMAIL,
    "ssn": PHICategory.SSN,
    "social security": PHICategory.SSN,
    "mrn": PHICategory.MRN,
    "medical record number": PHICategory.MRN,
    "chart number": PHICategory.MRN,
    "account number": PHICategory.ACCOUNT,
    "account": PHICategory.ACCOUNT,
    "insurance id": PHICategory.HEALTH_PLAN_ID,
    "member id": PHICategory.HEALTH_PLAN_ID,
    "policy number": PHICategory.HEALTH_PLAN_ID,
    "subscriber id": PHICategory.HEALTH_PLAN_ID,
    "provider license": PHICategory.LICENSE,
    "license": PHICategory.LICENSE,
    "npi": PHICategory.LICENSE,
    "date of birth": PHICategory.DATE,
    "dob": PHICategory.DATE,
    "admission date": PHICategory.DATE,
    "discharge date": PHICategory.DATE,
}

# Labels whose value should stop at a comma. "Attending Physician: Dr. Omar
# Osei, Cardiology" -- the specialty after the comma is clinical context worth
# keeping, not PHI.
_COMMA_TERMINATED = {PHICategory.NAME}

# Confidence assigned to label-derived spans. High: the label is direct
# evidence, stronger than a statistical model's guess about the value.
_FIELD_LABEL_SCORE = 0.85

# Names following a clinical title, in running prose rather than a header --
# "Results were reviewed by Dr. Emeka Villanueva."
#
# The same reasoning as field labels applies: statistical NER tags names it has
# seen and misses names it has not, which a >=0.99 gate cannot tolerate. A
# title is structural evidence that whatever follows is a person, independent
# of whether the model knows that particular name. Only the name is captured;
# the title itself identifies nobody.
_TITLE_NAME = re.compile(
    r"\b(?:Dr|Doctor|Prof|Professor|Mr|Mrs|Ms|Miss|Sr|Sister|Nurse)\.?\s+"
    r"((?:[A-Z][A-Za-z'\-]+)(?:\s+[A-Z][A-Za-z'\-]+){0,2})"
)
_TITLE_NAME_SCORE = 0.8


class Deidentifier:
    """Detects and replaces PHI in clinical text."""

    def __init__(self, *, min_score: float = 0.3, salt: str = "sihha") -> None:
        """
        `min_score` sits below Presidio's usual 0.4 because the custom
        recognizers carry low base scores by design and rely on context
        boosting; raising it silently drops the broad-pattern matches that
        exist to catch unfamiliar identifier formats.

        `salt` makes surrogate tokens non-guessable. It must be stable for a
        client (so the same MRN maps to the same token across their documents)
        and must not be shared between clients.
        """
        self._min_score = min_score
        self._salt = salt
        self._analyzer = AnalyzerEngine()
        for recognizer in custom_recognizers():
            self._analyzer.registry.add_recognizer(recognizer)

    # --- Public API --------------------------------------------------------

    def detect(self, text: str) -> list[PHISpan]:
        """Return the PHI spans found in `text`, resolved and non-overlapping."""
        results = self._analyzer.analyze(
            text=text, language="en", score_threshold=self._min_score
        )
        candidates = self._to_phi_spans(text, results)
        candidates.extend(self._labelled_field_spans(text))
        candidates.extend(self._title_name_spans(text))
        return self._resolve_overlaps(candidates)

    def deidentify(self, document: Document) -> tuple[Document, dict[str, str]]:
        """Redact `document`, returning the redacted copy and the surrogate map.

        The map is `{surrogate_token: original_value}`. It is returned rather
        than stored so the caller can encrypt it under the client's key --
        the platform must never hold it in plaintext (FR-4).
        """
        spans = self.detect(document.text)
        redacted_text, surrogate_map, placed = self._apply_surrogates(document.text, spans)
        return replace(document, text=redacted_text, phi_spans=placed), surrogate_map

    # --- Detection internals ----------------------------------------------

    def _to_phi_spans(self, text: str, results: list[RecognizerResult]) -> list[PHISpan]:
        spans: list[PHISpan] = []
        for result in results:
            category = _ENTITY_TO_CATEGORY.get(result.entity_type)
            if category is None:
                continue  # not a Safe Harbor identifier

            bounds = self._trim(text, result.start, result.end)
            if bounds is None:
                continue
            start, end = self._expand_to_token(text, *bounds)

            if category is PHICategory.PHONE and self._looks_like_fax(text, start):
                category = PHICategory.FAX

            spans.append(
                PHISpan(
                    span=Span(start=start, end=end, text=text[start:end]),
                    category=category,
                    confidence=result.score,
                )
            )
        return spans

    @staticmethod
    def _trim(text: str, start: int, end: int) -> tuple[int, int] | None:
        """Strip surrounding punctuation Presidio absorbed into the match.

        Parentheses are handled separately from other punctuation: one is
        dropped only when its partner is absent from the span, so grouped
        formats like "(617) 555-0143" survive intact.
        """
        changed = True
        while changed and start < end:
            changed = False

            while start < end and text[start] in _TRIM_CHARS:
                start += 1
                changed = True
            while end > start and text[end - 1] in _TRIM_CHARS:
                end -= 1
                changed = True

            if (
                start < end
                and text[start] == _PAREN_OPEN
                and _PAREN_CLOSE not in text[start:end]
            ):
                start += 1
                changed = True
            if (
                end > start
                and text[end - 1] == _PAREN_CLOSE
                and _PAREN_OPEN not in text[start:end]
            ):
                end -= 1
                changed = True

        return (start, end) if end > start else None

    def _labelled_field_spans(self, text: str) -> list[PHISpan]:
        """Redact values following a known PHI field label.

        Scans line by line. A line of the form "<label>: <value>" where the
        label is a known PHI field yields the value as PHI, whether or not any
        recogniser matched it.
        """
        spans: list[PHISpan] = []
        offset = 0

        for line in text.splitlines(keepends=True):
            separator = line.find(":")
            if separator > 0:
                label = line[:separator].strip().lower()
                category = _FIELD_LABELS.get(label)
                if category is not None:
                    bounds = self._field_value_bounds(line, separator, category)
                    if bounds is not None:
                        start, end = bounds
                        spans.append(
                            PHISpan(
                                span=Span(
                                    start=offset + start,
                                    end=offset + end,
                                    text=line[start:end],
                                ),
                                category=category,
                                confidence=_FIELD_LABEL_SCORE,
                            )
                        )
            offset += len(line)

        return spans

    @staticmethod
    def _title_name_spans(text: str) -> list[PHISpan]:
        """Names following a clinical or honorific title in running prose."""
        return [
            PHISpan(
                span=Span(start=match.start(1), end=match.end(1), text=match.group(1)),
                category=PHICategory.NAME,
                confidence=_TITLE_NAME_SCORE,
            )
            for match in _TITLE_NAME.finditer(text)
        ]

    @staticmethod
    def _field_value_bounds(
        line: str, separator: int, category: PHICategory
    ) -> tuple[int, int] | None:
        """Bounds of the value portion of a labelled line."""
        start = separator + 1
        end = len(line)

        if category in _COMMA_TERMINATED:
            comma = line.find(",", start)
            if comma != -1:
                end = comma

        while start < end and line[start] in _TRIM_CHARS:
            start += 1
        while end > start and line[end - 1] in _TRIM_CHARS:
            end -= 1
        return (start, end) if end > start else None

    @staticmethod
    def _expand_to_token(text: str, start: int, end: int) -> tuple[int, int]:
        """Grow the span outward to whole alphanumeric tokens.

        Competing recognizers frequently match overlapping prefixes of the same
        identifier -- "BC400742608" can match as "BC4007426" under one pattern
        and the full string under another. When the shorter reading wins
        overlap resolution, redaction stops mid-token and leaves "08" in the
        output.

        A partially redacted identifier is a leak, and there is no case where
        redacting to the token boundary is wrong: the surrounding characters
        belong to the same word as the matched identifier. So the span always
        expands to the boundary.
        """
        while start > 0 and text[start - 1].isalnum():
            start -= 1
        while end < len(text) and text[end].isalnum():
            end += 1
        return start, end

    @staticmethod
    def _looks_like_fax(text: str, start: int) -> bool:
        window = text[max(0, start - _FAX_LOOKBACK) : start].lower()
        return any(word in window for word in _FAX_CONTEXT)

    @staticmethod
    def _resolve_overlaps(spans: list[PHISpan]) -> list[PHISpan]:
        """Greedily keep the widest span from each overlapping cluster.

        Presidio routinely returns several readings of the same characters --
        a seven-digit MRN also matches the account-number and driver-licence
        patterns, and "Dr. Emeka Villanueva" yields both a title-derived span
        covering the full name and an NER span covering only the surname.

        Width is ordered ahead of confidence deliberately. Resolving by score
        first lets a high-confidence narrow match beat a lower-confidence span
        that contains it, and redaction then stops mid-name and leaks the
        remainder -- which is how "Emeka" survived while "Villanueva" was
        removed. Since one span containing another is always at least as long,
        ordering by width means the container wins, and no overlapping cluster
        can leave part of an identifier behind.

        Confidence still breaks ties between equal-width readings.
        """
        ordered = sorted(
            spans,
            key=lambda p: (p.span.end - p.span.start, p.confidence or 0.0),
            reverse=True,
        )
        kept: list[PHISpan] = []
        for candidate in ordered:
            if not any(candidate.span.overlaps(k.span) for k in kept):
                kept.append(candidate)
        return sorted(kept, key=lambda p: p.span.start)

    # --- Redaction internals ----------------------------------------------

    def _surrogate(self, value: str, category: PHICategory) -> str:
        """Deterministic, non-reversible token for a PHI value.

        Deterministic so the same patient identifier maps to the same token
        across documents, which downstream linkage depends on. Non-reversible
        because the token itself must leak nothing -- recovery happens through
        the encrypted map, not by inverting the token.
        """
        digest = hashlib.sha256(f"{self._salt}:{category.value}:{value}".encode()).hexdigest()
        return f"[{category.value.upper()}_{digest[:8]}]"

    def _apply_surrogates(
        self, text: str, spans: list[PHISpan]
    ) -> tuple[str, dict[str, str], list[PHISpan]]:
        """Replace each span with its surrogate, rebuilding offsets as we go.

        Replacement runs left to right while tracking the running offset delta,
        so the returned spans point at the *redacted* text. Downstream stages
        and the dashboard read those offsets, so they have to describe the
        document that actually exists after this stage.
        """
        parts: list[str] = []
        surrogate_map: dict[str, str] = {}
        placed: list[PHISpan] = []
        cursor = 0
        offset = 0

        for phi in spans:
            surrogate = self._surrogate(phi.span.text, phi.category)
            surrogate_map[surrogate] = phi.span.text

            parts.append(text[cursor : phi.span.start])
            parts.append(surrogate)

            new_start = phi.span.start + offset
            new_end = new_start + len(surrogate)
            placed.append(
                PHISpan(
                    span=Span(start=new_start, end=new_end, text=surrogate),
                    category=phi.category,
                    confidence=phi.confidence,
                    surrogate=surrogate,
                )
            )

            offset += len(surrogate) - (phi.span.end - phi.span.start)
            cursor = phi.span.end

        parts.append(text[cursor:])
        return "".join(parts), surrogate_map, placed
