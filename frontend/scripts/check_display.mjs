// Offline checks of the display rules in src/components/citecheck/verdicts.js
// (no browser, no server). Run from frontend/:
//   node scripts/check_display.mjs
import {
  HOW_TO_READ, LOW_CONFIDENCE_STAMP, NOT_CHECKED_ARXIV, NOT_CHECKED_NO_DOI, NOT_CHECKED_OTHER_DOI,
  STAMPS, VERDICT_FILTERS, isLowConfidenceSupport, retractionText, stampOf,
} from '../src/components/citecheck/verdicts.js';

let failed = 0;
function check(name, ok) {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}`);
  if (!ok) failed += 1;
}

const paper = { title: 'TEST paper' };

// F2 point 5: low confidence is display only; it stays a "supported" verdict.
const low = { verdict: 'supported', confidence: 'low', retracted: false };
check('low-confidence support gets its own stamp',
  stampOf(low) === LOW_CONFIDENCE_STAMP && stampOf(low).label === 'SUPPORTED (LOW CONFIDENCE)');
check('the data is not changed (verdict and confidence stay)',
  low.verdict === 'supported' && low.confidence === 'low');
check('it stays in the Supported filter (filter uses the internal verdict)',
  VERDICT_FILTERS.some(([value]) => value === 'supported') && low.verdict === 'supported');
check('high or medium confidence keeps the normal SUPPORTED stamp',
  stampOf({ verdict: 'supported', confidence: 'high' }) === STAMPS.supported
  && stampOf({ verdict: 'supported', confidence: 'medium' }) === STAMPS.supported);
check('a retracted paper is RETRACTED even with low confidence',
  stampOf({ verdict: 'supported', confidence: 'low', retracted: true }).label === 'RETRACTED'
  && !isLowConfidenceSupport({ verdict: 'supported', confidence: 'low', retracted: true }));
check('low confidence on another verdict changes nothing',
  stampOf({ verdict: 'cannot tell', confidence: 'low' }).label === 'NEEDS A LOOK');
check('COULD NOT VERIFY label, ERROR in the same style',
  stampOf({ verdict: 'could not verify' }).label === 'COULD NOT VERIFY'
  && stampOf({ status: 'error' }).label === 'ERROR' && stampOf({ status: 'error' }).css === 'nomatch');

// F2 point 6: retraction "not checked" in plain words.
check('arXiv DOI not in Crossref -> the arXiv sentence', retractionText({
  matched_paper: paper, retracted: null,
  notes: ['retraction not checked: the DOI 10.48550/arxiv.1706.03762 is not registered with Crossref (for example an arXiv DOI)'],
}) === NOT_CHECKED_ARXIV);
check('other DOI not in Crossref -> the other-DOI sentence', retractionText({
  matched_paper: paper, retracted: null,
  notes: ['retraction not checked: the DOI 10.1234/test is not registered with Crossref'],
}) === NOT_CHECKED_OTHER_DOI);
check('no DOI -> the no-DOI sentence', retractionText({
  matched_paper: paper, retracted: null, notes: ['retraction not checked: the matched paper has no DOI'],
}) === NOT_CHECKED_NO_DOI);
check('not retracted / retracted / no paper', retractionText({ matched_paper: paper, retracted: false })
  === 'Retraction: not retracted' && retractionText({ retracted: true }) === null
  && retractionText({ retracted: null }) === null);

// F2 point 7: one line per stamp, six stamps.
check('"How to read this" explains the six stamps',
  HOW_TO_READ.length === 6 && ['SUPPORTED', 'NEEDS A LOOK', 'CONTRADICTED', 'RETRACTED',
    'COULD NOT VERIFY', 'SKIPPED'].every((label) => HOW_TO_READ.some(([, l]) => l === label)));

console.log(failed === 0 ? '\nALL PASSED' : `\n${failed} FAILED`);
process.exit(failed === 0 ? 0 : 1);
