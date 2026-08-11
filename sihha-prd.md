# Product Requirements Document: Sihha

**Document owner:** Musa
**Status:** Draft v1.0
**Last updated:** August 2026

---

## 1. Executive Summary

Sihha is a clinical NLP middleware platform that converts unstructured clinical text (discharge summaries, clinical notes) into structured, coded, HIPAA-compliant data — enabling hospitals and health systems to run risk prediction and analytics on data that currently sits unusable in free text.

MVP scope: ingest discharge summaries → de-identify → extract medications and diagnoses via NLP → map to standard codes → store in OMOP format → generate a 30-day readmission risk score → present findings through an explainable AI dashboard.

**Phased approach:** Sihha's MVP is deliberately analytics-first — structured extraction, coding, and explainable risk prediction on deterministic, auditable pipelines. A conversational AI assistant / RAG layer over clinical data is a deliberate Phase 2 capability, introduced only after the extraction and prediction pipeline has earned trust with a design partner. This sequencing is a product decision, not a resourcing constraint: RAG over clinical notes carries hallucination and liability risk that is harder to justify to a hospital's compliance function before Sihha has an established track record on the more deterministic analytics layer.

---

## 2. Problem Statement

Hospitals and health systems generate enormous volumes of clinical data, but a large share of the highest-value information — medications, diagnoses, complications, clinical reasoning — lives in unstructured free text: discharge summaries, progress notes, pathology reports. This data is largely invisible to analytics, risk models, and billing systems until someone manually structures it.

Health systems know this is a problem (evidenced by large payers like CVS actively building internal teams to solve it), but building a compliant, production-grade NLP pipeline in-house requires a rare combination of clinical domain knowledge, NLP/ML expertise, and regulatory compliance experience — a slow and expensive hire.

**Sihha's bet:** most health systems don't need to build this themselves. They need a compliant, plug-in service that does it for them.

---

## 3. Goals & Success Metrics

### Business goals
- Land one design partner (mid-size hospital system or health plan) for a paid pilot within 6 months
- Demonstrate a measurable accuracy improvement over manual chart review for a single use case (readmission risk)
- Establish a repeatable, compliant onboarding process (BAA + data pipeline setup) that takes weeks, not months

### Product success metrics (MVP)
| Metric | Target |
|---|---|
| Medication/diagnosis extraction accuracy (F1) | ≥ 0.85 against clinician-annotated validation set |
| De-identification recall (PHI caught) | ≥ 0.99 (false negatives are the highest-risk failure mode) |
| Readmission risk model AUC | ≥ 0.70 (competitive with published 30-day readmission baselines) |
| End-to-end processing latency per document | < 30 seconds |
| Pilot design partner onboarded | 1 within 6 months of MVP completion |

---

## 4. Target Users & Personas

**Primary buyer: Data science / clinical analytics lead** at a hospital system or health plan (mirrors the CVS Data Scientist, Clinical AI persona) — needs structured features to feed into existing risk models, currently blocked by unstructured data.

**Primary end user: Care management / utilization review teams** — use the risk dashboard to prioritize discharge follow-up and reduce readmissions.

**Secondary stakeholder: Compliance / privacy officer** — must approve any vendor touching PHI; is a gatekeeper, not a user, but their sign-off is required before any pilot can start.

---

## 5. MVP Scope

### In scope
1. **Ingestion** — accept discharge summaries in plain text or PDF format via secure upload/API
2. **De-identification** — tokenize/pseudonymize the 18 HIPAA identifiers before any downstream processing; reversible only within the client's own environment
3. **NLP extraction pipeline** — named entity recognition for medications and diagnoses from discharge summary text
4. **Standard code mapping** — map extracted medications to RxNorm, diagnoses to ICD-10
5. **OMOP-formatted storage** — persist extracted, coded features in OMOP CDM tables (person, drug_exposure, condition_occurrence)
6. **30-day readmission risk model** — a single, simple predictive model (logistic regression or gradient boosting) trained on structured features
7. **Explainable AI dashboard** — web dashboard showing, per patient: extracted entities with source-text highlighting, risk score, and the top features driving that score (SHAP values)
8. **FastAPI backend** — exposes extraction and prediction results via API for integration into existing hospital systems

### Explicitly out of scope for MVP
- Lab reports and general clinical notes (discharge summaries only)
- Allergy extraction (add after medications/diagnoses are validated)
- Clinical RAG / conversational assistant
- Population health analytics (multi-patient cohort views)
- SNOMED-CT and LOINC mapping (RxNorm + ICD-10 only)
- On-prem/VPC deployment (cloud-hosted pilot only, on HIPAA-eligible infrastructure)
- Billing use case (readmission risk only)

---

## 6. Functional Requirements

### 6.1 Ingestion
- FR-1: System shall accept discharge summary documents via authenticated API upload (PDF and plain text)
- FR-2: System shall validate document format and reject malformed/unsupported files with a clear error

### 6.2 De-identification
- FR-3: System shall detect and tokenize all 18 HIPAA Safe Harbor identifiers before the document is passed to any downstream component
- FR-4: De-identification tokens shall be reversible only by the originating client, via a key the platform does not retain in plaintext
- FR-5: System shall log every de-identification event for audit purposes without storing the original PHI in logs

### 6.3 NLP Extraction
- FR-6: System shall extract medication mentions, including drug name, dosage, and frequency where present
- FR-7: System shall extract diagnosis/condition mentions, including negation status (e.g., "no evidence of pneumonia" is not a positive diagnosis)
- FR-8: System shall attach a confidence score to each extracted entity

### 6.4 Code Mapping
- FR-9: System shall map extracted medication text to RxNorm concept codes
- FR-10: System shall map extracted diagnosis text to ICD-10 codes
- FR-11: Unmapped/ambiguous entities shall be flagged for human review rather than silently dropped or guessed

### 6.5 Storage
- FR-12: Structured, coded output shall be persisted in OMOP CDM-compliant tables
- FR-13: All stored data shall be encrypted at rest and in transit

### 6.6 Prediction
- FR-14: System shall generate a 30-day readmission risk score per patient encounter using structured OMOP features
- FR-15: Risk scores shall be recalculated when new documents for the same patient are ingested

### 6.7 Explainability & Dashboard
- FR-16: Dashboard shall display, per patient, the extracted entities with links back to the source text span
- FR-17: Dashboard shall display the top contributing features behind each risk score (e.g., SHAP-based feature attribution)
- FR-18: Dashboard shall allow a clinician/analyst to flag an extraction or prediction as incorrect (feedback loop for future model improvement)

### 6.8 API
- FR-19: System shall expose extraction and prediction results via a documented FastAPI REST endpoint, authenticated per client

---

## 7. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Compliance** | HIPAA-eligible cloud infrastructure only; signed BAA required before any client PHI is processed |
| **Security** | Encryption at rest and in transit; role-based access control; full audit logging of all PHI access |
| **Auditability** | Every extraction, mapping, and prediction must be traceable to a model version and input document for compliance review |
| **Latency** | End-to-end document processing under 30 seconds |
| **Availability** | 99.5% uptime target for pilot phase |
| **Explainability** | Every prediction must have an associated, human-readable explanation — no black-box scores without attribution |
| **Model efficiency** | Extraction tasks should default to the smallest model (rules-based → traditional ML → SLM → LLM) that meets the accuracy bar, to control cost and latency |

---

## 8. Technical Architecture (Summary)

Ingestion → De-identification → NLP extraction pipeline → Code mapping (RxNorm/ICD-10) → OMOP data store → Risk model + explainability layer → FastAPI backend → Dashboard, with encryption, audit logging, and monitoring applied across every stage.

*(See accompanying architecture diagram from prior discussion.)*

**Canonical data model:** OMOP CDM internally. FHIR/CCD accepted as an ingest format where applicable; OMOP is used for all storage, modeling, and analytics given the platform's analytics-first (not real-time interoperability) purpose.

**Model strategy:** hybrid — traditional ML and rules-based methods used wherever they meet the accuracy bar; fine-tuned small language models (SLMs) used for extraction tasks that require them; general-purpose LLMs reserved for tasks like synthetic training data generation, not production inference on PHI by default.

---

## 9. Risks & Open Questions

| Risk | Mitigation / Notes |
|---|---|
| De-identification false negatives (missed PHI) | Requires rigorous validation against a labeled test set before any pilot; err toward over-redaction in v1 |
| Long enterprise sales cycles | Target a single high-value use case and a design partner relationship rather than a broad sales motion at MVP stage |
| Getting real clinical text to train/validate on | Need a BAA-backed data partnership or a public/synthetic clinical text dataset (e.g., MIMIC-III/IV) to bootstrap before a design partner is signed |
| Incumbent EHR vendors building this natively | Differentiate on multi-EHR interoperability and compliance-first design rather than competing on breadth |
| Model accuracy on real-world messy notes vs. benchmark datasets | Plan for a human-in-the-loop review step during pilot phase; don't fully automate decision-making at MVP stage |
| Open question | Which initial data source will be used for training/validation — MIMIC-III/IV, a synthetic dataset, or a design partner's data under BAA? |
| Open question | Cloud provider choice (AWS/GCP/Azure) and specific HIPAA-eligible services to standardize on |

---

## 10. Milestones (Indicative)

1. **Weeks 1–4:** De-identification pipeline + validation against labeled PHI test set
2. **Weeks 5–10:** NLP extraction pipeline (medications, diagnoses) + RxNorm/ICD-10 mapping
3. **Weeks 11–14:** OMOP storage layer + readmission risk model (v1)
4. **Weeks 15–18:** Explainability layer + dashboard
5. **Weeks 19–20:** FastAPI integration, end-to-end testing, security review
6. **Week 21+:** Design partner outreach and pilot onboarding

---

## 11. Future Roadmap (Post-MVP)

### Phase 2: Extend the analytics core
- Expand document types: progress notes, pathology reports, lab reports
- Add allergy extraction and SNOMED-CT/LOINC mapping
- Population health / cohort-level analytics dashboard
- On-prem / VPC deployment tier for large health systems
- Billing/coding use case as a second vertical

### Phase 3: AI assistant / RAG layer
- Introduced only after the analytics core has a proven track record with at least one design partner
- Clinical RAG assistant for querying structured + unstructured patient data conversationally
- Requires its own dedicated evaluation for hallucination risk, source attribution, and clinical liability before any pilot — not a simple extension of the extraction pipeline
- Compliance review (and likely a distinct BAA/consent conversation with design partners) should be scoped separately from the core platform's compliance posture, given the different risk profile of generative, non-deterministic output
