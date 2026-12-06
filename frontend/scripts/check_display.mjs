// Offline checks of the display rules in src/components/citecheck/verdicts.js
// (no browser, no server). Run from frontend/:
//   node scripts/check_display.mjs
import {
  HOW_TO_READ, HOW_TO_READ_TITLE, LOW_CONFIDENCE_NOTE, LOW_CONFIDENCE_STAMP, lowConfidenceNote, NOT_CHECKED_ARXIV, NOT_CHECKED_NO_DOI, NOT_CHECKED_OTHER_DOI,
  STAMPS, filterButtons, filterKey, isLowConfidenceSupport, retractionText, stampOf,
  budgetWarning, checkRestFrom, checkRestWarning, runCostLine, skippedText,
  stopSummaryLines, summarySentence, whyLine,
  COULD_NOT_VERIFY_NOTE, MODEL_BUSY_NOTE, UNVERIFIED_NOTES, couldNotVerifyNote,
} from '../src/components/citecheck/verdicts.js';
import {
  AGENTS, NO_DETAIL, STATE_ICONS, TIP_NOW, TIP_WHAT, activeText, agentInfo, countText, detailLine,
  hasAgentPanel, panelTitle, stateWord,
} from '../src/components/citecheck/agents.js';
import {
  PLAIN_ARXIV, PLAIN_NO_DOI, PLAIN_NOT_CLOSE, PLAIN_QUOTE_DROPPED_LESS_SURE, PLAIN_SECOND_LOOK,
  PLAIN_YEAR, plainNote, plainNotes, showConfidence, technicalLines, PLAIN_ID_UNKNOWN,
  NEXT_ABSTRACT_ONLY, NEXT_DEFAULT, NEXT_NO_QUOTE, NEXT_NO_TEXT, NEXT_SEVERAL, nextStepSentence,
  READ_ABSTRACT, cardNotes, ID_UNKNOWN_LINE, idWarningLine,
} from '../src/components/citecheck/plainNotes.js';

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

// Plain-words task (was F2 point 7, six stamps): "What the words mean", eight lines.
check('"What the words mean": eight lines in this order, with the agreed meanings',
  HOW_TO_READ_TITLE === 'What the words mean'
  && HOW_TO_READ.map(([, l]) => l).join('|')
    === 'SUPPORTED|PROBABLY SUPPORTED|NEEDS A LOOK|COULD NOT VERIFY|CONTRADICTED|RETRACTED|'
    + 'SKIPPED|Retraction: not checked'
  && HOW_TO_READ[2][2] === 'The paper is real and found, but our check could not settle it. '
    + 'It does not mean the citation is wrong.'
  && HOW_TO_READ[3][2] === 'We could not confirm the paper (the card says why). It may still be real.'
  && HOW_TO_READ[4][2] === 'The paper seems to say the opposite.'
  && HOW_TO_READ[5][2] === 'The paper was withdrawn. Do not rely on it.'
  && HOW_TO_READ[6][2] === 'Not checked: table text, a book or other non-paper source, or too many citations in one run.'
  && HOW_TO_READ[7][2] === 'We have no retraction data for this paper. This is not the same as fine.');
check('Why line: "the verdict has low confidence" -> "We could not fully confirm it."',
  whyLine({ review_reason: 'the verdict has low confidence' }) === 'Why: We could not fully confirm it.'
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
  && PLAIN_QUOTE_DROPPED_LESS_SURE === "The AI's quote could not be found in the paper's text, "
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
check('low confidence: PROBABLY SUPPORTED and the agreed sentence (no quote)',
  LOW_CONFIDENCE_NOTE === 'Probably supported. We could not show an exact quote, so please '
    + 'read the paper.'
  && lowConfidenceNote({ evidence_quote: '' }) === LOW_CONFIDENCE_NOTE
  && lowConfidenceNote({ evidence_quote: 'TEST quote' }) !== LOW_CONFIDENCE_NOTE);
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

// One plain sentence under the stamp: only NEEDS A LOOK and PROBABLY SUPPORTED,
// chosen from the backend's own notes (TEST notes in the backend's wording).
const look = (notes) => ({ verdict: 'cannot tell', confidence: 'low', notes });
// PROBABLY SUPPORTED WITH a quote (without one, the card already says "We could not
// show an exact quote" and gets no next-step sentence; see the check further down).
const probably = (notes) => ({ verdict: 'supported', confidence: 'low', evidence_quote: 'TEST quote', notes });
const SEVERAL_NOTE = 'several citations in one sentence: the Judge should use only the part '
  + 'around this citation';
const TOO_LARGE = 'full text skipped: the PDF is larger than 20 MB (reason code: too_large)';
const ABSTRACT_ONLY_KEPT = 'kept the 5 best of 6 abstract and 0 full-text passages';
check('next step: no text at all, with the reason (busy source, or the full-text reason)',
  nextStepSentence(look(['the paper was found, but its text could not be fetched (a source may '
    + 'be rate limited)', 'no evidence text available: the Judge must say cannot tell']))
    === NEXT_NO_TEXT('a data source may have been busy')
  && nextStepSentence(look(['full text not used: no open PDF link is known for this paper '
    + '(reason code: no_pdf_link)', 'no evidence text available: the Judge must say cannot tell']))
    === NEXT_NO_TEXT('no abstract, and no open full text is known for it')
  && nextStepSentence(look(['no passages of the cited paper: cannot tell (no model call)']))
    === NEXT_NO_TEXT('no abstract and no open full text'));
check('next step: the AI quote could not be shown (dropped, missing, or contradicted without one)',
  nextStepSentence(look(["the Judge's quote is not in the passages: quote dropped ('TEST')",
    SEVERAL_NOTE])) === NEXT_NO_QUOTE
  && nextStepSentence(look(["'supported' without a quote: confidence lowered"])) === NEXT_NO_QUOTE
  && nextStepSentence(look(["'contradicted' without a real conflicting quote: changed to cannot "
    + 'tell'])) === NEXT_NO_QUOTE);
check('next step: several citations in one sentence',
  nextStepSentence(look([SEVERAL_NOTE, TOO_LARGE])) === NEXT_SEVERAL);
check('next step: only the abstract was readable, and why (new code and older wording)',
  nextStepSentence(look([TOO_LARGE, ABSTRACT_ONLY_KEPT]))
    === NEXT_ABSTRACT_ONLY('its PDF is too large for us to read')
  && nextStepSentence(look(['full text could not be downloaded (HTTP 403)']))
    === NEXT_ABSTRACT_ONLY('its PDF could not be downloaded')
  && nextStepSentence(look(['full text could not be read (too little text in the PDF) (reason '
    + 'code: too_little_text)'])) === NEXT_ABSTRACT_ONLY('its PDF could not be read'));
check('next step: otherwise the plain default (full text WAS read, or no known note)',
  nextStepSentence(look(['kept the 5 best of 4 abstract and 120 full-text passages'])) === NEXT_DEFAULT
  && nextStepSentence(look([])) === NEXT_DEFAULT
  && nextStepSentence(probably(['openalex has 2 versions of this paper; used the one that fits '
    + 'the reference best'])) === NEXT_DEFAULT);
check('next step: no sentence on other badges (supported, contradicted, retracted, skipped, '
  + 'could not verify)',
  [{ verdict: 'supported', confidence: 'high', notes: [SEVERAL_NOTE] },
    { verdict: 'supported', confidence: 'medium', notes: [] },
    { verdict: 'contradicted', confidence: 'high', notes: [] },
    { verdict: 'cannot tell', retracted: true, notes: [] },
    { verdict: 'not checked: table or fragment', notes: [] },
    { verdict: 'could not verify', notes: [] }].every((item) => nextStepSentence(item) === ''));
check('next step: the technical details are unchanged (every original note, as written)',
  technicalLines({ notes: [TOO_LARGE, SEVERAL_NOTE] }).join('|') === `${TOO_LARGE}|${SEVERAL_NOTE}`);

// Option 1: the card's passages decide between "abstract only" and "no text at all".
const FOUR = ['TEST passage 1', 'TEST passage 2', 'TEST passage 3', 'TEST passage 4'];
const agentBenchStyle = { verdict: 'cannot tell', confidence: 'low', passages: FOUR, notes: [TOO_LARGE] };
check('AgentBench-style (4 abstract passages, too_large, NO kept line): abstract-only sentence '
  + 'and "We read the abstract." in the Notes',
  nextStepSentence(agentBenchStyle) === NEXT_ABSTRACT_ONLY('its PDF is too large for us to read')
  && cardNotes(agentBenchStyle)[0] === READ_ABSTRACT
  && cardNotes(agentBenchStyle).filter((line) => line === READ_ABSTRACT).length === 1);
const osWorldStyle = { verdict: 'cannot tell', confidence: 'low', passages: FOUR.concat(['TEST 5']),
  notes: [TOO_LARGE, ABSTRACT_ONLY_KEPT] };
check('OSWorld-style (kept 5 of 6 abstract and 0 full text + too_large): abstract-only sentence, '
  + 'and "We read the abstract." only once (from the kept line)',
  nextStepSentence(osWorldStyle) === NEXT_ABSTRACT_ONLY('its PDF is too large for us to read')
  && cardNotes(osWorldStyle).filter((line) => line === READ_ABSTRACT).length === 1);
const noTextStyle = { verdict: 'cannot tell', confidence: 'low', passages: [],
  notes: [TOO_LARGE, 'no evidence text available: the Judge must say cannot tell'] };
check('no passages + "no evidence text available": the no-text sentence, and no "We read the '
  + 'abstract." line',
  nextStepSentence(noTextStyle) === NEXT_NO_TEXT('no abstract, and its PDF is too large for us to read')
  && !cardNotes(noTextStyle).includes(READ_ABSTRACT)
  && nextStepSentence({ verdict: 'cannot tell', passages: [], notes: [] })
    === NEXT_NO_TEXT('no abstract and no open full text'));
check('PROBABLY SUPPORTED that already shows "We could not show an exact quote": no second sentence',
  nextStepSentence({ verdict: 'supported', confidence: 'low', evidence_quote: '', passages: FOUR,
    notes: [TOO_LARGE, "'supported' without a quote: confidence lowered"] }) === ''
  && lowConfidenceNote({ evidence_quote: '' }) === LOW_CONFIDENCE_NOTE
  && nextStepSentence({ verdict: 'supported', confidence: 'low', evidence_quote: 'TEST quote',
    passages: FOUR, notes: [TOO_LARGE] }) === NEXT_ABSTRACT_ONLY('its PDF is too large for us to read'));
check('"We read the abstract." is not added when full text was read or the text came from the '
  + 'full text only',
  !cardNotes({ passages: FOUR, notes: ['kept the 5 best of 4 abstract and 120 full-text passages'] })
    .includes(READ_ABSTRACT)
  && !cardNotes({ passages: FOUR, notes: ['no abstract: evidence from the full text only'] })
    .includes(READ_ABSTRACT)
  && !cardNotes({ notes: [TOO_LARGE] }).includes(READ_ABSTRACT));   // older report: no passages field
// The visible line for an arXiv ID that no source knew (any verdict).
check('a SUPPORTED card with the "arXiv ID not found in any source" note shows the visible line',
  idWarningLine({ verdict: 'supported', confidence: 'high', notes: [ID_NOTE] }) === ID_UNKNOWN_LINE
  && idWarningLine({ verdict: 'cannot tell', notes: ['TEST note', ID_NOTE] }) === ID_UNKNOWN_LINE);
check('a card without that note shows no such line',
  idWarningLine({ verdict: 'supported', confidence: 'high', notes: ['matched by the arXiv ID in '
    + 'the reference (0000.00001, openalex)'] }) === ''
  && idWarningLine({ verdict: 'supported', notes: [] }) === ''
  && idWarningLine({ verdict: 'could not verify' }) === '');
console.log(failed === 0 ? '\nALL PASSED' : `\n${failed} FAILED`);
process.exit(failed === 0 ? 0 : 1);
