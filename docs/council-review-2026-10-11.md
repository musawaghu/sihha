# Council review and action plan, 2026-10-11

This is an overview check of Sihha, covering the product idea and the code. It was run through the LLM Council skill:
- five advisors each answered from one angle: Contrarian, First Principles, Expansionist, Outsider and Executor;
- five reviewers then critiqued their answers without knowing who wrote which;
- a chairman combined everything into the verdict below.

**Decision (Musa, 2026-10-11):** adopt the chairman's recommendation as the plan.

**Read this with three caveats:**
1. **The council worked from a brief, not from the code or the market.** The brief was written from the PRD, the
   implementation plan, `tasks/todo.md`, the code layout and the discovery tracker. Treat its claims about competitors
   and markets as leads to check. Examples are what AWS Comprehend Medical or John Snow Labs sell, and what HCC review
   or SEP-1 needs.
2. **It is not customer feedback.** It doesn't count as the outside feedback that takes the backend off hold.
3. **The PRD stays as it is for now.** Don't rewrite the product direction in `sihha-prd.md` until the calls below
   confirm it.

## In one paragraph

Code isn't the bottleneck; demand is. Nobody outside has been asked about Sihha yet: the tracker has 0 contacts logged,
and the video and post are finished but not posted. Meanwhile the product leads with its weakest part, a readmission
score trained on 1999–2008 diabetes records with no notes, which has never been tested from notes to risk. The real
asset is extraction you can trace: every fact is linked to the words it came from, and the model runs on hardware you
control. The only realistic first partner runs Sihha inside their own environment, and an academic medical centre is
the likeliest one. So talk to people first, spend one capped day on code that protects the pitch, start the slow
paperwork today, and freeze everything else.

---

## Action plan

**Who does each item:**
- **(you)**: only Musa can do it;
- **(Claude)**: I can do it once you say go;
- **(both)**: I draft it and you decide.

### 1. First: talk to people, before posting anything

- [ ] **(you)** Message 10 named people and log each one in the
      [discovery tracker](https://claude.ai/artifact/EHckyBAcoQpUL96ce5DQeU). Mix three groups:
  - care-management leads;
  - clinical analytics leads;
  - informatics researchers at academic medical centres. They're the likeliest first partner (see 3).
- [ ] **(you)** Ask each person the same question:
  > *"What do you get from discharge summaries that your coded data doesn't give you, and who pulls it out by hand
  > today?"*
- [ ] **(you)** On calls, test this sentence. It's a hypothesis to test, not something to claim on the site:
  > *"Sihha reads your discharge summaries inside your own cloud and pulls out what billing codes miss, each fact
  > linked to the sentence it came from."*
- [ ] **(you)** Look for a clinical advisor. You'll need one for labelling, for credibility, and for any research
      agreement.
- [ ] **Weekly test:** did a stranger talk to you this week? If not, the week went to the wrong place.

### 2. Start the slow clocks (today)

- [ ] **(you)** Start PhysioNet credentialing: the CITI training course, then the MIMIC-IV application. Its US
      discharge summaries come with billed codes and readmission dates, which gives three measurements at once (see 6).
- [ ] **(you)** Email a lawyer to book the licence review. Any paid deal waits on it.

### 3. Restate the 6-month goal

- [ ] **(both)** Change the goal from "one paid design partner" to **one partner running Sihha on real US notes inside
      their own environment**. Paid if possible. An academic medical centre running it under a research agreement and
      ethics approval (an IRB) is more likely. It would give you real US notes, labels you didn't make, and a
      reference, without you ever handling patient data.

### 4. Before posting (after the first calls)

- [ ] **(you)** Fix the waitlist cap. Formspree's free tier silently drops sign-ups after 50 a month, so move to a
      paid plan or another form service. Once you have the new endpoint, set `VITE_WAITLIST_ENDPOINT` in Vercel.
- [ ] **(both)** Rewrite the first line of the post (`marketing/launch-video/share-copy.txt`) so it no longer leads
      with the risk score. It also still says "register interest" where the site now says "Join the waitlist".
- [ ] **(Claude)** Rewrite the site's headline paragraph (`frontend/src/Landing.jsx`, the hero) so the readmission
      score moves from the headline to "where this leads". Keep the risk-score code and the demo as they are.
- [ ] **(Claude)** Add one line under each published number on How it works, saying what it means for a reader.
      "1.000 recall, self-graded" reads as suspicious without that line.
- [ ] **(you)** A domain is optional. `sihha-sooty.vercel.app` keeps working after you add one, so the video needs no
      re-render.
- [ ] **(you)** Then post the video and the post. Don't re-render the video, and don't touch the palette.

### 5. Code: one capped day, as one PR (Claude)

All four items protect the claim you'll pitch. Nothing here adds features.

1. [ ] **Explain why "quote not found" rose from 4 to 257** after the loop fix, then add a test that fails if it
       rises again.
   - The 257 is the `unlocated_span` count in `docs/evals/2026-10-06-extraction-synthetic-200.txt`.
   - "Every fact is linked to its words" is the pitch, so treat this as a bug until it's explained.
   - Likely suspects are the per-list prompts and the cycle guard, but that's unverified.
2. [ ] **Restrict the model endpoint check to your exact Cloud Run address.**
   - `src/sihha/llm/client.py:46` accepts any host ending in `.run.app`, so a typo could send note text to a stranger's
     service.
   - The fix is an exact-host setting, plus a test.
3. [ ] **Add GitHub Actions to run the tests on every push, plus a lock file** (`uv lock`).
   - It's about 100 commits in six weeks with no CI, which is how a jump like the 257 can slip through.
   - **Caveat:** the de-identification tests need the ~400 MB spaCy model, so CI has to download and cache it. Budget
     more than the council's two hours.
4. [ ] **Fix the known name leak:** a name on the line after "Patient Name:", pinned as an xfail at
       `tests/test_deid.py:301`.
   - **The trade-off:** the earlier plan was to measure the leak on real layouts first, because a broad rule can
     swallow narrative text.
   - **The safe version:** take the next line only when it's short and the label is a pure identifier label, with
     tests showing narrative lines are left alone.

### 6. After the calls (don't start before)

- [ ] **(you)** Pick the direction from what people said:
  - **What billing codes miss:** social and functional factors, adherence, missed follow-ups, unresolved plan items.
  - **A coding market:** HCC risk adjustment, or SEP-1 abstraction.
  - **Neither.**
- [ ] **(both)** Then update `sihha-prd.md` and the site to match.
- [ ] **(Claude)** First build after the calls: a package a partner can install in their own cloud, such as a
      container plus an install script. It replaces the VM restored from a snapshot, and the empty `api/` package
      becomes its interface. Every pilot shape needs this.
- [ ] **(you, then Claude)** Once PhysioNet approves you, take three measurements on MIMIC-IV. Treat its text like the
      Brazilian notes: Claude doesn't read it.
  - condition extraction, graded against billed codes instead of your own grader;
  - what the notes contain that the billed codes don't (a direct test of the direction above);
  - the first real test from notes to readmission risk, replacing the UCI Diabetes stand-in.
- [ ] **(Claude)** Before any demo on real text, collapse the 2,333 repeated-quote review items into one item per list,
      with a count.

### 7. Frozen until the calls say otherwise

- palette, site design, logo, video;
- speed: track cost per note instead. It's about $0.03 at 171 s a note and $0.71/h, so the 30-second target is
  dropped;
- tuning condition accuracy against the synthetic notes;
- frontend tests;
- the empty `api/` and `audit/` packages, FastAPI, Postgres;
- retraining the readmission model;
- hand-labelling the Brazilian notes, for two reasons:
  - the translated sepsis notes won't tell you how Sihha does on US notes;
  - only you or a clinician may read them.

---

## The full verdict

### Where the council agrees

- **Peer review was unanimous.** All five reviewers named the Contrarian's answer the strongest. All five named the
  Executor's plan the biggest blind spot: its steps were sound, but it treated the product as settled.
- **Demand is the bottleneck, not code.**
  - The tracker has 0 contacts against a target of 10 calls.
  - The video and post are finished but not posted.
  - Two weeks went to palettes, a logo and a re-rendered video.
  - Holding the backend "until outside feedback arrives" while asking nobody means it never comes off hold.
- **The readmission score is the weakest part, and it's the headline.**
  - AUROC is 0.671 against a 0.66 bar.
  - The model was trained on structured ICD-9 records of diabetic patients from 1999–2008, with no notes.
  - The path from notes to risk has never been tested.
  - Epic already ships a readmission model.
- **The real asset is extraction you can trace, on your own hardware.** Each coded fact is linked to its source words,
  and no third-party AI service is involved.
- **The only realistic pilot runs inside the partner's environment.** There's no BAA and no HIPAA-eligible hosting. So
  pitch "the model comes to your data" as the point, not as a workaround.
- **Speed isn't the problem.** This is batch work.
- **The 4 → 257 jump in quotes not found is a bug until explained.** It undercuts the claim you lead with.
- **Numbers you graded yourself aren't evidence yet.** Every passing figure comes from your own synthetic notes and
  grader, and the only real-text runs show results dropping.

### Where the council clashes, and the chairman's calls

- **What Sihha is for.**
  - **The Contrarian:** hospitals already have billing codes and coded medication lists, and both are more accurate
    than 0.636 condition recall. Extract what never gets coded instead: living alone, missed follow-ups, not taking
    medications, functional decline, unfinished plans.
  - **The Expansionist and First Principles:** sell evidence-backed coding where people already pay for manual
    abstraction, such as HCC risk adjustment, SEP-1 sepsis abstraction, or de-identification as its own product.
  - **Call: the Contrarian's version first.** It fits the input you have (discharge summaries) and the end user you
    named (care managers). The coding markets stay as backup hypotheses, weakened in peer review (see Blind spots).
- **No code at all, or a little?**
  - **First Principles:** every code change optimises a product with no buyer yet.
  - **Call: the Executor's capped day.** Explaining the 257 defends the pitch; it isn't polishing.
- **Post now, or fix the message first?**
  - **The Executor:** post by noon, because it's finished.
  - **The reviewers:** a post that leads with the risk score spends your first impression on the wrong message.
  - **Call: both.** Fix the waitlist and rewrite the first line and the headline, then post. No re-render.
- **Hand-label 40 of the Brazilian notes?**
  - **The Contrarian:** it's the cheap way out of self-grading.
  - **The reviewers:** translated sepsis notes don't validate US notes, and only you or a clinician may read them.
  - **Call: defer it.** MIMIC-IV is the better route.

### Blind spots the council caught (from peer review)

- **"Traceable and self-hosted" isn't unique.** AWS Comprehend Medical and John Snow Labs already sell ICD-10 and
  RxNorm extraction with character positions, and both run in or near the customer's environment. Sihha has to win on
  *what* it extracts and how well, not on its architecture.
- **The coding markets need data Sihha doesn't take in.** HCC review needs the full outpatient chart. SEP-1 needs
  lactate and antibiotic timestamps. Both have established vendors, such as Optum and Cotiviti.
- **The real-text results aren't US results.** The drop in coding rates may come from the translation.
- **A paid partner within 6 months is unlikely.** Hospital procurement and security review take longer, and no pilot
  can touch patient data today.
- **The "academic" phase is a route, not a waiting room.** Four of the five reviewers raised this independently. A
  research partner could run Sihha under an IRB and a data-use agreement.
- **There's no clinical co-founder or advisor.**
- **Company or portfolio piece?** Nobody asked, and the answer changes the plan. The academic route serves both, so you
  can act this month without deciding.

---

## Appendix: what each advisor said

**The Contrarian.**
- **The fatal flaw:** Sihha extracts what the buyer already has. Billing codes and RxNorm-coded medication lists are
  queryable today, and they're more accurate than 0.636 recall.
- **Extract the right things:** notes are worth processing for what never gets coded, the readmission signal that
  claims data misses.
- **Pilots:** there's no legal route to one except software inside the hospital's own cloud.
- **The differentiator:** the jump from 4 to 257 may mean it's broken.
- **The numbers:** "honest numbers" mostly means self-graded numbers.
- **The last two weeks:** they were displacement activity. Ask on the first calls: "What do you get from notes that
  your coded data doesn't give you?"

**The First Principles Thinker.**
- **Wrong question:** the product isn't defined yet. Each component was chosen because a dataset was available, not
  because a buyer needed it. Readmission exists because UCI Diabetes was downloadable, and the 30-second target was
  borrowed from interactive tools.
- **What holds up:** traceable coded facts, plus self-hosting.
- **Where that points:** buyers who already pay for coding from text.
- **The next two weeks:** write no code, get the 10 calls done, and let the answers choose the wedge.

**The Expansionist.**
- **What to sell:** stop selling the commodity (the risk score) and sell extraction with an evidence trail. Three
  markets pay for it:
  - HCC risk adjustment, where auditors need evidence for every code;
  - SEP-1 quality abstraction;
  - de-identification as its own product.
- **Reframe:** sell overnight batch processing priced per GPU-dollar, and make "the model comes to your data" the
  pitch to the privacy officer.

**The Outsider.**
- **What it does:** I can't tell what Sihha does for a person on a Monday morning.
- **The unanswered question:** "don't hospitals already have codes?"
- **Two products:** it reads as two products stuck together, and the weaker one is in front.
- **Early access:** there's no plain statement of what an early-access user gets.
- **The numbers:** they have no frame for a stranger.
- **Before more code or design:** write one sentence a care manager would repeat back to you.

**The Executor.**
- **Do this now:**
  - fix the waitlist, then post;
  - start PhysioNet credentialing and the lawyer's review;
  - list 30 named people and message 10 a day.
- **Code gets one capped afternoon:** CI plus a lock file, the endpoint check, and the 4 → 257 jump.
- **Freeze:** everything else.
- **Weekly test:** did a stranger talk to you?
