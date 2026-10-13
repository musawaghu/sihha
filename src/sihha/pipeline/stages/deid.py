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

Where this fits: step 1 of `pipeline/run.py`. Detection combines Presidio's
built-in recognizers, the custom ones in `recognizers.py`, and the rules in
this file; replacement draws realistic fakes from `synth/surrogates.py`. The
redacted `Document` goes on to `extract.py`; the surrogate map goes back to
the caller. `eval/deid_eval.py` scores `detect()` against synthetic gold.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from datetime import datetime, timedelta

from presidio_analyzer import AnalyzerEngine, RecognizerResult

from sihha.domain import Document, PHICategory, PHISpan, Span
from sihha.pipeline.stages.recognizers import custom_recognizers
from sihha.synth.surrogates import CATEGORY_GENERATORS, SurrogateGenerator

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

# Labels whose value may stop at a comma. "Attending Physician: Dr. Omar Osei,
# Cardiology" -- the specialty after the comma is clinical context worth
# keeping, not PHI. But "Patient Name: Osei, Omar" is surname-first, the usual
# EHR header layout, and there the comma is inside the name. So the value stops
# at the comma only when everything after it is a credential or a specialty;
# anything else is redacted to the end of the line. An unfamiliar suffix then
# costs an over-redaction, never a leaked first name.
_COMMA_TERMINATED = {PHICategory.NAME}

# Compared lower-cased with dots removed, so "M.D." matches "md".
_NOT_A_NAME = frozenset(
    {
        # Credentials
        "md", "do", "mbbs", "mbchb", "phd", "np", "pa", "pa-c", "rn", "bsn", "msn",
        "aprn", "fnp", "fnp-c", "dnp", "crna", "cnm", "lpn", "pharmd", "rph", "dds",
        "dmd", "dpm", "mph", "facp", "facc", "facs", "frcp",
        # Specialties and services
        "allergy and immunology", "anesthesiology", "cardiac surgery",
        "cardiology", "cardiothoracic surgery", "critical care", "dermatology",
        "electrophysiology", "emergency medicine", "endocrinology", "ent",
        "family medicine", "gastroenterology", "general surgery", "geriatrics",
        "gynecology", "hematology", "hematology/oncology", "hematology-oncology",
        "hepatology", "hospital medicine", "hospitalist", "infectious disease",
        "infectious diseases", "internal medicine", "interventional radiology",
        "nephrology", "neurology", "neurosurgery", "ob/gyn", "obstetrics",
        "obstetrics and gynecology", "oncology", "ophthalmology",
        "orthopaedic surgery", "orthopaedics", "orthopedic surgery", "orthopedics",
        "otolaryngology", "palliative care", "pathology", "pediatrics",
        "physical medicine and rehabilitation", "plastic surgery", "psychiatry",
        "pulmonary", "pulmonary and critical care", "pulmonology", "radiology",
        "rehabilitation", "rheumatology", "surgery", "transplant surgery",
        "trauma surgery", "urology", "vascular surgery",
    }
)

# Confidence assigned to label-derived spans. High: the label is direct
# evidence, stronger than a statistical model's guess about the value.
_FIELD_LABEL_SCORE = 0.85

# A label with nothing after it ("Patient Name:" and the name on the line
# below) takes the next line as its value -- but only a short line that is not
# a field of its own, so a heading followed by prose keeps the prose.
# "Patient:" is left out entirely: it also heads narrative sections, where the
# next line is about the patient rather than their name.
_NEXT_LINE_MAX_CHARS = 60
_HEADING_LABELS = frozenset({"patient"})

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

# Places following a preposition that introduces one -- "in Revere",
# "transferred to Lakeshore General".
#
# Same argument as the two rules above, and the same reason a gazetteer is the
# wrong instrument: NER tags the place names it was trained on and misses the
# rest, and "Revere" reads as a surname. A list of cities only moves the
# boundary to the edge of the list, while the preposition is evidence about
# whatever follows it, listed or not.
#
# `[A-Z][a-z]` requires a capitalised word with a lower-case second letter, so
# ward acronyms (ICU, ED, PACU) are left alone.
_PLACE_CONTEXT = re.compile(
    # A setting word, then a preposition, then the place. The preposition
    # alone is not enough: "in Trendelenburg positioning" would become a town.
    r"\b(?:department|hospital|clinic|facility|center|centre|campus|residence"
    r"|resident|resides?|lives?|transferred|discharged|admitted|presented"
    r"|returned|referred|born)\b[^.\n]{0,40}?"
    r"\b(?:in|to|from|of|near)\s+"
    r"((?:[A-Z][a-z][A-Za-z'\-]*)(?:\s+[A-Z][a-z][A-Za-z'\-]*){0,3})"
)
_PLACE_CONTEXT_SCORE = 0.7

# Capitalised words that follow those prepositions without naming a place: a
# month ("in January"), a care setting ("in Room 4", "discharged to Hospice"),
# or a title that a name follows ("presented to Dr. Rosa Novotny", where the
# title rule already owns the name).
_NOT_A_PLACE = frozenset(
    {
        "january", "february", "march", "april", "may", "june", "july",
        "august", "september", "october", "november", "december",
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
        "sunday", "room", "bed", "unit", "clinic", "ward", "theatre",
        "surgery", "recovery", "hospice", "rehab", "telemetry", "isolation",
        "dr", "doctor", "prof", "professor", "mr", "mrs", "ms", "miss",
        "nurse", "sister",
    }
)

# Date formats the redactor can parse and therefore shift. A shifted date is
# written back in the format it arrived in. Anything unparsed gets a random
# fake date instead, which is still safe -- only the interval is lost.
_DATE_FORMATS = (
    "%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%d-%b-%Y",
    "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y",
)
# Shift range in days. The floor keeps a shifted date from landing near the
# original; the ceiling stays well short of a year, so month and day can never
# come back unchanged under a different year.
_MIN_SHIFT_DAYS = 15
_MAX_SHIFT_DAYS = 180

# Draws attempted before a surrogate is made unique by suffix. Only reached
# when a document holds more distinct values in one category than the fake
# pool does -- there are six fake cities.
_MAX_SURROGATE_DRAWS = 20

_HOSPITAL_WORDS = ("hospital", "medical center", "clinic", "health center")

# Statistical NER results that are clinical content, not identifiers. spaCy
# tags "daily" and "3 days" as DATE and "50 mcg" as whatever it guesses, and
# once the surrogate is a realistic fake that mistake stops being a visible
# placeholder and becomes misinformation: "furosemide 40 mg twice daily" turns
# into "furosemide 40 mg twice 05/04/2024", in exactly the fields extraction
# reads. Each pattern matches the *whole* span, so a real identifier that
# merely contains one of these words is untouched.
_NUMBER_WORD = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_NOT_PHI = (
    # Dosing frequency: "daily", "twice daily", "every 6 hours", "every morning".
    re.compile(
        r"(?:(?:once|twice|three times)\s+)?(?:daily|nightly|weekly|monthly|hourly)"
        r"|every\s+(?:other\s+)?(?:\d+\s+)?(?:morning|evening|night|hours?|days?|weeks?)",
        re.IGNORECASE,
    ),
    # Duration: "3 days", "three-day", "2 weeks".
    re.compile(_NUMBER_WORD + r"[\s-]+(?:hours?|days?|weeks?|months?)", re.IGNORECASE),
    # Dose amount: "50 mcg", "20 units", or the unit alone.
    re.compile(
        r"(?:\d+(?:\.\d+)?\s*)?(?:mg|mcg|g|kg|ml|l|meq|units?|puffs?|tabs?|tablets?)",
        re.IGNORECASE,
    ),
)
# Ages are PHI only above 89 (Safe Harbor aggregates those into "90 or older"),
# so an age span is dropped only when it is 89 or under.
_AGE = re.compile(r"(\d{1,3})[\s-]+(?:year|yr)s?(?:[\s-]+old)?", re.IGNORECASE)

# A dose, route or schedule straight after a word is what separates a drug from
# a person: "apixaban 5 mg PO daily" against "Emeka Zhao". Matched against the
# text following the span, so it anchors at the start.
_DOSE_CUE = re.compile(
    r"^[\s,(-]*(?:"
    r"\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|meq|units?|puffs?|tabs?|tablets?|%)"
    r"|(?:po|iv|im|sq|subq|sl|pr|inh|inhaled|nebulized|topical|"
    r"daily|nightly|bid|tid|qid|qhs|prn)\b"
    r")",
    re.IGNORECASE,
)
_DOSE_CUE_WINDOW = 40


class Deidentifier:
    """Detects and replaces PHI in clinical text."""

    def __init__(
        self,
        *,
        min_score: float = 0.3,
        salt: str = "sihha",
        drug_names: frozenset[str] = frozenset(),
    ) -> None:
        """
        `min_score` sits below Presidio's usual 0.4 because the custom
        recognizers carry low base scores by design and rely on context
        boosting; raising it silently drops the broad-pattern matches that
        exist to catch unfamiliar identifier formats.

        `salt` makes surrogate tokens non-guessable. It must be stable for a
        client (so the same MRN maps to the same token across their documents)
        and must not be shared between clients.

        `drug_names` are lower-cased ingredient names, usually
        `CodeIndex.drug_names`. Empty means the drug guard is off.
        """
        self._min_score = min_score
        self._salt = salt
        self._drug_names = drug_names
        self._analyzer = AnalyzerEngine()
        for recognizer in custom_recognizers():
            self._analyzer.registry.add_recognizer(recognizer)

    # --- Public API --------------------------------------------------------

    def detect(self, text: str) -> list[PHISpan]:
        """Return the PHI spans found in `text`, resolved and non-overlapping."""
        # Step 1: run Presidio, with the custom recognizers registered in __init__.
        results = self._analyzer.analyze(
            text=text, language="en", score_threshold=self._min_score
        )
        # Evidence-backed spans first: overlap resolution breaks ties in this
        # order, and a field label states the category outright where a
        # recogniser only infers it from shape. "MRN: 6088743" was being
        # redacted as a date, because seven digits also read as one.
        # Step 2: collect candidates from this file's rules, then Presidio's hits.
        candidates = self._labelled_field_spans(text)
        candidates.extend(self._title_name_spans(text))
        candidates.extend(self._place_context_spans(text))
        candidates.extend(self._to_phi_spans(text, results))
        # Step 3: where candidates overlap, keep one per cluster.
        return self._resolve_overlaps(candidates)

    def deidentify(self, document: Document) -> tuple[Document, dict[str, str]]:
        """Redact `document`, returning the redacted copy and the surrogate map.

        The map is `{surrogate_token: original_value}`. It is returned rather
        than stored so the caller can encrypt it under the client's key --
        the platform must never hold it in plaintext (FR-4).
        """
        # Step 1: find every identifier.
        spans = self.detect(document.text)
        # Step 2: pick this document's date shift, so all its dates move together.
        shift = self._date_shift(document.document_id)
        # Step 3: swap each identifier for a fake and recompute the offsets.
        redacted_text, surrogate_map, placed = self._apply_surrogates(
            document.text, spans, shift
        )
        return replace(document, text=redacted_text, phi_spans=placed), surrogate_map

    # --- Detection internals ----------------------------------------------

    def _to_phi_spans(self, text: str, results: list[RecognizerResult]) -> list[PHISpan]:
        """Turn Presidio's hits into `PHISpan`s, dropping the ones that are clinical text."""
        spans: list[PHISpan] = []
        for result in results:
            category = _ENTITY_TO_CATEGORY.get(result.entity_type)
            if category is None:
                continue  # not a Safe Harbor identifier

            bounds = self._trim(text, result.start, result.end)
            if bounds is None:
                continue
            start, end = self._expand_to_token(text, *bounds)
            if _is_clinical_content(text[start:end]) or self._is_dosed_drug(text, start, end):
                continue

            if category is PHICategory.GEOGRAPHIC and _is_lower_case_prose(text[start:end]):
                # Presidio reads diagnoses as places: "sepsis", "atrial
                # fibrillation" and "cellulitis" all arrive as LOCATION. A
                # place in a clinical note is capitalised -- Quincy, Revere --
                # while prose is not, so case separates them where a
                # vocabulary lookup cannot (clinical synonyms like "acute
                # kidney injury" are in no code description).
                continue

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

    def _is_dosed_drug(self, text: str, start: int, end: int) -> bool:
        """Whether the span is a known drug name carrying a dose or route.

        Presidio reads `apixaban` as a person's name, and a realistic surrogate
        then turns "apixaban 5 mg PO" into "Emeka Zhao 5 mg PO" — a drug that
        does not exist, in the field extraction reads. Measured at 5.7% of gold
        medication mentions destroyed.

        The dose cue is required, not optional: a patient really can be called
        Rosemary, and a name that reaches the model is a PHI leak, while a drug
        that gets redacted is only a miss. Without a cue the span stays PHI.
        """
        if not self._drug_names:
            return False
        if text[start:end].strip().lower() not in self._drug_names:
            return False
        return _DOSE_CUE.match(text[end : end + _DOSE_CUE_WINDOW]) is not None

    @staticmethod
    def _trim(text: str, start: int, end: int) -> tuple[int, int] | None:
        """Strip surrounding punctuation Presidio absorbed into the match.

        Parentheses are handled separately from other punctuation: one is
        dropped only when its partner is absent from the span, so grouped
        formats like "(617) 555-0143" survive intact.
        """
        # No identifier spans a paragraph break. NER sometimes reads the last
        # words of one section and the heading of the next as a single
        # organisation -- "atrial fibrillation\n\nHOSPITAL COURSE" became
        # "St. Aldwyn's Hospital COURSE", taking a diagnosis with it.
        paragraph = text.find("\n\n", start, end)
        if paragraph != -1:
            end = paragraph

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
        recogniser matched it. A label with no value takes a short next line
        instead (`_NEXT_LINE_MAX_CHARS`).
        """
        spans: list[PHISpan] = []
        lines = text.splitlines(keepends=True)
        offset = 0

        def add(line_offset: int, line: str, bounds: tuple[int, int], category: PHICategory):
            start, end = bounds
            spans.append(
                PHISpan(
                    span=Span(line_offset + start, line_offset + end, line[start:end]),
                    category=category,
                    confidence=_FIELD_LABEL_SCORE,
                )
            )

        for i, line in enumerate(lines):
            separator = line.find(":")
            if separator > 0:
                label = line[:separator].strip().lower()
                category = _FIELD_LABELS.get(label)
                if category is not None:
                    bounds = self._field_value_bounds(line, separator + 1, category)
                    if bounds is not None:
                        add(offset, line, bounds, category)
                    elif label not in _HEADING_LABELS and i + 1 < len(lines):
                        # Nothing after the label: the value may be on the next line.
                        following = lines[i + 1]
                        if ":" not in following and len(following.strip()) <= _NEXT_LINE_MAX_CHARS:
                            bounds = self._field_value_bounds(following, 0, category)
                            if bounds is not None:
                                add(offset + len(line), following, bounds, category)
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
    def _place_context_spans(text: str) -> list[PHISpan]:
        """Places introduced by a preposition, whatever NER makes of them."""
        spans = []
        for match in _PLACE_CONTEXT.finditer(text):
            value = match.group(1)
            if value.split()[0].lower() in _NOT_A_PLACE:
                continue
            spans.append(
                PHISpan(
                    span=Span(start=match.start(1), end=match.end(1), text=value),
                    category=PHICategory.GEOGRAPHIC,
                    confidence=_PLACE_CONTEXT_SCORE,
                )
            )
        return spans

    @staticmethod
    def _field_value_bounds(
        line: str, start: int, category: PHICategory
    ) -> tuple[int, int] | None:
        """Bounds of the value in `line`, which begins at `start`."""
        end = len(line)

        if category in _COMMA_TERMINATED:
            comma = line.find(",", start)
            if comma != -1 and all(
                part.strip().replace(".", "").lower() in _NOT_A_NAME
                for part in line[comma + 1 :].split(",")
            ):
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
        """Whether "fax" appears just before a phone number, so it is filed as FAX."""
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

        Confidence breaks ties between equal-width readings, and input order
        breaks what confidence cannot: two readings of the identical
        characters at the identical score. `sorted` is stable, so the caller
        decides that case by passing evidence-backed spans -- a labelled field,
        a clinical title -- ahead of recogniser guesses.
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

    def _surrogate(self, value: str, category: PHICategory, attempt: int) -> str:
        """A realistic fake for a PHI value -- "Omar Haddad", not "[NAME_7f3a]".

        Realistic because the next reader is a language model that has never
        seen bracketed tokens. Feeding it "[MRN_a1b2c3d4]" puts
        out-of-distribution text in front of it at exactly the point it has to
        perform ("hiding in plain sight").

        Deterministic: seeded from sha256(salt:category:value), so the same
        identifier becomes the same fake across a client's documents, which
        downstream linkage depends on. `attempt` re-seeds when a draw is
        rejected. Non-reversible: fakes come from fixed lists, and recovery
        goes through the encrypted map, never by inverting the fake.
        """
        digest = hashlib.sha256(
            f"{self._salt}:{category.value}:{value}:{attempt}".encode()
        ).hexdigest()
        fake = SurrogateGenerator(seed=int(digest[:16], 16))

        if category is PHICategory.DATE:
            return fake.clinical_date()[0]
        if category is PHICategory.GEOGRAPHIC:
            # One category covers ZIPs, streets, cities and hospitals. Match the
            # shape of the value so "presented to the ED in Quincy" does not
            # become "presented to the ED in 144 Longwood Street".
            if value.isdigit():
                return str(int(digest[16:24], 16) % 90000 + 10000)
            if any(ch.isdigit() for ch in value):
                return fake.street_address()
            if any(word in value.lower() for word in _HOSPITAL_WORDS):
                return fake.hospital_name()
            return fake.city()
        return getattr(fake, CATEGORY_GENERATORS[category])()

    def _date_shift(self, document_id: str) -> int:
        """Days to shift every date in one document, derived from the salt.

        One shift per document keeps intervals intact -- admitted on day 0,
        discharged on day 8, follow-up two weeks later -- so the model reads a
        coherent timeline. Random fake dates would put discharge before
        admission. Per document rather than per client: a single known real
        date would otherwise reveal the shift for every patient.
        """
        digest = hashlib.sha256(f"{self._salt}:date-shift:{document_id}".encode()).digest()
        days = _MIN_SHIFT_DAYS + int.from_bytes(digest[:4], "big") % (
            _MAX_SHIFT_DAYS - _MIN_SHIFT_DAYS + 1
        )
        return days if digest[4] % 2 else -days

    @staticmethod
    def _shift_date(value: str, days: int) -> str | None:
        """`value` moved by `days`, in its original format, or None if unparsed."""
        for fmt in _DATE_FORMATS:
            try:
                parsed = datetime.strptime(value, fmt)
            except ValueError:
                continue
            shifted = (parsed + timedelta(days=days)).strftime(fmt)
            # strftime zero-pads the day; "March 4, 2024" should stay unpadded.
            if "%B %d" in fmt or "%b %d" in fmt:
                return shifted.replace(" 0", " ")
            return shifted
        return None

    def _pick_surrogate(
        self,
        phi: PHISpan,
        shift: int,
        originals: set[str],
        name_words: set[str],
        used: set[str],
    ) -> str:
        """Choose a fake for `phi` that cannot be mistaken for real PHI.

        A random fake can coincide with a real value -- the fake lists are
        small, and real names overlap them. So a draw is rejected if it:

        * equals any original value in the document, which would put a real
          identifier back into the text, possibly next to a different person;
        * for names, shares any word with any real name in the document --
          replacing "Sofia Martinez" with "Sofia Okonkwo" leaves the real first
          name where it was;
        * already stands in for a different value, which would make the
          reverse map ambiguous (FR-4).
        """
        if phi.category is PHICategory.DATE:
            shifted = self._shift_date(phi.span.text, shift)
            if shifted is not None and shifted not in used and shifted not in originals:
                return shifted

        candidate = ""
        for attempt in range(_MAX_SURROGATE_DRAWS):
            candidate = self._surrogate(phi.span.text, phi.category, attempt)
            if candidate in originals or candidate in used:
                continue
            if phi.category is PHICategory.NAME and _words(candidate) & name_words:
                continue
            return candidate

        # Pool exhausted. A suffix is unnatural but keeps every fake unique.
        suffix = 2
        while f"{candidate} {suffix}" in used:
            suffix += 1
        return f"{candidate} {suffix}"

    def _apply_surrogates(
        self, text: str, spans: list[PHISpan], shift: int
    ) -> tuple[str, dict[str, str], list[PHISpan]]:
        """Replace each span with its surrogate, rebuilding offsets as we go.

        Replacement runs left to right while tracking the running offset delta,
        so the returned spans point at the *redacted* text. Downstream stages
        and the dashboard read those offsets, so they have to describe the
        document that actually exists after this stage.

        A value repeated in the document gets the same fake each time.
        """
        originals = {phi.span.text for phi in spans}
        name_words: set[str] = set()
        for phi in spans:
            if phi.category is PHICategory.NAME:
                name_words |= _words(phi.span.text)

        assigned: dict[str, str] = {}  # original -> surrogate, within this document
        surrogate_map: dict[str, str] = {}
        parts: list[str] = []
        placed: list[PHISpan] = []
        cursor = 0
        offset = 0

        for phi in spans:
            surrogate = assigned.get(phi.span.text)
            if surrogate is None:
                surrogate = self._pick_surrogate(
                    phi, shift, originals, name_words, set(surrogate_map)
                )
                assigned[phi.span.text] = surrogate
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


def _is_clinical_content(value: str) -> bool:
    """Whether an NER hit is a frequency, duration, dose or age under 90."""
    if any(pattern.fullmatch(value) for pattern in _NOT_PHI):
        return True
    age = _AGE.fullmatch(value)
    return age is not None and int(age.group(1)) <= 89


def _is_lower_case_prose(value: str) -> bool:
    """Whether the span carries letters and none of them are capitalised.

    A ZIP code has no letters to judge, so it is never prose by this test.
    """
    return any(ch.isalpha() for ch in value) and value == value.lower()


def _words(value: str) -> set[str]:
    """Lower-cased alphanumeric words, for comparing names word by word."""
    return set(re.findall(r"[a-z0-9]+", value.lower()))
