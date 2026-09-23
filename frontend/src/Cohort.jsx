import { useState } from "react";

/**
 * The discharge cohort: a triage list of scored admissions, and the breakdown
 * of whichever one is selected.
 *
 * Every row is a real held-out admission the model scored, with its real
 * contributions — no invented patients and no invented numbers. The columns
 * read as a structured record rather than a clinical one-liner because that
 * is what the risk model consumes: it takes coded features, while the
 * pipeline emits ICD-10 from notes, and the crosswalk between them is not
 * built yet.
 *
 * Tiers are Design.md's: >= 0.70 danger, 0.40-0.69 attention, below that
 * confirm.
 */

function tier(probability) {
  if (probability >= 0.7) return "high";
  if (probability >= 0.4) return "moderate";
  return "low";
}

const TIER_CLASS = { high: "r-high", moderate: "r-mod", low: "r-low" };

export default function Cohort({ cohort }) {
  const [selected, setSelected] = useState(0);
  const row = cohort[selected];
  const largest = Math.max(
    ...row.contributions.map((c) => Math.abs(c.contribution)),
  );

  return (
    <div className="cohort">
      <div className="cohort-table card" style={{ padding: 0, overflow: "hidden" }}>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Admission</th>
                <th scope="col">Record</th>
                <th scope="col" className="num-col">
                  Risk
                </th>
                <th scope="col">Outcome</th>
              </tr>
            </thead>
            <tbody>
              {cohort.map((item, index) => {
                const band = tier(item.probability);
                return (
                  <tr
                    key={item.label}
                    className={index === selected ? "selected" : ""}
                    onClick={() => setSelected(index)}
                    tabIndex={0}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setSelected(index);
                      }
                    }}
                  >
                    <td className="mono">{item.label}</td>
                    <td className="record-cell">
                      {item.summary.diagnosis} · {item.summary.age} ·{" "}
                      <span className="mono">{item.summary.days}d</span> ·{" "}
                      <span className="mono">{item.summary.prior_admissions}</span> prior ·{" "}
                      {item.summary.disposition}
                    </td>
                    <td className={`num-col mono ${TIER_CLASS[band]}`}>
                      {(item.probability * 100).toFixed(1)}%
                      {band === "high" ? " ▲" : ""}
                    </td>
                    <td>
                      {item.readmitted ? (
                        <span className="badge danger">readmitted</span>
                      ) : (
                        <span className="badge neutral">no readmission</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <aside className="cohort-detail card">
        <span className="caption">30-day readmission risk</span>
        <div className={`score-value mono ${TIER_CLASS[tier(row.probability)]}`}>
          {(row.probability * 100).toFixed(1)}%
        </div>
        <span className={`caption ${TIER_CLASS[tier(row.probability)]}`}>
          {tier(row.probability)} · {row.label}
        </span>

        <hr className="rule" />

        <span className="caption">Top contributors</span>
        <ul className="shap">
          {row.contributions.map((c) => (
            <li
              key={c.feature}
              className={c.contribution >= 0 ? "up" : "down"}
              style={{ "--bar-width": `${(Math.abs(c.contribution) / largest) * 100}%` }}
            >
              <span className="shap-name">
                {c.feature} <em>{c.value}</em>
              </span>
              <span className="shap-weight mono">
                {c.contribution >= 0 ? "+" : "−"}
                {Math.abs(c.contribution).toFixed(2)}
              </span>
            </li>
          ))}
        </ul>

        <hr className="rule" />
        <p className="model-note">
          contributions in log-odds · they sum to the model's own output
        </p>
      </aside>
    </div>
  );
}
