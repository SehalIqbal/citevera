// The words and stamp styles on screen (docs/FRONTEND_DESIGN.md, "Stamp Desk").
// The INTERNAL verdict values from the backend (for example "cannot tell") do not
// change; only what the user reads does.

// Internal verdict value -> stamp word and style class.
export const STAMPS = {
  supported: { label: 'SUPPORTED', css: 'supported' },
  'cannot tell': { label: 'NEEDS A LOOK', css: 'look' },
  contradicted: { label: 'CONTRADICTED', css: 'contradicted' },
  'could not verify': { label: 'COULD NOT VERIFY', css: 'nomatch' },
  'not checked: table or fragment': { label: 'SKIPPED', css: 'skipped' },
};
export const RETRACTED_STAMP = { label: 'RETRACTED', css: 'retracted' };
export const ERROR_STAMP = { label: 'ERROR', css: 'nomatch' };       // the COULD NOT VERIFY style
export const UNJUDGED_STAMP = { label: 'NOT JUDGED', css: 'nomatch' };

// The note under a COULD NOT VERIFY stamp (F2 point 2).
export const COULD_NOT_VERIFY_NOTE = 'We could not match this reference to a paper. The paper '
  + 'may be real: please check the reference. A data source may also have been rate limited '
  + '(see the notes).';

// Plain words for the verdict (used next to a RETRACTED stamp).
export const VERDICT_WORDS = {
  supported: 'Supported',
  'cannot tell': 'Needs a look',
  contradicted: 'Contradicted',
  'could not verify': 'Could not verify',
  'not checked: table or fragment': 'Skipped (table or fragment)',
};

// F2 point 5: a "supported" verdict with LOW confidence. Display only: the verdict
// and the confidence in the data stay as they are (it is still in the Supported filter).
export const LOW_CONFIDENCE_STAMP = { label: 'SUPPORTED (LOW CONFIDENCE)', css: 'supported' };
export const LOW_CONFIDENCE_NOTE = 'We could not fully confirm this: please read the paper.';

export function isLowConfidenceSupport(item) {
  return item.verdict === 'supported' && item.confidence === 'low' && item.retracted !== true;
}

// The main stamp of one card. A retracted paper gets the RETRACTED stamp first.
export function stampOf(item) {
  if (item.retracted === true) return RETRACTED_STAMP;
  if (item.status === 'error' && !item.verdict) return ERROR_STAMP;
  if (isLowConfidenceSupport(item)) return LOW_CONFIDENCE_STAMP;
  return STAMPS[item.verdict] || UNJUDGED_STAMP;
}

// F2 point 6: the retraction line in plain words. null = nothing to show here
// (a retracted paper is shown in the note box; no matched paper = no line).
export const NOT_CHECKED_ARXIV = 'Not checked: arXiv papers have no retraction data in our '
  + 'source. This does not mean the paper is fine or retracted.';
export const NOT_CHECKED_OTHER_DOI = 'Not checked: this DOI is not in our retraction source '
  + '(Crossref). This does not mean the paper is fine or retracted.';
export const NOT_CHECKED_NO_DOI = 'Not checked: the matched paper has no DOI, so it cannot be '
  + 'looked up. This does not mean the paper is fine or retracted.';

export function retractionText(item) {
  if (item.retracted === true) return null;
  if (item.retracted === false) return 'Retraction: not retracted';
  if (!item.matched_paper) return null;
  const notes = (item.notes || []).join(' | ').toLowerCase();
  if (notes.includes('not registered with crossref')) {
    return notes.includes('arxiv') ? NOT_CHECKED_ARXIV : NOT_CHECKED_OTHER_DOI;
  }
  if (notes.includes('the matched paper has no doi')) return NOT_CHECKED_NO_DOI;
  return 'Retraction: not checked';
}

// F2 point 7: "How to read this", one plain line per stamp.
export const HOW_TO_READ = [
  ['supported', 'SUPPORTED', 'The cited paper says what your sentence says it does.'],
  ['look', 'NEEDS A LOOK', 'The text we could read does not settle it either way. Please read the paper.'],
  ['contradicted', 'CONTRADICTED', 'The cited paper seems to say the opposite. Check this one first.'],
  ['retracted', 'RETRACTED', 'The paper was withdrawn by its publisher. Do not rely on it.'],
  ['nomatch', 'COULD NOT VERIFY', 'We could not match the reference to a real paper. Check the reference.'],
  ['skipped', 'SKIPPED', 'Not checked: table or figure text, or over the limit for one run.'],
];

// The filter buttons of the result list: [value, label]. The values are the
// internal ones the page filters on.
export const VERDICT_FILTERS = [
  ['all', 'All'],
  ['retracted', 'Retracted'],
  ['contradicted', 'Contradicted'],
  ['could not verify', 'Could not verify'],
  ['error', 'Error'],
  ['cannot tell', 'Needs a look'],
  ['supported', 'Supported'],
  ['not checked: table or fragment', 'Skipped'],
];
