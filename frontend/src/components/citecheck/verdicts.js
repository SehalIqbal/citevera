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

// "How to read this", one plain line per badge (F3: simpler words).
export const HOW_TO_READ = [
  ['supported', 'SUPPORTED', 'The paper says what your sentence says.'],
  ['look', 'NEEDS A LOOK', 'We could not tell. Please read the paper yourself.'],
  ['contradicted', 'CONTRADICTED', 'The paper seems to say the opposite.'],
  ['retracted', 'RETRACTED', 'The paper was withdrawn. Do not rely on it.'],
  ['nomatch', 'COULD NOT VERIFY', 'We could not find this paper. Check the reference.'],
  ['skipped', 'SKIPPED', 'Not checked (table text, or too many citations in one run).'],
];

// The filter buttons of the result list: [value, label]. F3: a card is in the
// filter of its BADGE, so every card is in exactly one filter (a low-confidence
// SUPPORTED stays under Supported; a retracted paper is under Retracted).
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

// The filter of one card: the value of VERDICT_FILTERS it belongs to.
// F5: a low-confidence SUPPORTED is filtered under "Needs a look", the same way the
// summary sentence counts it, so the filter counts match the sentence. The card
// keeps its "SUPPORTED (LOW CONFIDENCE)" badge.
export function filterKey(item) {
  if (item.retracted === true) return 'retracted';
  if (item.status === 'error' && !item.verdict) return 'error';
  if (isLowConfidenceSupport(item)) return 'cannot tell';
  if (STAMPS[item.verdict]) return item.verdict;
  return 'cannot tell';                      // not judged: shown as needing a look
}

// [value, label, count] for "All" and every filter with at least one card.
export function filterButtons(items) {
  return VERDICT_FILTERS
    .map(([value, label]) => [value, label,
      value === 'all' ? items.length : items.filter((item) => filterKey(item) === value).length])
    .filter(([value, , count]) => value === 'all' || count > 0);
}

// F3: the one summary sentence, from the backend's summary_counts, e.g.
// "9 citations checked: 7 need attention, 1 look fine, 1 skipped."
export function summarySentence(report) {
  const counts = report.summary_counts || {};
  const total = report.citations ?? 0;
  const skipped = counts.skipped ?? 0;
  return `${total} citation${total === 1 ? '' : 's'} checked: `
    + `${counts.need_attention ?? 0} need attention, ${counts.look_fine ?? 0} look fine`
    + `${skipped > 0 ? `, ${skipped} skipped` : ''}.`;
}

// F3: the "Why: ..." line of a compact card (the backend's review reason).
export function whyLine(item) {
  const reason = (item.review_reason || '').trim();
  if (!reason) return '';
  const text = reason.charAt(0).toUpperCase() + reason.slice(1);
  return `Why: ${/[.!?]$/.test(text) ? text : `${text}.`}`;
}
