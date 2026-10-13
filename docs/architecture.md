# How Sihha works

Sihha reads a clinical note (a discharge summary or a radiology report) and turns it into a structured, coded
record. Every medication, condition and lab finding is tied to the exact words it came from. Next to that sits a
30-day readmission risk model that explains each score.

This page follows the code from a file on disk to a number on the website. Each step names the file and function
that does it, so you can open the code and read along; the code itself carries "Where this fits" notes and
`# Step N` comments at the same points.

**The short version:**
1. A batch script reads notes.
2. Each note is cleaned, then has every identifier replaced with a realistic fake.
3. Then a self-hosted model (MedGemma) lists what's in it.
4. Each item gets a standard code.
5. The results go to a JSON-lines file.
6. A second script turns that file, plus the risk model's output, into the JSON the website shows.

Nothing runs as a live server yet: it's all batch scripts, and a static site.

## The big picture

```mermaid
flowchart LR
    subgraph sources["Inputs (all under data/, gitignored)"]
        synth[("data/synthetic/corpus.jsonl<br/>synthetic notes + gold labels")]
        real[("a folder of .txt / .pdf notes,<br/>or data/sepsis_br/corpus.jsonl")]
        codes[("data/vocab/codes.sqlite<br/>ICD-10-CM + RxNorm index")]
        uci[("data/diabetic_data.csv<br/>UCI Diabetes 130")]
    end

    gen["scripts/synth/<br/>generate_discharge_summaries.py"] --> synth
    conv["scripts/convert_sepsis_br.py"] --> real
    build["scripts/build_code_index.py"] --> codes

    synth --> run["scripts/run_pipeline.py<br/>(the pipeline, once per note)"]
    real --> run
    codes --> run
    run --> results[("data/results/*.jsonl<br/>one processed note per line")]

    results --> export["scripts/export_demo_data.py"]
    uci --> export
    export --> pub[("frontend/public/<br/>preview.json, cohort.json")]
    pub --> site(["Website on Vercel<br/>Landing.jsx"])

    results --> publish["scripts/publish_results.py"]
    publish --> bucket(["Supabase private bucket<br/>(on hold)"])
    bucket --> dash(["Dashboard.jsx, after sign-in<br/>(on hold)"])
```

Rectangles are scripts you run, cylinders are files, and rounded boxes are things outside this repo. The scripts
in `eval/` read the same inputs to measure every published number; see
[How the numbers are measured](#how-the-numbers-are-measured-eval).

## Where ingestion starts

Everything starts in `scripts/run_pipeline.py`:

```
python scripts/run_pipeline.py --input data/synthetic/corpus.jsonl --out data/results/demo.jsonl
```

- `main()` builds the pipeline once, with `Pipeline.build()` in `src/sihha/pipeline/run.py`. This is where the
  run stops early if anything isn't safe:
  - real data with no `SIHHA_DEID_SALT`;
  - a model endpoint that isn't localhost or Cloud Run.
- `read_documents()` walks the input. That's either a JSONL file of `{"document_id", "text"}` lines, or a folder of
  `.txt` and `.pdf` files.
- Each item goes to `src/sihha/pipeline/stages/ingest.py`:
  - **`from_text()`** decodes strict UTF-8 and rejects anything that isn't text.
  - **`from_pdf()`** reads the PDF's text layer. It rejects encrypted PDFs and scanned PDFs (no OCR yet).
  - **Both** pass through `sanitise()`. It normalises Unicode, unifies line endings, and strips invisible control
    characters, which can hide instructions from a human reviewer while the model still reads them.
  - **Size limits:** files over 20 MB or 200,000 characters are refused.
  - **A rejected file** raises `IngestError`; the batch reports it, skips it and carries on.

The cleaned text is the *canonical* text. Every character offset from here on (identifiers, entity spans,
highlights on the website) points into it.

## One note through the pipeline

```mermaid
flowchart TD
    A["scripts/run_pipeline.py<br/>read_documents()"] --> B["pipeline/stages/ingest.py<br/>from_text() / from_pdf() → sanitise()"]
    B -->|"Document"| C["pipeline/run.py<br/>Pipeline.run()"]

    C --> D["Step 1 · pipeline/stages/deid.py<br/>Deidentifier.deidentify()"]
    D -.->|"uses"| D1["recognizers.py · Presidio<br/>synth/surrogates.py"]
    D -->|"redacted Document"| E["Step 2 · pipeline/stages/extract.py<br/>Extractor.extract()"]
    D -->|"surrogate map"| X["discarded<br/>(never stored)"]

    E --> E1["3 list calls: medications,<br/>conditions, lab findings<br/>each watched by RunawayGuard"]
    E1 --> E2["_ground() / locate()<br/>find each quote in the note"]
    E2 --> E3["summary call, then<br/>ungrounded_terms() check"]
    E1 -.->|"every model call"| M["llm/client.py<br/>MedGemmaClient.complete_json()"]
    E3 -.-> M
    M -.-> L(["MedGemma on an L4 GPU<br/>(Ollama)"])

    E3 -->|"Document + entities"| F["Step 3 · coding/assign.py<br/>CodeAssigner.assign()"]
    F --> F1["coding/lookup.py<br/>CodeIndex.search(): top 5 codes"]
    F1 -.-> DB[("data/vocab/codes.sqlite")]
    F --> F2["one selection call<br/>(via llm/client.py)"]
    F2 -->|"coded Document"| G["scripts/run_pipeline.py<br/>serialise() → one JSON line"]
    G --> R[("data/results/*.jsonl")]
```

The order is the main safety rule. De-identification runs first and returns a *new* document, and only that copy
moves on. So the model never sees an original name, date or record number.

### Step 1: de-identify (`pipeline/stages/deid.py`)

`Deidentifier.deidentify()` does two things.

**Finding identifiers.** `detect()` finds all 18 HIPAA identifier types. Its sources:
- Microsoft Presidio's built-in recognizers;
- the extra patterns in `recognizers.py`: record numbers, plan IDs, device serials, vehicle IDs and more;
- rules in this file:
  - any value after a label like `MRN:`;
  - a capitalised name after a title like `Dr.` or `Mrs.`;
  - a capitalised place after phrases like "lives in" or "presented to the ED in".

It throws out hits that are really clinical text, such as doses, durations, ages under 90, and drug names that
carry a dose. Where readings overlap, the widest one wins, so no half of a name is left behind.

**Replacing them.** Each one is swapped for a realistic fake, "Omar Haddad" rather than `[NAME]`, from
`synth/surrogates.py`.
- **The same value always gets the same fake.** The fake is seeded from the salt.
- **Dates move together.** Every date in a document shifts by one per-document offset of 15 to 180 days, so
  intervals between them stay true.

**The surrogate map** (fake → original) is the only thing that can undo this. It's returned to the caller, and
`run_pipeline.py` throws it away.

### Step 2: extract (`pipeline/stages/extract.py`)

`Extractor.extract()` makes four calls to the model:

1. **Three list calls:** medications, then conditions, then lab findings. Each call:
   - is told the note is data, not instructions;
   - must return JSON that matches a fixed schema;
   - quotes each item exactly as the note writes it, gives its clinical name, and gives its *assertion*: present,
     negated, uncertain, historical, hypothetical, or a family member's.
2. **`RunawayGuard`** watches each reply as it streams in. On real notes the model can loop, repeating one quote
   until it runs out of room. When the last 8 quotes have 2 or fewer distinct values, or the last 40 have 8 or fewer,
   the guard stops the reply and keeps what came before. A `frequency_penalty` of 0.3 also discourages repetition.
3. **Grounding.** For every quote, `_ground()` and `locate()` find the exact words in the note:
   - first an exact match, then one that ignores case and spacing;
   - the entity's span is a slice of the note itself, never the model's text;
   - a quote that can't be found becomes a review item, not a guess.
4. **The summary call.** It gets the note plus the list of what was found, and writes 3–6 sentences.
   `ungrounded_terms()` then flags any drug or diagnosis the summary names that the lists don't contain.

### Step 3: assign codes (`coding/assign.py`)

`CodeAssigner.assign()` gives each medication an RxNorm code and each condition an ICD-10-CM category; lab findings
aren't coded.
- **Candidates.** `coding/lookup.py` searches the SQLite full-text index for the 5 best candidate codes per mention.
- **Selection.** One model call picks one candidate per mention, or none. A candidate whose title matches the
  mention exactly is taken without asking.
- **Validation.** The model never *writes* a code: anything it returns that wasn't offered for that mention is
  rejected, and the mention goes to review as `uncoded`.

### The model client (`llm/client.py`)

Every model call goes through `MedGemmaClient.complete_json()`:

- **Where text may go.** `check_endpoint()` refuses to send restricted text anywhere but localhost or a Cloud Run
  address over https. Today the model is Ollama on an L4 VM, reached through an SSH tunnel at localhost.
- **The request.** It uses the OpenAI chat-completions format at temperature 0, so the same note always gives the
  same answer, and asks the server to follow the JSON schema.
- **Retries.** A busy or loading server is retried after 2 s and then 4 s. A reply that doesn't fit the schema gets
  one repair attempt with a reminder, then the call fails and the item goes to review.
- **Streaming.** With a guard attached, the reply is streamed so a loop can be cut off early.

### What gets written

Each line of `data/results/*.jsonl` is one note:

| Field | What it holds |
|---|---|
| `document_id` | The note's ID |
| `data_source` | Which corpus it came from. The export and publish scripts decide what may leave the machine by this stamp. |
| `text` | The **de-identified** note |
| `phi_spans` | Where each fake was placed in `text`, and what kind of identifier it replaced |
| `entities` | Each medication, condition and lab finding: span, assertion, name, dose, value, code |
| `summary` | The model's summary, for a clinician to read; nothing else uses it |
| `review_items` | What a person should check, and why: `unlocated_span`, `uncoded`, `ungrounded_summary`, `extraction_failed` or `extraction_partial` |
| `processing_seconds` | Wall time for this note, end to end |

## The risk model (`ml/readmission.py`)

The risk model is separate from the note pipeline: nothing in `pipeline/` calls it yet. It trains on the UCI
Diabetes 130-US Hospitals dataset, which has structured codes and real readmission outcomes but no notes.

1. **`load_dataset()`** drops encounters that couldn't be readmitted (death, hospice). It collapses ICD-9
   diagnoses into nine condition groups (`icd9_group()`) and labels "readmitted within 30 days".
2. **`split()`** holds out whole patients, so the model is never tested on someone it trained on.
3. **`train()`** fits gradient-boosted trees, and **`evaluate()`** reports AUROC (0.671) and PR-AUC.
4. **`attributions()` and `explain_encounter()`** use SHAP to say which features pushed each score up or down.

The planned bridge is to map the pipeline's ICD-10 codes onto the same nine groups, so the model can score
patients from their notes. It isn't built yet, and the site says so.

## From results to the website

```mermaid
flowchart LR
    R[("data/results/demo.jsonl<br/>synthetic only")] --> X["scripts/export_demo_data.py<br/>main() → build_bundle()"]
    U[("data/diabetic_data.csv")] --> RS["risk_section()<br/>uses ml/readmission.py"]
    RS --> X
    X --> P[("frontend/public/preview.json<br/>one example note")]
    X --> C[("frontend/public/cohort.json<br/>scored admissions + reasons")]
    P --> LND["Landing.jsx<br/>NoteView.jsx · Entities.jsx"]
    C --> LND2["Landing.jsx<br/>Cohort.jsx"]

    R2[("data/results/*.jsonl<br/>synthetic or sepsis_br")] --> PB["scripts/publish_results.py<br/>build_bundle() → upload"]
    PB --> SB(["Supabase 'results' bucket"])
    SB --> RJ["results.js"] --> DB["Dashboard.jsx<br/>(after Login.jsx)"]
```

- **`export_demo_data.py`** refuses anything but synthetic data, by the shell setting and by each record's
  `data_source` stamp. It writes:
  - `preview.json`: the first note, trimmed, with its highlights;
  - `cohort.json`: ten held-out admissions spread across the risk range, each with its five biggest reasons.
- **The frontend** (`frontend/`, React built with Vite, hosted on Vercel) is a static site:
  - `App.jsx` picks the page from the URL fragment: About us (`#/`), `#/how-it-works`, `#/waitlist`, or the
    unlinked `#/login` and `#/app`;
  - `Landing.jsx` renders the three public pages around one nav and footer, and fetches the two JSON files through
    `useJson.js`;
  - `WaitlistForm.jsx` posts the "Join the waitlist" form to Formspree.
- **`publish_results.py`** with `Login.jsx`, `Dashboard.jsx` and `results.js` make up the private review dashboard.
  It's built but switched off until a Supabase project exists.

## How the numbers are measured (`eval/`)

| Script | Measures | Current figure |
|---|---|---|
| `eval/deid_eval.py` | Identifiers caught, per HIPAA category, against the synthetic gold | 1.000 span recall |
| `eval/extraction_eval.py` | Medication and condition F1, assertion and code accuracy | medications 0.964, conditions 0.770 |
| `eval/model_eval.py` | Risk model AUROC on held-out patients, with SHAP | 0.671 |
| `eval/sepsis_br_check.py` | Real-note health with no gold: failures, volume, sepsis found | 1 of 103 notes failed |
| `eval/verify_codes.py` | That every code in the synthetic generator exists in the real index | 30 of 30 |
| `eval/loop_experiment/` | The one-off experiments behind the loop fix | see `results-2026-10-0*.txt` |

The synthetic notes are written by `src/sihha/synth/generator.py`, which records the exact position of every
identifier and entity as it writes them. That's what makes it possible to score the pipeline at all. The catch is
that the generator and the pipeline share an author, so these figures are a development signal. Human-labelled
data (n2c2, i2b2) is the real test, and it's waiting on access.

## Settings and safety switches (`config.py`)

`Settings` reads every option from `SIHHA_*` environment variables or `.env`. Three of them guard real data:

- **`SIHHA_DATA_SOURCE`** says which corpus is running: `synthetic`, `sepsis_br`, `n2c2` and so on. It decides
  what may go to a model and what may leave the machine.
- **`SIHHA_DEID_SALT`** seeds the fakes. The default is public, so non-synthetic data refuses to run without one.
- **`SIHHA_LLM_ENDPOINT`** is where the model is. It has no default, and `check_endpoint()` limits it to localhost
  or the one Cloud Run host named in `SIHHA_CLOUD_RUN_HOST`.

## Every Python file

**Pipeline** (`src/sihha/`)

| File | What it does | Called by |
|---|---|---|
| `pipeline/run.py` | Chains the three stages in a fixed order; times each note | `run_pipeline.py` |
| `pipeline/stages/ingest.py` | Bytes → clean `Document`; rejects bad or oversized files | `run_pipeline.py` |
| `pipeline/stages/deid.py` | Finds the 18 identifier types and swaps in consistent fakes | `pipeline/run.py`, `eval/deid_eval.py` |
| `pipeline/stages/recognizers.py` | Extra Presidio patterns for identifiers Presidio misses | `deid.py` |
| `pipeline/stages/extract.py` | Three list calls, a summary call, the loop guard, and grounding quotes in the note | `pipeline/run.py`, `eval/extraction_eval.py` |
| `coding/assign.py` | Candidate codes, plus one model call to choose among them | `pipeline/run.py`, `eval/extraction_eval.py` |
| `coding/lookup.py` | The SQLite full-text code index: build, search, drug names, lexicon | `assign.py`, `build_code_index.py`, `pipeline/run.py` |
| `llm/client.py` | The only way text reaches the model: endpoint check, retries, schema, streaming | `extract.py`, `assign.py` |
| `ml/readmission.py` | Risk model: load, split by patient, train, score, explain | `export_demo_data.py`, `eval/model_eval.py` |
| `domain.py` | The shared data types: `Document`, `Span`, `PHISpan`, `ClinicalEntity`, `ReviewItem` | everything |
| `config.py` | `Settings`, `DataSource` and the safety switches | every script |
| `synth/generator.py` | Writes synthetic discharge summaries with exact gold labels | `generate_discharge_summaries.py` |
| `synth/surrogates.py` | Realistic fake names, dates, numbers and places | `generator.py`, `deid.py` |
| `synth/clinical.py` | The drugs, diagnoses and sentence templates the generator draws from | `generator.py` |
| `api/`, `audit/` | Empty packages: the API and audit log are not built yet | (none) |

**Scripts you run** (`scripts/`)

| File | What it does |
|---|---|
| `run_pipeline.py` | Runs the pipeline over a corpus or folder and writes `data/results/*.jsonl` |
| `export_demo_data.py` | Builds the website's `preview.json` and `cohort.json` (synthetic only) |
| `publish_results.py` | Uploads a results set to the private dashboard (on hold) |
| `build_code_index.py` | One-time: builds `codes.sqlite` from the free CMS ICD-10-CM and RxNorm files |
| `convert_sepsis_br.py` | One-time: turns the Brazilian sepsis spreadsheet into a corpus |
| `synth/generate_discharge_summaries.py` | Writes the synthetic corpus with gold labels |

**Elsewhere:**
- `tests/` holds 286 pytest tests. They swap the real model for a fake (`tests/fakes.py`), so they run without a GPU.
- `deploy/medgemma/` packages the model for Cloud Run, for when GPU quota arrives.

## Not built yet

- **A live API, a database, and an audit log.** Results are files today.
- **CCD/C-CDA XML input.** It needs a hardened XML parser first.
- **Linking notes to risk.** The pipeline's ICD-10 codes can't yet be mapped onto the risk model's condition
  groups, so the model can't score patients from their notes.
- **Cloud Run hosting for the model.** That waits on GPU quota.
