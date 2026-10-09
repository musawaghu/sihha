"""Synthetic discharge summary generator with exact gold annotations.

The central design choice is that documents are built by *composition*, not
generated and then annotated. `AnnotatedTextBuilder` records a span at the
moment each fragment is appended, so offsets are correct by construction.

The alternative -- generate text, then locate annotations by string search --
is quietly wrong in exactly the cases that matter. A note containing both
patient "Marcus Whitfield" and "Dr. Marcus Delacroix" has two distinct NAME
spans and one shared token; searching for "Marcus" finds the wrong one roughly
half the time, and the resulting gold set silently understates de-identification
recall.

Nothing here derives from MIMIC or any real record. Content comes from the
fixed lists in `surrogates.py` and `clinical.py`, which keeps generation
compliant with the PhysioNet DUA (see `Settings.allows_external_inference`).

Where this fits: `scripts/synth/generate_discharge_summaries.py` calls
`generate_corpus()` and writes `data/synthetic/corpus.jsonl`. The gold spans
recorded here are what `eval/deid_eval.py` and `eval/extraction_eval.py`
score the pipeline against.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from sihha.domain import (
    AnnotatedDocument,
    AssertionStatus,
    ClinicalEntity,
    EntityType,
    PHICategory,
    PHISpan,
    Span,
)
from sihha.synth.clinical import (
    CONDITIONS,
    FAMILY_TEMPLATES,
    HISTORICAL_TEMPLATES,
    HYPOTHETICAL_TEMPLATES,
    MEDICATIONS,
    NEGATION_TEMPLATES,
    UNCERTAINTY_TEMPLATES,
    Condition,
)
from sihha.synth.surrogates import SurrogateGenerator

_ASSERTION_TEMPLATES: dict[AssertionStatus, tuple[str, ...]] = {
    AssertionStatus.NEGATED: NEGATION_TEMPLATES,
    AssertionStatus.UNCERTAIN: UNCERTAINTY_TEMPLATES,
    AssertionStatus.HISTORICAL: HISTORICAL_TEMPLATES,
    AssertionStatus.FAMILY: FAMILY_TEMPLATES,
    AssertionStatus.HYPOTHETICAL: HYPOTHETICAL_TEMPLATES,
}


class AnnotatedTextBuilder:
    """Accumulates text while recording gold spans at append time."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._length = 0
        self._phi: list[PHISpan] = []
        self._entities: list[ClinicalEntity] = []

    def add(self, text: str) -> AnnotatedTextBuilder:
        """Append text carrying no annotation."""
        self._parts.append(text)
        self._length += len(text)
        return self

    def add_phi(self, text: str, category: PHICategory) -> AnnotatedTextBuilder:
        """Append an identifier and record its gold PHI span."""
        start = self._length
        self._parts.append(text)
        self._length += len(text)
        self._phi.append(
            PHISpan(span=Span(start=start, end=self._length, text=text), category=category)
        )
        return self

    def add_entity(
        self,
        text: str,
        entity_type: EntityType,
        assertion: AssertionStatus = AssertionStatus.PRESENT,
        *,
        dosage: str | None = None,
        frequency: str | None = None,
        route: str | None = None,
        concept_code: str | None = None,
        vocabulary_id: str | None = None,
    ) -> AnnotatedTextBuilder:
        """Append a medication or condition mention and record its gold entity."""
        start = self._length
        self._parts.append(text)
        self._length += len(text)
        self._entities.append(
            ClinicalEntity(
                span=Span(start=start, end=self._length, text=text),
                entity_type=entity_type,
                assertion=assertion,
                confidence=1.0,  # ground truth
                dosage=dosage,
                frequency=frequency,
                route=route,
                concept_code=concept_code,
                vocabulary_id=vocabulary_id,
            )
        )
        return self

    def add_templated_entity(
        self,
        template: str,
        surface_form: str,
        entity_type: EntityType,
        assertion: AssertionStatus,
        *,
        concept_code: str | None = None,
        vocabulary_id: str | None = None,
        capitalize: bool = False,
    ) -> AnnotatedTextBuilder:
        """Append `template` with `{}` filled by an annotated entity.

        The surrounding template text stays unannotated, so the gold span
        covers the condition mention alone -- which is what an extractor
        should produce. The assertion carries the modifier.

        `capitalize` uppercases the first character of the resulting sentence.
        This is not cosmetic: medspaCy's ConText scopes modifiers within
        sentence boundaries, and spaCy's sentence segmenter treats
        capitalisation as a boundary cue. A corpus of lowercase sentence
        starts would mis-scope negation and make the FR-7 evaluation measure
        the segmenter rather than the assertion logic.
        """
        prefix, _, suffix = template.partition("{}")
        if capitalize and prefix:
            prefix = prefix[0].upper() + prefix[1:]
        elif capitalize:
            surface_form = surface_form[0].upper() + surface_form[1:]
        self.add(prefix)
        self.add_entity(
            surface_form,
            entity_type,
            assertion,
            concept_code=concept_code,
            vocabulary_id=vocabulary_id,
        )
        self.add(suffix)
        return self

    def build(self) -> tuple[str, list[PHISpan], list[ClinicalEntity]]:
        """The finished text, with every gold PHI span and entity recorded along the way."""
        return "".join(self._parts), list(self._phi), list(self._entities)


class DischargeSummaryGenerator:
    """Generates discharge summaries with gold PHI and entity annotations."""

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(seed)
        self._surrogates = SurrogateGenerator(seed=seed)

    def generate(self, document_id: str) -> AnnotatedDocument:
        """One discharge summary, written section by section, with its gold annotations."""
        b = AnnotatedTextBuilder()
        s = self._surrogates

        patient = s.patient_name()
        admit_str, admit_date = s.clinical_date()
        los_days = self._rng.randint(2, 12)
        discharge_date = admit_date + timedelta(days=los_days)
        age_str, age_years = s.age()

        # Each section appends its text to `b`, recording spans as it goes.
        self._header(b, patient, admit_str, admit_date, discharge_date, age_str)
        self._admitting_diagnosis(b)
        self._history_present_illness(b, age_str)
        self._past_medical_history(b)
        self._hospital_course(b, los_days)
        self._discharge_diagnoses(b)
        self._discharge_medications(b)
        self._followup(b, discharge_date)
        self._footer(b)

        text, phi, entities = b.build()
        return AnnotatedDocument(
            document_id=document_id,
            text=text,
            gold_phi=phi,
            gold_entities=entities,
        )

    # --- Sections ----------------------------------------------------------

    def _header(
        self,
        b: AnnotatedTextBuilder,
        patient: str,
        admit_str: str,
        admit_date: date,
        discharge_date: date,
        age_str: str,
    ) -> None:
        """Hospital, patient demographics and identifiers, dates and the attending."""
        s = self._surrogates
        b.add_phi(s.hospital_name(), PHICategory.GEOGRAPHIC)
        b.add("\nDISCHARGE SUMMARY\n")
        b.add("=" * 60 + "\n\n")

        b.add("Patient Name: ").add_phi(patient, PHICategory.NAME).add("\n")
        b.add("MRN: ").add_phi(s.mrn(), PHICategory.MRN).add("\n")
        b.add("Account Number: ").add_phi(s.account_number(), PHICategory.ACCOUNT).add("\n")
        b.add("SSN: ").add_phi(s.ssn(), PHICategory.SSN).add("\n")

        # Date of birth derived from age so the record stays internally
        # consistent -- an extractor or reviewer spotting a contradiction here
        # would be right to distrust the whole corpus.
        birth_year = admit_date.year - int(age_str.split("-")[0])
        dob = date(birth_year, self._rng.randint(1, 12), self._rng.randint(1, 28))
        b.add("Date of Birth: ").add_phi(s.format_date(dob), PHICategory.DATE).add("\n")

        # City and ZIP are annotated as PHI; the state is not -- Safe Harbor
        # (B) restricts subdivisions smaller than a state only.
        city, state, zip_code = s.city_state_zip()
        b.add("Address: ").add_phi(s.street_address(), PHICategory.GEOGRAPHIC)
        b.add(", ").add_phi(city, PHICategory.GEOGRAPHIC)
        b.add(f", {state} ").add_phi(zip_code, PHICategory.GEOGRAPHIC).add("\n")
        b.add("Phone: ").add_phi(s.phone(), PHICategory.PHONE).add("\n")
        b.add("Email: ").add_phi(s.email(), PHICategory.EMAIL).add("\n")
        b.add("Insurance ID: ").add_phi(s.health_plan_id(), PHICategory.HEALTH_PLAN_ID).add("\n")

        b.add("Admission Date: ").add_phi(admit_str, PHICategory.DATE).add("\n")
        b.add("Discharge Date: ")
        b.add_phi(s.format_date(discharge_date), PHICategory.DATE).add("\n")

        # "Dr." is added as plain text: a title identifies nobody and must stay
        # outside the gold span.
        b.add("Attending Physician: Dr. ").add_phi(s.physician_name(), PHICategory.NAME)
        b.add(", ").add(s.specialty()).add("\n")
        b.add("Provider License: ").add_phi(s.license_number(), PHICategory.LICENSE).add("\n\n")

    def _admitting_diagnosis(self, b: AnnotatedTextBuilder) -> None:
        """One present condition."""
        cond = self._rng.choice(CONDITIONS)
        b.add("ADMITTING DIAGNOSIS\n")
        b.add_entity(
            self._surface(cond),
            EntityType.CONDITION,
            AssertionStatus.PRESENT,
            concept_code=cond.icd10_code,
            vocabulary_id="ICD10CM",
        )
        b.add("\n\n")

    def _history_present_illness(self, b: AnnotatedTextBuilder, age_str: str) -> None:
        """The presenting story: a city, one present condition, and three that are not."""
        s = self._surrogates
        b.add("HISTORY OF PRESENT ILLNESS\n")
        b.add(f"The patient is a {age_str} ")
        b.add(self._rng.choice(["man", "woman", "individual"]))
        b.add(" who presented to the emergency department in ")
        b.add_phi(s.city(), PHICategory.GEOGRAPHIC)
        b.add(
            self._rng.choice(
                [
                    " with worsening dyspnea and lower extremity edema. ",
                    " with a three-day history of progressive shortness of breath. ",
                    " reporting chest tightness and fatigue on exertion. ",
                ]
            )
        )

        primary = self._rng.choice(CONDITIONS)
        b.add("Evaluation was consistent with ")
        b.add_entity(
            self._surface(primary),
            EntityType.CONDITION,
            AssertionStatus.PRESENT,
            concept_code=primary.icd10_code,
            vocabulary_id="ICD10CM",
        )
        b.add(". ")

        # Non-present assertions. These are the FR-7 test cases, so the
        # generator emits several per document rather than leaving them rare.
        for assertion in self._rng.sample(
            [
                AssertionStatus.NEGATED,
                AssertionStatus.UNCERTAIN,
                AssertionStatus.HISTORICAL,
                AssertionStatus.FAMILY,
            ],
            k=3,
        ):
            cond = self._rng.choice(CONDITIONS)
            template = self._rng.choice(_ASSERTION_TEMPLATES[assertion])
            b.add_templated_entity(
                template,
                self._surface(cond),
                EntityType.CONDITION,
                assertion,
                concept_code=cond.icd10_code,
                vocabulary_id="ICD10CM",
                capitalize=True,
            )
            b.add(". ")
        b.add("\n\n")

    def _past_medical_history(self, b: AnnotatedTextBuilder) -> None:
        """Two to four historical conditions, one per line."""
        b.add("PAST MEDICAL HISTORY\n")
        for cond in self._rng.sample(CONDITIONS, k=self._rng.randint(2, 4)):
            b.add("- ")
            b.add_entity(
                self._surface(cond),
                EntityType.CONDITION,
                AssertionStatus.HISTORICAL,
                concept_code=cond.icd10_code,
                vocabulary_id="ICD10CM",
            )
            b.add("\n")
        b.add("\n")

    def _hospital_course(self, b: AnnotatedTextBuilder, los_days: int) -> None:
        """A medication started, a device ID, a reviewing doctor, and a ruled-out condition."""
        s = self._surrogates
        b.add("HOSPITAL COURSE\n")
        b.add(f"The patient was admitted for {los_days} days. ")

        med = self._rng.choice(MEDICATIONS)
        b.add("Treatment was initiated with ")
        b.add_entity(
            med.name,
            EntityType.MEDICATION,
            AssertionStatus.PRESENT,
            dosage=self._rng.choice(med.dosages),
            frequency=self._rng.choice(med.frequencies),
            route=med.route,
            concept_code=med.rxnorm_code,
            vocabulary_id="RxNorm",
        )
        b.add(" with good clinical response. ")

        b.add("Telemetry monitoring was performed using device ")
        b.add_phi(s.device_id(), PHICategory.DEVICE_ID)
        b.add(". ")

        b.add("Results were reviewed by Dr. ").add_phi(s.physician_name(), PHICategory.NAME)
        b.add(". ")

        cond = self._rng.choice(CONDITIONS)
        b.add_templated_entity(
            self._rng.choice(NEGATION_TEMPLATES),
            self._surface(cond),
            EntityType.CONDITION,
            AssertionStatus.NEGATED,
            concept_code=cond.icd10_code,
            vocabulary_id="ICD10CM",
            capitalize=True,
        )
        b.add(" during the admission.\n\n")

    def _discharge_diagnoses(self, b: AnnotatedTextBuilder) -> None:
        """Two to four present conditions, numbered."""
        b.add("DISCHARGE DIAGNOSES\n")
        for i, cond in enumerate(self._rng.sample(CONDITIONS, k=self._rng.randint(2, 4)), start=1):
            b.add(f"{i}. ")
            b.add_entity(
                self._surface(cond),
                EntityType.CONDITION,
                AssertionStatus.PRESENT,
                concept_code=cond.icd10_code,
                vocabulary_id="ICD10CM",
            )
            b.add("\n")
        b.add("\n")

    def _discharge_medications(self, b: AnnotatedTextBuilder) -> None:
        """Three to six medications, each with dose, route and frequency."""
        b.add("DISCHARGE MEDICATIONS\n")
        for i, med in enumerate(self._rng.sample(MEDICATIONS, k=self._rng.randint(3, 6)), start=1):
            dosage = self._rng.choice(med.dosages)
            frequency = self._rng.choice(med.frequencies)
            b.add(f"{i}. ")
            b.add_entity(
                med.name,
                EntityType.MEDICATION,
                AssertionStatus.PRESENT,
                dosage=dosage,
                frequency=frequency,
                route=med.route,
                concept_code=med.rxnorm_code,
                vocabulary_id="RxNorm",
            )
            b.add(f" {dosage} {med.route} {frequency}\n")
        b.add("\n")

    def _followup(self, b: AnnotatedTextBuilder, discharge_date: date) -> None:
        """Follow-up appointment, clinic contacts, and one hypothetical condition."""
        s = self._surrogates
        b.add("FOLLOW-UP\n")
        followup_date = discharge_date + timedelta(days=self._rng.randint(7, 21))
        b.add("Follow up with Dr. ").add_phi(s.physician_name(), PHICategory.NAME)
        b.add(" on ").add_phi(s.format_date(followup_date), PHICategory.DATE).add(". ")
        b.add("Clinic phone ").add_phi(s.phone(), PHICategory.PHONE).add(", ")
        b.add("fax ").add_phi(s.fax(), PHICategory.FAX).add(". ")
        b.add("Records available at ").add_phi(s.url(), PHICategory.URL).add(". ")

        cond = self._rng.choice(CONDITIONS)
        b.add_templated_entity(
            self._rng.choice(HYPOTHETICAL_TEMPLATES),
            self._surface(cond),
            EntityType.CONDITION,
            AssertionStatus.HYPOTHETICAL,
            concept_code=cond.icd10_code,
            vocabulary_id="ICD10CM",
            capitalize=True,
        )
        b.add(".\n\n")

    def _footer(self, b: AnnotatedTextBuilder) -> None:
        """The rarer identifiers: IP address, biometric, photo, vehicle and study ID."""
        s = self._surrogates
        b.add("-" * 60 + "\n")
        b.add("Transcribed from workstation ").add_phi(s.ip_address(), PHICategory.IP_ADDRESS)
        b.add(".\n")
        # The identifier term alone is annotated; the surrounding narrative is
        # plain text, since a de-identifier is not expected to redact prose.
        b.add("Patient identity confirmed via ")
        b.add_phi(s.biometric_reference(), PHICategory.BIOMETRIC)
        b.add(" on file in the patient portal.\n")
        b.add("A ").add_phi(s.photo_reference(), PHICategory.FACE_PHOTO)
        b.add(" is retained for identification.\n")
        b.add("Patient vehicle registered for parking validation: ")
        b.add_phi(s.vehicle_id(), PHICategory.VEHICLE_ID).add(".\n")
        b.add("Research enrollment identifier: ")
        b.add_phi(s.other_unique_id(), PHICategory.OTHER_UNIQUE_ID).add(".\n")

    # --- Helpers -----------------------------------------------------------

    def _surface(self, cond: Condition) -> str:
        """Pick a surface form, favouring the canonical name.

        Abbreviations ("CHF", "afib") are where rule-based extractors tend to
        fail, so they need to appear -- but weighting them at parity with full
        names would make the corpus less realistic than real discharge text.
        """
        if cond.synonyms and self._rng.random() < 0.35:
            return self._rng.choice(cond.synonyms)
        return cond.name


def generate_corpus(count: int, seed: int = 0) -> list[AnnotatedDocument]:
    """Generate `count` annotated discharge summaries."""
    generator = DischargeSummaryGenerator(seed=seed)
    stamp = datetime.now().strftime("%Y%m%d")
    return [generator.generate(f"synth-{stamp}-{i:05d}") for i in range(count)]
