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

// The main stamp of one card. A retracted paper gets the RETRACTED stamp first.
export function stampOf(item) {
  if (item.retracted === true) return RETRACTED_STAMP;
  if (item.status === 'error' && !item.verdict) return ERROR_STAMP;
  return STAMPS[item.verdict] || UNJUDGED_STAMP;
}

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
