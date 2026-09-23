/**
 * The structured record: what was extracted, how it was asserted, and the code
 * it was given. Selecting a row marks it in the note.
 *
 * Badges are outlined rather than filled, and a code that failed validation is
 * "review needed" in attention amber — not danger red, which Design.md
 * reserves for high risk, destructive actions and validation errors.
 */

const GROUPS = [
  ["medication", "Medications"],
  ["condition", "Conditions"],
  ["lab_finding", "Lab findings"],
];

const QUALIFIED = new Set(["negated", "historical", "hypothetical", "family"]);

const ASSERTION_LABEL = {
  negated: "ruled out",
  uncertain: "uncertain",
  historical: "history",
  hypothetical: "conditional",
  family: "family",
};

function detail(entity) {
  return (
    [entity.dosage, entity.route, entity.frequency].filter(Boolean).join(" · ") ||
    entity.value ||
    ""
  );
}

export default function Entities({ doc, selected, onSelect }) {
  const rows = doc.entities.map((entity, index) => ({ entity, index }));

  return (
    <>
      {GROUPS.map(([type, heading]) => {
        const group = rows.filter(({ entity }) => entity.entity_type === type);
        if (group.length === 0) return null;

        return (
          <section className="group" key={type}>
            <h3>
              {heading} <span className="num">{group.length}</span>
            </h3>
            <ul>
              {group.map(({ entity, index }) => (
                <li key={index}>
                  <button
                    type="button"
                    className={`entity-row ${selected === index ? "selected" : ""}`}
                    onClick={() => onSelect(selected === index ? null : index)}
                  >
                    <span
                      className={`name ${QUALIFIED.has(entity.assertion) ? "qualified" : ""}`}
                    >
                      {entity.normalized_name || entity.span.text}
                    </span>

                    <span className="code mono">
                      {entity.concept_code ? (
                        `${entity.vocabulary_id} ${entity.concept_code}`
                      ) : (
                        <span className="badge attention">review</span>
                      )}
                    </span>

                    {(detail(entity) || entity.assertion !== "present") && (
                      <span className="detail">
                        {entity.assertion !== "present" && (
                          <>{ASSERTION_LABEL[entity.assertion] ?? entity.assertion}</>
                        )}
                        {entity.assertion !== "present" && detail(entity) ? " · " : ""}
                        {detail(entity)}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        );
      })}

      {doc.review_items.length > 0 && (
        <section className="group">
          <h3>
            Needs review <span className="num">{doc.review_items.length}</span>
          </h3>
          <p className="hint">
            Nothing is dropped silently. Anything the pipeline could not place,
            code or ground is listed here.
          </p>
          <ul>
            {doc.review_items.map((item, index) => (
              <li key={index} className="review-item">
                <span className="badge attention">
                  {item.reason.replace(/_/g, " ")}
                </span>
                <span className="detail">{item.detail}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
