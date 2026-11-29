# Implementation plan

Where the build is and what happens next. The PRD (`sihha-prd.md`) says what Sihha is and
why; this says how it gets built and in what order.

**Closed, 2026-11-28.** Sihha is a finished personal project. The snapshot
`sihha-medgemma-py311` is deleted and billing is detached from `sihha-dev-13174`, so the
snapshot-restore steps below no longer work as written; a new run starts from a fresh VM.
The plan is kept as the record.

**Phase: academic.** Built and evaluated on research-licensed data. Commercial use waits on
a lawyer's review of those licences.

## Status

| | State |
|---|---|
| De-identification | **Gate met** — 1.000 span recall on synthetic, all 18 categories, 72 ms/doc. Category recall 0.975. Over-redactions 1.5% of predictions, down from 4.4%. Realistic surrogates with per-document date shifting (step 2 done) |
| Synthetic generator | **Working** — gold PHI and entity annotations, all 18 categories |
| Steps 1, 3, 4, 5 | **Built and scored against the real model** on all 200 synthetic notes, on an L4. Medications clear the 0.85 gate; conditions do not — see below |
| Extraction quality | On **200 synthetic notes**, with one call per list (the loop fix, 2026-10-06). Medications F1 **0.964** (P 0.999, R 0.932), assertion 0.999, code 0.965. Conditions F1 **0.770** (P 0.976, R 0.636), assertion 0.803, code 0.839, retriever recall@5 0.862. 0 of 200 extraction failures, 16 lists cut short; median 27.2 s/note, p95 51.2 s. Quotes not found in their note rose from 4 to 257. A rerun on 2026-10-12 reproduced every figure and explained it (`docs/evals/2026-10-12-extraction-synthetic-200.txt`): 226 are lab findings for tests no synthetic note mentions, since the generator writes no labs and the model, asked for lab findings alone, fills in whole panels (urinalysis, a basic metabolic panel); 28 are lab quotes listed more often than they occur; medications and conditions account for 3. None reaches the record, because an unlocated quote goes to review. The eval now fails if more than 1% of medication and condition quotes are absent from their note (1 in 2,714 here). Full report: `docs/evals/2026-10-06-extraction-synthetic-200.txt`. The single-call figures before it (medications 0.948, conditions 0.716, 5 failures, median 17.6 s) are in `docs/evals/2026-09-29-extraction-synthetic-200.txt` |
| Cloud Run deployment | **Written, not deployed** — `deploy/medgemma/`. Blocked on GPU quota; an L4 VM stands in |
| Code index | **Working** — CMS ICD-10-CM FY2026 + RxNorm prescribable; retriever recall@5 15/15 on synthetic canonical names; all 30 synthetic gold codes verified |
| Real text | **Loop fix, 2026-10-06.** On the same 103 notes, notes whose extraction failed fell from 46 to 1, and sepsis was found in 68 instead of 30. It is slow, at a mean of 171 s a note, so the 5-hour limit stopped the run at 103 of 200. **First run, 2026-10-05**, on 200 Brazilian sepsis discharge summaries (English translation, no gold). **87 of 200 (44%) produced nothing**, because the extraction JSON hit `llm_max_tokens` (8,192). The cause is the model looping (Next session, item 4). The failure rate rises with length: 19% under 3,000 characters, 87% over 6,000. Sepsis was named or coded in 68 of the 113 notes that finished. See *Real text* below |
| Readmission model | **Working, gate met** — AUROC 0.671 on held-out patients, PR-AUC 0.232 (11.4% positive rate). Split by patient, expired and hospice encounters dropped, SHAP verified additive |
| Everything else | Not started. `api/` and `audit/` are empty packages |

## Recall: three causes, two fixed

MedGemma 1.5 4B Q8, temperature 0, on an L4. The first four rows are 20 synthetic notes. The
last two are across all 200: the same pipeline, then the loop fix (Next session, item 4). Rerunning gives identical scores, so every effect
below is deterministic, not sampling noise.

| | Medications | Conditions | Notes that failed |
|---|---|---|---|
| First run | 0.830 | 0.605 | 3 of 20 |
| + 8192-token budget, sectioned prompt | 0.893 | 0.685 | 1 of 20 |
| + de-ID drug guard | 0.961 | 0.702 | 0 of 20 |
| + place rule, paragraph clamp, category fix | 0.929 | 0.699 | 1 of 20 |
| Same pipeline, all 200 notes | 0.948 | 0.716 | 5 of 200 |
| One call per list, penalty and loop guard (2026-10-06), all 200 notes | **0.964** | **0.770** | 0 of 200 |

**Read the 0.929 row as noise, not a regression.** The de-ID fixes changed the redacted
text, so the model's input changed, and one note went long again and scored zero. A note
carries about five medications — roughly five points of recall out of 106 mentions — so a
single failure moves medication F1 by about four points. Every delta in this table sits
inside that band. The direction of the first three rows is trustworthy because each had a
mechanism behind it (failures 3 → 1 → 0); no individual figure is trustworthy to three
decimals. **Twenty notes was too small; the last row is the figure to quote.** Across 200
notes a single failure moves medication F1 by well under a point. Both scores came out
slightly higher than on the 20 — the first 20 notes were a little harder than the corpus, not
evidence that anything improved.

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
   +0.08; the next lever is a second pass dedicated to conditions. The 200-note run shows the
   same shape — recall 0.563 against precision 0.985, assertion 0.776. The loop fix, which gives
   conditions their own call, raised recall to 0.636 against precision 0.976, with assertion
   0.803. The shape holds: about 8 found per note against 13 gold mentions.

The 200-note run also surfaced two small precision leaks the 20 hid: condition names listed
as medications (`chronic obstructive pulmonary disease`, medication precision 0.978), and
town names scored as conditions (`Revere`, `Somerville`). Neither is diagnosed yet.

## Real text: the Brazilian sepsis summaries

This was the first non-synthetic run, on 2026-10-05:
- **Data:** 200 anonymised discharge summaries from Hospital das Clínicas, Ribeirão Preto
  (Harvard Dataverse, CC0), in the authors' English translation.
- **Setup:** MedGemma 1.5 4B Q8 on an L4, with de-ID parity confirmed on the VM first. The
  report comes from `eval/sepsis_br_check.py` and stays in the gitignored `eval/results/`.
- **What it isn't:** there is no gold, so none of this is precision or recall. None of it
  compares with the synthetic F1 either: the text is translated, the practice is Brazilian,
  and the notes are about twice as long, at a median of 3,925 characters.

| 200 notes | |
|---|---|
| Extraction failed | **87 (44%)**, every one `output hit llm_max_tokens` at 8,192 tokens. By note length: 19% under 3,000 characters, 41% at 3,000–4,500, 44% at 4,500–6,000, 87% over 6,000. A failed note yields no entities |
| Time | Median 44 s for a note that completes, 172 s for one that fails; 6.4 h in all |
| Volume, the 113 that completed | Per note: 22.4 conditions, 8.3 medications, 11.3 lab findings. Coded: 66% of conditions and 71% of medications. Lab findings are not coded, by design |
| Sepsis found (silver) | In **68 of the 113** that completed (60%), 57 of them asserted present. Every patient was selected for suspected or confirmed sepsis |
| Quotes not found in the note | 2,010 `unlocated_span` items, in 61 notes. The worst eight carry 180–199 each: the model repeating itself (confirmed below) |
| De-ID on already-anonymised text | 3,949 detections, in 200 of 200 notes: date 1,979, vehicle_identifier 772, name 530, certificate_license_number 384, phone 187. Not yet reviewed, so residual identifiers and over-redaction are not yet told apart |

### Rerun with the loop fix, 2026-10-06

This is the same corpus and the same L4, with one call per list, `frequency_penalty` 0.3 and the runaway guard
(Next session, item 4). The VM's 5-hour limit stopped it after **103 of 200 notes**, so both columns below cover
those same 103 notes. The report is `eval/sepsis_br_check.py`, kept in the gitignored `eval/results/`.

| Same 103 notes | First run | Loop fix |
|---|---|---|
| Extraction failed | 46 (45%) | **1** (the summary hit the token limit; its lists finished) |
| Lists cut short (kept what had finished) | — | 76, in 55 notes: 60 stopped by the guard, 16 at the 8,192-token limit |
| Per note: conditions / medications / lab findings | 11.9 / 5.0 / 6.4 | 31.3 / 13.7 / 25.4 |
| Coded: conditions / medications | 69% / 70% | 57% / 55% |
| Sepsis found (silver), any assertion | 30 (29%) | **68 (66%)**, 60 of them present |
| Quotes not found in the note | 1,367, in 30 notes | 3,056, in 81 notes |
| Seconds per note | median 167, p90 173 | median 138, p90 375, max 629 |

What this shows:
- **The loop fix works on real text.** Almost every note now yields entities, and the sepsis cohort is found twice
  as often.
- **Most "quotes not found" are surplus repeats, not invented text.** 2,333 of the 3,056 occur in the note but were
  listed more times than they appear there. These are short loops under the guard's threshold. They never become
  entities, but they fill the review queue. Only 723 are absent from the note (conditions 278, lab findings 425,
  medications 20), against 498 before, while located mentions tripled. That is 7% of all quotes, down from 13%.
  Counted by case-insensitive match on the first 80 characters, so the split is approximate.
- **Coding rates fell** as the lists grew. That is consistent with the extra mentions being harder ones, but it is
  unverified without gold.
- **It is slow.** The 103 notes took 4.9 h, a mean of 171 s each:
  - The 15 notes with a list at the token limit took a median of 313 s, a third of all the time.
  - The 48 notes with no list cut short still took a median of 87 s, three times the synthetic median. Real notes are
    longer and carry about three times as many mentions, so most of the time is real output, not loops.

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
gcloud compute scp deploy/medgemma/Modelfile sihha-medgemma-vm:/tmp/Modelfile --zone us-central1-a
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a --command \
    'ollama pull medgemma1.5:4b-it-q8_0 && ollama create sihha-medgemma -f /tmp/Modelfile'
gcloud compute ssh sihha-medgemma-vm --zone us-central1-a -- -N -L 11434:localhost:11434
SIHHA_LLM_ENDPOINT=http://localhost:11434/v1 SIHHA_LLM_MODEL=sihha-medgemma \
    python eval/extraction_eval.py --limit 20               # then again with --no-deid
```

About **$0.71/hour, billed while the VM runs whether or not it is busy** — the opposite of
Cloud Run's scale to zero. Delete the VM when done; `--max-run-duration=3h` is a backstop,
not a plan. Ollama binds to loopback on the VM and the SSH tunnel keeps it there, so the
endpoint is never public and the client's endpoint gate still passes.

`deploy/medgemma/deploy.sh` stays as written, for when the Cloud Run quota lands.

### Between runs: a snapshot, not a VM

There is no VM between runs. Even stopped, its 100 GB `pd-balanced` disk bills about
**$10/month**; the snapshot `sihha-medgemma-py311` holds the same contents in 19 GB for under
$1/month. It carries the CUDA image, Ollama with `sihha-medgemma` built, and `~/sihha/.venv`
— Python 3.11 with the de-ID stack pinned to the measured versions (presidio 2.2.364,
spacy 3.7.5, en_core_web_lg 3.7.1, phonenumbers 9.0.36). Ubuntu 22.04's own Python is 3.10,
too old for this project. Restoring takes about two minutes:

```bash
gcloud compute instances create sihha-medgemma-vm --zone us-central1-b \
    --machine-type g2-standard-4 --accelerator type=nvidia-l4,count=1 \
    --create-disk=boot=yes,auto-delete=yes,name=sihha-medgemma-vm,source-snapshot=sihha-medgemma-py311,size=100GB,type=pd-balanced \
    --maintenance-policy TERMINATE --max-run-duration=3h --instance-termination-action=STOP \
    --metadata install-nvidia-driver=True
```

**L4s run out by zone.** On 2026-09-29 `us-central1-a` refused twice with `STOCKOUT` while
`us-central1-b` had capacity. The project holds one L4 of quota in each of us-central1,
us-east1, us-east4, us-west1 and us-west4, so on a stockout try the next zone. A snapshot
restores into any of them; a stopped VM can only restart where it is.

**Running an eval unattended**, as the 200-note run was: copy the code over fresh (the
snapshot's copy is from `75eea6a`), confirm `eval/deid_eval.py` on the VM reproduces 1.000
span recall and 85 over-redactions — if it does not, the environment differs and the run is
not comparable — then launch detached so it survives a closed laptop:

```bash
tar --force-local -czf run.tgz src eval data/synthetic/corpus.jsonl data/vocab/codes.sqlite
gcloud compute scp run.tgz sihha-medgemma-vm:run.tgz --zone us-central1-b  # pscp rejects ~/
# on the VM, after untarring into ~/sihha:
setsid nohup sh -c 'cd ~/sihha && SIHHA_LLM_ENDPOINT=http://localhost:11434/v1 \
    SIHHA_LLM_MODEL=sihha-medgemma .venv/bin/python eval/extraction_eval.py --limit 200 \
    > report.txt 2>&1; touch DONE; sleep 600; sudo shutdown -h now' </dev/null >/dev/null 2>&1 &
```

The ten minutes between `DONE` and `shutdown` are for copying `report.txt` off while the VM is
still up — restarting it later risks a stockout. The launching SSH call may not return on
Windows; the run is detached and survives it being killed.

What the 2026-10-05 run (`scripts/run_pipeline.py` on 200 real notes) added to this:
- **The snapshot's venv has no `pypdf`**, which `run_pipeline.py` imports through ingest. It has
  no `pip` either. Install it with `~/.local/bin/uv pip install --python .venv/bin/python
  "pypdf>=6.16.1"`. It has no dependencies, so the pinned de-ID stack is untouched.
- **Size `--max-run-duration` for the slowest case.** It can only be changed on a stopped VM, and
  restarting a stopped VM stocked out six times in a row. Real notes ran 44 s each when the
  extraction succeeded and 172 s when it truncated, so 200 notes took 6.4 h. The run used 7h.
- **`GPUS_ALL_REGIONS` is 1**, so only one L4 VM can exist at a time; a second one for a parallel
  shard is refused. Ollama serves one request at a time (`OLLAMA_NUM_PARALLEL:1`).
- **Count progress from the log, not the results file.** The results file is buffered and lags.
  `run.log` gets one line per finished note.
- **If a run may outlast the limit, interrupt it with SIGINT before the stop.** That unwinds
  Python, closes the results file and keeps every finished note. The stop's own shutdown
  loses the write buffer.

## Next session

The 200-note run, the snapshot-and-delete, and the Formspree check (a live submission
arrived on 2026-09-23) are done.

**1. Independent gold data: working towards PhysioNet, waiting on n2c2.** De-ID's 1.000 and
conditions' 0.77 are both scored against a generator written alongside the pipeline; only
human-annotated notes can check them. A request to the n2c2 portal on 2026-09-29 found it
still closed, so n2c2 and i2b2 wait for it to reopen. Meanwhile PhysioNet credentialing —
not yet started — unlocks stand-ins for the de-ID and condition benchmarks. Both routes are
under Access prerequisites.

**2. Demand check.** The post is drafted and the landing page is live at
`sihha-sooty.vercel.app`. A custom domain (~$12/yr) is worth buying before posting — a
random Vercel subdomain is noticed by exactly the audience being courted. Free-tier
Formspree caps at 50 submissions a month and fails silently past it.

**3. Condition recall**, the one gate still failing, at 0.77 against 0.85. Do not tune it
further against synthetic data; the next honest signal is i2b2 2010.

**4. The model loops on real text.** On real text, 44% of notes hit the 8,192-token output budget
and yield nothing (see *Real text*).

The diagnosis (2026-10-05) reran 9 notes with the largest budget the context allows. The script
printed numbers only. The notes were 6 that failed, 2 that flooded with unlocated quotes, and 1
clean control. **Every one looped.**
- **How the loops look:** a list fills to the schema's 200-item cap with 1–3 distinct quotes,
  either the same quote back to back (runs of 160–200) or two or three alternating. Some looped
  quotes appear nowhere in the note.
- **More budget doesn't help.** With up to 15,600 tokens, 4 of the 6 failed notes still
  truncated. The other 2 finished only because their looping lists hit the cap.
- **Note length isn't the cause.** A 949-character note looped. Long notes fail more because
  they give the model more chances to fall in, not because their output is genuinely long.
  So per-section extraction would not fix it.
- **Whether a given note loops is unstable.** The clean control looped once its surrogates
  changed with a new salt. The rate is what can be measured.
- **The 200-item cap can't simply be lowered.** Real notes legitimately need long lists:
  located condition mentions reach 111 in one note (p95 70).

The candidates, to be measured against each other on the same notes rather than chosen by guess:
- **The prompt.** "If something is mentioned twice, list it twice" invites the repetition.
  Asking for each distinct mention once would mean the extraction eval scores distinct
  concepts.
- **A decode-time penalty**, such as `frequency_penalty` or `repeat_penalty`. Quotes must still
  copy exactly.
- **A loop guard in the client.** Stream the output, stop at the first repeated run, and keep
  what parsed. This is the most code, but it salvages a note whatever the model does.

**Measured, 2026-10-05.** `eval/loop_experiment/` ran all three against baseline on identical
inputs: 9 real notes chosen for failing, so a stress test rather than a rate, plus 20 synthetic
notes. The results file is `results-2026-10-05.txt`, IDs and counts only.

| Variant | Real: failed / 9 | Located per note | Synthetic F1, med / cond | Concept recall, med / cond |
|---|---|---|---|---|
| baseline | 7 | 6.6 | 0.935 / 0.712 | 0.949 / 0.785 |
| prompt, list once | 5 | 11.0 | 0.929 / 0.702 | 0.939 / 0.757 |
| penalty, `frequency_penalty` 0.3 | 6 | 13.4 | **0.961 / 0.730** | **1.000 / 0.819** |
| guard, streaming stop | **0** | **18.6** | 0.896 / 0.680 | 0.878 / 0.723 |

On 20 synthetic notes, one document moves a score by about 0.03–0.05, so those columns are
only indicative.

None of the three is enough alone:
- **The prompt change** does little and is dropped.
- **The penalty** improves synthetic but only reshapes the loop. Lists still fill to 200, by
  cycling through several distinct quotes.
- **The guard** ends the real-text failures. But it costs synthetic recall, because a loop in one
  list discards every list after it. It also missed a 7-quote cycle, and streaming by itself
  changes Ollama's output slightly.

The candidate is **the penalty plus per-list extraction, each list with a cycle-aware guard**,
measured on the same notes before any full rerun.

**Built and measured, 2026-10-06.** The candidate is implemented on `fix/extraction-loops`. It ran against the old
code on the same 9 + 20 notes with the same salt (`eval/loop_experiment/results-2026-10-06.txt`, IDs and counts
only), and passed the scripted gate:
- **Real notes with a failed list:** 5 of 9 → **0**. Located mentions per note went from 15.7 to 66.7. 10 lists were
  cut short and kept what had finished.
- **Synthetic F1, medications / conditions:** 0.935 / 0.712 → 0.945 / 0.751. Concept recall went from 0.949 / 0.785
  to 0.969 / 0.808.

The full runs followed. On 200 synthetic notes, medications score 0.964 and conditions 0.770, with 0 failures (see
Status). On real text, 1 of 103 notes failed, against 46 (see *Real text*). The loops are fixed as a failure. What's
left is cost:
- **Speed.** Real notes average 171 s. A third of that goes to the 15 notes with a list that ran to the token limit.
  Most of the rest is genuine output.
- **Surplus repeats.** These are 2,333 review items from quotes listed more often than they occur.
- **Quotes absent from the note.** Recounted on 2026-10-12 with the eval's own check, which allows for quotes cut
  at 80 characters (counts only): 2,306 listed too often and 750 not in the note (lab findings 438, conditions 290,
  medications 22). That is 4.8% of medication and condition quotes, against 0.04% on synthetic. Why can't be seen
  without reading the notes; translation and paraphrase are as likely as invention.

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
ICD-10 categories from Sihha's extraction — via the free CMS crosswalk (GEMs). The crosswalk
is not built yet — only the ICD-9 side, `icd9_group`, exists — and it is what will let a
model trained on UCI score Sihha's output. The limits are real: diabetic patients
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

n2c2 and PhysioNet each take days to weeks once started. The rest are immediate downloads.

1. **Harvard DBMI — waiting for the portal to reopen.** n2c2 2014 (PHI gold), i2b2 2010
   (conditions), n2c2 2011 (UPMC radiology reports) and n2c2 2018 (medications), with i2b2
   2009 as the medication fallback. **Request all of them together**; same portal, same
   queue. A request on 2026-09-29 found it closed: "Temporarily Unavailable", registration
   shut since at least 28 July, no reopening date, and the legacy i2b2.org portal erroring.
   Check it periodically; n2c2 stays the benchmark reviewers will ask about.
2. **PhysioNet — working towards credentialing, not yet started.** A CITI "Data or
   Specimens Only Research" course, then an application that names a reference; approval
   takes days to weeks. One credential covers two stand-ins for the closed portal, each
   under its own DUA:
   - *Deidentified Medical Text* — 2,434 MIMIC-II nursing notes, PHI marked by three or more
     human reviewers. Stands in for n2c2 2014. Nursing notes, not discharge summaries, and
     its PHI categories do not map one-to-one onto our 18.
   - *ShARe/CLEF eHealth 2013* and *2014 Task 2* — disorder mention spans on MIMIC-II notes
     with SNOMED CT codes, plus negation, uncertainty and historical attributes. Stands in
     for i2b2 2010, and scores assertion status too.

   Nothing on PhysioNet replaces n2c2 2018's human medication gold, so medications wait for
   n2c2. The notes may not be shared or sent to a third-party model API; self-hosted
   MedGemma in our own project is the intended setup, but confirm it against PhysioNet's
   guidance on LLM use before the first run. This does not undo the MIMIC-IV deferral below
   — the credential is for these two gold corpora.
3. **Indiana University chest X-ray reports** — free from NLM Open-i, no account. Do not share
   outside the research group; credit the National Library of Medicine.
4. **UCI Diabetes 130-US Hospitals** — free download, no account. CC BY 4.0.

5. **Brazilian sepsis discharge summaries**: downloaded 2026-10-05 from Harvard Dataverse
   (doi:10.7910/DVN/GWNBQQ, CC0 1.0, `anotated_dataset_v2.xlsx`, MD5 `e6bd34e3…`). 200 notes
   from Hospital das Clínicas, Ribeirão Preto. They were anonymised by the authors with GLiNER,
   then spaCy, then a manual review, and translated into English by a method they don't state.
   - **No gold labels**, so it is a real-text check, not a benchmark. Run it with
     `scripts/convert_sepsis_br.py`, then `run_pipeline.py` with `SIHHA_DATA_SOURCE=sepsis_br`,
     then `eval/sepsis_br_check.py`.
   - Restricted by choice, because the notes are real patients' text.

   Checked on the same day and **not used**:
   - *MIMIC_III_IPI* (Zenodo 15044596) is span offsets only, for indirect identifiers, which
     is not our 18-category scheme. The text needs PhysioNet MIMIC-III access.
   - The HKU "Discharge summary workshop dataset" (figshare 30588491) holds course surveys,
     not notes.
6. **GCP** — project for Cloud Run GPU. BAA before any client PHI.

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
- **Only synthetic eval reports are committed.** A report's worked examples quote source
  text, so a report over n2c2, PhysioNet, Indiana or Brazilian sepsis notes stays in the gitignored
  `eval/results/`, never in `docs/evals/`.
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
