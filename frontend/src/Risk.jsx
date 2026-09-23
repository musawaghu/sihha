import Cohort from "./Cohort.jsx";

/**
 * The readmission model: what drives it across admissions, and the discharge
 * cohort with the breakdown of whichever admission is selected.
 *
 * This tab reads a different corpus from the document view and says so. The
 * model takes structured ICD-9 features; the pipeline emits ICD-10 from
 * notes. Until the condition-group crosswalk exists these are two real halves
 * shown side by side, never one implied to feed the other.
 */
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

      <section>
        <h2>Discharge cohort</h2>
        <p
          className="hint"
          style={{ margin: "var(--space-2) 0 var(--space-5)", maxWidth: "var(--width-prose)" }}
        >
          Ranked by the risk of returning within 30 days. Select a row to see
          the features that produced its score.
        </p>
        <Cohort cohort={risk.cohort} />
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
    </div>
  );
}
