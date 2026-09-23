/**
 * The readmission model: what drives it across admissions, and what drove
 * three in particular (FR-17).
 *
 * Risk tiers follow Design.md: >= 0.70 danger, 0.40-0.69 attention, below
 * that confirm. The tier colours the numeral and the word beneath it, never a
 * filled pill. Contribution bars sit behind their labels at 12% of the row's
 * own colour — positive pushes risk up in danger red, negative pulls it down
 * in confirm green.
 *
 * This tab reads a different corpus from the document view and says so. The
 * model takes structured ICD-9 features; the pipeline emits ICD-10 from
 * notes. Until the condition-group crosswalk exists these are two real halves
 * shown side by side, never one implied to feed the other.
 */

function tier(probability) {
  if (probability >= 0.7) return "high";
  if (probability >= 0.4) return "moderate";
  return "low";
}

export default function Risk({ risk }) {
  const widest = Math.max(...risk.drivers.map((d) => d.mean_abs_shap));

  return (
    <div className="risk">
      <section className="section-head">
        <h1>30-day readmission risk</h1>
        <p>
          Scored on{" "}
          <span className="num">{risk.encounters_scored.toLocaleString()}</span>{" "}
          held-out admissions. AUROC <span className="num">{risk.auroc}</span>,
          PR-AUC <span className="num">{risk.pr_auc}</span> against a{" "}
          <span className="num">{(risk.positive_rate * 100).toFixed(1)}%</span>{" "}
          readmission rate.
        </p>
      </section>

      <section className="drivers">
        <h2>What moves the score, across all admissions</h2>
        <div style={{ marginTop: "var(--space-4)" }}>
          {risk.drivers.map((driver) => (
            <div
              className="bar-row"
              key={driver.feature}
              style={{ "--bar-width": `${(driver.mean_abs_shap / widest) * 100}%` }}
            >
              <span className="bar-name">{driver.feature}</span>
              <span className="bar-value">{driver.mean_abs_shap.toFixed(3)}</span>
            </div>
          ))}
        </div>
        <p className="model-note" style={{ marginTop: "var(--space-4)" }}>
          mean |SHAP| in log-odds · {risk.source}
        </p>
      </section>

      <section>
        <h2>Three admissions, scored</h2>
        <p
          className="hint"
          style={{ margin: "var(--space-2) 0 var(--space-5)", maxWidth: "var(--width-prose)" }}
        >
          Every score comes apart into the features that produced it. The
          contributions are additive in log-odds and sum back to the model's own
          output, which is asserted by a test rather than assumed.
        </p>

        <div className="example-grid">
          {risk.examples.map((example, index) => {
            const largest = Math.max(
              ...example.contributions.map((c) => Math.abs(c.contribution)),
            );
            return (
              <article className="card compact" key={index}>
                <div className={`score ${tier(example.probability)}`}>
                  <span className="value">
                    {(example.probability * 100).toFixed(1)}%
                  </span>
                  <span className="tier">
                    <span className="caption">{tier(example.probability)} risk</span>
                    <span className="model-note">
                      {example.readmitted
                        ? "readmitted within 30 days"
                        : "not readmitted"}
                    </span>
                  </span>
                </div>

                <ul className="contributions">
                  {example.contributions.map((c) => (
                    <li
                      key={c.feature}
                      className={c.contribution >= 0 ? "up" : "down"}
                      style={{
                        "--bar-width": `${(Math.abs(c.contribution) / largest) * 100}%`,
                      }}
                    >
                      <span className="c-name">
                        {c.feature} <em>{c.value}</em>
                      </span>
                      <span className="c-value">
                        {c.contribution >= 0 ? "+" : "−"}
                        {Math.abs(c.contribution).toFixed(2)}
                      </span>
                    </li>
                  ))}
                </ul>
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}
