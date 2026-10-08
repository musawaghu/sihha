"""Clinical content for synthetic discharge summaries.

Concentrated on the cardiac / renal / metabolic comorbidity cluster that drives
most 30-day readmissions, since that is the MVP's prediction target. A synthetic
corpus spread evenly across all of medicine would produce an extraction F1 that
says little about performance on the population the risk model actually scores.

Codes below are carried so the synthetic corpus can also exercise the
code-mapping stage (FR-9, FR-10). They are provisional: `eval/verify_codes.py`
checks every one against the CMS and NLM code files, and that check is the
authority, not this file.

KNOWN LIMITATION -- conditions and medications are sampled independently, so a
patient may present with dyspnea and be diagnosed with hypothyroidism. This is
harmless for de-identification and extraction evaluation, which score spans and
assertions and do not care whether the clinical picture coheres.

It does mean the synthetic corpus **cannot** smoke-test the readmission risk
model: its features would be noise, and any AUC measured on it would be
meaningless. The risk model trains and evaluates on UCI Diabetes 130-US
Hospitals, which carries real outcome labels. Do not repurpose this corpus for that.

Where this fits: `generator.py` samples from `MEDICATIONS`, `CONDITIONS` and
the assertion templates below to write each synthetic note.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Medication:
    """A drug the generator can prescribe, and the ways its dose may be written."""

    name: str
    rxnorm_code: str  # RxNorm ingredient RXCUI — checked by eval/verify_codes.py
    dosages: tuple[str, ...]
    frequencies: tuple[str, ...]
    route: str


@dataclass(frozen=True, slots=True)
class Condition:
    """A diagnosis the generator can write, with its code and other names for it."""

    name: str
    icd10_code: str  # ICD-10-CM — checked by eval/verify_codes.py
    # Alternate surface forms a clinician might write. Extraction must catch
    # these too, so the generator samples across them rather than always
    # emitting the canonical name.
    synonyms: tuple[str, ...] = ()


MEDICATIONS: tuple[Medication, ...] = (
    Medication("furosemide", "4603", ("20 mg", "40 mg", "80 mg"), ("daily", "twice daily"), "PO"),
    Medication("metoprolol succinate", "6918", ("25 mg", "50 mg", "100 mg"), ("daily",), "PO"),
    Medication("lisinopril", "29046", ("5 mg", "10 mg", "20 mg"), ("daily",), "PO"),
    Medication("atorvastatin", "83367", ("20 mg", "40 mg", "80 mg"), ("nightly",), "PO"),
    Medication("aspirin", "1191", ("81 mg", "325 mg"), ("daily",), "PO"),
    Medication("warfarin", "11289", ("2.5 mg", "5 mg"), ("daily",), "PO"),
    Medication("apixaban", "1364430", ("2.5 mg", "5 mg"), ("twice daily",), "PO"),
    Medication("metformin", "6809", ("500 mg", "1000 mg"), ("twice daily",), "PO"),
    Medication("insulin glargine", "274783", ("10 units", "20 units"), ("nightly",), "SC"),
    Medication("amlodipine", "17767", ("5 mg", "10 mg"), ("daily",), "PO"),
    Medication("spironolactone", "9997", ("12.5 mg", "25 mg"), ("daily",), "PO"),
    Medication("levothyroxine", "10582", ("50 mcg", "100 mcg"), ("every morning",), "PO"),
    Medication("albuterol", "435", ("2 puffs",), ("every 6 hours as needed",), "INH"),
    Medication("prednisone", "8640", ("10 mg", "20 mg"), ("daily",), "PO"),
    Medication("pantoprazole", "40790", ("40 mg",), ("daily",), "PO"),
)

CONDITIONS: tuple[Condition, ...] = (
    Condition("congestive heart failure", "I50.9", ("CHF", "heart failure")),
    Condition("acute on chronic systolic heart failure", "I50.23", ()),
    Condition("atrial fibrillation", "I48.91", ("afib", "AF")),
    Condition("type 2 diabetes mellitus", "E11.9", ("T2DM", "type II diabetes")),
    Condition("chronic kidney disease stage 3", "N18.3", ("CKD stage 3",)),
    Condition("chronic obstructive pulmonary disease", "J44.9", ("COPD",)),
    Condition("pneumonia", "J18.9", ("community-acquired pneumonia",)),
    Condition("essential hypertension", "I10", ("hypertension", "HTN")),
    Condition("hyperlipidemia", "E78.5", ("dyslipidemia",)),
    Condition("acute kidney injury", "N17.9", ("AKI",)),
    Condition("anemia", "D64.9", ()),
    Condition("sepsis", "A41.9", ()),
    Condition("cellulitis", "L03.90", ()),
    Condition("urinary tract infection", "N39.0", ("UTI",)),
    Condition("hypothyroidism", "E03.9", ()),
)

# Phrasings that carry a ConText assertion other than PRESENT. These are the
# cases FR-7 is about: each contains a genuine condition mention that must NOT
# become a condition_occurrence row. `{}` is the condition surface form.
#
# Getting these wrong is not a cosmetic error. A negated condition scored as
# present inflates the patient's comorbidity count and moves their readmission
# risk in the wrong direction.
NEGATION_TEMPLATES: tuple[str, ...] = (
    "no evidence of {}",
    "denies {}",
    "ruled out for {}",
    "negative for {}",
    "without signs of {}",
    "no history of {}",
)

UNCERTAINTY_TEMPLATES: tuple[str, ...] = (
    "possible {}",
    "cannot exclude {}",
    "concern for {}",
    "suspected {}",
    "{} versus reactive process",
)

HISTORICAL_TEMPLATES: tuple[str, ...] = (
    "history of {}",
    "prior episode of {}",
    "status post treatment for {}",
)

FAMILY_TEMPLATES: tuple[str, ...] = (
    "family history of {}",
    "mother with {}",
    "father had {}",
)

HYPOTHETICAL_TEMPLATES: tuple[str, ...] = (
    "return if symptoms of {} develop",
    "watch for signs of {}",
    "should {} recur",
)
