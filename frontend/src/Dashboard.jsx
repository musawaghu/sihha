import { useState } from "react";

import Entities from "./Entities.jsx";
import NoteView from "./NoteView.jsx";
import { useResultSet, useResultSets } from "./results.js";
import Risk from "./Risk.jsx";
import { supabase } from "./supabase.js";

/**
 * Read-only review of precomputed results, behind sign-in.
 *
 * Each result set is a bundle published to the private `results` bucket by
 * scripts/publish_results.py: a synthetic run, or a real-text run such as the
 * Brazilian sepsis notes. App.jsx only shows this page with a session; the
 * bucket itself refuses anyone without one.
 */
export default function Dashboard() {
  const { sets, error: listError } = useResultSets();
  const [chosen, setChosen] = useState(null);
  const name = chosen ?? sets?.[0] ?? null;
  const { data, error: loadError } = useResultSet(name);
  const [current, setCurrent] = useState(0);
  const [selected, setSelected] = useState(null);
  const [showPhi, setShowPhi] = useState(true);
  const [tab, setTab] = useState("documents");

  const error = listError ?? loadError;
  if (error) {
    return (
      <div className="loading">
        <h1>Results didn't load</h1>
        <p>{error}. Refresh the page to try again, or sign in again if it keeps failing.</p>
      </div>
    );
  }

  if (sets && sets.length === 0) {
    return (
      <div className="loading">
        <h1>No results to show yet</h1>
        <p>
          Publish a run with <code>scripts/publish_results.py</code>, then refresh.
        </p>
      </div>
    );
  }

  if (!data) return <div className="loading">Loading results…</div>;

  const doc = data.documents[current];
  const provenance = data.provenance ?? {};

  return (
    <div className="app">
      <nav className="nav">
        <a className="wordmark" href="#/">
          Sihha
        </a>

        <div className="nav-items">
          <button
            type="button"
            className={`nav-item ${tab === "documents" ? "active" : ""}`}
            onClick={() => setTab("documents")}
          >
            Documents <span className="num">{data.documents.length}</span>
          </button>
          <button
            type="button"
            className={`nav-item ${tab === "risk" ? "active" : ""}`}
            onClick={() => setTab("risk")}
          >
            Readmission risk
          </button>
        </div>

        <p className="provenance">
          {provenance.corpus ?? "Documents"} · de-identified before extraction
        </p>

        <div className="nav-account">
          {sets.length > 1 && (
            <select
              id="result-set"
              aria-label="Result set"
              value={name}
              onChange={(event) => {
                setChosen(event.target.value);
                setCurrent(0);
                setSelected(null);
              }}
            >
              {sets.map((set) => (
                <option key={set} value={set}>
                  {set.replace(/\.json$/, "")}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            className="button-secondary"
            onClick={() => supabase.auth.signOut().then(() => (window.location.hash = "#/"))}
          >
            Sign out
          </button>
        </div>
      </nav>

      {tab === "risk" ? (
        <Risk risk={data.risk} />
      ) : (
        <main className="workspace">
          <aside className="doc-list">
            <div className="doc-list-head">
              <span className="caption">Documents</span>
            </div>
            {data.documents.map((item, index) => (
              <button
                type="button"
                key={item.document_id}
                className={`doc-item ${index === current ? "active" : ""}`}
                onClick={() => {
                  setCurrent(index);
                  setSelected(null);
                }}
              >
                <span className="doc-id">{item.document_id}</span>
                <span className="doc-meta">
                  <span className="num">{item.entities.length}</span> entities
                  {item.review_items.length > 0 && (
                    <span className="badge attention">
                      {item.review_items.length} to review
                    </span>
                  )}
                </span>
              </button>
            ))}
          </aside>

          <section className="reading">
            <div className="record-head">
              <h1>{doc.document_id}</h1>
              <div className="record-actions">
                <span className="num">
                  {doc.processing_seconds?.toFixed(1)}s end to end
                </span>
                <label className="toggle" htmlFor="show-phi">
                  <input
                    type="checkbox"
                    id="show-phi"
                    checked={showPhi}
                    onChange={(event) => setShowPhi(event.target.checked)}
                  />
                  Show replaced identifiers
                </label>
              </div>
            </div>

            {doc.summary && (
              <div className="card summary">
                <h3>Summary</h3>
                <p>{doc.summary}</p>
              </div>
            )}

            <div className="card">
              <div className="legend">
                <span>
                  <i className="dot medication" /> <span className="caption">Medication</span>
                </span>
                <span>
                  <i className="dot condition" /> <span className="caption">Condition</span>
                </span>
                <span>
                  <i className="dot lab_finding" /> <span className="caption">Lab finding</span>
                </span>
                {showPhi && (
                  <span>
                    <i className="dot redacted" />{" "}
                    <span className="caption">Replaced identifier</span>
                  </span>
                )}
              </div>

              <div style={{ marginTop: "var(--space-5)" }}>
                <NoteView
                  doc={doc}
                  showPhi={showPhi}
                  selected={selected}
                  onSelect={setSelected}
                />
              </div>
            </div>
          </section>

          <aside className="rail">
            <Entities doc={doc} selected={selected} onSelect={setSelected} />
          </aside>
        </main>
      )}

      <footer>
        <div className="footer-inner">
          <p>
            The document view and the risk model read different corpora. The model
            takes structured ICD-9 features; the pipeline emits ICD-10 from notes.
            The crosswalk between them is not built yet, so neither view feeds the
            other.
          </p>
          <div className="provenance-list">
            <span>
              <strong>model</strong> {provenance.model ?? "unknown"}
            </span>
            <span>
              <strong>documents</strong> {provenance.corpus ?? "synthetic"}
            </span>
            <span>
              <strong>risk data</strong> {provenance.risk_corpus ?? "UCI Diabetes 130"}
            </span>
            <span>
              <strong>processed</strong>{" "}
              {new Date(data.generated_at).toLocaleString()}
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
