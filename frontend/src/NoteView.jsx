import { QUALIFIED, assertionLabel, codeLabel } from "./entity.js";

/**
 * The de-identified note, with every extracted entity marked where it was
 * found (FR-16).
 *
 * The offsets come from the pipeline, which locates each entity by the words
 * the model quoted. A highlight here is therefore evidence the extraction is
 * grounded, not a second guess made in the browser — nothing is re-matched.
 *
 * Marking is a 2px underline in the category colour, per Design.md. The text
 * colour never changes and no background is tinted, so the note still reads
 * as a note.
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
    <p className="note">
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
        const classes = [
          "entity",
          entity.entity_type,
          QUALIFIED.has(entity.assertion) ? "qualified" : "",
          selected === piece.index ? "selected" : "",
        ]
          .filter(Boolean)
          .join(" ");

        return (
          <mark
            key={index}
            className={classes}
            title={[assertionLabel(entity), codeLabel(entity) ?? "no code assigned"].join(" · ")}
            onClick={() => onSelect(selected === piece.index ? null : piece.index)}
          >
            {piece.text}
          </mark>
        );
      })}
    </p>
  );
}
