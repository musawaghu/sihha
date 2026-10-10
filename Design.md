# Sihha — Design System

**Vibe:** A well-lit lab bench. Instruments laid out in order, every label legible at arm's length, and nothing on the bench that isn't being used.

**Theme:** Light only.

---

## Assumptions

Two things were resolved by judgment rather than by answer. Flagging them so they can be overridden.

1. **"Elite Health" could not be identified.** Cursor and Omanta anchor the visual direction below — warm white ground, one deep accent, generous air, sharp geometry, scientific rather than decorative. If Elite Health pulls somewhere else, say so and this document changes.
2. **Density was answered twice, inconsistently.** "Clinical instrument" and 32px triage rows were chosen early; "not dense and cramped" was chosen last. The later answer wins, and the two are reconciled by separating *precision* from *compression*: this system is unornamented and exact, but it is not packed. Triage rows are 44px, not 32px. Instrument quality comes from tabular numerals, hairline rules, and the absence of decoration — never from squeezing.
3. **Tandem Health is a structural reference for the public site (2026-10), not a visual one.** Its nav layout, its split between a "why" page and a "how" page, and its closing call to action are borrowed; its look is not. *Public site* below lists what was taken and what was left.

---

## Style summary

Sihha looks like a scientific instrument that respects the person reading it. The ground is white, surfaces are flat white separated by single-pixel rules rather than shadows, and the page has real air in it — prose is capped at a comfortable reading measure and sections are separated by generous gaps. Every number in the interface is set in a monospaced face with tabular figures so that risk scores and feature weights align in a column and can be compared by eye without reading them. Saturated color is rationed to the point of severity: navy marks only things you can act on, the logo's teal fills the one call to action and draws a few small brand marks, light green marks only work that is finished, red and amber mean only risk, and nothing in the interface is colored because color would look nice there. Extracted entities are marked with a two-pixel underline in their category color rather than a highlighter fill, so a clinical note still reads as a note. There are no gradients, no shadows on anything that isn't genuinely floating, no illustration of people or mascots, and no motion — a risk score that animates upward from zero is a small lie about certainty, and this product's entire claim is that it shows its work.

---

## Tokens — Colors

Every color below has exactly one job. Colors without a job were cut.

### Neutrals — structure and text

| Name | Hex | Token | Role |
|---|---|---|---|
The palette was reset in 2026-10 to the logo's colours: a white ground, navy for action and teal for the call to action. The greys lean cool, toward the navy.

| Name | Hex | Token | Role |
|---|---|---|---|
| Canvas | `#FFFFFF` | `--color-canvas` | Page background. The only thing behind everything else. |
| Surface | `#FFFFFF` | `--color-surface` | Cards, tables, nav bar, input fields. The same white as the canvas, so a card is carried by its hairline alone. |
| Surface sunken | `#F4F6F8` | `--color-surface-sunken` | Table header rows, code blocks, disabled input fills, secondary button hover. |
| Border | `#E4E7EC` | `--color-border` | Default 1px hairline on cards, tables, inputs, dividers. Carries all elevation. |
| Border strong | `#D0D5DD` | `--color-border-strong` | Input borders at rest, secondary button borders, hover state of `--color-border`. |
| Text primary | `#101828` | `--color-text` | Body copy, headings, table values, numerals. |
| Text secondary | `#475467` | `--color-text-secondary` | Labels, table headers, metadata, supporting copy under a heading. |
| Text muted | `#667085` | `--color-text-muted` | Placeholder text, disabled text, timestamps, unit suffixes. 5.0:1 on white and 4.6:1 on sunken, the lightest that keeps AA. Before 2026-10 it was `#A1A1AA`, at 2.3–2.6:1. |
| Text inverse | `#FFFFFF` | `--color-text-inverse` | Text on a navy fill. No component uses one today; the primary button's label is navy on teal. |

### Accent — action, call to action and completion

Three accents, each with a job. Navy is what you can do; teal is the one thing we ask you to do; green is what is done.

| Name | Hex | Token | Role |
|---|---|---|---|
| Action navy | `#0E3A6B` | `--color-accent` | Links, focus rings, active nav item, selected row indicator, and the primary button's label. The logo's ground. Nothing else. |
| Action navy hover | `#0A2E57` | `--color-accent-hover` | Hover state of any `--color-accent` surface. |
| Action navy pressed | `#082545` | `--color-accent-pressed` | Pressed state of any `--color-accent` surface. |
| Action wash | `#F1F5FB` | `--color-accent-wash` | Selected table row background, active nav item background. Pale enough that an amber numeral on a selected row keeps 4.5:1. |
| Brand teal | `#22C3B4` | `--color-brand` | **Fills only, never text** (2.2:1 on white). The primary button's fill and the brand marks: the 40px segment under the hero caption and each section heading, and the square before each Stage label. The logo's cross. |
| Brand teal hover | `#45CFC2` | `--color-brand-hover` | Primary button hover. Lighter, not darker, so the navy label keeps its contrast. |
| Brand teal pressed | `#63D7CC` | `--color-brand-pressed` | Primary button pressed. |
| Fresh green | `#4ADE80` | `--color-fresh` | **Fills only, never text.** Progress bars at completion, the validated-code indicator stripe, the "reviewed" marker on a triage row, success-state borders. |
| Fresh wash | `#ECFDF5` | `--color-fresh-wash` | Background of a completed or fully-validated row or card. |

`--color-fresh` fails contrast against white and must never be used for text or for any
glyph carrying meaning on its own. Where a completed state needs a *word*, that word is set
in `--color-confirm`. The pairing is deliberate: light green fills the shape, deep green
labels it.

### Semantic — risk and state

Three colors, each covering a stated set of roles. Reused deliberately rather than duplicated.

| Name | Hex | Token | Role |
|---|---|---|---|
| Danger | `#B91C1C` | `--color-danger` | High readmission risk (≥ 0.70) numerals and glyph. Destructive action text. Validation error text and border. |
| Attention | `#B45309` | `--color-attention` | Moderate risk (0.40–0.69) numerals and glyph. Review-queue counts and flags. "Needs human review" badges. |
| Confirm | `#15803D` | `--color-confirm` | Low risk (< 0.40) numerals and glyph. Validated-code text. Save-succeeded confirmations. |

Two greens exist on purpose and are not interchangeable. `--color-confirm` is a **text**
color with the contrast to carry meaning at 12–14px; `--color-fresh` is a **fill** color
used where contrast is irrelevant. If a green is legible as a word, it is `--color-confirm`.

### Entity spans — source-text highlighting

Used **only** as 2px underline colors on extracted spans (FR-16) and as the dot glyph in the entity legend. Never as a background fill, never as text color.

| Name | Hex | Token | Role |
|---|---|---|---|
| Entity medication | `#7C3AED` | `--color-entity-medication` | Underline beneath extracted medication mentions. |
| Entity condition | `#0F766E` | `--color-entity-condition` | Underline beneath extracted condition/diagnosis mentions. A deep teal, not navy, because navy belongs to action and a condition span is not something you click. It is far darker than the brand teal and only ever an underline, so the two don't meet. |
| Entity lab | `#A16207` | `--color-entity-lab` | Underline beneath extracted lab findings. |
| Entity redacted | `#98A2B3` | `--color-entity-redacted` | Underline beneath de-identified surrogate values, so a reviewer can see what was replaced. |

Negated, historical, hypothetical and family assertions are rendered in `--color-text-muted` with `text-decoration: line-through`, **keeping their category underline**. Assertion status is never encoded in red — a negated finding is not a dangerous one.

---

## Tokens — Typography

Two faces, both SIL Open Font License, both free. They are siblings, designed together for technical and scientific contexts.

| Face | Weights used | Role | Free substitute |
|---|---|---|---|
| **IBM Plex Sans** | 400, 500, 600 | All prose, headings, labels, buttons, nav | Already free (OFL). Fallback stack: `"IBM Plex Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif` |
| **IBM Plex Mono** | 400, 500 | Every numeral, patient ID, RxNorm/ICD-10 code, SHAP weight, confidence score, timestamp | Already free (OFL). Fallback stack: `"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace` |

`font-variant-numeric: tabular-nums` is set globally on IBM Plex Mono. Non-negotiable: risk scores stacked in a column must align digit-for-digit.

### Type scale

| Role | Token | Size / line-height | Weight | Letter-spacing | Used for |
|---|---|---|---|---|---|
| Display | `--text-display` | 40px / 44px | 600 | −0.02em | Page title on a patient record. One per page, maximum. |
| Heading 1 | `--text-h1` | 30px / 36px | 600 | −0.015em | Top-level section titles. |
| Heading 2 | `--text-h2` | 22px / 28px | 600 | −0.01em | Card titles, section headers within a page. |
| Heading 3 | `--text-h3` | 17px / 24px | 600 | −0.005em | Sub-sections, table group labels. |
| Body large | `--text-body-lg` | 17px / 28px | 400 | 0 | Clinical summary prose in the patient view. |
| Body | `--text-body` | 15px / 24px | 400 | 0 | Default UI text, card content, form labels. |
| Body small | `--text-body-sm` | 13px / 20px | 400 | 0 | Table cells, dense metadata, helper text. |
| Caption | `--text-caption` | 12px / 16px | 500 | 0.02em | Table column headers (uppercase), badge text, legend labels. |
| Mono large | `--text-mono-lg` | 28px / 32px | 500 | −0.01em | The headline risk score on a patient record. |
| Mono | `--text-mono` | 14px / 20px | 400 | 0 | Numerals in tables, SHAP weights, codes. |
| Mono small | `--text-mono-sm` | 12px / 16px | 400 | 0 | Patient IDs, timestamps, inline codes. |

---

## Tokens — Spacing and Shapes

### Spacing scale

4px base. Use only these values.

| Token | Value | Typical use |
|---|---|---|
| `--space-1` | 4px | Icon-to-label gap, badge inner padding |
| `--space-2` | 8px | Tight stacks, table cell vertical padding |
| `--space-3` | 12px | Table cell horizontal padding, input inner padding |
| `--space-4` | 16px | Default gap between related elements |
| `--space-5` | 24px | Card padding (compact), gap between cards |
| `--space-6` | 32px | Card padding (reading view), gap between subsections |
| `--space-8` | 48px | Gap between major blocks within a section |
| `--space-10` | 64px | Gap between page sections |
| `--space-12` | 96px | Space above the footer |

### Border radius

| Element | Token | Value |
|---|---|---|
| Button (all variants) | `--radius-button` | 6px |
| Input, select, textarea | `--radius-input` | 6px |
| Card, panel, table container | `--radius-card` | 8px |
| Badge, tag, chip | `--radius-badge` | 4px |
| Avatar | `--radius-avatar` | 50% |
| Modal, dropdown, popover | `--radius-card` | 8px |

**8px is the ceiling.** Nothing in this system is rounder except avatars.

### Shadows

Four values. Three of them are for things that genuinely float.

```css
--shadow-none:    none;
--shadow-popover: 0 4px 12px rgba(24, 24, 27, 0.08), 0 1px 3px rgba(24, 24, 27, 0.06);
--shadow-modal:   0 16px 48px rgba(24, 24, 27, 0.16), 0 2px 8px rgba(24, 24, 27, 0.08);
--shadow-tooltip: 0 2px 8px rgba(24, 24, 27, 0.12);
```

Cards, tables, buttons, inputs, nav and footer all use `--shadow-none`. This is not a default to be overridden.

### Layout constants

| Constant | Token | Value |
|---|---|---|
| App shell max-width | `--width-app` | 1280px |
| Content max-width | `--width-content` | 1120px |
| Reading measure | `--width-prose` | 68ch |
| Page gutter (desktop) | `--gutter` | 24px |
| Page gutter (mobile) | `--gutter-sm` | 16px |
| Section gap | `--space-10` | 64px |
| Card padding, compact | `--space-5` | 24px |
| Card padding, reading | `--space-6` | 32px |
| Nav bar height | `--height-nav` | 56px |
| Table row height | `--height-row` | 44px |
| Control height | `--height-control` | 36px |
| Focus ring | `--focus-ring` | `0 0 0 2px var(--color-canvas), 0 0 0 4px var(--color-accent)` |

---

## Components

### Primary button

| Property | Value |
|---|---|
| Background | `--color-brand` (teal) |
| Text | `--color-accent` (navy), `--text-body`, weight 500. Navy on teal is 5.2:1; white on teal would be 2.2:1. |
| Border | none |
| Radius | `--radius-button` (6px) |
| Padding | `0 16px`, height `--height-control` (36px) |
| Hover | Background `--color-brand-hover`. No transform, no shadow. |
| Active | Background `--color-brand-pressed` |
| Focus | `--focus-ring` |
| Disabled | Background `--color-border`, text `--color-text-muted`, `cursor: not-allowed` |
| Transition | `background-color 100ms linear` — the only transition permitted |

### Secondary button

| Property | Value |
|---|---|
| Background | `--color-surface` |
| Text | `--color-text`, `--text-body`, weight 500 |
| Border | `1px solid --color-border-strong` |
| Radius | `--radius-button` (6px) |
| Padding | `0 16px`, height 36px |
| Hover | Background `--color-surface-sunken`. Border unchanged. |
| Focus | `--focus-ring` |
| Disabled | Text `--color-text-muted`, border `--color-border` |

Destructive actions use the secondary button with text `--color-danger` and border `--color-danger`. There is no filled red button in this system.

### Nav bar

| Property | Value |
|---|---|
| Height | 56px |
| Background | `--color-surface` |
| Border | `1px solid --color-border` on the bottom edge only |
| Shadow | none |
| Padding | `0 var(--gutter)` |
| Layout | App (dashboard): wordmark left, nav items left-adjacent, account menu right. Public site: three columns, `1fr auto 1fr` — brand left, page tabs centred on the bar, account and the call to action right. |
| Brand | Logo mark (`frontend/public/logo-64.png`) at 28px with `--radius-button` corners, `--space-2` left of the wordmark, both one link to the home page. The same mark is the favicon (`favicon-32.png`) and the Apple touch icon. |
| Logo exception | The logo is a supplied brand asset with its own dark ground, gradient and glow. The no-gradient rule governs the interface, not the mark. The interface takes two flat colours from it, navy (`--color-accent`) and teal (`--color-brand`), and never its gradient or glow. |
| Account, public | "Log in" as a nav item, then the primary button "Join the waitlist". While sign-in is not built, Log in is a `disabled` nav item in `--color-text-muted` with a neutral badge reading "Coming soon" — never a link to a page that can't sign anyone in. |
| Below 760px, public | Two rows: brand and the primary button, then the page tabs, left-aligned under the wordmark. Log in is hidden until it works. |
| Item, rest | `--text-body`, `--color-text-secondary`, padding `0 12px`, height 32px, radius 6px |
| Item, hover | Text `--color-text`, background `--color-surface-sunken` |
| Item, active | Text `--color-accent`, background `--color-accent-wash`, weight 500 |
| Position | `position: sticky; top: 0; z-index: 10` |

### Card

| Property | Value |
|---|---|
| Background | `--color-surface` |
| Border | `1px solid --color-border` |
| Radius | `--radius-card` (8px) |
| Padding | `--space-5` (24px) default, `--space-6` (32px) in the patient reading view |
| Shadow | none, in all states |
| Hover | No change unless the whole card is a link, in which case border → `--color-border-strong` |
| Title | `--text-h2`, `--color-text`, margin-bottom `--space-4` |

### Input

| Property | Value |
|---|---|
| Background | `--color-surface` |
| Text | `--color-text`, `--text-body` |
| Placeholder | `--color-text-muted` |
| Border | `1px solid --color-border-strong` |
| Radius | `--radius-input` (6px) |
| Padding | `0 12px`, height 36px |
| Hover | Border `--color-text-muted` |
| Focus | Border `--color-accent`, plus `--focus-ring`. No glow. |
| Error | Border `--color-danger`; message below in `--text-body-sm`, `--color-danger` |
| Disabled | Background `--color-surface-sunken`, text `--color-text-muted` |
| Label | `--text-body-sm`, weight 500, `--color-text-secondary`, margin-bottom `--space-2` |

### Badge

Outlined, never filled — consistent with the decision that color lives in text, not backgrounds.

| Property | Value |
|---|---|
| Background | transparent |
| Text | `--text-caption`, weight 500, color per semantic role |
| Border | `1px solid currentColor` at 40% opacity |
| Radius | `--radius-badge` (4px) |
| Padding | `2px 6px`, height 20px |
| Variants | Neutral → `--color-text-secondary`. Review needed → `--color-attention`. Validated → `--color-confirm`. Failed → `--color-danger`. |

### Section header

| Property | Value |
|---|---|
| Title | `--text-h1`, `--color-text` |
| Description | `--text-body`, `--color-text-secondary`, margin-top `--space-2`, max-width `--width-prose` |
| Rule | `1px solid --color-border` below, margin-top `--space-4` |
| Spacing | `--space-6` below the rule before content |
| Actions | Right-aligned on the title row, vertically centered |

### Footer

| Property | Value |
|---|---|
| Background | `--color-canvas` |
| Border | `1px solid --color-border` on the top edge only |
| Padding | `--space-8` `--gutter` |
| Margin-top | `--space-12` (96px) |
| Text | `--text-body-sm`, `--color-text-secondary` |
| Links | `--color-text-secondary`, underline on hover, `--color-text` on hover |
| Content | Model version, data source, build hash, last processed timestamp — all in `--text-mono-sm`. This is an auditable system; the footer states what produced the page. |

---

## Do's and Don'ts

### Do

1. **Set every numeral in IBM Plex Mono with `font-variant-numeric: tabular-nums`, right-aligned in tables.** Risk scores, SHAP weights, confidence values, ICD-10 codes, patient IDs, dates. A column of scores must align digit-for-digit.
2. **Show elevation with a 1px border plus a background step**, in that order: `--color-canvas` → `--color-surface` → `--color-surface-sunken`. Never reach for a shadow to separate two surfaces.
3. **Run two densities, chosen by task.** Tables and lists: 44px rows, 12px horizontal cell padding. Reading views: 32px card padding, `--text-body-lg` at 28px line-height, capped at 68ch.
4. **Mark every extracted entity with a 2px `text-decoration: underline` in its category color**, with `text-underline-offset: 3px`. The underline is the only marking; the text color stays `--color-text`.
5. **Render negated, historical, hypothetical and family assertions in `--color-text-muted` with `line-through`, keeping the category underline.** A negated finding is not a dangerous finding and never appears in `--color-danger`.
6. **Reserve `--color-accent` (navy) for links, focus rings, the active/selected state, and the primary button's label. Reserve `--color-brand` (teal) for the primary button's fill and the brand marks.** If either appears anywhere else, it is a bug. Teal is never text.
7. **Use `--color-fresh` as a fill and never as text.** Completion bars, validated stripes, reviewed markers, success borders. A completed state that needs a word uses `--color-confirm` instead.
8. **Cap all prose at `--width-prose` (68ch).** Clinical summaries, descriptions, help text. Full-bleed paragraphs across a 1280px shell are unreadable.
9. **Put every risk score within one glance of its attribution.** A number with no SHAP breakdown adjacent or one click away violates the product's core claim and must not ship.
10. **State provenance in the footer of every page that shows model output** — model version, data source, processing timestamp. This system is audited.

### Don't

1. **Don't use `box-shadow` on cards, tables, buttons, inputs, nav, or footer.** Shadows are permitted on exactly four things: dropdown, popover, modal, tooltip. Any other shadow is a defect.
2. **Don't use `border-radius` above 8px anywhere except avatars**, which are 50%. No pills, no `border-radius: 9999px`, no fully-rounded buttons or tags.
3. **Don't fill any background with a risk or entity color.** No red pills, no highlighter-yellow spans, no tinted rows encoding severity. `--color-accent-wash` is the single tinted background in the system and it means "selected," nothing more.
4. **Don't ship any gradient, `backdrop-filter`, `blur()`, or translucent panel.** Not in headers, not in cards, not in hero sections. They reduce contrast on the numbers people need to read exactly.
5. **Don't use AI visual clichés.** No ✨ sparkle icons, no purple-to-blue gradients, no glow effects on model output, no "magic," "powered by AI," or "intelligent" in microcopy. Sihha's credibility is that it is auditable, not that it is magical. Say what the model did.
6. **Don't add illustrations of people, mascots, cartoon characters, or cheerful empty states.** An empty triage queue says "No patients in this cohort." *Permitted exception:* technical diagrams that carry real information — a pipeline schematic, a feature-attribution chart, a molecular or anatomical figure — are content, not decoration.
7. **Don't animate anything.** No count-up numbers, no staggered reveals, no slide-ins, no parallax, no skeleton shimmer, no page transitions. The only permitted transition is `background-color 100ms linear` on hover. A risk score animating up from zero misrepresents certainty.
8. **Don't use color decoratively.** Every saturated color must encode risk tier, entity category, or interactive state. If a color is there to look good, remove it.
9. **Don't compress to fit more in.** Rows below 44px, line-height below 1.4, or padding below `--space-3` on interactive elements are out of bounds. Precision is the goal; compression is not.
10. **Don't use `--color-danger` for anything that isn't high risk, a destructive action, or a validation failure.** Not for review queues (that's `--color-attention`), not for negated findings, not for emphasis.

---

## Surfaces and Elevation

Four levels. Elevation is carried by background steps and 1px borders, not by depth.

| Level | Background | Border | Shadow | What lives here |
|---|---|---|---|---|
| 0 — Canvas | `--color-canvas` | — | none | The page itself. Nothing else. |
| 1 — Surface | `--color-surface` | `1px --color-border` | none | Cards, tables, nav bar, inputs, panels. The working plane. |
| 2 — Sunken | `--color-surface-sunken` | `1px --color-border` | none | Table headers, code blocks, disabled fields. Recessed *within* a Level 1 surface. |
| 3 — Floating | `--color-surface` | `1px --color-border` | `--shadow-popover` / `--shadow-modal` / `--shadow-tooltip` | Dropdowns, popovers, modals, tooltips. **The only elements permitted a shadow.** |

Level 2 is recessed, not raised — it sits inside Level 1, never on top of it. A card does not stack on another card; if two cards appear nested, the inner one is a Level 2 panel.

Modals additionally place a `rgba(24, 24, 27, 0.32)` scrim over the page. The scrim is a flat fill with no blur.

---

## Layout

**Shell.** App content is capped at `--width-app` (1280px), centered, with `--gutter` (24px) side padding, dropping to `--gutter-sm` (16px) below 640px. Text-led pages cap at `--width-content` (1120px).

**Vertical rhythm.** Sections are separated by `--space-10` (64px). Blocks within a section: `--space-8` (48px). Related elements: `--space-4` (16px). The footer is preceded by `--space-12` (96px).

**Column patterns.**

- *Triage list* — single full-width table inside a Level 1 card. Columns: patient ID (mono, left), summary (truncated at one line), risk score (mono, right-aligned), status badge, action. 44px rows.
- *Patient record* — two columns at ≥1024px: `1fr` reading column capped at `--width-prose` for the summary and highlighted source text, and a `360px` fixed rail for the risk score and SHAP attributions. Stacks to a single column below 1024px, rail first.
- *Review queue* — single column, 720px max. One item per card, decision actions bottom-right.
- *Settings and forms* — single column, 640px max, labels above fields.

**Alignment.** Text and labels align left. Every numeral aligns right, in every context. Section headers align to the content column, not the shell. Nothing is centered except the shell itself, empty-state text, and the public nav's page tabs.

**Breakpoints.** 640px, 1024px, 1280px. Below 1024px, multi-column layouts collapse to one column in reading order.

---

## Public site

The public site is two pages and a form, chosen by the URL fragment. The nav's two tabs switch between the pages; the active one takes the nav item's active state.

| Route | Tab | Holds |
|---|---|---|
| `#/` | About us (home) | The hero (early-access caption, headline, lede, technical line, "Join the waitlist" and "See how it works", the Built for HIPAA facts). Then *The problem*, three points; *What Sihha does about it*, three points; *Who it's for*, which names the teams it serves and says where the product is today. Then the closing call to action. |
| `#/how-it-works` | How it works | The four stages, *See it run* (the annotated synthetic note and what came out), the discharge cohort, and the accuracy measurements with their caveats. Then the closing call to action. |
| `#/waitlist` | — | The waitlist copy and form. Reached from the nav's primary button and every closing call to action. |

**Rules.**

- Problem and solution points are cards in the stage-card pattern: a title and two or three sentences, three to a row. No icons, no statistics without a source.
- The closing call to action is a Level 1 card at the end of each page: a heading and one sentence on the left, the primary button on the right. It is the only repeat of the primary button below the hero.
- A page switch starts at the top of the new page. Anchors from the old one-page site (`#how`, `#demo`, `#cohort`, `#evidence`, `#register`) redirect to the page that now holds them, so links already shared keep working.
- Everything shown is synthetic or measured, and every accuracy number sits on How it works with its sample size, including the one that misses its target.

**From Tandem Health, and not.** Tandem (tandemhealth.ai) sells an ambient scribe to clinicians at the point of care; Sihha reads documents after the fact. Its site was used for structure only.

| Borrowed | Left |
|---|---|
| Brand left, pages centred, a quiet "Log in" and one solid call to action right | The full-screen video hero (no motion) |
| Separate pages for why (About us) and how (How it works), instead of one long scroll | Pill buttons (8px is the radius ceiling) |
| A closing call to action at the end of each page | The lime accent and serif display face (one accent, one family) |
| | Customer logos, testimonials and stat counters (there are none that are real yet) |

---

## Agent Quick Reference

```
text              #101828   --color-text
text-secondary    #475467   --color-text-secondary
text-muted        #667085   --color-text-muted
background        #FFFFFF   --color-canvas
card surface      #FFFFFF   --color-surface       carried by its hairline
border            #E4E7EC   --color-border
accent            #0E3A6B   --color-accent        navy, action only
accent wash       #F1F5FB   --color-accent-wash
brand             #22C3B4   --color-brand         teal, FILLS ONLY: primary button + brand marks
fresh             #4ADE80   --color-fresh         light green, FILLS ONLY
fresh wash        #ECFDF5   --color-fresh-wash
primary action    #22C3B4   --color-brand   (navy text, 6px radius, 36px tall)

risk high         #B91C1C   --color-danger
risk moderate     #B45309   --color-attention
risk low          #15803D   --color-confirm

body font         IBM Plex Sans, 15px / 24px
numeral font      IBM Plex Mono, tabular-nums, ALWAYS
radius            button 6px · input 6px · card 8px · badge 4px · max 8px
shadows           none, except dropdown / modal / tooltip / popover
motion            none, except background-color 100ms on hover
page max-width    1280px · prose 68ch · section gap 64px · row height 44px
public nav        brand left · About us | How it works centred · Log in (Coming soon) + Join the waitlist right
public routes     #/ About us · #/how-it-works · #/waitlist
```

### Example prompts

**1 — Triage table**

> Build the patient triage table per Design.md. Level 1 card: `--color-surface`, 1px `--color-border`, 8px radius, no shadow. Header row on `--color-surface-sunken` with `--text-caption` uppercase in `--color-text-secondary`. Body rows 44px tall, 12px horizontal cell padding, 1px `--color-border` between rows. Columns: patient ID in `--text-mono-sm`; one-line summary in `--text-body-sm` truncated with ellipsis; risk score right-aligned in `--text-mono` colored `--color-danger` ≥0.70, `--color-attention` 0.40–0.69, `--color-confirm` below, with a small ▲ glyph on high only; status badge; action. Row hover: `--color-surface-sunken`. Selected row: `--color-accent-wash` with a 2px `--color-accent` left border. No shadows, no animation, no filled risk pills.

**2 — Highlighted source text**

> Build the source-text panel that renders a de-identified clinical note with extracted entity spans. Body text in `--text-body-lg` (17px/28px), `--color-text`, capped at 68ch. Each entity span gets `text-decoration: underline`, `text-decoration-thickness: 2px`, `text-underline-offset: 3px`, colored by category: medications `--color-entity-medication`, conditions `--color-entity-condition` (teal), lab findings `--color-entity-lab`, redacted surrogates `--color-entity-redacted`. Text color stays `--color-text` — never tint the background. Spans with a negated, historical, hypothetical or family assertion render in `--color-text-muted` with `line-through`, keeping their underline. Hovering a span shows a tooltip (Level 3, `--shadow-tooltip`, 8px radius) with the assigned code and confidence in `--text-mono-sm`. Legend above the panel: colored dot plus `--text-caption` label per category.

**3 — Risk score with attribution**

> Build the readmission risk panel for the patient record rail (360px fixed). Level 1 card, 24px padding, no shadow. Score in `--text-mono-lg` (28px/32px) colored by tier, with the tier word beneath in `--text-caption` uppercase `--color-text-secondary`. Below a 1px `--color-border` rule, list the top five SHAP contributors: feature name left in `--text-body-sm`, signed weight right-aligned in `--text-mono` — positive contributions `--color-danger`, negative `--color-confirm`. Each row 32px with a horizontal bar behind the label, width proportional to absolute weight, at 12% opacity of the row's weight color. No count-up animation, no gauge, no donut chart, no gradient bars. Footer line in `--text-mono-sm` `--color-text-muted`: model version and scoring timestamp.
