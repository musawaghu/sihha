/**
 * The readmission model: what drives it in general, and what drove one
 * admission in particular (FR-17).
 *
 * This reads a different corpus from the document view, and says so on the
 * page. The model takes structured ICD-9 features; the pipeline emits ICD-10
 * from notes. Until the condition-group crosswalk exists these are two real
 * halves shown side by side, not one flow.
 */

function band(probability) {
  if (probability >= 0.4) return "high";
  if (probability >= 0.15) return "moderate";
  return "low";
}

export default function Risk({ risk }) {
  const widest = Math.max(...risk.drivers.map((d) => d.mean_abs_shap));

  return (
    <div className="risk">
      <section className="risk-head">
        <h2>30-day readmission risk</h2>
        <p>
          Trained on {risk.encounters_scored.toLocaleString()} held-out admissions.
          AUROC <strong>{risk.auroc}</strong>, PR-AUC <strong>{risk.pr_auc}</strong> against
          a {(risk.positive_rate * 100).toFixed(1)}% readmission rate.
        </p>
        <p className="provenance">{risk.source}</p>
      </section>

      <section className="drivers">
        <h3>What moves the score, across all admissions</h3>
        <div className="bars">
          {risk.drivers.map((driver) => (
            <div className="bar-row" key={driver.feature}>
              <span className="bar-name">{driver.feature}</span>
              <span className="track">
                <span
                  className="fill"
                  style={{ width: `${(driver.mean_abs_shap / widest) * 100}%` }}
                />
              </span>
              <span className="bar-value">{driver.mean_abs_shap.toFixed(3)}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="examples">
        <h3>Three admissions, scored</h3>
        <p className="hint">
          Every score comes apart into the features that produced it. A bar to the
          right pushed the risk up, to the left pulled it down.
        </p>

        <div className="example-grid">
          {risk.examples.map((example, index) => {
            const largest = Math.max(
              ...example.contributions.map((c) => Math.abs(c.contribution)),
            );
            return (
              <article className="example" key={index}>
                <header className={`score ${band(example.probability)}`}>
                  <span className="probability">
                    {(example.probability * 100).toFixed(1)}%
                  </span>
                  <span className="score-label">
                    {band(example.probability)} risk
                    <em>
                      {example.readmitted
                        ? "readmitted within 30 days"
                        : "not readmitted"}
                    </em>
                  </span>
                </header>

                <ul className="contributions">
                  {example.contributions.map((c) => (
                    <li key={c.feature}>
                      <span className="c-name">
                        {c.feature}
                        <em>{c.value}</em>
                      </span>
                      <span className="c-track">
                        <span className="c-axis" />
                        <span
                          className={`c-fill ${c.contribution >= 0 ? "up" : "down"}`}
                          style={{
                            width: `${(Math.abs(c.contribution) / largest) * 50}%`,
                            [c.contribution >= 0 ? "left" : "right"]: "50%",
                          }}
                        />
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
