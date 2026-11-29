# Todo

## 2026-11-28: wind down (Musa: "I am not taking this into a startup")

Sihha stays as a project built in free time. Musa chose each item below on 2026-11-28.

- [x] **GCP:** delete the snapshot `sihha-medgemma-py311` (the only billable resource, about $1/month), then detach
  billing from `sihha-dev-13174`. Verified: no snapshots, disks, VMs, buckets, images or services left;
  `billingEnabled: false`. The project shell stays, with its GPU quota.
- [x] **Discovery tracker:** the artifact with notes on 10 contacts is deleted.
- [x] **Revert PR #31**, so `main` matches the published numbers.
- [x] **Remove sign-in:** Supabase client, login page, results bucket reader, `publish_results.py` and its tests. The
  dashboard goes back to reading the local `demo.json`, exactly as before the login PR.
- [x] **Site:** no waitlist, Log in or "Early access"; worded as a finished personal project.
- [x] **Docs:** finished status in the README, PRD and implementation plan.

**Left for Musa** (his accounts; Claude can't sign in):
- Vercel: delete the now-unused `VITE_WAITLIST_ENDPOINT` environment variable.
- Formspree: delete the form, or the account.
- The launch video and `marketing/launch-video/share-copy.txt` still say "Join the waitlist". They're kept as made.

### Review (2026-11-28)

- **Tests:** 293 pass. The 14 removed were `publish_results.py`'s own. `npm run build` passes.
- **Site, rendered headless at 1280 and 390 px:** About us, How it works and the old `#/waitlist` and `#register`
  links (now home) all render, with no console or network errors and no horizontal scroll on the public pages.
  Nothing on them mentions a waitlist, early access or Log in.
- **Not changed:** the dashboard at `#/app` scrolls sideways at phone width. It always has: it's a desktop review
  tool, unlinked, and it shows data only under `npm run dev`, since `demo.json` is never committed.
- **Historical docs left as written:** the council reviews, the PRD's business sections and the older todo
  entries below describe what was planned at the time.

## 2026-10-12: the council's code day and site wording

Musa adopted the council plan in `docs/council-review-2026-10-11.md` and is messaging people himself. These are the
items it marks for Claude. A cloud L4 rerun was approved to explain the unlocated quotes.

**PR 1, `fix/council-code-day`:**
- [x] `eval/extraction_eval.py` splits unlocated quotes into "in the note, listed more often than it occurs" and
  "not in the note", with examples. The helper parses extract.py's review detail, and a test pins that round trip.
- [x] Rerun 200 synthetic notes on an L4 (us-central1-a; us-central1-b was out of stock). De-ID parity on the VM:
  1.000 / 0.975 / 85.
- [x] Explain the jump from 4 to 257, then fix it or gate it, and record the report. It's model behaviour in the lab
  list, so it's gated in the eval (see the review). The report is `docs/evals/2026-10-12-extraction-synthetic-200.txt`.
- [x] `check_endpoint` accepts a `*.run.app` host only when it equals `SIHHA_CLOUD_RUN_HOST`, and the setting can't
  allowlist anything else.
- [x] De-ID reads a labelled value from the next line when the label line is empty: a short line, no colon, and
  never after "Patient:". The strict xfail is now a passing test. Parity is unchanged: 1.000 / 0.975 / 85.
- [x] `uv.lock` (uv 0.12.20) and `.github/workflows/tests.yml`, with SHA-pinned actions and a cached spaCy model.

**PR 2, `site/lead-with-extraction` (#30):**
- [x] The hero ends on the traceable record, the third About card becomes "Where it leads", each published number gets
  a line saying what it means, and the post copy is reworded.

### Review (2026-10-12)

**The rerun reproduced 2026-10-06 exactly.** Every score, review count and example matched; only the timing moved
(median 27.3 s). It used about 1.9 hours on the L4 (about $1.35). The VM is deleted and only the snapshot remains.

**Where the 257 came from:**

| | Lab findings | Medications | Conditions |
|---|---|---|---|
| Not in the note | 226 | 0 | 1 |
| In the note, listed too often | 28 | 2 | 0 |

The lab quotes are tests that no synthetic note mentions: Urinalysis, Sodium, Creatinine, BUN, Leukocyte Esterase. The
generator writes no labs. Asked for lab findings on their own, the model fills in whole panels. Before the loop fix all
three lists came from one call, and the total was 4.

Nothing invented reaches the record: a quote that can't be found becomes a review item, never an entity. **The claim
that every fact is linked to its words holds.** Medications and conditions had 1 absent quote in 2,714.

**Gate:** `extraction_unlocated_gate`, 1%. The eval fails when more than 1% of medication and condition quotes are
absent from their note. Lab findings are reported but not gated, because they have no gold. This runs with the eval,
not in CI, because it needs the model.

**Fixed along the way:** the review detail keeps 80 characters of a quote. My first count judged a long quote cut
mid-word as "not in the note". It now drops the split word; a test pins this, and fails without the fix.

**Real text, counts only:**
- 2,306 quotes listed too often;
- 750 not in the note: labs 438, conditions 290, medications 22;
- 4.8% of medication and condition quotes are absent.

Why can't be seen without reading the notes.

**Open, Musa decides:**

**1. The lab list invents tests on notes without labs, and nothing measures it.** Labs have no gold. Code assignment
and the risk model read only medications and conditions; lab findings are only shown, on the dashboard and the demo.
Yet the lab list costs one of the four model calls per note. Options:
- (a) Tell the lab prompt to return an empty list when the note reports no tests, and measure it at the next GPU run.
- (b) Drop the lab call until there is gold, which saves one model call per note.
- (c) Leave it as it is.

**Recommend (a) at the next GPU run.** It's one prompt line, the new split measures it, and the site keeps "lab
findings".

**Decided 2026-10-13: (a).** It was merged unmeasured as PR #31 on 2026-11-01, then **reverted on 2026-11-28** at
wind-down, because the GPU run that would measure it won't happen. The change is one prompt line in `extract.py`
(see the revert commit) if anyone picks this up.

**2. The 4.8% absent quotes on real text.** Look at it when there is gold, or when you can read examples yourself.
Claude can write a local script that prints them for you, without reading them itself.

## 2026-10-09: About us / How it works, after Tandem Health

Musa asked to compare Tandem Health with Sihha, take inspiration from its site, and restructure ours:
- the logo and name top left;
- About us (the problem and our solution) and How it works (the stages, See it run, the accuracy numbers) in the
  middle;
- a Log in that says Coming soon, and "Join the waitlist" in place of "Register interest", on the right.

Decided with him in plan mode:
- `Design.md` plus the build, in one PR;
- two pages, About us as home;
- he supplies the logo, and the wordmark stands until then;
- Log in greyed out with a Coming soon badge.

- [x] `Design.md`: the nav bar rows (public layout, brand and logo slot, coming-soon Log in, phone layout), a new
  *Public site* section (routes, page contents, rules, borrowed from Tandem vs left), the alignment exception, the
  Assumptions note and the quick reference.
- [x] `App.jsx`: `#/how-it-works` and `#/waitlist`, About as the default, old anchors redirected, scroll to the top
  on a page switch.
- [x] `Landing.jsx`: one nav and footer around three pages. Existing sections are regrouped, not rewritten. New:
  The problem, What Sihha does about it, Who it's for, and the closing call to action.
- [x] `landing.css`: a three-column nav grid with centred tabs, a two-row phone nav, the coming-soon state, and the
  CTA band.
- [x] The rename to "Join the waitlist" in `WaitlistForm.jsx`, `Login.jsx`, `.env.example` and
  `docs/architecture.md`. The Formspree email subject is kept.
- [x] `marketing/launch-video/extract.js` reads the hero from `/` and the demo, cohort and numbers from
  `#/how-it-works`. No re-render.

### Review (2026-10-09)
- **Checked headless** on the built site: About us, How it works and the waitlist at 1440, 860 and 390 px.
  - 0 contrast failures and 0 overflow everywhere.
  - Tabs are centred on the bar at desktop and tablet, and the right tab is active on each page.
  - Log in is disabled and can't be reached by keyboard.
  - How it works still renders 6 entity marks, 10 cohort rows and 4 numbers.
  - The four old anchors land on the right page, and a tab switch starts at the top.
  - The only page error was `/favicon.ico` 404, which the live site has too. The logo fixed it; see below.
- **Logo added (same PR).** Musa supplied a 1024px JPG, a gradient cross with a note on a dark ground. Headless
  Chrome's canvas resized it, so no new dependency was needed, into:
  - `logo-64.png` for the nav, shown at 28px with 6px corners;
  - `favicon-32.png`;
  - `apple-touch-icon.png`.

  `Design.md` records the brand row and the logo exception: the mark keeps its own gradient, and the interface doesn't
  borrow it. After the change, the checks show no failed requests and 0 contrast failures.
- **New palette, from the logo (same PR).** Musa picked the "Teal buttons" variant of the Navy Teal draft. The other
  drafts (Ivory, Sage) stay as artifacts.
  - **Colours:** a white ground and cool greys; navy `#0E3A6B` for action (links, focus, selected, the button label);
    teal `#22C3B4` as `--color-brand`, filling the primary button and drawing the brand marks. Teal is never text.
  - **Brand marks:** the 40px segment under the hero caption and each section heading, and the square before each
    Stage label.
  - **Unchanged:** the risk trio and entity hues.
  - **Docs:** `Design.md` updates the colour tables, the primary button spec, Do #6, the logo exception (the interface
    now takes the logo's navy and teal, flat) and the quick reference.
  - **Checks:**
    - 0 contrast failures on every page at 1440, 860 and 390 px;
    - computed colours confirmed;
    - dashboard-only pairs computed: muted on wash 4.55, amber on wash 4.59, amber on a hovered row 4.64, navy on
      teal hover 5.97.
- **The video scraper still works:** `extract.js` against the local build finds all 12 parts, with Admission 01's
  contributors open.
- **Looked at:** all three pages on desktop, plus the phone nav on both pages.
- **Open:**
  - the committed launch video still shows "Register interest" and the old one-page nav; re-rendering needs Musa's
    OK;
  - About us copy is new, and Musa should read it. It makes no numeric claims, and the HRRP reference is a public
    fact.

## 2026-10-09: make the site's muted grey readable

Musa tried two more palettes (Ivory, Sage; both kept as private artifacts) and chose to keep the original. The one
fix carried over: `--color-text-muted` `#a1a1aa` fails WCAG AA on every background it sits on, at 2.3–2.6:1. It
carries the sample-size notes under the numbers, the stage labels, the form notes and the footer provenance.

- [x] `--color-text-muted` → `#6e6e77` in `frontend/src/styles.css`. It's the lightest grey in the same zinc hue at 4.5:1 or better
  on canvas (4.83), surface (5.05), sunken (4.59) and accent wash (4.58). Zinc-500 `#71717a` fails on the last two
  (4.40).
- [x] `Design.md` token table updated to match.
- [x] Nothing else changes: `--color-entity-redacted` keeps `#a1a1aa`, because it's an underline, not text.

### Review (2026-10-09)
- **Contrast checked.** A headless sweep of every visible text node and placeholder on the built site, at 1440 and
  390 px, on the landing page and sign-in: 19 failures on `main`, 0 on the branch. No overflow and no page errors.
- **Nothing else changed.** The computed colour, background, border and decoration colour of all 342 landing
  elements were diffed against `main`. 15 changed, and every change is the old grey becoming the new one.
- **Looked at:** the stage labels and the numbers strip. They are readable and still lighter than the labels above
  them.
- **Not rendered:** the review dashboard (`#/app`) needs a Supabase sign-in, which is on hold. It uses the same token,
  and the new grey passes on the backgrounds it uses there (surface, sunken, wash), by calculation.

## 2026-10-08: explain the code (architecture doc and guide comments)

Plan approved in plan mode. Musa wants to follow his own codebase. Decided with him:
- a repo doc with Mermaid flowcharts;
- "guide" comment density;
- scope limited to `src/sihha/` and `scripts/` (eval and the frontend are explained in the doc, not commented).

- [x] `docs/architecture.md` covers:
  - the big picture, where ingestion starts, and each pipeline stage with its file and function;
  - the model client, the record written, the risk model and the path to the website;
  - how each number is measured, the safety switches, and an index of every Python file;
  - three flowcharts.
- [x] README links to it under the pipeline table
- [x] Guide comments in 20 files:
  - a "Where this fits" paragraph in each module docstring;
  - a docstring on each function and class that lacked one, unless its name already says it;
  - `# Step N` markers on the main flows.
- [x] Pydantic schemas get `#` comments, never docstrings. Pydantic copies a class docstring into the JSON schema,
  and that schema is sent to the model.

### Review (2026-10-08)
- **Behavior is unchanged, and checked.** For each of the 20 files, the AST on `main` and on the branch are
  identical once docstrings are removed. The 10 model-facing JSON schemas are byte-identical, and `pytest` and
  `ruff` pass.
- **The flowcharts and paths are checked.** All three render with Mermaid 11 and were looked at. Every file and
  function the doc names exists.
- **One visible change:** scripts print their module docstring as `--help`, so `--help` now includes the "Where
  this fits" paragraph.
- **Two stale docstrings, fixed at Musa's request:**
  - `src/sihha/__init__.py` said "OMOP-formatted" and implied the risk model runs on the pipeline's output. It now
    names RxNorm and ICD-10-CM, and says the two aren't linked yet.
  - `ClinicalEntity` now includes lab findings.

Plan approved in plan mode. Combine the two fixes that each helped one side in the three-fix experiment:
- `frequency_penalty` 0.3 on the extraction calls;
- one model call per entity list, each with a streaming guard.

A loop then costs only the tail of its own list. The summary gets its own call, given the note plus the located
mentions in the note's words with their assertion labels (FR-24).

### Code (`fix/extraction-loops`)
- [x] Tests first: per-list extraction, guard cases (run, alternation, 7-cycle, legitimate repeats, truncation),
  client streaming (stop, truncation, penalty, retry)
- [x] `extract.py`: per-list schemas and prompts, `RunawayGuard`, summary call; `client.py`: `frequency_penalty`,
  streaming with a guard
- [x] `ReviewReason.EXTRACTION_PARTIAL`; `Settings.extraction_frequency_penalty` = 0.3; `Pipeline.build` and
  `extraction_eval.py` pass it
- [x] `pytest` and `ruff` pass (272 passed, 1 xfailed)

### Measure (one unattended VM session)
- [x] `eval/loop_experiment/compare.py` (gate tested on invented summaries) and `run_all.sh`: old code against new on the same 9 real notes (fixed salt) plus 20 synthetic
- [x] Gate: at most 1 of 9 real notes with a failed list, and synthetic F1 and concept recall within 0.03 of the old code
  (passed: 5 → 0 failed; F1 0.945 / 0.751 against 0.935 / 0.712)
- [x] If it passes: 200 synthetic `extraction_eval`, 200 real `run_pipeline` + `sepsis_br_check` (real stopped at 103
  of 200 by the 5-hour limit; checked locally on 2026-10-08)
- [x] Collect the results, then delete the VM. L4s were out of stock, so the disk was read on a small e2 VM. Both VMs
  and the disk are deleted; only the snapshot remains

### Record
- [x] Synthetic report in `docs/evals/`; implementation-plan Status, *Real text*, item 4; review section here

### Review (2026-10-08)

**The fix works.** Real notes whose extraction failed went from 46 to 1 of the same 103. Synthetic F1 rose for both
lists: medications 0.948 → 0.964, conditions 0.716 → 0.770. Conditions are still below the 0.85 gate. What's left:

**1. Real notes are slow: a mean of 171 s, against a synthetic median of 27 s.** A third of the time goes to 15 notes
with a list that ran to the 8,192-token limit. Notes with no list cut short still take a median of 87 s, because real
notes are longer and carry about three times as many mentions. Options:
- (a) Run the three list calls concurrently (`OLLAMA_NUM_PARALLEL` 3). This cuts wall time per note. It needs a
  measurement of the L4's memory and throughput, and of F1, since batching can shift the model's output slightly.
- (b) Cap each list's `max_tokens`, e.g. 3,072. Truncation is now salvaged, so this bounds the tail, but it saves at
  most about a quarter, and a cap can cut a legitimately long list.
- (c) Accept it for now. 103 notes in 4.9 h is fine for evaluation runs.

**Recommend (c) now, then (a) before any client volume.** (a) is the only one that helps the 87 s majority.

**2. Surplus repeats fill the review queue.** These are 2,333 `unlocated_span` items on real text, quotes that occur
in the note but were listed more times than they appear. Synthetic `unlocated_span` also rose, from 4 to 257, but
that hasn't been split the same way. Options:
- (a) Collapse them into one review item per list, with a count.
- (b) Drop surplus repeats silently when the quote matches already-located text.
- (c) Leave them as they are.

**Recommend (a):** the signal is kept and the queue becomes readable. Quotes absent from the note (723, 7% of all
quotes, down from 13%) stay as individual items.

**3. Coding rates fell on real text** (conditions 69% → 57%, medications 70% → 55%) as the lists tripled, and the
synthetic medication code accuracy went from 0.990 to 0.965. This is unverified without gold. Watch it on the next
gold set; it isn't worth tuning on synthetic.

## 2026-10-05: first real-text run, on the Brazilian sepsis discharge summaries

Plan approved in plan mode. Of the three "open-access" sets Musa found, only the Brazilian sepsis summaries (Harvard
Dataverse, CC0, 200 notes with an English translation) carry usable text:
- MIMIC_III_IPI on Zenodo is offsets only, and the text needs PhysioNet MIMIC-III access.
- The HKU figshare set is course surveys, with no notes.

Decided: run a real-text check with no gold labels. Treat the set like restricted data: Claude reads headers,
counts and aggregates only. Land the provenance and salt fixes (review items 1 and 2 below) first.

### PR 1: `fix/provenance-and-salt`
- [x] `SIHHA_DEID_SALT`: `Settings.surrogate_salt` refuses to default for non-synthetic data; `Pipeline.build` uses it
- [x] `run_pipeline.py` stamps `data_source` on every record; the export refuses any record stamped non-synthetic
- [x] Tests fail before their fix and pass after; `.env.example` documents the salt
- [x] Verified: de-ID eval parity (1.000 / 0.975 / 85); today's demo export unchanged apart from `generated_at`;
  a no-salt n2c2 run refuses before writing. 234 passed, 1 xfailed

### PR 2: `data/sepsis-br` (stacked on PR 1)
- [x] `DataSource.SEPSIS_BR`; download checked against the Dataverse MD5
- [x] `scripts/convert_sepsis_br.py` → `data/sepsis_br/corpus.jsonl` + `selection_codes.txt` (200 notes, 0 empty,
  median 3,925 characters, about twice the synthetic notes; 30 selection codes)
- [x] `eval/sepsis_br_check.py`: run health, extraction volume, sepsis found (silver), de-ID detections; quoted
  text only to `--examples-out`
- [x] Tests on fake data; README, implementation plan and PRD updated. 247 passed, 1 xfailed
- [x] De-ID section run locally (no model needed): 3,949 detections on the already-anonymised text, in 200/200
  notes. Mostly date 1,979, vehicle_identifier 772, name 530, certificate_license_number 384, phone 187.
  Strings in `eval/results/sepsis_br_deid.tsv` for Musa

### The run (GCP VM)
- [x] 200 notes through the self-hosted model (us-east4-c, 6.4 h, 0 rejected); aggregates with n and caveats in
  `docs/implementation-plan.md` (*Real text*). VM deleted afterwards; only the snapshot remains
- [ ] Musa decides: any number on the site? Report residual PHI to the dataset's authors?

### Review (2026-10-05)

**1. 44% of real notes produce nothing.** All 87 failures are the same one: the extraction JSON hits `llm_max_tokens`
(8,192). The rate climbs with note length, from 19% under 3,000 characters to 87% over 6,000. A failed note costs
172 s and yields no entities, so it hurts both coverage and runtime. The synthetic notes, half as long, hid it (5 of
200 failed).
- (a) Raise the budget, e.g. to 12k. This is cheap, but input plus output must fit the 16,384-token context.
- (b) Extract per section and merge, so each call's output stays small whatever the note's length.
- (c) Before either, measure a few truncated outputs on the VM, as counts only: do they hold 100+ distinct mentions,
  or the same quotes repeated? The worst notes carry 180–199 unlocated quotes, which looks like looping.

**Recommend (c), then (b).** If the model is looping, (a) only buys a longer loop. If the output is genuinely long,
(b) also fixes runtime.

*(c) done the same day, and it rules out both (a) and (b): the model loops.* Nine notes were rerun at the largest
budget the context allows (6 failed, 2 floods, 1 clean control). All nine filled at least one list to its 200-item cap
with 1–3 distinct quotes. 4 of the 6 failed notes still truncated at about 14k tokens, and a 949-character note
looped too. Next is to measure three candidates on the same notes plus 20 synthetic ones (no F1 regression):
- a prompt without "list it twice";
- a decode-time penalty;
- a streaming loop guard.
Detail is in the implementation plan, Next session item 4. Musa to decide.

**Measuring the three fixes: launched 2026-10-05 23:32 CDT, left running when Musa closed his PC.**
- `eval/loop_experiment/experiment.py` is running on `sihha-medgemma-vm` in **us-east4-a**, in this order:
  baseline, prompt, penalty, guard. Each variant sees the same 9 real notes (one fixed salt) plus 20 synthetic notes.
  Expect about 2 h.
- `finish.sh` copies the numbers-only output to the serial console, then shuts the VM down. `--max-run-duration=3h`
  is the backstop.
- [x] Collect the results:
  `gcloud compute instances get-serial-port-output sihha-medgemma-vm --zone us-east4-a`, between `SIHHA-EXP-BEGIN`
  and `SIHHA-EXP-END`. If the serial log is empty after the stop, start the VM and
  `gcloud compute scp sihha-medgemma-vm:sihha/exp.txt ...`.
- [x] Then **delete the VM**. Even stopped, its disk bills, and it holds the real corpus.
- [x] Compare the variants:
  - real: failed, looped, located per note, unlocated;
  - synthetic: F1 and concept recall must not drop.
  Then recommend a fix.

**Results, collected 2026-10-06.** The experiment exited 0 with an empty stderr. The serial console was cleared by
the stop, so the VM was restarted, `exp.txt` copied off (`eval/loop_experiment/results-2026-10-05.txt`, IDs and counts
only), and the VM deleted; only the snapshot remains.

| Variant | Real 9: failed | looped | located/note | unlocated | min | Synthetic 20: med F1 | med concept-R | cond F1 | cond concept-R | failed |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 7 | 7 | 6.6 | 4 | 21 | 0.935 | 0.949 | 0.712 | 0.785 | 1 |
| prompt | 5 | 6 | 11.0 | 231 | 18 | 0.929 | 0.939 | 0.702 | 0.757 | 1 |
| penalty | 6 | 5 | 13.4 | 15 | 22 | 0.961 | 1.000 | 0.730 | 0.819 | 0 |
| guard | 0 | 1 | 18.6 | 240 | 6 | 0.896 | 0.878 | 0.680 | 0.723 | 2 |

Read with care:
- The 9 real notes were picked for failing, so they are a stress test, not a rate.
- On 20 synthetic notes, one document moves a score by about 0.03-0.05. Most of these synthetic differences are one
  or two documents.

**prompt ("list once").** It helps real text a little (5 failures, not 7) and is slightly worse on synthetic. One
note still filled a list to 200 by cycling. **Drop it.**

**penalty (frequency_penalty 0.3).** Ollama honours it: outputs differ from baseline. It is the only variant better
on all four synthetic measures, with 0 failures, at about 2.7 s more per note. On real text it barely helps (6
failures). It changes the loop's shape rather than ending it: identical runs vanish, but lists still fill to 200 by
cycling through 3-18 distinct quotes. One note ran out of tokens with only 15 mentions, so the budget went somewhere
inside a string.

**guard (streaming stop).** It is the only variant that ends the real-text failures: 0 of 9 failed, the most entities
per note, and 3.5x faster. But it is worst on synthetic (F1 -0.04 and -0.03, concept recall -0.07 and -0.06).
- When it fires it drops every later list, so a medication loop costs the conditions too.
- Its two-distinct window missed a 7-quote cycle (sepsis-br-162).
- Streaming alone changed outputs on notes where it never fired: sepsis-br-014 went from 1,466 to 1,707 tokens. So
  part of the synthetic change is streaming, not the guard.

**Recommend: penalty plus a per-list guard, measured again before any 200-note run.**
- Keep the penalty, for the synthetic gain at no failures.
- Extract each list in its own call, with a cycle-aware guard: a loop is the last 24 quotes being at most a third
  distinct. A loop then costs only that list's tail, never the other lists.
- Rerun these same 9 + 20 notes against baseline, then the full 200.

Not done yet; Musa to decide.

**2. Sepsis found in 68 of the 113 notes that completed (60%).** Without gold, I can't tell under-reporting from notes
that never name it. The synthetic condition recall of 0.56 suggests at least some is under-reporting.
- (a) Score condition recall against the spreadsheet's free-text diagnosis column, as a silver label.
- (b) Wait for i2b2 2010.

**Recommend (a)** after item 1 is fixed. It's cheap and it's real text.

**3. De-ID made 3,949 detections on text the authors had already anonymised.** The strings are in
`eval/results/sepsis_br_deid.tsv` for Musa. Claude hasn't read them.
- If they're mostly over-redaction (e.g. vehicle_identifier, 772), they're a precision target on real text.
- If they're residual identifiers (dates, CRM numbers), it may be worth telling the dataset's authors.

**Musa's call.**

## 2026-09-30: CLAUDE.md workflow + the four Schedule.md jobs

The plan was approved in plan mode. It produced six draft PRs, #9–#14.

After they were opened, `gh pr list` turned up draft **#8** (2026-09-24, from another machine). It already held an
earlier run of the same jobs. With Musa's approval I stacked on it:
- `maintenance` was brought up to date with a merge from `main`.
- #9–#12 were rebased onto it, so each keeps only what #8 lacks, and their base is now `maintenance`.
- Where both fixed the same passage, #8's wording and decisions won, including its `spacy==3.7.5` pin over my
  en_core_web_lg URL pin.
- #13 and #14 target `main` directly.

All 21 pairs among the seven branches merge cleanly. With all seven combined: 221 passed, 1 xfailed, ruff clean,
and the frontend builds. Merge order: #8 first, then any order.

### Setup
- [x] `tasks/lessons.md`, seeded with the three past corrections, plus a fourth from today (check open PRs first)
- [x] Install `gh` 2.102.0 with winget; Musa signed in

### 1. `maint/dependency-advisories` → #9, stacked on #8 (Schedule 1: dependencies)
- [x] Drop `presidio-anonymizer`. Nothing imports it, and its `cryptography<49` pin carried 3 advisories.
- [x] Raise the floor to `pypdf>=6.16.1`, which fixes 3 DoS advisories reachable from `ingest.py` (#8 had it already, so it was dropped on the rebase)
- [x] Bump launch-video `puppeteer-core` from ^24 to ^25.12, which clears 3 high `extract-zip` advisories; change the Node requirement to 22.12+
- [x] Verified: `npm audit` 3 high → 0, a rendered still matches the poster, 209 passed

### 2. `maint/config-drift` → #10, stacked on #8 (Schedule 1: config)
- [x] Set the `llm_model` default to `sihha-medgemma`. The old default got a 404 on every note.
- [x] `deid_eval --gate` now falls back to `Settings.deid_recall_gate`
- [x] Removed the other 8 unused dependencies. The `en_core_web_lg` pin was dropped for #8's `spacy==3.7.5`.
- [x] Moved the misplaced comment in `.env.example`
- [x] `.gitignore`: added `*.tgz`, dropped the duplicate and stale lines
- [x] Verified: 209 passed, ruff, the gate fallback (0.5 and 0.7 override; 1.5 rejected), pyproject parses, the wheel URL returns 200

### 3. `maint/stale-docs` → #11, stacked on #8 (Schedule 1: docs)
- [x] Fixed 12 doc and comment mismatches against the current code, with CRLF intact
- [x] TODO/FIXME older than 90 days: none, so no PR. The repo is 51 days old and has zero markers.

### 4. `cleanup/dead-code` → #12, stacked on #8 (Schedule 2)
- [x] Deleted `FEATURES`, 59 lines of dead CSS, `clinical_date`'s unused parameters, and `extract.js`'s cohort download
- [x] PR description ranks the medium and low items for Musa to decide
- [x] Verified: 209 passed; the seeded corpus is byte-identical; 14 of 14 screenshots are byte-identical to `main`

### 5. `test/high-stakes-gaps` → #13, base `main` (Schedule 3)
- [x] De-ID labelled names: failing tests, then the fix. Names are cut at the comma only before a credential or specialty.
- [x] Public export: failing test, then the fix. An empty batch is refused, and all three files are built before any is written.
- [x] Batch writer: failing test, then the fix. It writes to `.partial`, then `replace()`.
- [x] Verified: each new test was red before its fix; 221 passed, 1 xfailed. `deid_eval` on 200 notes gives the same output as `main` apart from latency (1.000 / 0.975 / 85).

### 6. `refactor/shared-frontend-helpers` → #14, base `main` (Schedule 4)
- [x] `useJson.js` replaces 3 fetches. Landing now says when a file didn't load, where it used to say "still loading" forever.
- [x] `entity.js` is shared by Entities, NoteView and Landing. The dashboard tooltip now says "ruled out", not "negated".
- [x] PR description has a checklist of the remaining duplication, side by side
- [x] Verified: 14 of 14 screenshots are byte-identical to `main`; blocked fetches show the new copy; tooltips read "ruled out"

### Finish
- [x] Every pair of branches merges cleanly; the combined tree passes
- [x] Branches pushed
- [x] Six draft PRs opened with `gh` (#9–#14); #9–#12 restacked on #8
- [x] Review below
- [x] Commit CLAUDE.md, Schedule.md and `tasks/` to `main`; push

## Review

What the session found beyond the six PRs, in priority order. Each item gives options and a recommendation.

**1. The surrogate salt is public.** *Done on `fix/provenance-and-salt` (2026-10-05), option (a).* `Deidentifier` and `Pipeline.build` default the salt to `"sihha"`, and nothing
overrides it. Date shifts are `sha256("sihha:date-shift:" + document_id)`, and `document_id` is in every output.
Anyone with the repo can un-shift every date, and can recover an MRN or DOB by brute-forcing surrogates. That's
harmless on synthetic data. On client data it's a real leak.
- (a) Add a `SIHHA_DEID_SALT` setting with no default whenever `data_source != synthetic`, and refuse to start
  without it. This is the same "no default" rule `llm_endpoint` already follows.
- (b) Use a per-client salt from a secret store, decided at the pilot.
- (c) Leave it until a pilot.

**Recommend (a).** It's about 10 lines, and it closes the leak before the first real corpus arrives.

**2. The export trusts the current shell, not the data.** *Done on `fix/provenance-and-salt` (2026-10-05), option (a).* `export_demo_data.py` refuses non-synthetic data by reading
`SIHHA_DATA_SOURCE` from its own environment. The results JSONL doesn't record its source, so an n2c2 batch exported
later from a fresh shell would pass the check.
- (a) `run_pipeline.py` stamps `data_source` into each record, and the export refuses anything not stamped
  `synthetic`.
- (b) Give each source its own results directory, and let the export read only `data/results/synthetic/`.
- (c) Leave it until restricted data exists locally.

**Recommend (a), before the first PhysioNet/n2c2 batch.**

**3. The next-line name layout still leaks** (`Patient Name:` with the name on the following line). It's pinned as a
strict xfail in PR 5.
- (a) Take the next line only when it's short and the label is a pure identifier label.
- (b) Handle it with a dedicated recogniser.
- (c) Measure how often it happens in n2c2 2014 first.

**Recommend (c), then (a).** Guessing the rule without real layouts risks swallowing narrative.

**4. The load-bearing de-ID test can't see a miss.** `test_no_original_phi_survives_redaction` only checks values
that `detect()` itself found. That's how the surname-first leak got through.
- (a) A property test over about 20 synthetic notes that checks every **gold** PHI value is absent from the output.
- (b) Hand-written gold lists per test.

**Recommend (a).** The generator already emits gold spans.

**5. No Python lock file.** The published de-ID figures depend on the presidio, spaCy and phonenumbers versions, and
only spaCy's model is pinned (PR 2).
- (a) `uv lock`, since uv already builds the VM venv.
- (b) `pip-compile` to `requirements.lock`.
- (c) Exact pins in `pyproject`.

**Recommend (a).**

**6. The local `.venv` is stale.** It has 22 undeclared packages, including nltk with 17 advisories and urllib3 with
3. Recreate it after PRs 1 and 2 merge: `python -m venv .venv --clear` then `pip install -e ".[dev]"`.

**7. `check_endpoint` accepts any `*.run.app` host**, including other people's services.
- (a) Use an exact-host allowlist setting.
- (b) Match the project-number suffix.
- (c) Leave it while inference runs over a localhost tunnel.

**Recommend (c) now, and (a) when Cloud Run returns.**

**8. The frontend has no tests.** The pre-deploy smoke test from 2026-09-29 is still open. This session's
`compare.js`/`checks.js` (headless Chrome, byte-compare against `main`, request blocking) are a ready basis.
- (a) A `frontend/smoke.js` that fails on overflow and on the error states.
- (b) Vitest plus Testing Library.

**Recommend (a).** It needs no new dependencies, and it tests what a visitor sees.

**Architecture note.** The pipeline's safety ordering (de-ID before any model call) is enforced structurally in
`Pipeline.run` and tested end to end. That's the right shape. The weak points are all at the edges: the salt,
where the export gets its data source, and the eval building its own pipeline copy (PR 6 checklist). Nothing in the
serving path is performance-sensitive. The site is static JSON, and the batch cost is the model's ~18 s per note.
