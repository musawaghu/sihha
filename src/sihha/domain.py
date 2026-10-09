"""Core domain types shared across pipeline stages.

Everything here is offset-based: a span is defined by character offsets into a
specific document's text, never by the substring alone. Two reasons that
matters:

1. FR-16 requires the dashboard to link every extracted entity back to its
   source text span, which needs offsets.
2. De-identification correctness is measured per-span (FR-3, gate >=0.99
   recall). Substring matching would silently conflate a patient name with the
   same string appearing as a physician name elsewhere in the note.

Where this fits: every stage takes and returns a `Document`. Ingestion
creates it, de-identification fills `phi_spans`, extraction adds `entities`,
`summary` and `review_items`, and code assignment fills each entity's
`concept_code`. `scripts/run_pipeline.py` then writes it out as one JSON line.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class PHICategory(StrEnum):
    """The 18 HIPAA Safe Harbor identifiers (45 CFR 164.514(b)(2)).

    Enumerated in full and in regulation order so that de-identification
    coverage can be audited category by category. Reporting recall as a single
    aggregate number hides the failure mode that matters -- one category at
    0.60 recall averaged against seventeen at 1.00 still reads as ~0.98.
    """

    NAME = "name"                                    # (A)
    GEOGRAPHIC = "geographic_subdivision"            # (B) smaller than a state
    DATE = "date"                                    # (C) all elements except year
    PHONE = "phone"                                  # (D)
    FAX = "fax"                                      # (E)
    EMAIL = "email"                                  # (F)
    SSN = "ssn"                                      # (G)
    MRN = "medical_record_number"                    # (H)
    HEALTH_PLAN_ID = "health_plan_beneficiary_id"    # (I)
    ACCOUNT = "account_number"                       # (J)
    LICENSE = "certificate_license_number"           # (K)
    VEHICLE_ID = "vehicle_identifier"                # (L)
    DEVICE_ID = "device_identifier"                  # (M)
    URL = "url"                                      # (N)
    IP_ADDRESS = "ip_address"                        # (O)
    BIOMETRIC = "biometric_identifier"               # (P)
    FACE_PHOTO = "full_face_photo"                   # (Q)
    OTHER_UNIQUE_ID = "other_unique_identifier"      # (R)


class AssertionStatus(StrEnum):
    """ConText assertion values from medspaCy (FR-7).

    A diagnosis mention is not a diagnosis. "No evidence of pneumonia" and
    "family history of pneumonia" both contain the span "pneumonia"; neither is
    a positive condition for this patient, and persisting them as such would
    corrupt both the OMOP record and the risk model's features.
    """

    PRESENT = "present"
    NEGATED = "negated"
    UNCERTAIN = "uncertain"
    HISTORICAL = "historical"
    HYPOTHETICAL = "hypothetical"
    FAMILY = "family"


class EntityType(StrEnum):
    """The kinds of clinical mention extraction produces."""

    MEDICATION = "medication"
    CONDITION = "condition"
    # A lab result or imaging finding stated in prose -- "creatinine 2.1",
    # "small left pleural effusion" (FR-20).
    LAB_FINDING = "lab_finding"


@dataclass(frozen=True, slots=True)
class Span:
    """A half-open character range [start, end) into a document's text."""

    start: int
    end: int
    text: str

    def __post_init__(self) -> None:
        """Refuse a span whose text does not match its character range."""
        if self.start < 0:
            raise ValueError(f"span start must be non-negative, got {self.start}")
        if self.end <= self.start:
            raise ValueError(f"span end {self.end} must exceed start {self.start}")
        if len(self.text) != self.end - self.start:
            raise ValueError(
                f"span text length {len(self.text)} does not match range "
                f"[{self.start}, {self.end}) of width {self.end - self.start}"
            )

    def overlaps(self, other: Span) -> bool:
        """Whether the two ranges share at least one character."""
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class PHISpan:
    """A span of protected health information.

    Used both as ground truth (from the synthetic generator and from n2c2 gold
    annotations) and as prediction output from the de-identification stage, so
    that evaluation is a direct span-set comparison.
    """

    span: Span
    category: PHICategory
    # Populated on predictions, absent on gold annotations.
    confidence: float | None = None
    # The realistic fake this PHI was replaced with, e.g. "Omar Haddad" for a
    # patient name. The mapping back to `span.text` is encrypted under a
    # client-held key and never persisted in plaintext by the platform (FR-4).
    surrogate: str | None = None


@dataclass(frozen=True, slots=True)
class ClinicalEntity:
    """A medication, condition or lab finding mention extracted from clinical text."""

    span: Span
    entity_type: EntityType
    assertion: AssertionStatus
    # How firmly the span is grounded in the source text (FR-8): 1.0 when the
    # model's quote matched the note exactly, lower when it matched only after
    # case and whitespace were relaxed. It is not the model's certainty.
    confidence: float

    # Medication attributes (FR-6); None for conditions or when not stated.
    dosage: str | None = None
    frequency: str | None = None
    route: str | None = None

    # Lab finding attribute (FR-20): the result as written, e.g. "2.1 mg/dL".
    value: str | None = None

    # The canonical term for the mention -- "congestive heart failure" for
    # "CHF". Code lookup searches on this, because abbreviations do not
    # lexically match code descriptions. None on gold annotations.
    normalized_name: str | None = None

    # Populated by the code-mapping stage (FR-9, FR-10). Left as None when the
    # concept could not be resolved -- such entities go to the review queue
    # rather than being dropped or guessed (FR-11).
    concept_id: int | None = None
    concept_code: str | None = None
    vocabulary_id: str | None = None
    mapping_confidence: float | None = None

    @property
    def is_clinically_positive(self) -> bool:
        """Whether this mention asserts a real, current finding for this patient.

        Only positive mentions become condition_occurrence / drug_exposure rows.
        """
        return self.assertion == AssertionStatus.PRESENT


class ReviewReason(StrEnum):
    """Why something was routed to a human instead of being persisted."""

    # The model quoted text that is not in the note, so there is no span (FR-21).
    UNLOCATED_SPAN = "unlocated_span"
    # No candidate code fit, or the selection failed validation (FR-11).
    UNCODED = "uncoded"
    # The summary names a medication or condition the entity list lacks (FR-25).
    UNGROUNDED_SUMMARY = "ungrounded_summary"
    # The model returned no usable output for one list, or for the summary.
    EXTRACTION_FAILED = "extraction_failed"
    # A list was cut short: the model looped, or ran into the token limit, and
    # only the mentions before that were kept.
    EXTRACTION_PARTIAL = "extraction_partial"


@dataclass(frozen=True, slots=True)
class ReviewItem:
    """One thing a person should check, with the reason and a short detail."""

    reason: ReviewReason
    detail: str


@dataclass
class Document:
    """A clinical document moving through the pipeline.

    `text` is replaced in place by the de-identification stage. Nothing
    downstream of that stage should ever hold the original text.
    """

    document_id: str
    text: str
    source_format: str  # "pdf" | "text"
    ingested_at: datetime

    # Stamped by the orchestrator so every derived row traces back to the run
    # and model versions that produced it (auditability NFR).
    pipeline_run_id: str | None = None

    phi_spans: list[PHISpan] = field(default_factory=list)
    entities: list[ClinicalEntity] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    # Clinician-review material only (FR-24). Nothing downstream reads it, so a
    # summary error cannot reach the risk model.
    summary: str | None = None
    review_items: list[ReviewItem] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class AnnotatedDocument:
    """Ground truth for evaluation.

    Produced by the synthetic generator with exact gold spans, and by loaders
    for n2c2 (PHI gold) and clinician-annotated sets (entity gold). Fields are
    independently optional because no single corpus carries both: n2c2 has PHI
    annotations but no medication/diagnosis gold, and MIMIC has neither.
    """

    document_id: str
    text: str
    gold_phi: list[PHISpan] | None = None
    gold_entities: list[ClinicalEntity] | None = None
