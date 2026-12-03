// Offline checks of the display rules in src/components/citecheck/verdicts.js
// (no browser, no server). Run from frontend/:
//   node scripts/check_display.mjs
import {
  HOW_TO_READ, LOW_CONFIDENCE_STAMP, NOT_CHECKED_ARXIV, NOT_CHECKED_NO_DOI, NOT_CHECKED_OTHER_DOI,
  STAMPS, filterButtons, filterKey, isLowConfidenceSupport, retractionText, stampOf,
  budgetWarning, checkRestFrom, checkRestWarning, runCostLine, skippedText,
  stopSummaryLines, summarySentence, whyLine,
} from '../src/components/citecheck/verdicts.js';
import {
  AGENTS, NO_DETAIL, STATE_ICONS, TIP_NOW, TIP_WHAT, activeText, agentInfo, countText, detailLine,
  hasAgentPanel, panelTitle, stateWord,
} from '../src/components/citecheck/agents.js';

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
check('it is filtered under Needs a look, like the summary counts it (F5)',
  filterKey(low) === 'cannot tell');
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

// F3: filters by badge kind (each card in exactly one), only those with a card.
const cards = [
  { verdict: 'supported', retracted: true },            // RETRACTED
  { verdict: 'contradicted' },
  { verdict: 'could not verify' },
  { status: 'error' },                                  // ERROR
  { verdict: 'cannot tell' },
  { verdict: 'supported', confidence: 'low' },          // low confidence: Needs a look (F5)
  { verdict: 'supported', confidence: 'high' },
  { verdict: 'not checked: table or fragment' },
];
check('each card has exactly one filter',
  cards.map(filterKey).join('|') === 'retracted|contradicted|could not verify|error|cannot tell|cannot tell|supported|not checked: table or fragment');
const buttons = filterButtons(cards);
check('filter buttons: All plus one per used badge, with counts that add up',
  buttons[0].join('|') === 'all|All|8'
  && buttons.find(([v]) => v === 'cannot tell')[2] === 2
  && buttons.find(([v]) => v === 'supported')[2] === 1
  && buttons.slice(1).reduce((sum, [, , n]) => sum + n, 0) === 8);
check('a badge with no card gets no button',
  filterButtons([{ verdict: 'supported' }]).map(([v]) => v).join('|') === 'all|supported');

// F3: one summary sentence, from the backend's summary_counts.
check('summary sentence', summarySentence({ citations: 9, summary_counts: {
  need_attention: 7, look_fine: 1, skipped: 1 } })
  === '9 citations checked: 7 need attention, 1 look fine, 1 skipped.');
check('summary sentence without skipped, singular',
  summarySentence({ citations: 1, summary_counts: { need_attention: 0, look_fine: 1, skipped: 0 } })
  === '1 citation checked: 0 need attention, 1 look fine.');

// F3: the one "Why:" line comes from the review reason.
check('Why line from the review reason',
  whyLine({ review_reason: 'the cited paper was retracted' }) === 'Why: The cited paper was retracted.'
  && whyLine({ review_reason: 'The DOI in your reference belongs to a retracted paper. Please check that it is the paper you mean.' })
    === 'Why: The DOI in your reference belongs to a retracted paper. Please check that it is the paper you mean.'
  && whyLine({ review_reason: '' }) === '');

// Long drafts, Part C: the "where we stopped" block (citation numbers, no pages).
const capStop = { checked_to: 15, skipped_from: 16, total: 40, skipped_count: 25,
  skipped_numbers: [], one_block: true, reasons: ['cap'],
  last_checked: { number: 15, start: 'Large language models can memorise their training data…' } };
check('stop block: range, reason (per-run limit), last checked',
  stopSummaryLines(capStop).join('|') === 'Checked citations 1 to 15. Not checked: 16 to 40 '
  + '(25 citations).|Reason: per-run limit.|Last checked: citation 15, '
  + '"Large language models can memorise their training data…"');
check('stop block: request budget reached, never the word daily',
  stopSummaryLines({ ...capStop, reasons: ['budget'] })[1] === 'Reason: request budget reached.'
  && !stopSummaryLines({ ...capStop, reasons: ['budget', 'cap'] }).join(' ').includes('daily'));
check('stop block: a gap lists the numbers; nothing checked has no last line',
  stopSummaryLines({ checked_to: 0, skipped_from: 1, total: 4, skipped_count: 2,
    skipped_numbers: [1, 3], one_block: false, reasons: ['budget'], last_checked: null })
    .join('|') === 'No citations were checked. Not checked: 2 citations (numbers 1, 3).'
    + '|Reason: request budget reached.');
check('stop block: no stop summary, no block', stopSummaryLines(null).length === 0);

// Part C: the run's requests and the budget left, numbers only.
const costReport = { requests_used: { groq: 12, external: 1 },
  budget: { groq: { used: 1211, cap: 1300 }, external: { used: 1500, cap: 2000 } } };
check('run cost line',
  runCostLine(costReport) === 'This run used 12 AI requests and 1 lookup request. '
  + 'Budget left: 89 AI, 500 lookup.');
check('older report without the numbers: no line', runCostLine({ requests_used: {} }) === '');
check('warning only when less than 10% is left',
  budgetWarning(costReport) === 'Warning: the AI request budget is nearly used up (less than '
  + '10% left). A long draft may stop early.'
  && budgetWarning({ budget: { groq: { used: 100, cap: 1300 },
    external: { used: 1500, cap: 2000 } } }) === '');

// Long drafts, Part D: "start from citation N".
const restStop = { started_at: 16, earlier_count: 15, checked_to: 30, skipped_from: 31,
  total: 40, skipped_count: 10, skipped_numbers: [], one_block: true, reasons: ['cap'],
  last_checked: { number: 30, start: 'TEST sentence thirty…' } };
check('earlier skips: their own line first, then what this run checked',
  stopSummaryLines(restStop).join('|') === 'Citations 1 to 15 were skipped on purpose '
  + '(already checked in an earlier run).|Checked citations 16 to 30. Not checked: 31 to 40 '
  + '(10 citations).|Reason: per-run limit.|Last checked: citation 30, "TEST sentence thirty…"');
check('earlier skips only: no "not checked", no reason, no button',
  stopSummaryLines({ started_at: 2, earlier_count: 1, checked_to: 5, skipped_from: null,
    total: 5, skipped_count: 0, skipped_numbers: [], one_block: false, reasons: [],
    last_checked: { number: 5, start: 'TEST five' } }).join('|')
    === 'Citation 1 was skipped on purpose (already checked in an earlier run).'
    + '|Checked citations 2 to 5.|Last checked: citation 5, "TEST five"'
  && checkRestFrom({ skipped_count: 0, skipped_from: null }) === null);
check('Check the rest starts at the first citation cut at the end',
  checkRestFrom(restStop) === 31 && checkRestFrom(null) === null);
check('the warning next to the button',
  checkRestWarning(31) === 'Starts at citation 31. Citations before it will show as skipped '
  + 'in the new results, so keep the earlier results page or a screenshot.');
check('earlier card: own words, not the table text, not the budget words',
  skippedText({ skip_reason: 'earlier', not_checkable_reason: 'already checked in an earlier run' })
    === 'already checked in an earlier run.');
check('cap, budget and table cards keep their words',
  skippedText({ skip_reason: 'budget', not_checkable_reason: 'request budget reached' })
    === 'request budget reached. It was not checked at all.'
  && skippedText({ not_checkable_reason: 'over the limit of 30 per run' })
    === 'over the limit of 30 per run. It was not checked at all.'
  && skippedText({ not_checkable_reason: 'TEST reason' })
    === 'this looks like table or figure text, not a sentence (TEST reason).');
check('summary sentence names the earlier skips apart',
  summarySentence({ citations: 5, summary_counts: { need_attention: 1, look_fine: 2,
    skipped: 2, skipped_earlier: 2 } })
  === '5 citations checked: 1 need attention, 2 look fine, 2 skipped (2 already checked in an earlier run).');


// Part E, step 2B: the live agent panel (text rules in agents.js).
const panelInfo = (fields) => agentInfo({ judge: fields }, 'judge');
check('agent panel: a word and an icon for every state (never colour alone)',
  ['waiting', 'working', 'done', 'skipped', 'error'].every((state) =>
    stateWord(panelInfo({ state })) === state && STATE_ICONS[state])
  && new Set(Object.values(STATE_ICONS)).size === 5);
check('agent panel: "done · 1 problem", "done · 2 problems"; error stays "error"',
  stateWord(panelInfo({ state: 'done', problems: 1 })) === 'done · 1 problem'
  && stateWord(panelInfo({ state: 'done', problems: 2 })) === 'done · 2 problems'
  && stateWord(panelInfo({ state: 'done', problems: 0 })) === 'done'
  && stateWord(panelInfo({ state: 'error', problems: 3 })) === 'error');
check('agent panel: the count "5 of 15"; none for Finder, Reporter or no total',
  countText(panelInfo({ done: 5, total: 15 })) === '5 of 15'
  && countText(agentInfo({ finder: { done: null, total: null } }, 'finder')) === ''
  && countText(panelInfo({ done: 0, total: 0 })) === '');
check('agent panel: "citation 6" and "citations 4, 5, 6"',
  activeText(panelInfo({ now: [6] })) === 'citation 6'
  && activeText(panelInfo({ now: [4, 5, 6] })) === 'citations 4, 5, 6'
  && activeText(panelInfo({ now: [] })) === '');
check('agent panel: "No detail available"; "Latest update" when several are active',
  detailLine(panelInfo({ detail: '' })) === NO_DETAIL && NO_DETAIL === 'No detail available'
  && detailLine(panelInfo({ detail: '  ' })) === 'No detail available'
  && detailLine(panelInfo({ detail: 'TEST detail', now: [6] })) === 'TEST detail'
  && detailLine(panelInfo({ detail: 'TEST detail', now: [4, 5] })) === 'Latest update: TEST detail');
const whatOf = Object.fromEntries(AGENTS.map((a) => [a.key, a.what]));
check('agent panel: the 7 agents in order, with the fixed tip texts',
  AGENTS.map((a) => a.name).join('|')
    === 'Finder|Matcher|Retraction checker|Retriever|Judge|Critic|Reporter'
  && whatOf.finder === 'Reads your draft and finds every sentence that points to a source, '
    + 'and the list of sources at the end.'
  && whatOf.matcher === 'Takes each source from your list and looks for the real paper in '
    + 'public libraries of research papers.'
  && whatOf.retraction === 'Checks if the paper was officially withdrawn. Papers only posted '
    + 'on arXiv cannot be checked this way.'
  && whatOf.retriever === 'Gets the text of the paper and picks the few parts most related to '
    + 'your sentence.'
  && whatOf.judge === 'An AI model reads those parts and decides if the paper really says what '
    + 'your sentence claims.'
  && whatOf.critic === 'If the Judge is unsure, it asks for a second look at more parts of the paper.'
  && whatOf.reporter === 'Collects all the answers and shows them on this page. These are hints '
    + 'for a human to check, not a final judgement.'
  && TIP_WHAT === 'What it does' && TIP_NOW === 'Right now, for your draft');
check('agent panel: "AI model" tag only on Judge and Critic; Finder has the backup note',
  AGENTS.filter((a) => a.model).map((a) => a.key).join(',') === 'judge,critic'
  && AGENTS[0].note === 'AI model only as a backup.'
  && AGENTS.slice(1).every((a) => !a.note));
check('agent panel: hidden without "agents" (older server); missing agent = waiting',
  !hasAgentPanel(undefined) && !hasAgentPanel(null) && !hasAgentPanel({})
  && hasAgentPanel({ finder: { state: 'done' } })
  && agentInfo({}, 'critic').state === 'waiting' && agentInfo(null, 'critic').detail === '');
check('agent panel: the title says "being checked" while running',
  panelTitle(true) === 'How your draft is being checked'
  && panelTitle(false) === 'How your draft was checked');

// Part E wording fixes.
check('Why line on an earlier-skipped card says "skipped" once (the badge says it)',
  whyLine({ review_reason: 'skipped: already checked in an earlier run' })
    === 'Why: Already checked in an earlier run.');
check('stop block: one checked citation that is also the last checked is said once',
  stopSummaryLines({ started_at: 5, earlier_count: 4, checked_to: 5, skipped_from: null,
    total: 5, skipped_count: 0, skipped_numbers: [], one_block: false, reasons: [],
    last_checked: { number: 5, start: 'TEST five' } }).join('|')
    === 'Citations 1 to 4 were skipped on purpose (already checked in an earlier run).'
    + '|Checked citation 5 ("TEST five").'
  && stopSummaryLines({ checked_to: 1, skipped_from: 2, total: 3, skipped_count: 2,
    skipped_numbers: [], one_block: true, reasons: ['cap'],
    last_checked: { number: 1, start: 'TEST one' } }).join('|')
    === 'Checked citation 1 ("TEST one"). Not checked: 2 to 3 (2 citations).|Reason: per-run limit.');
console.log(failed === 0 ? '\nALL PASSED' : `\n${failed} FAILED`);
process.exit(failed === 0 ? 0 : 1);
