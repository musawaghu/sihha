# Sihha

Clinical NLP middleware. Converts discharge summaries into structured, coded,
OMOP-formatted data and produces explainable 30-day readmission risk scores.

Pipeline: **ingest → de-identify → extract → map codes → OMOP → predict → explain**,
exposed via FastAPI and a React dashboard.

## Data handling — read before running anything

This project touches three corpora with different legal constraints:

| Corpus | Governed by | Constraint |
|---|---|---|
| Synthetic | none | Generated locally. Safe to commit? **No** — keep under `data/`, which is gitignored, to avoid it being mistaken for real data. |
| MIMIC-IV | PhysioNet Credentialed DUA | No redistribution. **No third-party model APIs** — see below. |
| n2c2 2014 | Harvard DBMI DUA | No redistribution. |
| Client data | HIPAA + BAA | PHI. BAA must be signed before processing. |

**The PhysioNet DUA prohibits sending MIMIC text through third-party APIs**
(OpenAI, Anthropic, Gemini and similar); PhysioNet's guidance strongly
recommends locally deployed models instead. This applies to scripts and
notebooks as well as production code, and it includes using MIMIC notes as
few-shot examples in a prompt — that is still sending MIMIC to a third party.

`Settings.allows_external_inference` enforces this in code: it returns `False`
for any non-synthetic data source regardless of configuration.

MIMIC and n2c2 are **de-identified** corpora. During development the binding
constraint is therefore the DUA, not HIPAA. The HIPAA posture is built ahead of
a design partner, not because these datasets require it.

## Setup

Python is pinned to `>=3.11,<3.13`. spaCy's 3.13/3.14 wheels are unreliable
and scispaCy trails spaCy's wheel availability.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e ".[dev]"
```

## Access prerequisites

These gate all real-data work and each takes days to weeks. Apply in parallel.

1. **PhysioNet** — account, CITI "Data or Specimens Only Research" training,
   credentialing, then sign the DUA for MIMIC-IV *and* MIMIC-IV-Note v2.2
   separately. Afterwards request GCP cloud access from the project page to be
   added to the BigQuery/GCS access list.
2. **Harvard DBMI Data Portal** — separate DUA for the n2c2 2014
   de-identification challenge corpus. Independent queue from PhysioNet.
3. **OHDSI ATHENA** — vocabulary bundle (RxNorm, ICD10CM, SNOMED + core
   tables). A free UMLS account is needed for some vocabularies.
4. **GCP** — project plus signed BAA, before any client PHI.

### Why n2c2 is required

MIMIC-IV-Note is already de-identified — PHI is replaced with `___`. There is
no gold PHI in it, so it cannot measure de-identification recall against the
≥0.99 gate. n2c2 2014 provides gold PHI annotations; synthetic PHI re-injected
into MIMIC's `___` slots provides an in-distribution secondary set.

## Evaluation gates

| Metric | Gate | Harness | Status |
|---|---|---|---|
| De-ID recall (per PHI category) | ≥ 0.99 | `eval/deid_eval.py` | 0.994 synthetic; 17/18 categories at 1.000 |
| Extraction F1 (meds, diagnoses) | ≥ 0.85 | `eval/extraction_eval.py` | not built |
| Readmission AUC | ≥ 0.70 | `eval/model_eval.py` | not built |
| End-to-end latency per document | < 30s | pipeline instrumentation | 72 ms/doc for de-ID |

### De-identification: current state

```bash
python scripts/synth/generate_discharge_summaries.py --count 200
python eval/deid_eval.py
```

Recall is scored on **full coverage of identifying characters**, not partial
overlap — redacting "Nadia" from "Nadia Thornbury" leaves the surname readable,
so it counts as a miss. Punctuation is excluded from scoring: a leaked comma
reveals nothing.

Two numbers are reported per category. **Span recall** (did we redact it) is
the privacy-relevant one and carries the gate. **Category recall** (did we also
label it correctly) matters only for audit reporting — an MRN redacted but
labelled `DATE_TIME` still protects the patient.

Detection combines three signals, because statistical NER alone cannot reach
0.99: Presidio's recognizers, plus custom patterns for the categories it does
not cover, plus **structural cues** — values following a known field label
(`Patient Name:`) or a clinical title (`Dr. `) are PHI whether or not a model
recognises the value.

**Open gap:** geographic recall is 0.966. spaCy's `en_core_web_lg` misses some
city names in narrative prose. The fix is a real place-name gazetteer, not the
synthetic corpus's own city list — see the note on circularity below.

### On trusting these numbers

The synthetic corpus and the recognizers were written by the same author, so
high synthetic recall is partly self-fulfilling. The patterns are deliberately
broad and context-driven to limit this, and no fix is accepted that keys on a
value the generator happens to emit.

**n2c2 2014 is the benchmark that decides production readiness.** Synthetic
recall is a development signal only.
