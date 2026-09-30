/**
 * How an extracted entity is named and labelled. The note, the record and the
 * landing page all read it from here, so they never describe it differently.
 */

// Anything other than "present" changes what the mention means, so it is set
// muted and struck through while keeping its category underline. Never red: a
// ruled-out finding is not a dangerous one.
export const QUALIFIED = new Set(["negated", "historical", "hypothetical", "family"]);

const ASSERTION_LABEL = {
  negated: "ruled out",
  uncertain: "uncertain",
  historical: "history",
  hypothetical: "conditional",
  family: "family",
};

export function assertionLabel(entity) {
  return ASSERTION_LABEL[entity.assertion] ?? entity.assertion;
}

export function entityName(entity) {
  return entity.normalized_name || entity.span.text;
}

/** "ICD10CM I50", or null when no code was assigned: each view says that its own way. */
export function codeLabel(entity) {
  return entity.concept_code ? `${entity.vocabulary_id} ${entity.concept_code}` : null;
}
