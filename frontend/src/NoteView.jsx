/**
 * The de-identified note, with every extracted entity marked where it was
 * found (FR-16).
 *
 * The offsets come from the pipeline, which locates each entity by the words
 * the model quoted. That is the whole point of the design: a highlight here
 * is evidence the extraction is real, not a second guess at where it came
 * from. Nothing is matched again in the browser.
 */

const TYPE_LABEL = {
  medication: "Medication",
  condition: "Condition",
  lab_finding: "Lab finding",
};

/**
 * Cut the text into plain and marked pieces.
 *
 * Entities win over replaced identifiers wherever they overlap — it happens
 * when the model reads a surrogate as clinical content, and seeing that is
 * more useful than hiding it.
 */
function segments(text, entities, phiSpans, showPhi) {
  const marks = [
    ...entities.map((entity, index) => ({
      start: entity.span.start,
      end: entity.span.end,
      kind: "entity",
      entity,
      index,
    })),
    ...(showPhi
      ? phiSpans.map((phi) => ({
          start: phi.start,
          end: phi.end,
          kind: "phi",
          category: phi.category,
        }))
      : []),
  ].sort((a, b) => a.start - b.start || b.end - b.start - (a.end - a.start));

  const pieces = [];
  let cursor = 0;

  for (const mark of marks) {
    if (mark.start < cursor) continue; // already covered by a wider mark
    if (mark.start > cursor) {
      pieces.push({ kind: "plain", text: text.slice(cursor, mark.start) });
    }
    pieces.push({ ...mark, text: text.slice(mark.start, mark.end) });
    cursor = mark.end;
  }
  pieces.push({ kind: "plain", text: text.slice(cursor) });
  return pieces;
}

export default function NoteView({ doc, showPhi, selected, onSelect }) {
  const pieces = segments(doc.text, doc.entities, doc.phi_spans, showPhi);

  return (
    <pre className="note">
      {pieces.map((piece, index) => {
        if (piece.kind === "plain") {
          return <span key={index}>{piece.text}</span>;
        }
        if (piece.kind === "phi") {
          return (
            <mark
              key={index}
              className="phi"
              title={`Replaced identifier — ${piece.category.replace(/_/g, " ")}`}
            >
              {piece.text}
            </mark>
          );
        }
        const { entity } = piece;
        const isSelected = selected === piece.index;
        return (
          <mark
            key={index}
            className={`entity ${entity.entity_type} ${isSelected ? "selected" : ""}`}
            title={`${TYPE_LABEL[entity.entity_type] ?? entity.entity_type} · ${entity.assertion}${
              entity.concept_code ? ` · ${entity.vocabulary_id} ${entity.concept_code}` : ""
            }`}
            onClick={() => onSelect(isSelected ? null : piece.index)}
          >
            {piece.text}
          </mark>
        );
      })}
    </pre>
  );
}
