# Product Requirements Document: Sihha

**Document owner:** Musa
**Status:** Draft v1.0
**Last updated:** August 2026

---

## 1. Executive Summary

Sihha is a clinical NLP middleware platform that converts unstructured clinical text (discharge summaries, radiology reports) into structured, coded, HIPAA-compliant data — enabling hospitals and health systems to run risk prediction and analytics on data that currently sits unusable in free text.

**The goal:** turn a clinical document a machine cannot use into coded data it can, then predict something useful from it and show the reasoning.

**How the MVP works**, per document:

| # | Step | Built with |
|---|---|---|
| 1 | **Ingest** a discharge summary or radiology report | PDF / text / CCD parsing |
| 2 | **De-identify** — remove the 18 HIPAA identifiers before anything else sees the text | Rules + patterns, not a language model |
| 3 | **Extract** a narrative summary plus structured entities — medications, diagnoses, lab findings — each with a source span | MedGemma, a self-hosted medical SLM |
| 4 | **Assign codes** — retrieve RxNorm/ICD-10 candidates, let the model pick, validate the pick | Reference code lists + MedGemma |
| 5 | **Store** the coded records, each traceable to its source text and model version | Postgres |
| 6 | **Predict** 30-day readmission risk from the coded features | Logistic regression / gradient boosting |
| 7 | **Explain** the score and show the evidence behind it | SHAP + React dashboard |

Two models do the work, and they never overlap: **MedGemma reads text**, the **risk model reads coded features**. Keeping them separate is what makes the prediction explainable — a generative model cannot produce calibrated, attributable feature contributions.

**Phased approach:** Sihha's MVP is deliberately analytics-first — structured extraction, coding, and explainable risk prediction on deterministic, auditable pipelines. A conversational AI assistant / RAG layer over clinical data is a deliberate Phase 2 capability, introduced only after the extraction and prediction pipeline has earned trust with a design partner. This sequencing is a product decision, not a resourcing constraint: RAG over clinical notes carries hallucination and liability risk that is harder to justify to a hospital's compliance function before Sihha has an established track record on the more deterministic analytics layer.

**Infrastructure:** documents are processed in **batch** and results precomputed; the serving tier only reads them. Nothing is computed on request, which is honest to Sihha's analytics-first purpose.

- **Compute — GCP Cloud Run GPU** (NVIDIA L4, per-second billing, scales to zero). A GCP project is required regardless for MIMIC-IV access, so clinical text never leaves the environment it was credentialed to. Roughly 27 GPU-hours across development, about $18.
- **Data access — GCP BigQuery.** MIMIC-IV cloud access is available exclusively via GCP.
- **Serving — Railway** (Postgres + FastAPI) **and Vercel** (React dashboard), roughly \$5/month. No GPU in the serving path.

GCP is therefore the compute and data-access platform, but deliberately **not** the serving tier. HIPAA-eligible hosting becomes a requirement when a design partner's real PHI arrives — a post-pilot migration, not an MVP one (see §7).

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
| End-to-end processing latency per document | < 30 seconds. To be measured, not estimated — this target was set for a rules-based pipeline running at 72 ms/doc, and an SLM pass is orders of magnitude slower. For a batch architecture, throughput is the operative number. |
| Pilot design partner onboarded | 1 within 6 months of MVP completion |

---

## 4. Target Users & Personas

**Primary buyer: Data science / clinical analytics lead** at a hospital system or health plan (mirrors the CVS Data Scientist, Clinical AI persona) — needs structured features to feed into existing risk models, currently blocked by unstructured data.

**Primary end user: Care management / utilization review teams** — use the risk dashboard to prioritize discharge follow-up and reduce readmissions.

**Secondary stakeholder: Compliance / privacy officer** — must approve any vendor touching PHI; is a gatekeeper, not a user, but their sign-off is required before any pilot can start.

---

## 4a. EHR Integration Strategy

Epic Systems holds the largest share of the U.S. hospital EHR market, so most target customers will be running Epic. Rather than building deep, custom Epic integration for MVP (a significant undertaking on its own), Sihha's near-term strategy is:

- **Accept ingest formats that match what Epic (and most major EHRs) actually export** — primarily CCD/C-CDA (XML-based) and FHIR resources, in addition to plain text/PDF discharge summaries — so onboarding a new hospital doesn't require them to reformat their data
- **Defer deep Epic-specific integration (e.g., direct App Orchard / Epic API connectivity) to a post-MVP phase**, once there's a design partner relationship to justify the integration effort and Epic's own vendor requirements
- This keeps the MVP interoperable with Epic-originated data without taking on the cost and certification overhead of a full native Epic integration before product-market fit is established

---

## 4b. Business Model

Two pricing structures are under consideration, not mutually exclusive:

- **Usage-based API pricing** — priced per document processed or per structured feature extracted; suits early pilots and smaller clients who want to pay for what they use
- **Monthly subscription** — flat or tiered recurring fee, likely scaled by document volume or number of covered patients; better suited to larger health system contracts that prefer predictable budgeting over metered billing

**Recommendation for MVP/pilot stage:** start with usage-based API pricing during the pilot, since it's simpler to justify with a new, unproven vendor and scales naturally with a small initial pilot volume. Introduce subscription tiers once there's a track record to anchor a recurring-contract conversation.

---

## 5. MVP Scope

### In scope
1. **Ingestion** — accept discharge summaries and radiology reports in plain text, PDF, or CCD/C-CDA (XML). Processed in batch for MVP; CCD/C-CDA support matches what Epic and most major EHRs export natively
2. **De-identification** — pseudonymize the 18 HIPAA identifiers before any downstream processing, including before the text reaches the SLM; reversible only within the client's own environment
3. **SLM extraction and summarization** — a self-hosted medical small language model produces two outputs per document: a narrative summary for a clinician to read, and structured entities (medications, diagnoses, lab findings) with assertion status and a source-text span each
4. **Code assignment** — candidate codes are retrieved from RxNorm/ICD-10 reference lists by searching their descriptions, the SLM selects the correct one, and the selection is validated. Retrieval rather than recall: small models generate wrong-but-valid codes at high rates, which validation alone cannot catch
5. **Coded structured storage** — persist validated, coded entities as structured records in Postgres, each traceable to its source document and model version
6. **30-day readmission risk model** — a single, simple predictive model (logistic regression or gradient boosting) trained on the coded structured features
7. **Explainable AI dashboard** — web dashboard showing, per patient: extracted entities with source-text highlighting, risk score, and the top features driving that score (SHAP values)
8. **FastAPI backend** — exposes extraction and prediction results via API for integration into existing hospital systems

### Explicitly out of scope for MVP
- General clinical notes such as progress notes (discharge summaries and radiology reports only)
- Structured numeric lab values — already LOINC-coded in source systems, so they need trending, not a language model
- OMOP CDM storage (see §8 — coded JSON now; OMOP becomes an export in Phase 2)
- ATHENA / UMLS vocabulary loading — validation uses flat reference code lists instead
- Allergy extraction (add after medications/diagnoses are validated)
- Clinical RAG / conversational assistant
- Population health analytics (multi-patient cohort views)
- SNOMED-CT and LOINC mapping (RxNorm + ICD-10 only)
- On-prem/VPC deployment (cloud-hosted pilot only, on HIPAA-eligible infrastructure)
- Billing use case (readmission risk only)
- Native/deep Epic integration (App Orchard, direct API connectivity) — MVP supports Epic-compatible file formats (CCD/C-CDA, FHIR) only

---

## 6. Functional Requirements

### 6.1 Ingestion
- FR-1: System shall ingest discharge summaries and radiology reports (PDF, plain text, and CCD/C-CDA). MVP ingests in batch; authenticated per-document upload is a pilot-phase capability
- FR-2: System shall validate document format and reject malformed/unsupported files with a clear error

### 6.2 De-identification
- FR-3: System shall detect and tokenize all 18 HIPAA Safe Harbor identifiers before the document is passed to any downstream component
- FR-4: De-identification tokens shall be reversible only by the originating client, via a key the platform does not retain in plaintext
- FR-5: System shall log every de-identification event for audit purposes without storing the original PHI in logs

### 6.3 SLM Extraction
- FR-6: System shall extract medication mentions, including drug name, dosage, and frequency where present
- FR-7: System shall extract diagnosis/condition mentions with assertion status — negated, uncertain, historical, hypothetical, or family — so that "no evidence of pneumonia" is not persisted as a positive diagnosis
- FR-8: System shall attach a confidence score to each extracted entity
- FR-20: System shall extract findings from radiology reports. Pathology and microbiology reports are out of scope for MVP: MIMIC-IV-Note publishes only discharge and radiology notes, so there is no real data to evaluate them against
- FR-21: Every extracted entity shall carry character offsets into its source document. Where an entity cannot be located in the source text, it shall be routed to human review rather than persisted with a guessed or absent span
- FR-24: System shall produce a narrative summary per document, generated conditioned on the extracted entities. The summary is clinician-review material only — it shall never feed the risk model, so that a summary error cannot contaminate a prediction
- FR-25: System shall flag any medication or condition named in the summary that is absent from the extracted entity list, as a groundedness check

### 6.4 Code Assignment
- FR-9: System shall assign an RxNorm concept code to each extracted medication by retrieving candidates from the RxNorm reference list and selecting among them, then validating the selection
- FR-10: System shall assign an ICD-10 code to each extracted diagnosis by the same retrieve-and-select method. Three-character category codes (e.g. `I50`) are sufficient for risk features; full 4th/5th-digit specificity is a billing-phase requirement, not an MVP one
- FR-11: Entities whose code fails validation, or whose confidence falls below threshold, shall be flagged for human review rather than silently dropped or guessed

### 6.5 Storage
- FR-12: Structured, coded output shall be persisted as relational records, each traceable to its source document, source span, and the model version that produced it
- FR-13: All stored data shall be encrypted at rest and in transit

### 6.6 Prediction
- FR-14: System shall generate a 30-day readmission risk score per patient encounter using the validated coded features
- FR-15: Risk scores shall be recalculated when new documents for the same patient are ingested

### 6.7 Explainability & Dashboard
- FR-16: Dashboard shall display, per patient, the extracted entities with links back to the source text span
- FR-17: Dashboard shall display the top contributing features behind each risk score (e.g., SHAP-based feature attribution)
- FR-18: Dashboard shall allow a clinician/analyst to flag an extraction or prediction as incorrect (feedback loop for future model improvement)

### 6.8 API
- FR-19: System shall expose extraction and prediction results via a documented FastAPI REST endpoint, authenticated per client

### 6.9 Model Inference
- FR-22: All production inference shall run on self-hosted model weights, in infrastructure Sihha controls. No clinical text from any non-synthetic corpus may be sent to a third-party inference API — this is a hard gate, not a configurable default, since the failure is unrecoverable once text has left
- FR-23: Extraction shall be deterministic at a fixed model version (temperature 0), so that a given document and model version always produce the same structured output for audit replay

---

## 7. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Compliance** | Signed BAA and HIPAA-eligible hosting required before any *client* PHI is processed. Not required during development: MIMIC-IV and n2c2 are de-identified corpora governed by their DUAs, not by HIPAA. Railway's BAA sits on its Enterprise tier behind a $1,000/mo minimum spend, so HIPAA-eligible hosting is a post-pilot migration to be funded by a signed pilot |
| **Security** | Encryption at rest and in transit; role-based access control; full audit logging of all PHI access |
| **Auditability** | Every extraction, code assignment, and prediction must be traceable to a model version, input document, and source text span for compliance review |
| **Latency** | End-to-end document processing under 30 seconds, measured on the deployment host. Batch throughput is reported alongside it and is the operative number for MVP; cold start is excluded, since it amortises across a run |
| **Availability** | 99.5% uptime target for pilot phase |
| **Explainability** | Every prediction must have an associated, human-readable explanation — no black-box scores without attribution |
| **Model efficiency** | Each task uses the smallest model that clears its accuracy bar — which now cuts both ways. Extraction defaults to the SLM, because rules-based NER could not reach the F1 gate on narrative text. De-identification stays rules-and-pattern based, because it *beats* the model there: LLM-only de-ID benchmarks at 0.86–0.91 recall against a 0.99 gate. Risk scoring stays classical, because SHAP needs named feature dimensions |
| **Prompt injection** | Ingested clinical text now reaches a language model, so a document can attempt to redirect it. Defences: strict output schema with validation, model output never interpolated into a downstream prompt or query, and no execution of model-returned content. A note that tries to redirect the model yields invalid output, which routes to human review |

---

## 8. Technical Architecture (Summary)

Ingestion → De-identification → SLM extraction → Code validation (RxNorm/ICD-10) → Coded record store → Risk model + explainability layer → FastAPI backend → Dashboard, with encryption, audit logging, and monitoring applied across every stage.

*(See accompanying architecture diagram from prior discussion.)*

**Canonical data model:** coded structured records in Postgres — RxNorm/ICD-10 codes assigned by retrieval-and-selection, with source spans and model provenance. FHIR/CCD remain accepted ingest formats. OMOP CDM is no longer the internal model; it becomes an *export* in Phase 2 if a design partner asks for it, which is a view over coded data rather than a re-architecture.

**Model strategy:** **MedGemma 4B**, locally hosted, quantized to Q4_K_M GGUF and served through Ollama. Chosen over the alternatives on three grounds: a 128K context window that fits a full discharge summary, training on clinical and EHR text rather than literature, and Health AI Developer Foundations terms that permit commercial use.

Rejected alternatives, recorded so the decision isn't relitigated:
- **BioMistral-7B** — a 2,048-token context truncates most discharge summaries, it was pretrained on PubMed literature rather than clinical notes, and its authors explicitly advise against production deployment.
- **John Snow Labs Medical LLM** — strong clinical accuracy, but the published weights are CC-BY-NC-ND and commercial use requires a paid licence.

Served on an NVIDIA L4, which supports bfloat16, so the model runs at bf16 or Q8 rather than being forced down to Q4 — worth the quality given that MedGemma's instruction tuning targets clinical QA rather than structured extraction.

**Deployment:** batch precompute, static serving.

```
  GCP Cloud Run GPU (L4)              Railway              Vercel
  ──────────────────────              ───────              ──────
  batch:  notes → de-identify   ──►   Postgres    ◄──      React dashboard
          → SLM extract + summarize    FastAPI             (read-only)
          → retrieve + select codes
          → risk score
```

No GPU in the serving path — the dashboard reads precomputed results, so the serving tier is only Postgres and JSON. Railway offers no GPU on any plan, so this split is a constraint as much as a preference.

---

## 9. Risks & Open Questions

| Risk | Mitigation / Notes |
|---|---|
| De-identification false negatives (missed PHI) | Requires rigorous validation against a labeled test set before any pilot; err toward over-redaction in v1 |
| Long enterprise sales cycles | Target a single high-value use case and a design partner relationship rather than a broad sales motion at MVP stage |
| Getting real clinical text to train/validate on | Need a BAA-backed data partnership or a public/synthetic clinical text dataset (e.g., MIMIC-IV) to bootstrap before a design partner is signed |
| Incumbent EHR vendors building this natively | Differentiate on multi-EHR interoperability and compliance-first design rather than competing on breadth |
| Model accuracy on real-world messy notes vs. benchmark datasets | Plan for a human-in-the-loop review step during pilot phase; don't fully automate decision-making at MVP stage |
| ~~Open question: initial training/validation data source~~ **Resolved** | Three corpora, each with a distinct job: **synthetic** (generated locally) for development iteration; **n2c2 2014** (Harvard DBMI DUA) for gold PHI annotations — this is the benchmark that decides de-identification production readiness; **MIMIC-IV + MIMIC-IV-Note v2.2** (PhysioNet Credentialed DUA, via GCP/BigQuery) for in-distribution clinical text, with synthetic PHI re-injected into its `___` slots as a secondary de-ID set. Design partner data under BAA is a pilot-phase input, not an MVP one. Note both DUAs prohibit sending text to third-party model APIs, which forces local model deployment for anything touching MIMIC or n2c2. |
| Epic integration expectations | MVP supports Epic-compatible file formats (CCD/C-CDA, FHIR) rather than native Epic API integration — confirm this is sufficient for early design partner conversations, or whether a pilot partner will require deeper Epic connectivity sooner than planned |
| Pricing model validation | Usage-based vs. subscription pricing is untested with real buyers — validate willingness to pay and preferred billing structure during design partner conversations |
| **PhysioNet DUA forbids exposing MIMIC to non-credentialed people** | A publicly reachable dashboard rendering MIMIC notes would violate the DUA. Any public demo serves **synthetic data only**; MIMIC-backed views sit behind authentication. This is the sharpest constraint introduced by moving to a hosted dashboard |
| LLM code assignment accuracy at full ICD-10 specificity | Known to degrade at the 4th/5th digit. Mitigated by validating every code against a reference list, routing failures to human review, and requiring only 3-character categories for risk features — `I50` vs `I50.9` does not move a readmission score |
| Prompt injection via ingested clinical text | Newly live now that a model reads ingested documents. Strict output schema, validation before persistence, and no interpolation of model output into downstream prompts or queries |
| Summarization is a commodity | Epic ships native note summarization, and any team can pipe a note through an LLM. The defensible layer is **coded, validated, joinable output** — which is the reason RxNorm/ICD-10 survived the decision to drop OMOP |
| Single-GPU throughput as corpus size grows | The batch architecture absorbs this for MVP — throughput, not latency, is the operative measure. Revisit if a design partner needs live per-document processing |
| Self-graded de-identification accuracy | Current 0.994 recall is measured on a synthetic corpus whose generator and recognizers share an author. n2c2 2014 gold PHI remains the benchmark that decides production readiness; no SLM de-ID pass should be added before that measurement |

---

## 10. Milestones (Indicative)

1. **Done:** De-identification pipeline — 0.994 span recall on synthetic, 17/18 categories at 1.000, 72 ms/doc. Remaining: realistic surrogates in place of opaque tokens (so redacted text stays in-distribution for the SLM), a geographic-recall gazetteer (currently 0.966), and validation against n2c2 gold PHI
2. **Weeks 1–2:** Local model runtime — MedGemma via Ollama, structured-output client, local-endpoint enforcement
3. **Weeks 3–6:** SLM extraction stage (medications, diagnoses, lab findings) with source-span resolution and assertion status
4. **Weeks 7–8:** Code generation + reference-list validation, review queue for failures
5. **Weeks 9–10:** Extraction evaluation harness against the ≥0.85 F1 gate
6. **Weeks 11–14:** Readmission risk model + SHAP explainability — **blocked on PhysioNet credentialing**, since the synthetic corpus carries no outcome labels and cannot be used for this
7. **Weeks 15–18:** FastAPI backend and dashboard; deploy to Railway + Vercel
8. **Weeks 19–20:** End-to-end testing, security review
9. **Week 21+:** Design partner outreach and pilot onboarding

Steps 2–5 need no credentialed data and can start immediately. Step 1's n2c2 validation and step 6 both sit behind external access queues — apply in parallel, early.

---

## 11. Future Roadmap (Post-MVP)

### Phase 2: Extend the analytics core
- **OMOP CDM export** — a view over coded records, for design partners who want data landing in a standard model
- Expand document types: general clinical notes, pathology and microbiology reports, and structured lab values (beyond discharge summaries and radiology reports)
- Add SNOMED-CT and LOINC mapping, and full ATHENA vocabulary loading (extending beyond validated RxNorm/ICD-10)
- Full 4th/5th-digit ICD-10 specificity, required by the billing vertical below
- Add allergy extraction
- Population health / cohort-level analytics dashboard
- On-prem / VPC deployment tier for large health systems
- Native/deeper Epic integration (App Orchard, direct API connectivity), if design partner demand justifies it
- Billing/coding use case as a second vertical

### Phase 3: AI assistant / RAG layer
- Introduced only after the analytics core has a proven track record with at least one design partner
- Clinical RAG assistant for querying structured + unstructured patient data conversationally
- Requires its own dedicated evaluation for hallucination risk, source attribution, and clinical liability before any pilot — not a simple extension of the extraction pipeline
- Compliance review (and likely a distinct BAA/consent conversation with design partners) should be scoped separately from the core platform's compliance posture, given the different risk profile of generative, non-deterministic output