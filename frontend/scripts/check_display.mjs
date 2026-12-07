// Offline checks of the display rules in src/components/citecheck/verdicts.js
// (no browser, no server). Run from frontend/:
//   node scripts/check_display.mjs
import {
  HOW_TO_READ, HOW_TO_READ_INTRO, HOW_TO_READ_TITLE, LOW_CONFIDENCE_STAMP, NOT_CHECKED_ARXIV, NOT_CHECKED_NO_DOI, NOT_CHECKED_OTHER_DOI,
  STAMPS, filterButtons, filterKey, isLowConfidenceSupport, retractionText, stampOf,
  budgetWarning, checkRestFrom, checkRestWarning, runCostLine, skippedText,
  stopSummaryLines, summarySentence, whyLine,
  COULD_NOT_VERIFY_NOTE, MODEL_BUSY_NOTE, UNVERIFIED_NOTES, couldNotVerifyNote,
  UNREADABLE_NO_ENTRY, AMBIGUOUS_SOURCES_DISAGREE, MISMATCH_DOI, MISMATCH_ARXIV_OTHER,
  MISMATCH_ARXIV_AUTHOR, MISMATCH_TITLE, SOME_SOURCES_BUSY,
  PART_TITLES, OLD_REPORT_MEANING, NO_TEXT_MEANING, NO_REASON, NOT_SURE, FALLBACK_NOT_SURE,
  EVIDENCE_DROPPED, EVIDENCE_NO_QUOTE, EVIDENCE_NOT_APPLICABLE, TODO, cardParts,
  partsLayout,
} from '../src/components/citecheck/verdicts.js';
import {
  AGENTS, NO_DETAIL, STATE_ICONS, TIP_NOW, TIP_WHAT, activeText, agentInfo, countText, detailLine,
  hasAgentPanel, panelTitle, stateWord,
} from '../src/components/citecheck/agents.js';
import {
  PLAIN_ARXIV, PLAIN_NO_DOI, PLAIN_NOT_CLOSE, PLAIN_QUOTE_DROPPED_LESS_SURE, PLAIN_SECOND_LOOK,
  PLAIN_YEAR, plainNote, plainNotes, showConfidence, technicalLines, PLAIN_ID_UNKNOWN,
  READ_ABSTRACT, cardNotes, ID_UNKNOWN_LINE, idWarningLine, citedAs, judgePassages,
  shortPaperName,
} from '../src/components/citecheck/plainNotes.js';
import { faviconDot } from '../src/components/citecheck/favicon.js';

let failed = 0;
function check(name, ok) {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}`);
  if (!ok) failed += 1;
}

const paper = { title: 'TEST paper' };

// F2 point 5: low confidence is display only; it stays a "supported" verdict.
const low = { verdict: 'supported', confidence: 'low', retracted: false };
check('low-confidence support gets its own stamp',
  stampOf(low) === LOW_CONFIDENCE_STAMP && stampOf(low).label === 'PROBABLY SUPPORTED');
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

// "What the words mean": one plain line per stamp (ERROR added), then the retraction term.
check('"What the words mean": one line per stamp, in this order, with the agreed meanings',
  HOW_TO_READ_TITLE === 'What the words mean'
  && HOW_TO_READ.map(([, l]) => l).join('|')
    === 'SUPPORTED|PROBABLY SUPPORTED|NEEDS A LOOK|COULD NOT VERIFY|CONTRADICTED|RETRACTED|'
    + 'SKIPPED|ERROR|Retraction: not checked'
  && HOW_TO_READ[1][2] === 'Our model says it is supported, but our quote check failed '
    + '(or it gave no quote), or the model said it was not sure.'
  && HOW_TO_READ.every(([, , text]) => !/settle/i.test(text) && text.split('. ').length <= 2));
check('"What the words mean" starts with one line on what "our model" means',
  HOW_TO_READ_INTRO === 'Our model is the AI language model that Citevera uses to read the paper. '
    + 'It has nothing to do with any AI tool you used to write your draft.');
check('Why line: the backend reason as it is (no rewording of the low-confidence reason)',
  whyLine({ review_reason: 'our model was not sure, or its answer has no verified quote' })
    === 'Why: Our model was not sure, or its answer has no verified quote.'
  && whyLine({ review_reason: 'the cited paper was retracted' }) === 'Why: The cited paper was retracted.');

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
  runCostLine(costReport) === 'This run used 12 model requests and 1 lookup request. '
  + 'Budget left: 89 model, 500 lookup.');
check('older report without the numbers: no line', runCostLine({ requests_used: {} }) === '');
check('warning only when less than 10% is left',
  budgetWarning(costReport) === 'Warning: the model request budget is nearly used up (less than '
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

// Plain-words task: notes in plain sentences (plainNotes.js); the originals stay
// unchanged under "Technical details".
check('plain: "kept the N best ..." -> what was read, without the numbers',
  plainNote('kept the 5 best of 3 abstract and 12 full-text passages')
    === "We read the abstract and the paper's text."
  && plainNote('kept the 2 best of 4 abstract and 0 full-text passages') === 'We read the abstract.'
  && !/\d/.test(plainNote('kept the 5 best of 3 abstract and 12 full-text passages')));
check('plain: quote dropped + confidence lowered -> ONE line',
  plainNotes(["the Judge's quote is not in the passages: quote dropped ('TEST quote')",
    "'supported' without a quote: confidence lowered"]).join('|')
    === PLAIN_QUOTE_DROPPED_LESS_SURE
  && PLAIN_QUOTE_DROPPED_LESS_SURE === "Our model's quote could not be found in the paper's text, "
    + 'so we removed it and are less sure.');
check('plain: critic, same answer -> second look; changed answer -> from X to Y',
  plainNote('critic: second round (low confidence) gave cannot tell without a real quote; '
    + 'kept the first answer') === PLAIN_SECOND_LOOK
  && PLAIN_SECOND_LOOK === 'We looked at more of the paper a second time.'
  && plainNote('critic: second round (cannot tell, and unused passages exist) with 3 new '
    + 'passages gave supported with a real quote (was cannot tell)')
    === 'We looked at more of the paper a second time. The second look changed the answer '
    + 'from needs a look to supported.'
  && plainNote('critic: second round (low confidence) with 2 new passages gave supported with '
    + 'a real quote (was supported)') === PLAIN_SECOND_LOOK);
check('plain: arXiv DOI not in Crossref -> the preprint sentence (by the DOI)',
  plainNote('retraction not checked: the DOI 10.48550/arxiv.1706.03762 is not registered with '
    + 'Crossref (for example an arXiv DOI)') === PLAIN_ARXIV
  && PLAIN_ARXIV === 'This is an arXiv preprint. Preprints have no retraction records, so '
    + 'retraction was not checked. This does not mean it is fine or retracted.'
  && plainNote('retraction not checked: the DOI 10.1234/test is not registered with Crossref '
    + '(for example an arXiv DOI)') !== PLAIN_ARXIV);
check('plain: no DOI -> "No DOI was found ..."',
  plainNote('retraction not checked: the matched paper has no DOI') === PLAIN_NO_DOI
  && PLAIN_NO_DOI === 'No DOI was found for this paper, so retraction was not checked.');
check('plain: year differs -> please check it is the right paper',
  plainNote('matched paper: year differs by more than one, or is unknown') === PLAIN_YEAR
  && PLAIN_YEAR === 'The year of the paper we found differs from your reference. Please check '
    + 'that it is the right paper.');
check('plain: versions and published-version DOI notes -> technical details only',
  plainNote('openalex has 2 versions of this paper; used the one that fits the reference best') === ''
  && plainNote("retraction checked with the published version's DOI 10.1/x (found in Crossref "
    + 'by title and first author)') === '');
check('plain: a skipped source -> "One source (Semantic Scholar) was busy and skipped."',
  plainNote('matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate '
    + 'limits)') === 'One source (Semantic Scholar) was busy and skipped.');
check('plain: "best score 0.58, needed 0.8" -> a sentence without numbers',
  plainNote("no paper in openalex, crossref matches well enough (best score 0.58, needed 0.8; "
    + "searched for: 'TEST title')") === PLAIN_NOT_CLOSE
  && PLAIN_NOT_CLOSE === 'The closest paper we found was not close enough to your reference, so '
    + 'we did not use it. The paper may still be real.');
check('fix batch 1: a budget skip says the budget was used up (not "not a checkable claim")',
  whyLine({ skip_reason: 'budget', review_reason: 'not checked: the request budget was used up' })
    === 'Why: Not checked: the request budget was used up.');
check('plain: table reasons lose their counts (Why line and Skipped text)',
  whyLine({ review_reason: 'not a checkable claim: 11 numbers (65% of the words), as in a table '
    + 'of results' }) === 'Why: Not a checkable claim: mostly numbers, as in a table of results.'
  && skippedText({ not_checkable_reason: '214 words, too long for one sentence (table or figure '
    + 'text?)' }) === 'this looks like table or figure text, not a sentence (far too long for one '
    + 'sentence; it may be table or figure text).');
const unknown = 'TEST: a note the rules do not know (0.42)';
check('plain: an unknown note gets no plain line, and stays unchanged in Technical details',
  plainNote(unknown) === '' && plainNotes([unknown]).length === 0
  && technicalLines({ notes: [unknown], rounds: 2 }).join('|') === `${unknown}|Judge rounds: 2`);
check('plain: every original note is kept in Technical details, in order',
  technicalLines({ notes: ['matched paper: year differs by more than one, or is unknown',
    'kept the 5 best of 3 abstract and 12 full-text passages'] }).join('|')
    === 'matched paper: year differs by more than one, or is unknown|kept the 5 best of 3 '
    + 'abstract and 12 full-text passages');
check('Confidence shown only on Supported and Contradicted cards',
  showConfidence({ verdict: 'supported', confidence: 'high' })
  && showConfidence({ verdict: 'contradicted', confidence: 'medium' })
  && !showConfidence({ verdict: 'cannot tell', confidence: 'low' })
  && !showConfidence({ verdict: 'supported', confidence: null }));
check('the retraction line and the plain note are the same sentence (shown once)',
  retractionText({ matched_paper: paper, retracted: null, notes: ['retraction not checked: the '
    + 'DOI 10.48550/arxiv.0000.00003 is not registered with Crossref (for example an arXiv DOI) '
    + '(TEST, fake service)'] }) === PLAIN_ARXIV);
// C7: each reason code has its own note; only "not_found" talks about no matching paper.
check('C7: a different note for each reason code; a rate limit or a parse failure is never "no paper found"',
  ['unreadable', 'not_found', 'details_mismatch', 'ambiguous', 'rate_limited']
    .every((code) => couldNotVerifyNote({ verdict: 'could not verify', unverified_reason: code })
      === UNVERIFIED_NOTES[code])
  && new Set(Object.values(UNVERIFIED_NOTES)).size === 5
  && !/found no paper|no matching paper/i.test(UNVERIFIED_NOTES.rate_limited + UNVERIFIED_NOTES.unreadable)
  && couldNotVerifyNote({ verdict: 'could not verify', unverified_reason: 'rate_limited',
    matched_paper: paper }) === MODEL_BUSY_NOTE
  && couldNotVerifyNote({ verdict: 'could not verify' }) === COULD_NOT_VERIFY_NOTE);
check('C7: the Why line shows the backend reason as it is',
  whyLine({ review_reason: 'a data source was busy (rate limited), so the search could not finish' })
    === 'Why: A data source was busy (rate limited), so the search could not finish.'
  && whyLine({ review_reason: 'book or non-paper source, not checkable in paper databases' })
    === 'Why: Book or non-paper source, not checkable in paper databases.');
check('C6: a book is SKIPPED with its own words (not table text), never COULD NOT VERIFY',
  stampOf({ verdict: 'not checked: table or fragment', unverified_reason: 'book' }).label === 'SKIPPED'
  && skippedText({ unverified_reason: 'book', not_checkable_reason: 'book or non-paper source' })
    .startsWith('this is a book or other non-paper source')
  && filterKey({ verdict: 'not checked: table or fragment', unverified_reason: 'book' })
    === 'not checked: table or fragment');
const ID_NOTE = 'the arXiv ID in your reference was not found in any source; the paper was '
  + 'matched by title only, please check the reference';
check('unknown arXiv ID: a plain note AND the original in Technical details',
  plainNote(ID_NOTE) === PLAIN_ID_UNKNOWN
  && plainNotes([ID_NOTE]).includes(PLAIN_ID_UNKNOWN)
  && technicalLines({ notes: [ID_NOTE] }).includes(ID_NOTE));

// ---- The four labelled parts of a judged card (TEST items in the backend's own note wording).
const FIVE = ['TEST p1', 'TEST p2', 'TEST p3', 'TEST p4', 'TEST p5'];
const KEPT_FULL = 'kept the 5 best of 4 abstract and 120 full-text passages';
const KEPT_CAPPED = 'kept the 5 best of 6 abstract and 300 full-text passages';
const KEPT_ABSTRACT = 'kept the 5 best of 6 abstract and 0 full-text passages';
const TOO_LARGE = 'full text skipped: the PDF is larger than 20 MB (reason code: too_large)';
const DROPPED = "the Judge's quote is not in the passages: quote dropped ('TEST words'; part 1 of 1 "
  + "not found in the passages: 'test words')";
const NO_QUOTE_LOWERED = "'supported' without a quote: confidence lowered";
const CONTRA_CHANGED = "'contradicted' without a real conflicting quote: changed to cannot tell";
const CRITIC_USED = 'critic: second round (cannot tell, and unused passages exist) with 3 new '
  + 'passages gave supported with a real quote (was cannot tell)';
const CRITIC_KEPT = 'critic: second round (low confidence) gave cannot tell without a real quote; '
  + 'kept the first answer';
const SEVERAL_NOTE = 'several citations in one sentence: the Judge should use only the part '
  + 'around this citation';
const NO_TEXT = 'no evidence text available: the Judge must say cannot tell';
const READ_124 = 'We read the abstract and the full text of the paper (124 pieces in all). The model '
  + 'was shown the 5 pieces closest to your sentence.';
const judged = (fields) => ({ number: 1, sentence: 'TEST-Net classifies cat images [1].',
  reference_text: '[1] TEST entry.', passages: FIVE, judge_passages: FIVE, reason: 'TEST reason',
  evidence_quote: '', notes: [KEPT_FULL], ...fields });
const partsOf = (item) => Object.fromEntries(cardParts(item).map(([key, , text]) => [key, text]));
const AI = "In our model's words: “TEST reason”";

check('parts: four, in order, with the agreed titles',
  cardParts(judged({ verdict: 'supported', confidence: 'high', ai_label: 'supported',
    evidence_quote: 'TEST quote' })).map(([, title]) => title).join('|')
    === 'What we read|Does the meaning match? (our model\'s reading)|Is the quoted evidence really in the paper? (our check)|What to do'
  && PART_TITLES.todo === 'What to do');
let p = partsOf(judged({ verdict: 'supported', confidence: 'high', ai_label: 'supported',
  evidence_quote: 'TEST quote' }));
check('SUPPORTED with a verified quote: the four parts',
  stampOf(judged({ verdict: 'supported', confidence: 'high' })).label === 'SUPPORTED'
  && p.read === READ_124 && p.meaning === `Yes. ${AI}`
  && p.evidence === 'Yes. This quote is in the paper\'s text: “TEST quote”.'
  && p.todo === TODO.supported
  && TODO.supported === 'Nothing needed. Open the paper if you want the full context.');
p = partsOf(judged({ verdict: 'supported', confidence: 'medium', ai_label: 'supported' }));
check('SUPPORTED without a quote: nothing verified, and it says so',
  p.evidence === EVIDENCE_NO_QUOTE && EVIDENCE_NO_QUOTE === 'The model gave no quote, so nothing was verified.'
  && p.todo === TODO.supportedNoQuote);
p = partsOf(judged({ verdict: 'supported', confidence: 'low', ai_label: 'supported',
  notes: [KEPT_CAPPED, DROPPED, NO_QUOTE_LOWERED] }));
check('PROBABLY SUPPORTED, quote dropped: evidence "No ...", no "not sure" (our rule lowered it), '
  + 'and the first 300 pieces of a long full text',
  stampOf(judged({ verdict: 'supported', confidence: 'low' })) === LOW_CONFIDENCE_STAMP
  && p.read === 'We read the abstract and the first 300 pieces of the full text (306 pieces in '
    + 'all). The model was shown the 5 pieces closest to your sentence.'
  && p.meaning === `Yes. ${AI}` && p.evidence === EVIDENCE_DROPPED
  && EVIDENCE_DROPPED === "No. The model quoted evidence that is not in the paper's text, so we do "
    + "not show it. The meaning above is the model's reading only."
  && p.todo === TODO.probably
  && TODO.probably === "Read the part of the paper that your sentence describes. The model's "
    + 'reading was not backed by a verified quote, or it was not sure.');
p = partsOf(judged({ verdict: 'supported', confidence: 'low', ai_label: 'supported',
  evidence_quote: 'TEST quote' }));
check('PROBABLY SUPPORTED, the model itself said low: "The model said it was not sure."',
  p.meaning === `Yes. ${AI} ${NOT_SURE}` && NOT_SURE === 'The model said it was not sure.'
  && p.evidence.startsWith('Yes. This quote is in the paper') && p.todo === TODO.probably);
p = partsOf(judged({ verdict: 'supported', confidence: 'low', ai_label: 'supported', reason: '',
  notes: ['Judge used the plain-text fallback', KEPT_FULL, NO_QUOTE_LOWERED] }));
check('PROBABLY SUPPORTED from the plain-text fallback: no explanation, and why it counts as not sure',
  p.meaning === `Yes. ${NO_REASON} ${FALLBACK_NOT_SURE}` && NO_REASON === 'The model gave no explanation.');
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'medium', ai_label: 'cannot tell',
  judge_passages: FIVE, notes: [TOO_LARGE, KEPT_ABSTRACT] }));
check('NEEDS A LOOK, abstract only: the counts and the real reason; evidence not applicable',
  stampOf({ verdict: 'cannot tell' }).label === 'NEEDS A LOOK'
  && p.read === 'We could only read the abstract (6 pieces). The full text was not available: '
    + 'its PDF is too large for us to read. The model was shown the 5 pieces closest to your sentence.'
  && p.meaning === `Not shown in what the model read. ${AI}`
  && p.evidence === EVIDENCE_NOT_APPLICABLE && p.todo === TODO.look
  && TODO.look === 'Check this sentence against the paper yourself.');
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'medium', passages: FIVE.slice(0, 4),
  judge_passages: FIVE.slice(0, 4), notes: [TOO_LARGE] }));
check('abstract only, every piece shown (no "kept" note): no "shown the closest" sentence',
  p.read === 'We could only read the abstract (4 pieces). The full text was not available: its '
    + 'PDF is too large for us to read.');
check('D8: "too little text" and "could not be read" have different words',
  partsOf(judged({ verdict: 'cannot tell', notes: ['full text could not be read (too little text '
    + 'in the PDF) (reason code: too_little_text)'] })).read.includes('its PDF gave too little text to use')
  && partsOf(judged({ verdict: 'cannot tell', notes: ['full text could not be read (PdfReadError) '
    + '(reason code: parse_failed)'] })).read.includes('its PDF could not be read'));
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'low', passages: [], judge_passages: [],
  reason: '', notes: ['the paper was found, but its text could not be fetched (a source may be '
    + 'rate limited)', NO_TEXT] }));
check('NEEDS A LOOK, no text at all: says so (with the busy source), the model was not asked',
  p.read === 'We could not get any text of this paper. The paper was found, but its text could not '
    + 'be fetched (a data source may have been busy).'
  && p.meaning === NO_TEXT_MEANING && p.evidence === EVIDENCE_NOT_APPLICABLE && p.todo === TODO.look
  && partsOf(judged({ verdict: 'cannot tell', passages: [], judge_passages: [],
    notes: ['no passages of the cited paper: cannot tell (no model call)'] })).read
    === 'We could not get any text of this paper.'
  && partsOf(judged({ verdict: 'cannot tell', passages: [], judge_passages: [], notes: [
    'full text not used: no open PDF link is known for this paper (reason code: no_pdf_link)',
    NO_TEXT] })).read === 'We could not get any text of this paper. There was no abstract, and no '
    + 'open full text is known for it.');
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'low', ai_label: 'contradicted',
  notes: [KEPT_FULL, CONTRA_CHANGED] }));
check("NEEDS A LOOK changed from 'contradicted' without a quote: what the model first said, and the rule",
  p.meaning === `Not shown in what the model read. ${AI} The model first answered 'contradicted'. Our `
    + "rules changed it because it said 'conflict' without a quote."
  && p.evidence === EVIDENCE_NOT_APPLICABLE);
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'low', ai_label: 'contradicted',
  notes: [KEPT_FULL, DROPPED, CONTRA_CHANGED] }));
check("changed from 'contradicted' because its quote was dropped",
  p.meaning.endsWith("The model first answered 'contradicted'. Our rules changed it because its "
    + 'quote was not found in the paper.') && p.evidence === EVIDENCE_DROPPED);
p = partsOf(judged({ verdict: 'cannot tell', confidence: 'low', ai_label: 'cannot tell' }));
check('NEEDS A LOOK where the model itself said low: "not sure" is added',
  p.meaning === `Not shown in what the model read. ${AI} ${NOT_SURE}`);
p = partsOf(judged({ verdict: 'contradicted', confidence: 'medium', ai_label: 'contradicted',
  evidence_quote: 'TEST conflicting words' }));
check('CONTRADICTED: the model view, the verified quote, what to do',
  stampOf({ verdict: 'contradicted' }).label === 'CONTRADICTED'
  && p.meaning === `The model says the paper conflicts with your sentence. ${AI}`
  && p.evidence === 'Yes. This quote is in the paper\'s text: “TEST conflicting words”.'
  && p.todo === TODO.contradicted
  && TODO.contradicted === 'Read the quote. If the paper really says this, change your sentence.');
p = partsOf(judged({ verdict: 'supported', confidence: 'high', retracted: true, ai_label: 'supported',
  evidence_quote: 'TEST quote' }));
check('RETRACTED with a support answer: same stamp as before, "do not rely on it"',
  stampOf({ verdict: 'supported', retracted: true }).label === 'RETRACTED' && p.todo === TODO.retracted);
const usedItem = judged({ verdict: 'supported', confidence: 'medium', ai_label: 'supported',
  evidence_quote: 'TEST quote', judge_passages: ['TEST n1', 'TEST n2', 'TEST n3'],
  passages: ['TEST n1', 'TEST n2', 'TEST n3'], notes: [KEPT_FULL, CRITIC_USED] });
check('Critic second answer used: the read part says which pieces the final answer came from',
  partsOf(usedItem).read === 'We read the abstract and the full text of the paper (124 pieces in '
    + 'all). The model was first shown the 5 pieces closest to your sentence. For a second look it got '
    + 'the next 3 pieces, and its final answer comes from those.'
  && judgePassages(usedItem).length === 3);
check('Critic second answer not used: the first answer stands, said once',
  partsOf(judged({ verdict: 'cannot tell', confidence: 'medium', notes: [KEPT_FULL, CRITIC_KEPT] }))
    .read === `${READ_124} A second look at more of the paper gave no verified quote, so the first `
    + 'answer stands.');
check('several citations in one sentence: said in the read part',
  partsOf(judged({ verdict: 'cannot tell', notes: [KEPT_FULL, SEVERAL_NOTE] })).read
    .endsWith('Your sentence cites several papers, so the model judged only the part around this citation.'));
check('a new report with an empty reason: "The model gave no explanation."',
  partsOf(judged({ verdict: 'cannot tell', confidence: 'medium', reason: '' })).meaning
    === `Not shown in what the model read. ${NO_REASON}`);
const oldReport = { number: 2, verdict: 'supported', confidence: 'high', evidence_quote: 'TEST quote',
  sentence: 'TEST claim [2].', reference_text: '[2] TEST.', passages: FIVE, notes: [KEPT_FULL] };
p = partsOf(oldReport);
check('an OLD report without reason, ai_label and judge_passages: parts 1, 3, 4 as usual, part 2 '
  + 'says it is old; the passages fall back to "passages"',
  p.meaning === OLD_REPORT_MEANING
  && OLD_REPORT_MEANING === 'This report was made before explanations were saved.'
  && p.read === READ_124 && p.evidence.startsWith('Yes.') && p.todo === TODO.supported
  && judgePassages(oldReport).length === 5);
check('cards that were not judged have no parts (they keep their Why line)',
  [{ verdict: 'could not verify' }, { verdict: 'not checked: table or fragment' },
    { status: 'error' }, { verdict: 'could not verify', retracted: true }]
    .every((item) => cardParts(item).length === 0));
check('the parts never claim meaning on their own: the only meaning words are the model\'s reason',
  [judged({ verdict: 'supported', confidence: 'high' }), judged({ verdict: 'cannot tell' }),
    judged({ verdict: 'contradicted', evidence_quote: 'q' })]
    .every((item) => partsOf(item).meaning.includes(AI)
      && !/supports your sentence|says what your sentence/.test(partsOf(item).read + partsOf(item).evidence)));
check('a judged card\'s Notes leave out what the parts already say (originals stay in Technical details)',
  cardNotes(judged({ verdict: 'supported', confidence: 'low', notes: [KEPT_FULL, DROPPED,
    NO_QUOTE_LOWERED, 'matched paper: year differs by more than one, or is unknown'] })).join('|')
    === PLAIN_YEAR
  && technicalLines({ notes: [KEPT_FULL, DROPPED] }).length === 2);
check('"We read the abstract." is still added on a card that was not judged',
  cardNotes({ verdict: 'could not verify', passages: FIVE, notes: [] })[0] === READ_ABSTRACT);

// Layout: parts 2 and 4 always visible, part 3 unless "Not applicable", part 1 under details.
const keysOf = (list) => list.map(([key]) => key).join('|');
let lay = partsLayout(judged({ verdict: 'supported', confidence: 'high', ai_label: 'supported',
  evidence_quote: 'TEST quote' }));
check('layout: a SUPPORTED card shows meaning, evidence and what to do; "what we read" is in the details',
  keysOf(lay.visible) === 'meaning|evidence|todo' && keysOf(lay.details) === 'read');
lay = partsLayout(judged({ verdict: 'cannot tell', confidence: 'low', ai_label: 'cannot tell' }));
check('layout: evidence "Not applicable" is not shown; meaning and what to do still are',
  partsOf(judged({ verdict: 'cannot tell', confidence: 'low', ai_label: 'cannot tell' })).evidence
    === EVIDENCE_NOT_APPLICABLE
  && keysOf(lay.visible) === 'meaning|todo' && keysOf(lay.details) === 'read');
check('layout: a card that was not judged has no parts in either place',
  [{ verdict: 'could not verify' }, { status: 'error' }].every((item) => {
    const l = partsLayout(item);
    return l.visible.length === 0 && l.details.length === 0;
  }));

// "Cited as": the marker as written in the draft.
check('Cited as: the bracket that holds the number (list, range), else the list number',
  citedAs({ sentence: 'TEST claim [5, 6].', reference_text: '[6] TEST.' }) === '[5, 6]'
  && citedAs({ sentence: 'TEST claim [3–7].', reference_text: '[6] TEST.' }) === '[3–7]'
  && citedAs({ sentence: 'TEST claim [1].', reference_text: '[6] TEST.' }) === '[6]');
check('Cited as: author-year in brackets or in the text; nothing made up when not found',
  citedAs({ sentence: 'TEST agents remember (Park et al., 2023).', reference_text: 'Park, J. S. '
    + '(2023). TEST.' }) === '(Park et al., 2023)'
  && citedAs({ sentence: 'Park and colleagues (2023) built a TEST town.', reference_text: 'Park, '
    + 'J. S. (2023). TEST.' }) === 'Park and colleagues (2023)'
  && citedAs({ sentence: 'A TEST claim.', reference_text: 'Park, J. S. (2023). TEST.' }) === '');

// D4-D7: one reason code, several cases: the card names the real one.
const cnv = (code, notes, extra = {}) => couldNotVerifyNote({ verdict: 'could not verify',
  unverified_reason: code, notes, ...extra });
check('D4: no reference entry vs no title in the entry',
  cnv('unreadable', ['no reference entry to look up']) === UNREADABLE_NO_ENTRY
  && cnv('unreadable', ['could not find a title in the reference entry']) === UNVERIFIED_NOTES.unreadable);
check('D5: "several papers fit" vs "sources disagree" (no longer the same words)',
  cnv('ambiguous', ['sources disagree: the DOI points to one paper (openalex), the title search '
    + 'finds another (crossref); none was taken']) === AMBIGUOUS_SOURCES_DISAGREE
  && cnv('ambiguous', ['ambiguous: 2 different papers fit (openalex)']) === UNVERIFIED_NOTES.ambiguous
  && !/several different papers/i.test(AMBIGUOUS_SOURCES_DISAGREE));
check('D7: DOI, arXiv ID (other paper / author), near title: each its own words',
  cnv('details_mismatch', ['the DOI in the entry points to a paper that does not match the '
    + 'reference well (openalex, score 0.4)']) === MISMATCH_DOI
  && cnv('details_mismatch', ["the arXiv ID in your reference belongs to a different paper "
    + "(0000.00001 is 'TEST' in arxiv)"]) === MISMATCH_ARXIV_OTHER
  && cnv('details_mismatch', ['the arXiv ID in your reference points to this paper, but the first '
    + "author in your reference does not fit (0000.00001 is 'TEST' in arxiv); please check the "
    + 'reference']) === MISMATCH_ARXIV_AUTHOR
  && cnv('details_mismatch', ["found a paper with this title in openalex ('TEST', 2020), but the "
    + 'year in the reference does not fit']) === MISMATCH_TITLE);
check('D6: some sources busy, others answered: both are said, with their names',
  cnv('rate_limited', ['matcher: semanticscholar: rate limit, gave up', "no paper in openalex, "
    + "crossref matches well enough (best score 0.3, needed 0.8; searched for: 'TEST')"])
    === SOME_SOURCES_BUSY('Semantic Scholar', 'OpenAlex, Crossref')
  && cnv('rate_limited', []) === UNVERIFIED_NOTES.rate_limited);
check('no card text says "settle"; "check" is no longer a noun in the notes',
  ![MODEL_BUSY_NOTE, ...Object.values(UNVERIFIED_NOTES), ...HOW_TO_READ.map(([, , t]) => t)]
    .some((text) => /settle|the check|support check|run the check/i.test(text)));

// The visible line for an arXiv ID that no source knew (any verdict).
check('a SUPPORTED card with the "arXiv ID not found in any source" note shows the visible line',
  idWarningLine({ verdict: 'supported', confidence: 'high', notes: [ID_NOTE] }) === ID_UNKNOWN_LINE
  && idWarningLine({ verdict: 'cannot tell', notes: ['TEST note', ID_NOTE] }) === ID_UNKNOWN_LINE);
check('a card without that note shows no such line',
  idWarningLine({ verdict: 'supported', confidence: 'high', notes: ['matched by the arXiv ID in '
    + 'the reference (0000.00001, openalex)'] }) === ''
  && idWarningLine({ verdict: 'supported', notes: [] }) === ''
  && idWarningLine({ verdict: 'could not verify' }) === '');
// The tab icon dot: one colour per job state, no dot when idle.
check('favicon dot: idle none, queued/running green, done blue, failed red',
  faviconDot('idle') === null && faviconDot('queued') === 'green'
  && faviconDot('running') === 'green' && faviconDot('done') === 'blue'
  && faviconDot('failed') === 'red' && faviconDot(undefined) === null);
// The last-resort abstract from Europe PMC is named on the card.
const PMC_NOTE = 'abstract from Europe PMC (no abstract or full text from the other sources)';
const pmcItem = judged({ verdict: 'cannot tell', ai_label: 'cannot tell', notes: [
  'full text not used: no open PDF link is known for this paper (reason code: no_pdf_link)',
  PMC_NOTE] });
check('Europe PMC: part 1 says "We read the abstract (from Europe PMC).", said once',
  partsOf(pmcItem).read.startsWith('We read the abstract (from Europe PMC). The full text was not ')
  && !cardNotes(pmcItem).some((line) => line.includes('Europe PMC'))
  && plainNote(PMC_NOTE) === 'We read the abstract (from Europe PMC).');
check('Europe PMC: on a card that was not judged the note is shown, without a second "abstract" line',
  cardNotes({ verdict: 'could not verify', passages: FIVE, notes: [PMC_NOTE] }).join('|')
    === 'We read the abstract (from Europe PMC).');
// "Only partly shown": a cannot-tell answer with a quote that is in the paper.
check('partly shown: cannot tell WITH a verified quote says so; without a quote it does not',
  partsOf(judged({ verdict: 'cannot tell', ai_label: 'cannot tell', evidence_quote: 'TEST quote' }))
    .meaning.startsWith('Only partly shown in what the model read. ')
  && partsOf(judged({ verdict: 'cannot tell', ai_label: 'cannot tell' }))
    .meaning.startsWith('Not shown in what the model read. ')
  && partsOf(judged({ verdict: 'supported', confidence: 'high', evidence_quote: 'TEST quote' }))
    .meaning.startsWith('Yes. '));
// The paper's short name, only for a sentence with several citations.
const MANY = ['several citations in one sentence: the Judge should use only the part around this citation'];
const named = (authors, notes = MANY, extra = {}) => shortPaperName({ notes,
  matched_paper: { title: 'TEST title', year: 2020, authors, ...extra } });
check('short paper name: one, two and many authors, particles, comma form',
  named(['Anna Smith']) === 'Smith (2020)'
  && named(['Anna Smith', 'Bob Lee']) === 'Smith and Lee (2020)'
  && named(['Hans Van Dongen', 'B', 'C']) === 'Van Dongen et al. (2020)'
  && named(['Smith, Anna']) === 'Smith (2020)');
check('short paper name: none for one citation or no paper; the title when there are no authors',
  named(['Anna Smith'], []) === '' && shortPaperName({ notes: MANY }) === ''
  && named([], MANY, { title: 'One two three four five six seven', year: null })
    === 'One two three four five six …');
console.log(failed === 0 ? '\nALL PASSED' : `\n${failed} FAILED`);
process.exit(failed === 0 ? 0 : 1);
