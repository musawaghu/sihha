# Sihha — launch video plan

Source: https://sihha-sooty.vercel.app (rendered in headless Chrome; markup, CSS and data
taken from the live page). 1920×1080, 30 fps, 23.75 s at 96 BPM — every cut lands on a beat.
A 1080×1920 vertical cut uses the same timeline and soundtrack, re-laid out the way the
site itself stacks below 1024 px.

## The brief, answered

- **What it is:** Sihha reads a hospital discharge summary and returns a coded, structured
  record, plus a readmission risk score that shows its working.
- **For whom:** clinical analytics, care management and health information management
  teams — people whose data stops where the paragraphs start.
- **What sets it apart:** identifiers come out before anything reads the note; every
  extracted fact is underlined at the characters it came from; the model is self-hosted;
  and it publishes its failing number.
- **Most impressive / funniest claim:** "here are the measurements, including the ones that
  fail." A launch video that points at its own below-target score, played straight.
- **Visual hook:** a wall of clinical prose, then the line that says the useful facts are
  trapped in it.
- **Real UI shown:** the demo note (replaced identifiers, then condition underlines and
  ICD-10 codes), the discharge cohort (select a row, see its contributors), the evidence
  tiles, the Join the waitlist button. The site's nav (logo, About us / How it works,
  Log in · Coming soon) frames scenes 2–5, its active tab following the scene.
- **Tone:** `polished`, with one deadpan beat. Long holds, soft fades, nothing bouncy. No
  number ever counts up — Design.md calls that a small lie about certainty.
- **Share caption:** see `share-copy.txt`.

## Angle

Show the working. Every scene is the real page doing its job, and the one joke is that it
refuses to hide the score that fails.

## Visual identity (from the live CSS)

Canvas and surface `#FFFFFF`, hairline `#E4E7EC`, text `#101828` / `#475467` (the logo's
palette since 2026-10). Navy `#0E3A6B` on the active tab, the selected row and the button's
label; the logo's teal `#22C3B4` fills the button. Condition teal `#0F766E`,
replaced-identifier grey `#98A2B3` (dashed). Risk: `#B45309` moderate, `#15803D` low,
`#B91C1C` danger. IBM Plex Sans 400/500/600; IBM Plex Mono for every numeral. No gradients
outside the logo, no shadows except the cursor, radius ≤ 8 px.

## Storyboard

| # | Beats | Time | Scene | On screen to read |
|---|---|---|---|---|
| 1 | 0–6 | 0.00–3.75 | **Hook.** The demo note fills the frame as muted texture, drifting up. Over it, in large type: | "The most useful facts in a hospital are written in paragraphs." (11 words, settled by 0.5 s → 3.25 s held) |
| 2 | 6–11 | 3.75–6.88 | **Reveal.** Sihha wordmark, the site's headline, the pipeline line in mono as texture. | "Clinical notes, turned into data you can compute on." (9 words, 2.8 s held) |
| 3 | 11–19 | 6.88–11.88 | **See it run.** Note card + "What came out". Identifier underlines run down the header (a pentatonic run), the card pans to the history, six condition underlines land one per eighth note and each ICD-10 row appears with it. | "Structured, coded, and traceable to the words it came from." (9 words, 4.4 s held) |
| 4 | 19–26 | 11.88–16.25 | **The cohort.** Rows arrive; a cursor selects Admission 01; the detail opens at 64.1 % with five contributors. | "A readmission risk score that shows its working." (8 words, 3.9 s held) |
| 5 | 26–33 | 16.25–20.63 | **The honest beat.** The four evidence tiles arrive; then the music thins and every tile but 0.77 dims. | "The measurements — including the ones that fail." + the 0.77 tile, "below target" (3.8 s held) |
| 6 | 33–38 | 20.63–23.75 | **Outro.** Logo and wordmark, Join the waitlist (cursor presses it), the URL, and the disclaimer. | "Join the waitlist · sihha-sooty.vercel.app · Early access · not for clinical decisions" (3.1 s held) |

Transitions: old content out over 0.25 s, then new content in over 0.35 s — a dip through
the canvas, never a crossfade between two busy layouts.

## Sound

D major, 96 BPM, soft and warm. Pad on Dmaj9 through the hook; piano eighth-note arpeggio
from the reveal (Bm7 → Gmaj7 → D/F# → A7sus4 → Bm7 → Gmaj7); a low, soft pulse under the
two product scenes. Effects are notes in the same key: the identifier run is a quiet
ascending pentatonic run, each condition underline a pluck on the chord, the cursor clicks
are muted wood. At the honest beat the arpeggio stops on Em7 and one low note sits under the
0.77 tile; the outro resolves to Dmaj9 and rings out.

## Honesty constraints

Only public data (the demo note and cohort the site already serves). Figures exactly as
published, with their sample size. No assertion labels on the note — the demo's assertions
include errors, and showing them as right would be a claim the product doesn't earn. The
disclaimer is on screen at the end.
