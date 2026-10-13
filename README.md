# Sihha

Clinical NLP middleware. Converts discharge summaries and radiology reports
into structured, coded records and produces explainable 30-day readmission risk
scores.

Per document:

| # | Step | Built with |
|---|---|---|
| 1 | Ingest a discharge summary or radiology report | PDF / text parsing (CCD not yet) |
| 2 | De-identify — the 18 HIPAA identifiers, before anything else sees the text | Presidio + patterns + structural cues |
| 3 | Extract a summary and structured entities, each with a source span | MedGemma 4B |
| 4 | Assign codes — retrieve candidates, model selects, validate | RxNorm / ICD-10 lists + MedGemma |
| 5 | Predict 30-day readmission risk from coded features | scikit-learn |
| 6 | Explain the score | SHAP + React dashboard |

[docs/architecture.md](docs/architecture.md) follows a note through the code file by file, with flowcharts.

**Two models, never overlapping.** MedGemma reads text; the risk model reads coded
features. That separation is what makes the prediction explainable.

MedGemma is self-hosted on an NVIDIA L4 GPU in our own GCP project. Today that is a
Compute Engine VM; Cloud Run GPU is the intended home once quota is granted (see
[Model runtime](#model-runtime)). Nothing is sent to a third-party inference API — the
data-handling note below is the reason.

**Status: early access, not for clinical decisions.** Built and evaluated on research-licensed datasets.
Commercial use waits until a lawyer has reviewed their licences — see
[Licensing](#licensing-and-commercial-use).

## Data handling — read before running anything

This project touches these data sources, each with different legal constraints:

| Corpus | Governed by | Constraint |
|---|---|---|
| Synthetic | none | Generated locally. Safe to commit? **No** — keep under `data/`, which is gitignored, to avoid it being mistaken for real data. |
| n2c2 (2009, 2010, 2011, 2014, 2018) | Harvard DBMI DUA | Per-user access, no redistribution. **No third-party model APIs** — see below. |
| Indiana University chest X-ray reports | NLM Open-i terms | Radiology development set. Do not share outside the research group; credit the National Library of Medicine. |
| UCI Diabetes 130-US Hospitals | CC BY 4.0 | Structured readmission data, no text. Attribution only. |
| Brazilian sepsis discharge summaries (Harvard Dataverse, doi:10.7910/DVN/GWNBQQ) | CC0 1.0 | 200 real, anonymised notes with the authors' English translation, no gold labels. Restricted **by choice**, because they are real patients' notes: self-hosted model only, never in a public demo. |
| MIMIC-IV | PhysioNet Credentialed DUA | **Deferred** for the academic phase. Research use only. |
| Client data | HIPAA + BAA | PHI. BAA must be signed before processing. |

**No restricted text goes through third-party model APIs** (OpenAI, Anthropic,
Gemini and similar). The n2c2 DUA and the Indiana terms both forbid sharing the
data, and sending a note to someone else's model API is sharing it. This applies to
scripts and notebooks as well as production code, and it includes using real notes
as few-shot examples in a prompt.

`Settings.allows_external_inference` enforces this in code: it returns `False`
for any non-synthetic data source regardless of configuration, and the model
client refuses any endpoint that is not localhost or Cloud Run. Self-hosting
MedGemma is what satisfies the constraint — the architecture follows from the
data terms, not the other way round.

**Restricted text is never shown publicly.** n2c2 access is per user under a signed
DUA, and the Indiana reports may not leave the research group, so a publicly
reachable dashboard rendering either is a violation. Any public demo serves
**synthetic data only**; views over real corpora sit behind authentication.

n2c2 and the Indiana reports are **de-identified** corpora. During development the
binding constraint is therefore the data terms, not HIPAA. The HIPAA posture is
built ahead of a design partner, not because these datasets require it.

### Licensing and commercial use

Sihha stays academic until a lawyer reviews every licence below. What is known:

- **Usable commercially:** MedGemma (Google's Health AI Developer Foundations
  terms, with a prohibited-use policy and regulatory obligations), ICD-10-CM and
  RxNorm Prescribable (free public releases), UCI Diabetes 130 (CC BY 4.0), and
  the open-source libraries.
- **Research or evaluation only:** n2c2 — its company-user DUA allows evaluating
  tools but not building the data into products. The Indiana reports may not be
  redistributed. MIMIC-IV is research-only, and publishing results from it
  obliges releasing the code that produced them.

So nothing *trained* on n2c2 or the Indiana reports ships in a commercial product.

## Setup

Python is pinned to `>=3.11,<3.13`. spaCy's 3.13/3.14 wheels are unreliable, and
Presidio pulls spaCy in transitively for its NER recognizers.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e ".[dev]"
# The spaCy model the de-ID figures were measured with (matches spacy==3.7.5):
pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_lg-3.7.1/en_core_web_lg-3.7.1-py3-none-any.whl
```

`uv.lock` pins every package to the versions the tests last passed on. `uv sync --extra dev`
installs exactly those (then add the spaCy model with `uv pip install <the URL above>`); after
changing a dependency in `pyproject.toml`, run `uv lock` and commit the result. CI
(`.github/workflows/tests.yml`) runs the tests from the lock on every pull request.

Code assignment needs a local index built from two free downloads — the CMS
ICD-10-CM "Code Descriptions in Tabular Order" zip and NLM's RxNorm "Current
Prescribable Content" (no UMLS licence). Unzip `icd10cm_order_<year>.txt` and
`rrf/RXNCONSO.RRF` into `data/vocab/`, then:

```bash
python scripts/build_code_index.py --icd10cm data/vocab/icd10cm_order_<year>.txt  # writes data/vocab/codes.sqlite
python eval/verify_codes.py            # checks the synthetic corpus's gold codes
```

With `SIHHA_LLM_ENDPOINT` set (see `.env.example`), run the pipeline or its eval:

```bash
python scripts/run_pipeline.py --input data/synthetic/corpus.jsonl --out data/results/synthetic.jsonl
python eval/extraction_eval.py --limit 50
```

### Model runtime

MedGemma 1.5 4B (Q8) is served by Ollama on an NVIDIA L4 inside our own GCP project, so no
text reaches a vendor's model API. Before running n2c2 text there, confirm the DUA allows
processing on your own cloud account.

**Today that L4 is a Compute Engine VM, not Cloud Run**, because Cloud Run GPU quota was
refused on a new project — see `docs/implementation-plan.md` for the quota story and the
exact commands. About $0.71/hour, billed whenever the VM is running. Between runs the VM is
deleted and kept only as the snapshot `sihha-medgemma-py311`; the plan shows how to restore
it, in whichever zone has an L4 free. Ollama binds to loopback and an SSH tunnel keeps it there:

```bash
gcloud compute ssh sihha-medgemma-vm --zone <zone> -- -N -L 11434:localhost:11434  # keep running
export SIHHA_LLM_ENDPOINT=http://localhost:11434/v1 SIHHA_LLM_MODEL=sihha-medgemma   # second terminal
```

`deploy/medgemma/deploy.sh` deploys the same model to a private Cloud Run service at about
$1.16/hour with scale-to-zero, and is the preferred home once quota is granted.

Latency is **measured, not estimated**. The <30s gate was set when the pipeline was
rules-based at 72 ms/doc; an SLM pass is orders of magnitude slower. For a batch
architecture throughput is the operative number, and cold start is excluded since it
amortises across a run.

### Private review dashboard

"Log in" on the site leads to the review dashboard. It shows published result sets, and
only to invited users. Sign-in and storage are Supabase. The gate is on Supabase's side:
the `results` bucket is private, and its policy answers only a signed-in user.

One-time setup, in the Supabase dashboard:

1. Create a project in a US region.
2. **Authentication → Sign In / Providers:** turn **off** "Allow new users to sign up", keep
   Email enabled. **Authentication → Users:** invite yourself and set a password from the
   email.
3. **Storage:** create a **private** bucket named `results`. Then, in the SQL editor:

   ```sql
   create policy "signed-in users read results"
   on storage.objects for select to authenticated
   using (bucket_id = 'results');
   ```

4. **Project Settings → API:** put the URL and the anon key in `frontend/.env` as
   `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`, and in the Vercel project's environment
   for Git builds. Put the URL and the **service-role** key in the root `.env` as
   `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. That key bypasses the policy, so it
   never goes in `frontend/`, Vercel or git.

Then publish a result set and open the dashboard:

```bash
python scripts/publish_results.py --results data/results/demo.jsonl --name synthetic
python scripts/publish_results.py --results data/results/sepsis_br.jsonl
```

`publish_results.py` uploads only synthetic and `sepsis_br` results, by the stamp
`run_pipeline.py` writes on every record. n2c2, Indiana, MIMIC and client data may not be
stored with a third party, and are refused before anything is sent.

## Access prerequisites

Only the n2c2 request has a queue (days to weeks), so send it first.

1. **Harvard DBMI Data Portal** — one account, a DUA per dataset. Request together:
   n2c2 2014 (gold PHI), i2b2 2010 (conditions), n2c2 2011 (UPMC radiology reports)
   and n2c2 2018 (medications). 2018 is built from MIMIC-III notes and may also need
   PhysioNet credentialing; if so, use i2b2 2009 for medications instead. The portal
   was reported unavailable, with registration closed, from late July 2026.
2. **Indiana University chest X-ray reports** — free from NLM Open-i, no account.
3. **UCI Diabetes 130-US Hospitals** — free from the UCI Machine Learning Repository.
4. **GCP** — L4 GPU quota for inference. One GPU is granted and a Compute Engine VM uses
   it; Cloud Run GPU quota is still pending. Not the serving tier, which is Railway +
   Vercel. A signed BAA is needed before any client PHI, whenever that arrives.

MIMIC-IV (PhysioNet) is deferred for the academic phase.

Reference code lists (ICD-10-CM from CMS, RxNorm from NLM) are free downloads needing no
account, so they gate nothing. The OHDSI ATHENA vocabulary bundle and its UMLS account are
**not** required — codes are assigned by searching those lists for candidates and having the
model select one, rather than by a text-to-concept mapping engine.

### Why n2c2 is required

Synthetic recall is self-graded: the generator and the recognizers share an
author. n2c2 2014 provides human gold PHI annotations on real discharge
summaries, which makes it the only benchmark that can decide whether
de-identification clears the ≥0.99 gate.

## Evaluation gates

| Metric | Gate | Harness | Status |
|---|---|---|---|
| De-ID recall (per PHI category) | ≥ 0.99 | `eval/deid_eval.py` | **PASS** — 1.000 span recall on synthetic, all 18 categories; over-redactions 1.5% of predictions |
| Extraction F1 (meds, diagnoses, lab findings) | ≥ 0.85 | `eval/extraction_eval.py` | 200 synthetic notes: medications **0.964 PASS**, conditions **0.770 FAIL**: recall 0.636 against precision 0.976. 0 of 200 notes failed extraction (report: `docs/evals/2026-10-06-extraction-synthetic-200.txt`) |
| Code validity (RxNorm, ICD-10) | — | `eval/verify_codes.py` | 30/30 synthetic gold codes verified |
| Readmission AUC | ≥ 0.66 | `eval/model_eval.py` | **PASS** — 0.671 on held-out *patients* (UCI Diabetes 130). PR-AUC 0.232 against an 11.4% positive rate |
| End-to-end latency per document | < 30s | pipeline instrumentation | **PASS on synthetic, narrowly; FAIL on real notes.** Measured end to end on an L4 (de-ID, extraction, coding), Q8. Synthetic: median 27.2 s/note, p95 51.2 s, over 200 notes. That is up from 17.6 s since extraction became one call per list. Real notes: median 138 s, over 103 Brazilian sepsis summaries, which carry about three times as many findings |

The readmission model cannot be developed against the synthetic corpus — it carries
no outcome labels, and `src/sihha/synth/clinical.py` says so explicitly. It trains
and evaluates on UCI Diabetes 130-US Hospitals, whose best published baseline is
0.667 AUROC — hence the 0.66 gate. That dataset is structured codes for diabetic
patients (1999–2008), not notes, so its AUROC measures the risk model rather than
the notes-to-risk path end to end.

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

**Closed, but read the caveat.** Geographic recall was 0.966: spaCy reads
"Revere" as a surname, and that one word was every miss. A gazetteer was the
obvious fix and the wrong one — the synthetic corpus's own city list would
have graded itself, and a real gazetteer still fails on the city that is not
on it. The rule is structural instead: a setting word, a preposition, then a
capitalised name (`department in Revere`, `transferred to Marrowfield`), so an
unseen town is caught too. Recall is now 1.000 across all 18 categories with
over-redactions unchanged. The corpus exercises one phrasing, so treat that
1.000 as the floor of what n2c2 will say, not a preview of it.

### On trusting these numbers

The synthetic corpus and the recognizers were written by the same author, so
high synthetic recall is partly self-fulfilling. The patterns are deliberately
broad and context-driven to limit this, and no fix is accepted that keys on a
value the generator happens to emit.

**n2c2 2014 is the benchmark that decides production readiness.** Synthetic
recall is a development signal only.
