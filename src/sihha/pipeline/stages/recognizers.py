"""Custom Presidio recognizers for HIPAA identifiers Presidio does not cover.

Presidio's built-ins handle names, dates, phone numbers, email, SSN, URL and IP
addresses. Probing them against discharge summaries showed four Safe Harbor
categories detected not at all -- health plan beneficiary ID, device serial,
vehicle identifier, and biometric/photo references -- and two misclassified:
account numbers surfaced as LOCATION and medical record numbers as DATE_TIME.
The recognizers here close those gaps.

DESIGN NOTE -- avoiding a circular evaluation
---------------------------------------------
The synthetic corpus and these patterns were written by the same author. A
regex tuned to the exact surrogate formats in `synth/surrogates.py` would score
near-perfect recall on synthetic data while proving nothing about real notes,
because it would be testing that a regex matches its own fixtures.

So the patterns here are deliberately *broad* -- "six to ten digits", not
"ACCT- followed by seven digits" -- and category assignment leans on Presidio's
context-word scoring, which keys off the surrounding label text ("MRN:",
"Insurance ID:") that real discharge summaries also carry. Broad patterns cost
precision, which is the correct trade here: §9 of the PRD specifies erring
toward over-redaction in v1, and the gate is recall.

The honest limit remains that n2c2 is the benchmark that matters. Synthetic
recall is a development signal, not evidence of production readiness.

Where this fits: `deid.py` registers everything `custom_recognizers()`
returns with Presidio's analyzer when a `Deidentifier` is created. Each
recognizer below is a regex pattern plus the label words that boost it.
"""

from __future__ import annotations

from presidio_analyzer import Pattern, PatternRecognizer

# Presidio scores a match higher when one of these words appears nearby. Low
# base scores plus context is what lets broad patterns stay usable: a bare
# seven-digit number is weak evidence, the same number after "MRN:" is strong.

_MRN = PatternRecognizer(
    supported_entity="MEDICAL_RECORD_NUMBER",
    patterns=[
        # Deliberately generic: institutions use 6-10 digit MRNs in varying
        # widths, sometimes with an alpha prefix.
        Pattern(name="mrn_numeric", regex=r"\b\d{6,10}\b", score=0.35),
        Pattern(name="mrn_prefixed", regex=r"\b[A-Z]{1,3}[-\s]?\d{5,10}\b", score=0.4),
    ],
    context=["mrn", "medical record", "record number", "chart number", "patient id"],
)

_ACCOUNT = PatternRecognizer(
    supported_entity="ACCOUNT_NUMBER",
    patterns=[
        Pattern(name="account_prefixed", regex=r"\b[A-Z]{2,6}[-#]?\d{5,12}\b", score=0.4),
        Pattern(name="account_numeric", regex=r"\b\d{7,12}\b", score=0.3),
    ],
    context=["account", "acct", "billing", "invoice", "encounter number"],
)

_HEALTH_PLAN = PatternRecognizer(
    supported_entity="HEALTH_PLAN_ID",
    patterns=[
        # Payer member IDs are near-universally an alpha prefix plus a long
        # digit run, but the prefix length varies by payer.
        Pattern(name="plan_alpha_numeric", regex=r"\b[A-Z]{1,4}\d{6,12}\b", score=0.45),
        Pattern(name="plan_grouped", regex=r"\b[A-Z]{1,4}[-\s]?\d{3,5}[-\s]?\d{3,6}\b", score=0.4),
    ],
    context=[
        "insurance", "insurer", "policy", "member", "subscriber",
        "health plan", "beneficiary", "group number", "payer",
    ],
)

_LICENSE = PatternRecognizer(
    supported_entity="LICENSE_NUMBER",
    patterns=[
        Pattern(name="license_state_prefixed", regex=r"\b[A-Z]{2}[-\s]?\d{5,9}\b", score=0.4),
        Pattern(name="license_numeric", regex=r"\b\d{6,10}\b", score=0.3),
    ],
    context=[
        "license", "licence", "provider license", "npi", "dea",
        "certificate", "credential", "registration number",
    ],
)

_VEHICLE = PatternRecognizer(
    supported_entity="VEHICLE_IDENTIFIER",
    patterns=[
        # US plate formats vary widely by state; this covers the common
        # letter-group / digit-group shapes.
        Pattern(name="plate", regex=r"\b[A-Z]{2,3}[-\s]?\d{3,4}\b", score=0.35),
        Pattern(name="plate_reversed", regex=r"\b\d{1,3}[-\s]?[A-Z]{3,4}\b", score=0.35),
        # 17-character VIN, excluding I/O/Q per the VIN standard.
        Pattern(name="vin", regex=r"\b[A-HJ-NPR-Z0-9]{17}\b", score=0.6),
    ],
    context=["vehicle", "plate", "license plate", "parking", "vin", "automobile", "car"],
)

_DEVICE = PatternRecognizer(
    supported_entity="DEVICE_IDENTIFIER",
    patterns=[
        Pattern(name="serial_prefixed", regex=r"\b(?:SN|S/N)[-\s]?[A-Z0-9]{6,15}\b", score=0.55),
        Pattern(name="serial_alnum", regex=r"\b[A-Z]{1,3}\d{6,12}\b", score=0.35),
    ],
    context=[
        "device", "serial", "serial number", "implant", "pacemaker",
        "pump", "monitor", "telemetry", "udi", "model",
    ],
)

_STUDY_ID = PatternRecognizer(
    supported_entity="OTHER_UNIQUE_ID",
    patterns=[
        Pattern(name="study_id", regex=r"\b[A-Z]{3,8}[-_]?[A-Z]?\d{3,8}\b", score=0.4),
    ],
    context=[
        "study", "research", "enrollment", "protocol", "trial",
        "subject id", "participant", "registry",
    ],
)

# Biometric and full-face-photo identifiers are phrases rather than structured
# values, so they are matched as terms. `PatternRecognizer` accepts a deny-list
# and handles the word-boundary matching.
_BIOMETRIC = PatternRecognizer(
    supported_entity="BIOMETRIC_IDENTIFIER",
    deny_list=[
        "fingerprint", "fingerprints", "retinal scan", "retina scan",
        "iris scan", "voice print", "voiceprint", "biometric",
        "biometric identifier", "palm print", "gait analysis",
    ],
    deny_list_score=0.7,
)

_FACE_PHOTO = PatternRecognizer(
    supported_entity="FACE_PHOTO",
    deny_list=[
        "full-face photograph", "full face photograph", "facial photograph",
        "clinical photograph", "photograph", "photo", "facial image",
        "comparable image",
    ],
    deny_list_score=0.6,
)


# Presidio's LOCATION relies on spaCy NER, which reliably tags bare city names
# but not facility names or street addresses carrying a house number. Both are
# Safe Harbor (B) geographic identifiers, so they need explicit patterns.
#
# These key off structural suffixes ("Hospital", "Avenue") rather than any
# fixed list of places, so they generalise beyond the synthetic corpus.

_FACILITY = PatternRecognizer(
    supported_entity="FACILITY_NAME",
    patterns=[
        Pattern(
            name="facility",
            regex=(
                r"\b(?:[A-Z][A-Za-z'.\-]+\s+){1,4}"
                r"(?:Hospital|Medical\s+Cent(?:er|re)|Clinic|Infirmary|"
                r"Health\s+Cent(?:er|re)|Healthcare|Medical\s+Group|Nursing\s+Home|"
                r"Rehabilitation\s+Cent(?:er|re)|Hospice)\b"
            ),
            score=0.65,
        ),
    ],
    context=["hospital", "admitted", "transferred", "facility", "discharged"],
)

_STREET_ADDRESS = PatternRecognizer(
    supported_entity="STREET_ADDRESS",
    patterns=[
        Pattern(
            name="street_with_number",
            regex=(
                r"\b\d{1,6}\s+(?:[A-Z][A-Za-z'.\-]*\s+){0,3}"
                r"(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Terrace|Ter|"
                r"Way|Boulevard|Blvd|Court|Ct|Place|Pl|Circle|Cir|Highway|Hwy)\b\.?"
            ),
            score=0.7,
        ),
        # Apartment/unit designators trail an address and are equally identifying.
        Pattern(
            name="unit", regex=r"\b(?:Apt|Apartment|Unit|Suite|Ste)\.?\s*#?\s*[A-Z0-9\-]{1,6}\b",
            score=0.5,
        ),
    ],
    context=["address", "residence", "lives at", "home", "street", "resides"],
)


def custom_recognizers() -> list[PatternRecognizer]:
    """Every custom recognizer, for registration with the analyzer."""
    return [
        _MRN,
        _ACCOUNT,
        _HEALTH_PLAN,
        _LICENSE,
        _VEHICLE,
        _DEVICE,
        _STUDY_ID,
        _BIOMETRIC,
        _FACE_PHOTO,
        _FACILITY,
        _STREET_ADDRESS,
    ]
