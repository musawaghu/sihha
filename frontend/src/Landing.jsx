import { useState } from "react";

import Cohort from "./Cohort.jsx";
import { codeLabel, entityName } from "./entity.js";
import NoteView from "./NoteView.jsx";
import { useJson } from "./useJson.js";
import WaitlistForm from "./WaitlistForm.jsx";

/**
 * The public site: About us (the home page), How it works and the waitlist,
 * sharing one nav and one footer. `page` is "about", "how" or "waitlist";
 * App.jsx picks it from the URL.
 *
 * About us says what problem Sihha solves and how, in plain words. How it
 * works explains the product twice over — once plainly and once in the terms
 * a technical buyer will check you on — then shows a real document going
 * through the pipeline and the measurements, including the ones that fail.
 *
 * Everything on these pages is either synthetic or a measured number. No
 * customer logos, no claims about compliance, no invented figures.
 */

// About us, part one: why the problem exists. No statistics we can't source.
const PROBLEM = [
  {
    title: "The facts are in the prose",
    text: "What a patient was taking at discharge, what was ruled out, what actually happened on the ward: it's written in the discharge summary, in sentences.",
  },
  {
    title: "The tools only read codes",
    text: "Readmission models and quality dashboards run on coded fields such as billing codes and lab values. Medicare's Hospital Readmissions Reduction Program penalises excess 30-day readmissions, yet much of what explains a readmission sits in text those tools can't read.",
  },
  {
    title: "Reading by hand doesn't scale",
    text: "Abstracting notes by hand is slow and expensive. Sending them to a general-purpose AI service isn't an option either: the agreements that govern clinical text don't permit it.",
  },
];

// About us, part two: what Sihha does about it. Each one true of the code today.
const SOLUTION = [
  {
    title: "Identifiers out first",
    text: "Every name, date, address and other identifier is replaced before any model reads the note, on hardware Sihha controls. No clinical text goes to a third-party AI service.",
  },
  {
    title: "A coded record you can check",
    text: "Medications get RxNorm codes and diagnoses get ICD-10-CM codes, and every item is underlined at the words it came from, so a reviewer can check it against the note.",
  },
  {
    title: "Where it leads",
    text: "A risk score that shows its working: a separate model estimates the chance of readmission within 30 days and lists the facts that pushed the number up or down. Today it is trained on structured hospital records, not yet on notes.",
  },
];

const STAGES = [
  {
    plain:
      "Names, dates, addresses and fifteen other kinds of identifier come out of the note before anything else reads it.",
    technical:
      "18 HIPAA Safe Harbor categories · Presidio NER plus pattern and structural recognisers · realistic surrogates, one date shift per document",
    title: "Remove the identifiers",
  },
  {
    plain:
      "A medical language model reads the note and pulls out the medications, the diagnoses and the lab findings — quoting the exact words it took each one from.",
    technical:
      "MedGemma 1.5 4B (Q8), self-hosted · JSON-schema constrained decoding · every entity carries the span it came from",
    title: "Read the note",
  },
  {
    plain:
      "Each one gets a standard code, so it can be counted, compared between patients, and joined to the rest of your data.",
    technical:
      "RxNorm ingredients and ICD-10-CM categories · candidates retrieved from a local index, then selected by the model — never generated from memory",
    title: "Assign codes",
  },
  {
    plain:
      "A separate, conventional model estimates the chance of readmission within 30 days, and shows which facts pushed the number up or down.",
    technical:
      "Gradient boosting over coded features · SHAP attributions, additive in log-odds and asserted by test · AUROC 0.671, split by patient",
    title: "Score the risk",
  },
];

// Each one true of the code today, and checkable in it.
const TRUST = [
  "De-identifies all 18 HIPAA identifiers before the model reads a note",
  "Self-hosted model · no third-party AI APIs",
  "Every extraction traced to its source text",
];

// The note under each number says what it means for a reader, then the sample.
// From docs/evals/2026-10-06-extraction-synthetic-200.txt: medication recall
// 0.932 and precision 0.999; condition recall 0.636. AUROC is the chance a
// readmitted patient is ranked above one who wasn't.
const NUMBERS = [
  [
    "De-identification recall",
    "1.000",
    "Every identifier planted in 200 synthetic notes was removed, across all 18 categories.",
  ],
  [
    "Medication extraction, F1",
    "0.96",
    "Finds about 93 in 100 medications and almost never invents one. 200 synthetic notes.",
  ],
  [
    "Condition extraction, F1",
    "0.77",
    "Finds about 64 in 100 diagnoses, below the 0.85 target. 200 synthetic notes.",
  ],
  [
    "Readmission AUROC",
    "0.671",
    "Ranks a patient who was readmitted above one who wasn't, about two times in three. 19,821 held-out admissions, from structured records rather than notes.",
  ],
];

export default function Landing({ page }) {
  const { data: preview, error: previewError } = useJson("preview.json");
  // The cohort is model output, not note output, so it travels separately
  // from the document preview.
  const { data: risk, error: riskError } = useJson("cohort.json");
  const [showPhi, setShowPhi] = useState(true);
  const [selected, setSelected] = useState(null);

  const doc = preview?.document;

  return (
    <div className="app landing">
      {/* Design.md's public nav: brand left, the two pages centred as tabs,
          account and the one call to action right. */}
      <nav className="nav">
        {/* The logo mark, then the wordmark, as one link home. alt is empty
            because the name follows it in text. */}
        <a className="wordmark" href="#/">
          <img
            className="logo"
            src={`${import.meta.env.BASE_URL}logo-64.png`}
            alt=""
            width="28"
            height="28"
          />
          Sihha
        </a>
        <div className="nav-items">
          <NavTab href="#/" active={page === "about"}>
            About us
          </NavTab>
          <NavTab href="#/how-it-works" active={page === "how"}>
            How it works
          </NavTab>
        </div>
        <div className="nav-cta">
          {/* Sign-in is on hold, so the control says so instead of leading
              to a page that can't let anyone in. */}
          <span className="nav-soon">
            <button type="button" className="nav-item" disabled>
              Log in
            </button>
            <span className="badge neutral">Coming soon</span>
          </span>
          <a className="button-primary" href="#/waitlist">
            Join the waitlist
          </a>
        </div>
      </nav>

      {page === "about" && (
        <>
          <header className="hero">
            <p className="caption">Early access · not for clinical decisions</p>
            <h1>Clinical notes, turned into data you can compute on.</h1>
            <p className="hero-lede">
              The most useful facts in a hospital — what a patient was taking,
              what was ruled out, what actually happened on the ward — are
              written in paragraphs, where no risk model or dashboard can reach
              them. Sihha reads a discharge summary and returns a coded,
              structured record, with every fact underlined at the words it
              came from.
            </p>
            <p className="hero-technical">
              De-identification → entity extraction with source spans → RxNorm
              and ICD-10 assignment → explainable risk scoring. Self-hosted
              model; no clinical text is sent to a third-party inference API.
            </p>
            <div className="hero-actions">
              <a className="button-primary" href="#/waitlist">
                Join the waitlist
              </a>
              <a className="button-secondary" href="#/how-it-works">
                See how it works
              </a>
            </div>
            {/* Facts about the design, not a compliance claim: there is no BAA
                or audit trail yet, and the caveats on How it works say so. */}
            <div className="trust" aria-label="Built for HIPAA">
              <span className="caption">Built for HIPAA</span>
              <ul>
                {TRUST.map((fact) => (
                  <li key={fact} className="badge neutral">
                    {fact}
                  </li>
                ))}
              </ul>
            </div>
          </header>

          <section id="problem" className="section">
            <div className="section-head">
              <h2>The problem</h2>
              <p>
                Hospitals are judged on who comes back within 30 days, and the
                record that explains a readmission is the one their tools can't
                read.
              </p>
            </div>
            <Points items={PROBLEM} />
          </section>

          <section id="solution" className="section">
            <div className="section-head">
              <h2>What Sihha does about it</h2>
              <p>
                It reads the discharge summary for you, and every step can be
                checked.
              </p>
            </div>
            <Points items={SOLUTION} />
          </section>

          <section id="who" className="section">
            <div className="section-head">
              <h2>Who it's for</h2>
              <p>
                Sihha is for the teams that work after the note is written:
                clinical analytics, care management and health information
                management. It doesn't listen to consultations or write notes; it
                reads the ones that already exist.
              </p>
              <p>
                It is in early access and not for clinical decisions. Every
                accuracy number, including the one that misses its target, is on{" "}
                <a href="#/how-it-works">How it works</a>.
              </p>
            </div>
          </section>

          <WaitlistBand />
        </>
      )}

      {page === "how" && (
        <>
          <section id="how" className="section">
            <div className="section-head">
              <h2>How it works</h2>
              <p>
                Four stages, in this order. The order is the point: nothing reads
                the text until the identifiers are gone.
              </p>
            </div>

            <ol className="stages">
              {STAGES.map((stage, index) => (
                <li key={stage.title} className="stage">
                  <span className="caption stage-number">Stage {index + 1}</span>
                  <h3>{stage.title}</h3>
                  <p className="plain">{stage.plain}</p>
                  <p className="technical">{stage.technical}</p>
                </li>
              ))}
            </ol>
          </section>

          <section id="demo" className="section">
            <div className="section-head">
              <h2>See it run</h2>
              <p>
                A real synthetic discharge summary, processed by the pipeline.
                Not a mock-up: the underlines sit at the character offsets the
                model quoted, which is how every extraction can be checked
                against its source.
              </p>
            </div>

            {doc ? (
              <div className="demo">
                <div className="demo-note card">
                  <div className="demo-head">
                    <div className="legend">
                      <span>
                        <i className="dot medication" />{" "}
                        <span className="caption">Medication</span>
                      </span>
                      <span>
                        <i className="dot condition" />{" "}
                        <span className="caption">Condition</span>
                      </span>
                      <span>
                        <i className="dot lab_finding" />{" "}
                        <span className="caption">Lab finding</span>
                      </span>
                      {showPhi && (
                        <span>
                          <i className="dot redacted" />{" "}
                          <span className="caption">Replaced identifier</span>
                        </span>
                      )}
                    </div>

                    <label className="toggle" htmlFor="demo-phi">
                      <input
                        type="checkbox"
                        id="demo-phi"
                        checked={showPhi}
                        onChange={(event) => setShowPhi(event.target.checked)}
                      />
                      Show what was replaced
                    </label>
                  </div>

                  <NoteView
                    doc={doc}
                    showPhi={showPhi}
                    selected={selected}
                    onSelect={setSelected}
                  />

                  <p className="demo-caption">
                    Every name, date and address in this note was replaced with
                    a plausible stand-in — the patient is 59 in both versions,
                    because age under 90 identifies nobody and predicts
                    readmission. Processed in{" "}
                    <span className="num">{doc.processing_seconds?.toFixed(1)}s</span>.
                  </p>
                </div>

                <aside className="demo-record card compact">
                  <h3>What came out</h3>
                  <ul className="demo-entities">
                    {doc.entities.map((entity, index) => (
                      <li key={index}>
                        <span className={`dot ${entity.entity_type}`} />
                        <span className="name">{entityName(entity)}</span>
                        <span className="code mono">{codeLabel(entity) ?? "—"}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="demo-caption">
                    Structured, coded, and traceable to the words it came from.
                  </p>
                </aside>
              </div>
            ) : (
              <p className="hint">
                {previewError
                  ? "The example didn't load. Refresh the page to try again."
                  : "The example is still loading."}
              </p>
            )}
          </section>

          <section id="cohort" className="section">
            <div className="section-head">
              <h2>The discharge cohort</h2>
              <p>
                Admissions ranked by the risk of coming back within 30 days, each
                score opening into the facts that produced it. Select a row.
              </p>
            </div>

            {risk ? (
              <>
                <Cohort cohort={risk.cohort} />
                <p className="demo-caption">
                  Real admissions, really scored — held out from training, from{" "}
                  {risk.source}. They read as structured records rather than
                  clinical one-liners because the risk model consumes coded
                  features, while the pipeline produces ICD-10 from notes.
                  Joining the two needs a code crosswalk that is not built yet,
                  and inventing it for a screenshot would make every other
                  number on this page worth less.
                </p>
              </>
            ) : (
              <p className="hint">
                {riskError
                  ? "The cohort didn't load. Refresh the page to try again."
                  : "The cohort is still loading."}
              </p>
            )}
          </section>

          <section id="evidence" className="section">
            <div className="section-head">
              <h2>What it can and cannot do yet</h2>
              <p>
                Healthcare AI has earned its scepticism, so here are the
                measurements including the ones that fail.
              </p>
            </div>

            <div className="numbers">
              {NUMBERS.map(([label, value, note]) => (
                <div className="number" key={label}>
                  <span className="value num">{value}</span>
                  <span className="label">{label}</span>
                  <span className="note">{note}</span>
                </div>
              ))}
            </div>

            <ul className="caveats">
              <li>
                <strong>These scores are self-graded.</strong> They are measured
                on synthetic notes written by a generator built alongside the
                pipeline. The real test is human-annotated data — n2c2 and i2b2 —
                which is pending access.
              </li>
              <li>
                <strong>Condition extraction is not good enough yet.</strong> It
                finds about eight diagnoses per note where there are thirteen. It
                is not inventing things: 98% of the diagnoses it reports are
                right. The gap is the ones it misses.
              </li>
              <li>
                <strong>No identifiable patient data has touched this.</strong>{" "}
                The only real notes it has read are 200 openly licensed,
                already-anonymised discharge summaries, processed on hardware
                under my control. Nothing here claims HIPAA compliance; that comes
                with a design partner and a signed agreement, not before.
              </li>
            </ul>
          </section>

          <WaitlistBand />
        </>
      )}

      {page === "waitlist" && (
        <section id="register" className="section register">
          <div className="section-head">
            <h2>Join the waitlist</h2>
            <p>
              If you work in clinical analytics, care management or health
              information management, I would like twenty minutes to hear how
              discharge documentation and readmission flags actually work where
              you are — and where they hurt. There is nothing to buy.
            </p>
          </div>
          <WaitlistForm />
        </section>
      )}

      <footer>
        <div className="footer-inner">
          <p>
            Sihha is in early access, built and evaluated on synthetic and openly
            licensed data. The model runs on hardware under my control, because
            the agreements governing clinical text do not permit sending it to
            someone else's API.
          </p>
          {preview?.provenance && (
            <div className="provenance-list">
              <span>
                <strong>model</strong> {preview.provenance.model}
              </span>
              <span>
                <strong>example</strong> synthetic discharge summary
              </span>
              <span>
                <strong>risk data</strong> {preview.provenance.risk_corpus}
              </span>
            </div>
          )}
        </div>
      </footer>
    </div>
  );
}

/** A nav tab: Design.md's nav item, marked as the current page when active. */
function NavTab({ href, active, children }) {
  return (
    <a
      className={`nav-item${active ? " active" : ""}`}
      href={href}
      aria-current={active ? "page" : undefined}
    >
      {children}
    </a>
  );
}

/** Three titled points in a row of cards: the problem, then the solution. */
function Points({ items }) {
  return (
    <ul className="stages">
      {items.map((item) => (
        <li key={item.title} className="stage">
          <h3>{item.title}</h3>
          <p className="plain">{item.text}</p>
        </li>
      ))}
    </ul>
  );
}

/** The closing call to action at the end of About us and How it works. */
function WaitlistBand() {
  return (
    <section className="section">
      <div className="cta-band">
        <div>
          <h2>Hear when Sihha opens</h2>
          <p>
            Sihha is looking for a few teams that work with discharge summaries
            and readmission data to try it first. There is nothing to buy.
          </p>
        </div>
        <a className="button-primary" href="#/waitlist">
          Join the waitlist
        </a>
      </div>
    </section>
  );
}
