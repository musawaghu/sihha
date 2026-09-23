import { useEffect, useState } from "react";

import Entities from "./Entities.jsx";
import NoteView from "./NoteView.jsx";
import Risk from "./Risk.jsx";

/**
 * Read-only review of precomputed results, which is what the MVP serves.
 * Nothing is computed on request: `demo.json` is written by
 * scripts/export_demo_data.py after a batch run.
 */
export default function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [current, setCurrent] = useState(0);
  const [selected, setSelected] = useState(null);
  const [showPhi, setShowPhi] = useState(true);
  const [tab, setTab] = useState("documents");

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}demo.json`)
      .then((response) => {
        if (!response.ok) throw new Error(`demo.json — ${response.status}`);
        return response.json();
      })
      .then(setData)
      .catch((cause) => setError(cause.message));
  }, []);

  if (error) {
    return (
      <div className="loading">
        <h1>No results to show</h1>
        <p>
          {error}. Run <code>scripts/run_pipeline.py</code> then{" "}
          <code>scripts/export_demo_data.py</code> to produce it.
        </p>
      </div>
    );
  }

  if (!data) return <div className="loading">Loading results…</div>;

  const doc = data.documents[current];

  return (
    <div className="app">
      <header className="masthead">
        <div className="brand">
          <h1>Sihha</h1>
          <span className="tagline">Clinical document review</span>
        </div>

        <nav className="tabs">
          <button
            type="button"
            className={tab === "documents" ? "active" : ""}
            onClick={() => setTab("documents")}
          >
            Documents <span className="count">{data.documents.length}</span>
          </button>
          <button
            type="button"
            className={tab === "risk" ? "active" : ""}
            onClick={() => setTab("risk")}
          >
            Readmission risk
          </button>
        </nav>

        <p className="provenance">
          Synthetic documents · de-identified before extraction · no real patient data
        </p>
      </header>

      {tab === "risk" ? (
        <Risk risk={data.risk} />
      ) : (
        <main className="workspace">
          <aside className="doc-list">
            {data.documents.map((doc, index) => (
              <button
                type="button"
                key={doc.document_id}
                className={`doc-item ${index === current ? "active" : ""}`}
                onClick={() => {
                  setCurrent(index);
                  setSelected(null);
                }}
              >
                <span className="doc-id">{doc.document_id}</span>
                <span className="doc-meta">
                  {doc.entities.length} entities
                  {doc.review_items.length > 0 && (
                    <em className="flag">{doc.review_items.length} to review</em>
                  )}
                </span>
              </button>
            ))}
          </aside>

          <section className="document">
            <div className="doc-head">
              <h2>{doc.document_id}</h2>
              <div className="doc-actions">
                <span className="timing">
                  {doc.processing_seconds?.toFixed(1)}s end to end
                </span>
                <label className="toggle">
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
              <div className="summary">
                <h3>Summary</h3>
                <p>{doc.summary}</p>
              </div>
            )}

            <NoteView
              doc={doc}
              showPhi={showPhi}
              selected={selected}
              onSelect={setSelected}
            />
          </section>

          <section className="record">
            <Entities
              doc={doc}
              selected={selected}
              onSelect={setSelected}
            />
          </section>
        </main>
      )}

      <footer>
        <p>
          Generated {new Date(data.generated_at).toLocaleString()} from a batch run.
          The document view and the risk model read different corpora — the model takes
          structured ICD-9 features, the pipeline emits ICD-10 from notes, and the
          crosswalk between them is not built yet.
        </p>
      </footer>
    </div>
  );
}
