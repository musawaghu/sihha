# Implementation plan

Where the build is and what happens next. The PRD (`sihha-prd.md`) says what Sihha is and
why; this says how it gets built and in what order.

**Phase: academic.** Built and evaluated on research-licensed data. Commercial use waits on
a lawyer's review of those licences.

## Status

| | State |
|---|---|
| De-identification | **Gate met** — 1.000 span recall on synthetic, all 18 categories, 72 ms/doc. Category recall 0.975. Over-redactions 1.5% of predictions, down from 4.4%. Realistic surrogates with per-document date shifting (step 2 done) |
| Synthetic generator | **Working** — gold PHI and entity annotations, all 18 categories |
| Steps 1, 3, 4, 5 | **Built and scored against the real model** on 20 synthetic notes, on an L4. Medications clear the 0.85 gate; conditions do not — see below |
| Extraction quality | On **20 synthetic notes** — too small a sample for three decimals, see below. Medications F1 **0.929** (P 1.000, R 0.868), assertion 1.000, code 0.989. Conditions F1 **0.699** (P 0.986, R 0.542), assertion 0.741, code 0.804. One extraction failure; median 17.0 s/note |
| Cloud Run deployment | **Written, not deployed** — `deploy/medgemma/`. Blocked on GPU quota; an L4 VM stands in |
| Code index | **Working** — CMS ICD-10-CM FY2026 + RxNorm prescribable; retriever recall@5 15/15 on synthetic canonical names; all 30 synthetic gold codes verified |
| Readmission model | **Working, gate met** — AUROC 0.671 on held-out patients, PR-AUC 0.232 (11.4% positive rate). Split by patient, expired and hospice encounters dropped, SHAP verified additive |
| Everything else | Not started. `api/` and `audit/` are empty packages |

## Recall: three causes, two fixed

20 synthetic notes, MedGemma 1.5 4B Q8, temperature 0, on an L4. Rerunning gives identical
scores, so every effect below is deterministic, not sampling noise.

| | Medications | Conditions | Notes that failed |
|---|---|---|---|
| First run | 0.830 | 0.605 | 3 |
| + 8192-token budget, sectioned prompt | 0.893 | 0.685 | 1 |
| + de-ID drug guard | 0.961 | 0.702 | 0 |
| + place rule, paragraph clamp, category fix | **0.929** | **0.699** | 1 |

**Read that last row as noise, not a regression.** The de-ID fixes changed the redacted
text, so the model's input changed, and one note went long again and scored zero. A note
carries about five medications — roughly five points of recall out of 106 mentions — so a
single failure moves medication F1 by about four points. Every delta in this table sits
inside that band. The direction of the first three rows is trustworthy because each had a
mechanism behind it (failures 3 → 1 → 0); no individual figure is trustworthy to three
decimals. **Twenty notes is too small.** The corpus holds 200, and a run across all of them
costs about an hour of VM time; do that before quoting a number anywhere that matters.

1. **Output truncation was losing whole notes — fixed.** Three of 20 notes ran past the
   4096-token budget; the client rejects truncated JSON, so those notes scored zero. They
   held 14.2% of gold medications and 15.2% of conditions, capping recall at ~0.85 before
   the model was judged at all. The overflowing notes were the densest, not the longest, so
   no character-count guard would have predicted them. `llm_max_tokens` is now 8192 with a
   16384 context. Extraction failures went 3 → 1 → **0**, and p95 latency fell to 20.4 s
   because no note grinds to the cap any more.
2. **De-identification was destroying clinical entities — fixed for drugs.** Presidio read
   `apixaban` in a numbered discharge list as a person's name, so a realistic surrogate
   produced "1. Emeka Zhao 5 mg PO twice daily". 6 of 106 gold medication mentions were
   destroyed; now 0, with PHI recall unchanged at 0.994 and over-redactions down from 311 to
   249. Medication precision reached exactly 1.000 — every spurious drug had been a
   surrogate. **14 of 264 condition mentions are still destroyed** by a different class of
   false positive: hospital and place names swallowing adjacent diagnosis text, which is why
   `St. Aldwyn's Hospital` still shows up as a predicted condition.
3. **The model genuinely under-reports conditions — open.** Recall 0.545 against precision
   0.986: it finds ~7 conditions per note where gold has ~10.5 distinct ones. Deduplication
   is not the cause — the prompt says to list repeats separately, and distinct-concept
   counting (211, not 264) does not close the gap. Assertion accuracy 0.736 points the same
   way: past medical history is where it both misses items and mislabels them `present`
   instead of `historical`. Walking the model through the note section by section bought
   +0.08; the next lever is a second pass dedicated to conditions.

## Compute: GPU quota, and the VM that works around it

GCP project **`sihha-dev-13174`**, paid billing account. The constraint is quota, not money.

| Quota request | Outcome |
|---|---|
| Project-wide GPUs (`GPUS-ALL-REGIONS-per-project`) | approved at 1, within seconds |
| Cloud Run L4, no zonal redundancy | denied, resubmitted after the above, now in review |
| Cloud Run L4, with zonal redundancy | denied |

A new project on a freshly upgraded billing account is not given Cloud Run GPU quota
automatically, whatever the docs imply. Requests can be filed without fighting the console
UI, through the Cloud Quotas API (`cloudquotas.googleapis.com`) — POST a `quotaPreference`
naming the service, quota id, region and preferred value. Denials come back in seconds;
a request that reaches a human sits with `stateDetail` unset.

So the L4 runs as a **Compute Engine VM** for now. Same GPU, same project, same DUA
position — only the billing model differs.

```bash
gcloud compute instances create sihha-medgemma-vm --zone us-central1-a \
    --machine-type g2-standard-4 \
    --image-family common-cu129-ubuntu-2204-nvidia-580 \
    --image-project deeplearning-platform-release \
    --boot-disk-size 100GB --maintenance-policy TERMINATE \
    --max-run-duration=3h --instance-termination-action=STOP
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a --command \
    'curl -fsSL https://ollama.com/install.sh | sh'          # wait for the service, then pull
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a --command \
    'ollama pull medgemma1.5:4b-it-q8_0 && ollama create sihha-medgemma -f /tmp/Modelfile'
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a -- -N -L 11434:localhost:11434
SIHHA_LLM_ENDPOINT=http://localhost:11434/v1 SIHHA_LLM_MODEL=sihha-medgemma \
    python eval/extraction_eval.py --limit 20               # then again with --no-deid
```

About **$0.71/hour, billed while the VM runs whether or not it is busy** — the opposite of
Cloud Run's scale to zero. Stop the VM when done; `--max-run-duration=3h` is a backstop, not
a plan. Ollama binds to loopback on the VM and the SSH tunnel keeps it there, so the
endpoint is never public and the client's endpoint gate still passes.

`deploy/medgemma/deploy.sh` stays as written, for when the Cloud Run quota lands.

## Next session

**1. The 200-note extraction eval.** The corpus holds 200 and every published figure so far
comes from 20, where a single truncated note moves medication F1 by about four points. The
landing page quotes 0.93 and 0.70; those numbers are now public and deserve a real sample.
About 90 minutes of VM time, ~$1.10, from the measured 17.0 s median plus the slow tail.

Run it **on the VM**, not through the SSH tunnel, so it survives a closed laptop:

```bash
gcloud compute instances start sihha-medgemma-vm --zone us-central1-a
gcloud compute scp --recurse src eval data/synthetic/corpus.jsonl data/vocab/codes.sqlite \
    sihha-medgemma-vm:~/sihha --zone us-central1-a
# Pin the versions this repo was measured with -- a different Presidio changes
# de-identification, and the run stops being comparable to everything above.
#   presidio 2.2.364 · spacy 3.7.5 · en_core_web_lg 3.7.1
# Ubuntu 22.04 ships Python 3.10 and this project needs >=3.11; check first.
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a --command \
    'cd ~/sihha && nohup sh -c "python eval/extraction_eval.py --limit 200 > report.txt 2>&1;
     sudo shutdown -h now" &'
```

Chaining `shutdown` onto the end is what makes it safe to walk away: the instance stops
itself when the eval finishes, so billing ends whether it took 80 minutes or 130.
`--max-run-duration=3h` stays as the second net. The boot disk survives, so start the
instance the next day, copy `report.txt` off, and stop it again.

**2. Then snapshot the disk and delete the VM.** A stopped instance costs nothing, but its
100 GB `pd-balanced` boot disk bills at about **$0.10/GB/month — roughly $10/month** whether
or not anything runs. (An earlier note in this repo said ~$1/month. That was wrong by a
factor of ten; `pd-standard` is $0.04/GB and this disk is not that.) It holds the CUDA image
and MedGemma's 5 GB, which is what makes a restart two minutes rather than fifteen — worth
keeping while the eval is pending, not worth $120 a year afterwards.

```bash
gcloud compute snapshots create sihha-medgemma-ready \
    --source-disk sihha-medgemma-vm --source-disk-zone us-central1-a
gcloud compute instances delete sihha-medgemma-vm --zone us-central1-a   # removes the disk
```

A snapshot stores only used blocks at roughly a quarter of the rate, so the same contents
cost well under $1/month and restore in a few minutes:

```bash
gcloud compute disks create sihha-medgemma-vm --source-snapshot sihha-medgemma-ready \
    --zone us-central1-a --type pd-balanced
# then recreate the instance with that disk, per the create command above
```

Rebuilding from scratch instead is about fifteen minutes and is fully described by
`deploy/medgemma/` plus the create command above, so deleting outright is also defensible.

**3. Confirm the Formspree form.** A new form holds its first submission until the owner
confirms by email. Until that is done, every sign-up silently goes nowhere.

**4. Demand check.** The post is drafted and the landing page is live at
`sihha-sooty.vercel.app`. A custom domain (~$12/yr) is worth buying before posting — a
random Vercel subdomain is noticed by exactly the audience being courted. Free-tier
Formspree caps at 50 submissions a month.

**5. Condition recall**, the one gate still failing at 0.70 against 0.85. Do not tune it
further against synthetic data; the next honest signal is i2b2 2010.

## Order of work

Steps 1–6 are built and measured. Only the n2c2 benchmarks sit behind an access queue, and
they are what decides whether the synthetic scores mean anything. Step 7 follows.

### 1. Model runtime — `src/sihha/llm/`

Thin client over an OpenAI-compatible endpoint. No framework.

- `MedGemmaClient.complete_json(system, user, schema)` — retry on malformed JSON, token budget.
- `Settings` gains `llm_endpoint`, `llm_model`, `llm_temperature` (0.0 — extraction must be
  reproducible for the auditability NFR).

Runs on **GCP Cloud Run GPU** (L4, per-second, scales to zero) at about **$1.16/hour** — the
GPU plus the 4 vCPU and 16 GiB that Cloud Run requires alongside it — so ~$31 across
development. (An earlier $18 estimate counted the GPU alone.) Single vendor on purpose:
routing per corpus would mean a config typo could send n2c2 text to an unapproved endpoint.

Served by Ollama from an image with **MedGemma 1.5 4B at Q8** baked in (`deploy/medgemma/`):
private (IAM only), one instance at most, scale to zero, zonal redundancy off. Idle instances
linger up to ~15 minutes before shutting down, and that time is billed. Ollama's CUDA 13
backend crashed on first load in local testing; the image pins the CUDA 12 backend.

Left unconstrained, MedGemma 1.5 opens with a reasoning trace before its answer. The client
always sends the JSON schema, so constrained decoding suppresses it.

Before running n2c2 text on Cloud Run, confirm its DUA allows processing on your own cloud
account. If it does not, the n2c2 benchmarks need another host — decide that when the DUA is
read. Running locally is ruled out for now.

### 2. De-identification surrogates — `pipeline/stages/deid.py`

Detection is unchanged. Only the redactor's output changes.

`_surrogate()` used to emit `[MRN_a1b2c3d4]`. MedGemma has never seen that format — it is
out-of-distribution input at the point the model has to perform. Replace with consistent
realistic fakes, reusing `SurrogateGenerator` (`synth/surrogates.py`), seeded from the
existing `sha256(salt:category:value)` so a patient keeps one fake name across documents.

Recall cannot move, since detection is untouched. Four surrogate tests need updating, plus a
new assertion that a surrogate never equals the value it replaces.

### 3. Extraction — `pipeline/stages/extract.py`

One MedGemma call per document returning a narrative summary **and** structured entities
(medications, conditions, lab findings). Entities first in the response, so the summary is
conditioned on what was actually extracted.

- **Spans.** LLMs do not emit offsets. Have the model quote the source substring, then locate
  it: exact match, then whitespace-normalised, then review queue. Never guess an offset.
  `Span.__post_init__` already rejects a span whose text does not match its range.
- **Summary is clinician-review material only** — it never feeds the risk model, so a summary
  error cannot contaminate a prediction. Flag any medication or condition named in the
  summary but absent from the entity list.
- Add `EntityType.LAB_FINDING`.

Prompt injection is live here: strict output schema, model output never interpolated into a
downstream prompt or query, nothing returned by the model executed.

### 4. Code assignment — `src/sihha/coding/`

**Retrieve candidates, let the model select.** Do not generate codes from model memory —
Gemma-2-9b-it scores 7.2% exact match generating directly versus 26.4% with retrieval, and
validation cannot catch a wrong-but-valid code (`I50.9` returned for kidney disease passes).

```
entity text → search code descriptions → top-5 candidates → model selects → validate
                                                          ↓
                                              "none" → review queue
```

- `lookup.py` — index ICD-10-CM (CMS) and RxNorm (NLM) descriptions with SQLite FTS5 or
  `rapidfuzz`. No vector store. Same free downloads already needed for validation.
- Validation — no separate `validate.py`: `CodeAssigner` in `assign.py` accepts a selection
  only if it is one of the candidates offered, so it exists by construction.
- Only 3-character ICD-10 categories (`I50`) are needed for risk features — ~1,600 candidates
  rather than ~70,000. Full specificity is a billing-vertical concern.
- `eval/verify_codes.py`, which `clinical.py` cites as "the authority", checks the synthetic
  gold codes against the index — 30/30 verified.

Expected weak point is abbreviations — "CHF" will not lexically match "Heart failure,
unspecified". Escalate only on measurement: normalise the mention first (free, already in
the prompt), then load vocabulary synonym tables, then embeddings if `recall@5` proves to be
the bottleneck.

### 5. Extraction eval — `eval/extraction_eval.py` — the decision point

Mirrors `deid_eval.py`. Consumes the `gold_entities` the generator already emits.

| Entity type | Development | Gate |
|---|---|---|
| Medications | Synthetic | **n2c2 2018** — human gold (**i2b2 2009** if 2018 needs PhysioNet) |
| Conditions | Synthetic | **i2b2 2010** — human gold spans |
| Radiology findings | Indiana University reports — their MeSH/RadLex tags as rough gold | **n2c2 2011** UPMC radiology reports — concept mentions from the coreference annotations |
| Lab findings | Synthetic | No public gold source; measure informally |

Report F1 against the ≥0.85 gate, with assertion accuracy, code validity, and retriever
`recall@5` reported separately — they are different failures.

n2c2 2018 is built from MIMIC-III notes and may require PhysioNet credentialing on top of the
n2c2 DUA; i2b2 2009 (Partners discharge summaries) needs only the n2c2 DUA. i2b2 2010's
ontology is problems/treatments/tests, not ICD-10, so it scores whether a mention was
*found*, not whether it was *coded* right. The same holds for the n2c2 2011 radiology
annotations, whose exact coverage needs checking once the data arrives.

**This step decides whether fine-tuning is needed at all.**

### 6. Readmission model — `src/sihha/ml/readmission.py`

**Built. AUROC 0.671, gate 0.66.** Histogram gradient boosting over 99,343 encounters of
UCI Diabetes 130-US Hospitals (CC BY 4.0), with SHAP attributions. Published baselines reach
0.667 (XGBoost) and 0.642 (logistic regression), so the gate is 0.66 — but see the split
note below before comparing.

Three handling decisions, each of which inflates the score when skipped:

* **Split by patient, not encounter.** 16,773 patients have repeat admissions. A random
  encounter split scores the model on people it trained on. Baselines that do not state
  how they split are not comparable, and are probably optimistic — so 0.671 here is worth
  more than 0.667 there.
* **Drop the 2,423 encounters that cannot be readmitted** (expired, hospice). Keeping them
  teaches a rule that is true and useless.
* **`<30` only is positive.** A readmission at 40 days does not count against a 30-day
  measure, so `>30` joins `NO`.

**Categories are one-hot, not passed to the learner as native categoricals.** That costs
~0.003 AUROC and buys correct explanations: with native categoricals SHAP does not
reconstruct the model's own output — measured 3.7 off in log-odds, which would have made
the dashboard confidently wrong. Contributions are summed back per source feature, so an
explanation still reads `discharge_disposition_id` rather than 25 dummy columns, and a test
asserts the additivity.

What drives the score, by mean |SHAP|: prior inpatient admissions, then discharge
disposition, then primary diagnosis group — clinically unsurprising, which is the point.

Features are defined on **condition groups** that both code sets map into — ICD-9 from UCI,
ICD-10 categories from Sihha's extraction — via the free CMS crosswalk (GEMs). That is what
lets a model trained on UCI score Sihha's output. The limits are real: diabetic patients
only, 1999–2008, structured codes rather than notes. UCI AUROC measures the model, not the
notes-to-risk path end to end; MIMIC is the only public source that links notes to
outcomes, and the reason to revisit it later.

Stays classical rather than asking the SLM for a score: SHAP needs named feature dimensions,
and a generative score is neither calibrated nor attributable.

`readmission_auc_gate` is now range-checked by the `_unit_interval` validator in `config.py`,
like the other gates.

### 7. API and dashboard

FastAPI over precomputed results, rate-limited, with auth on any endpoint serving n2c2 or
Indiana text.
React on Vercel. **Read-only — no live upload in MVP**; that needs the model reachable from
the web tier and waits for a pilot that demands it.

Dashboard shows, per document: the summary, entities with source highlighting, the risk
score with SHAP attributions, the review queue, and a "flag as incorrect" control.

## Access prerequisites

The n2c2 request takes days to weeks, so send it now. The rest are immediate downloads.

1. **Harvard DBMI** — n2c2 2014 (PHI gold), i2b2 2010 (conditions), n2c2 2011 (UPMC
   radiology reports) and n2c2 2018 (medications), with i2b2 2009 as the medication fallback.
   **Request all of them together**; same portal, same queue. The portal was reported
   unavailable with registration closed from late July 2026 — check before relying on it.
2. **Indiana University chest X-ray reports** — free from NLM Open-i, no account. Do not share
   outside the research group; credit the National Library of Medicine.
3. **UCI Diabetes 130-US Hospitals** — free download, no account. CC BY 4.0.

4. **GCP** — project for Cloud Run GPU. BAA before any client PHI.

MIMIC-IV is deferred (see Decisions).

## Standing constraints

- **No SLM de-identification pass** before measuring against n2c2 2014. Span recall is
  now 1.000 on synthetic, and it is self-graded — the generator and the recognizers share
  an author, and the corpus exercises one phrasing per identifier type.
- **No fine-tuning** before step 5 measures zero-shot F1. MedGemma's instruction tuning
  targets clinical QA, not structured extraction, so assume nothing either way until measured.
- **Public demos serve synthetic data only.** n2c2 access is per user under a signed DUA, and
  the Indiana reports may not leave the research group; views over either require
  authentication.
- **Academic until a lawyer reviews the licences.** Nothing trained on n2c2 or the Indiana
  reports ships in a commercial product.

## Decisions already made

Recorded so they are not relitigated.

| Decision | Why |
|---|---|
| MedGemma 4B, not BioMistral or John Snow Labs | BioMistral's 2,048-token context truncates most discharge summaries and it was pretrained on literature, not notes; John Snow Labs is CC-BY-NC-ND and needs a paid commercial licence |
| De-identification stays rules-based | LLM-only de-ID benchmarks at 0.86–0.91 recall against a 0.99 gate |
| Risk model stays classical | SHAP needs named feature dimensions |
| Codes kept, OMOP dropped | Summarization is commodity; coded output is the defensible layer. OMOP becomes a Phase 2 export |
| Inpatient, not dermatology | Derm is outpatient, so readmission does not exist there — it would delete the risk model and every corpus being applied for, and there is no public derm note corpus |
| Niche decision deferred | Narrowing to a condition (heart failure, COPD) is marketing, not architecture — decidable any time before partner outreach without code changes |
| Academic now, commercial after legal review | MIMIC is research-only, n2c2's company DUA allows evaluation but not products, and the Indiana reports may not be redistributed. A lawyer reviews all of it before any commercial use |
| MIMIC-IV deferred | Heavy credentialing and a research-only licence. Its unique value — notes linked to readmission outcomes — is the reason to revisit it |
| Risk model on UCI Diabetes 130 | The only free readmission dataset with real outcomes and no credentialing; CC BY 4.0. Gate reset to 0.66 to match its published baselines |
| Compute on Cloud Run, not locally | Owner's call. Local ran fine (RTX 2060 Super, ~15 s per note) but is ruled out. About $1.16/hour, ~$31 across development |
| MedGemma 1.5 4B at Q8, served by Ollama | The newer release, stronger on EHR tasks. Q8 is the tested build and cold-starts faster than bf16 |
| Radiology: Indiana for development, n2c2 2011 as the benchmark | Indiana is available today; n2c2 2011's UPMC radiology reports come under the same DUA as the other benchmarks |
