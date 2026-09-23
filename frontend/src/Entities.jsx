/**
 * The structured record: what was extracted, how it was asserted, and the
 * code it was given. Clicking a row highlights it in the note.
 */

const GROUPS = [
  ["medication", "Medications"],
  ["condition", "Conditions"],
  ["lab_finding", "Lab findings"],
];

// Six ConText values. Anything other than "present" changes what the record
// means, so it is shown as a chip rather than buried in a tooltip.
const ASSERTION_TONE = {
  present: "now",
  negated: "ruled-out",
  uncertain: "uncertain",
  historical: "past",
  hypothetical: "conditional",
  family: "family",
};

function dose(entity) {
  return [entity.dosage, entity.route, entity.frequency].filter(Boolean).join(" · ");
}

export default function Entities({ doc, selected, onSelect }) {
  const byType = doc.entities.map((entity, index) => ({ entity, index }));

  return (
    <div className="entities">
      {GROUPS.map(([type, heading]) => {
        const rows = byType.filter(({ entity }) => entity.entity_type === type);
        if (rows.length === 0) return null;

        return (
          <section key={type} className="entity-group">
            <h3>
              {heading} <span className="count">{rows.length}</span>
            </h3>
            <ul>
              {rows.map(({ entity, index }) => (
                <li key={index}>
                  <button
                    type="button"
                    className={`entity-row ${selected === index ? "selected" : ""}`}
                    onClick={() => onSelect(selected === index ? null : index)}
                  >
                    <span className="entity-name">
                      {entity.normalized_name || entity.span.text}
                    </span>

                    <span className="entity-meta">
                      {entity.assertion !== "present" && (
                        <span className={`assertion ${entity.assertion}`}>
                          {ASSERTION_TONE[entity.assertion] ?? entity.assertion}
                        </span>
                      )}
                      {entity.concept_code ? (
                        <code className="code">
                          {entity.vocabulary_id} {entity.concept_code}
                        </code>
                      ) : (
                        <span className="uncoded">no code</span>
                      )}
                    </span>

                    {dose(entity) && <span className="dose">{dose(entity)}</span>}
                    {entity.value && <span className="dose">{entity.value}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}

      {doc.review_items.length > 0 && (
        <section className="entity-group review">
          <h3>
            Needs review <span className="count">{doc.review_items.length}</span>
          </h3>
          <p className="review-note">
            Nothing is dropped silently. Anything the pipeline could not place,
            code or ground lands here instead.
          </p>
          <ul>
            {doc.review_items.map((item, index) => (
              <li key={index} className="review-item">
                <span className="reason">{item.reason.replace(/_/g, " ")}</span>
                <span className="detail">{item.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
