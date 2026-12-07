// The words and stamp styles on screen (docs/FRONTEND_DESIGN.md, "Stamp Desk").
// The INTERNAL verdict values from the backend (for example "cannot tell") do not
// change; only what the user reads does.
import {
  PLAIN_ARXIV, PLAIN_NO_DOI, PLAIN_OTHER_DOI, fullTextWhy, hadNoText, judgePassages, lowerNotes,
  plainNote, plainReviewReason, plainSkipReason, readCounts, secondLook,
} from './plainNotes.js';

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

// The note under a COULD NOT VERIFY stamp (F2 point 2). Kept for older reports
// without a reason code.
export const COULD_NOT_VERIFY_NOTE = 'We could not match this reference to a paper. The paper '
  + 'may be real: please check the reference. A data source may also have been rate limited '
  + '(see the notes).';

// C7: the note for each reason code from the backend (item.unverified_reason).
// A parse failure, a busy source or a book never says "no matching paper".
export const UNVERIFIED_NOTES = {
  unreadable: 'We could not read a title or an ID in this reference, so we could not look it '
    + 'up. Please check how the reference is written.',
  not_found: 'We searched every source and found no paper that matches this reference. The '
    + 'paper may still be real: please check the reference.',
  details_mismatch: 'We found a paper that looks like this one, but the author, year or ID in '
    + 'your reference does not fit it. Please check the reference.',
  ambiguous: 'Several different papers fit this reference about equally well, so we did not '
    + 'pick one.',
  rate_limited: 'A data source was busy (rate limited) or could not be reached, so the search '
    + 'could not finish. This does not mean the paper is missing: please try again later.',
};
export const MODEL_BUSY_NOTE = 'We found the paper, but our model was busy (rate limited), '
  + 'so it could not judge this sentence. Please try again later.';

// One reason code can stand for several cases (D4, D5, D6, D7). The Matcher's own
// note tells them apart, so the card names the real case.
export const UNREADABLE_NO_ENTRY = 'We could not find this source in your reference list, so '
  + 'there was nothing to look up.';
export const AMBIGUOUS_SOURCES_DISAGREE = 'Two sources pointed to different papers for this '
  + 'reference (one by its DOI, one by its title), so we did not pick one. Please check the '
  + 'reference.';
export const MISMATCH_DOI = 'The DOI in your reference belongs to a paper that does not fit the '
  + 'rest of your reference. Please check the DOI.';
export const MISMATCH_ARXIV_OTHER = 'The arXiv ID in your reference belongs to a different paper. '
  + 'Please check the ID.';
export const MISMATCH_ARXIV_AUTHOR = 'The arXiv ID in your reference points to a paper with this '
  + 'title, but the first author in your reference does not fit it. Please check the reference.';
export const MISMATCH_TITLE = 'We found a paper with this title, but the first author or the '
  + 'year in your reference does not fit it. Please check the reference.';
const SOURCE_WORDS = {
  openalex: 'OpenAlex', crossref: 'Crossref', semanticscholar: 'Semantic Scholar', arxiv: 'arXiv',
};
export const SOME_SOURCES_BUSY = (busy, answered) => `Some data sources were busy or could not `
  + `be reached (${busy}), so the search was not complete. The sources that did answer `
  + `(${answered}) found no matching paper. Please try again later.`;

function sourceList(names) {
  return [...new Set(names)].map((name) => SOURCE_WORDS[name] || name).join(', ');
}

export function couldNotVerifyNote(item) {
  if (item.unverified_reason === 'rate_limited' && item.matched_paper) return MODEL_BUSY_NOTE;
  const notes = lowerNotes(item);
  const has = (start) => notes.some((note) => note.startsWith(start));
  if (item.unverified_reason === 'unreadable' && has('no reference entry')) return UNREADABLE_NO_ENTRY;
  if (item.unverified_reason === 'ambiguous' && has('sources disagree')) return AMBIGUOUS_SOURCES_DISAGREE;
  if (item.unverified_reason === 'details_mismatch') {
    if (has('the doi in the entry points to a paper that does not match')) return MISMATCH_DOI;
    if (has('the arxiv id in your reference belongs to a different paper')) return MISMATCH_ARXIV_OTHER;
    if (has('the arxiv id in your reference points to this paper, but the first author')) {
      return MISMATCH_ARXIV_AUTHOR;
    }
    if (has('found a paper with this title')) return MISMATCH_TITLE;
  }
  if (item.unverified_reason === 'rate_limited') {
    // D6: busy sources, but others DID answer and found nothing: say both.
    const busy = notes.map((n) => n.match(/^matcher: (\w+): /)).filter(Boolean).map((m) => m[1]);
    const searched = notes.map((n) => n.match(/^no paper in (.+?) matches well enough/)).find(Boolean);
    if (busy.length > 0 && searched) {
      return SOME_SOURCES_BUSY(sourceList(busy), sourceList(searched[1].split(', ')));
    }
  }
  return UNVERIFIED_NOTES[item.unverified_reason] || COULD_NOT_VERIFY_NOTE;
}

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
// Plain-words task: the badge says PROBABLY SUPPORTED, and the card explains it.
export const LOW_CONFIDENCE_STAMP = { label: 'PROBABLY SUPPORTED', css: 'supported' };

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

// ---- The explanation of a JUDGED card (supported / contradicted / cannot tell) in
// four labelled parts. Parts 1, 3 and 4 state only facts from the report (the
// backend's notes and fields, with the real numbers). Part 2 is our model's reading:
// the only words about MEANING are the model's own reason, shown as its words.
// Display only: no stamp or verdict changes here (stampOf above is unchanged).
export const PART_TITLES = {
  read: 'What we read',
  meaning: "Does the meaning match? (our model's reading)",
  evidence: 'Is the quoted evidence really in the paper? (our check)',
  todo: 'What to do',
};
export const OLD_REPORT_MEANING = 'This report was made before explanations were saved.';
export const NO_TEXT_MEANING = 'The model was not asked, because there was no text to give it.';
export const NO_REASON = 'The model gave no explanation.';
export const NOT_SURE = 'The model said it was not sure.';
export const FALLBACK_NOT_SURE = "The model's answer could only be read from plain text, so we count "
  + 'it as not sure.';
export const EVIDENCE_DROPPED = "No. The model quoted evidence that is not in the paper's text, so "
  + "we do not show it. The meaning above is the model's reading only.";
export const EVIDENCE_NO_QUOTE = 'The model gave no quote, so nothing was verified.';
export const EVIDENCE_NOT_APPLICABLE = 'Not applicable.';
export const TODO = {
  supported: 'Nothing needed. Open the paper if you want the full context.',
  supportedNoQuote: "Read the part of the paper that your sentence describes. The model's reading "
    + 'was not backed by a verified quote.',
  probably: "Read the part of the paper that your sentence describes. The model's reading was not "
    + 'backed by a verified quote, or it was not sure.',
  look: 'Check this sentence against the paper yourself.',
  contradicted: 'Read the quote. If the paper really says this, change your sentence.',
  retracted: 'The paper was retracted. Do not rely on it.',
};
const MEANING_LEAD = {
  supported: 'Yes. ',
  'cannot tell': 'Not shown in what the model read. ',
  contradicted: 'The model says the paper conflicts with your sentence. ',
};
// "cannot tell" with a quote that IS in the paper: something was found, not all of it.
const PARTLY_LEAD = 'Only partly shown in what the model read. ';
const MAX_FULLTEXT_PIECES = 300;   // the Retriever uses at most the first 300 full-text pieces

function pieces(count) {
  return `${count} piece${count === 1 ? '' : 's'}`;
}

export function hasCardParts(item) {
  return ['supported', 'contradicted', 'cannot tell'].includes(item.verdict);
}

// Part 1: what text there was, how much, and what the model was shown.
export function whatWeRead(item) {
  const notes = lowerNotes(item);
  const has = (start) => notes.some((note) => note.startsWith(start));
  const why = fullTextWhy(notes);
  if (hadNoText(item)) {
    if (has('the paper was found, but its text could not be fetched')) {
      return 'We could not get any text of this paper. The paper was found, but its text could '
        + 'not be fetched (a data source may have been busy).';
    }
    if (why) return `We could not get any text of this paper. There was no abstract, and ${why}.`;
    return 'We could not get any text of this paper.';
  }
  const counts = readCounts(notes);
  const shown = judgePassages(item).length;
  const second = secondLook(notes);
  let text;
  let leftOut = true;   // false when the model was shown every piece
  if (counts && counts.full > 0) {
    const total = counts.abstract + counts.full;
    const full = counts.full >= MAX_FULLTEXT_PIECES
      ? `the first ${counts.full} pieces of the full text` : 'the full text of the paper';
    text = counts.abstract > 0
      ? `We read the abstract and ${full} (${total} pieces in all).`
      : `We read ${full} (${pieces(total)}); no abstract was available.`;
  } else if (has('no abstract: evidence from the full text only')) {
    text = 'We read the full text of the paper; no abstract was available.';
  } else {
    // Abstract only. Without a "kept the ..." note every abstract piece was shown.
    const abstract = counts ? counts.abstract : shown;
    leftOut = Boolean(counts) && counts.kept < counts.abstract;
    const start = has('abstract from europe pmc')   // the Retriever's last resort
      ? 'We read the abstract (from Europe PMC).'
      : `We could only read the abstract (${pieces(abstract)}).`;
    text = `${start} The full text was not available: ${why || 'no reason was recorded'}.`;
  }
  if (second && second.used) {
    const first = counts ? `the ${pieces(counts.kept)}` : 'the pieces';
    text += ` The model was first shown ${first} closest to your sentence. For a second look it got `
      + `the next ${pieces(second.extra)}, and its final answer comes from those.`;
  } else if (leftOut && shown > 0) {
    text += ` The model was shown the ${pieces(shown)} closest to your sentence.`;
  }
  if (second && second.used === false) {
    text += ' A second look at more of the paper gave no verified quote, so the first answer stands.';
  }
  if (has('several citations in one sentence')) {
    text += ' Your sentence cites several papers, so the model judged only the part around this citation.';
  }
  return text;
}

// Part 2: our model's reading, in its own words.
export function meaningPart(item) {
  if (hadNoText(item)) return NO_TEXT_MEANING;
  if (!('reason' in item)) return OLD_REPORT_MEANING;   // an older saved report
  const notes = lowerNotes(item);
  const has = (start) => notes.some((note) => note.startsWith(start));
  const partly = item.verdict === 'cannot tell' && Boolean(item.evidence_quote);
  const parts = [(partly ? PARTLY_LEAD : MEANING_LEAD[item.verdict]) + (item.reason
    ? `In our model's words: “${item.reason}”` : NO_REASON)];
  if (item.ai_label && item.ai_label !== item.verdict) {
    const rule = has("the judge's quote is not in the passages")
      ? 'its quote was not found in the paper' : "it said 'conflict' without a quote";
    parts.push(`The model first answered '${item.ai_label}'. Our rules changed it because ${rule}.`);
  }
  if (item.confidence === 'low') {
    // Only when the model itself said "low": our rules also lower the confidence
    // (a dropped or missing quote, a changed answer), and Part 3 says that.
    const ruleLowered = has("the judge's quote is not in the passages")
      || has("'supported' without a quote") || has("'contradicted' without a real conflicting quote");
    if (has('judge used the plain-text fallback')) parts.push(FALLBACK_NOT_SURE);
    else if (!ruleLowered) parts.push(NOT_SURE);
  }
  return parts.join(' ');
}

// Part 3: is the quote really in the paper's text?
export function evidencePart(item) {
  if (item.evidence_quote) return `Yes. This quote is in the paper's text: “${item.evidence_quote}”.`;
  if (lowerNotes(item).some((note) => note.startsWith("the judge's quote is not in the passages"))) {
    return EVIDENCE_DROPPED;
  }
  if (item.verdict === 'supported' && !hadNoText(item)) return EVIDENCE_NO_QUOTE;
  return EVIDENCE_NOT_APPLICABLE;
}

// Part 4: what to do, by the card's stamp (stampOf decides the stamp).
export function todoPart(item) {
  const stamp = stampOf(item);
  if (stamp === RETRACTED_STAMP) return TODO.retracted;
  if (stamp === LOW_CONFIDENCE_STAMP) return TODO.probably;
  if (item.verdict === 'contradicted') return TODO.contradicted;
  if (item.verdict === 'supported') return item.evidence_quote ? TODO.supported : TODO.supportedNoQuote;
  return TODO.look;
}

// All four, in order: [key, title, text]. [] for a card that was not judged.
export function cardParts(item) {
  if (!hasCardParts(item)) return [];
  return [
    ['read', PART_TITLES.read, whatWeRead(item)],
    ['meaning', PART_TITLES.meaning, meaningPart(item)],
    ['evidence', PART_TITLES.evidence, evidencePart(item)],
    ['todo', PART_TITLES.todo, todoPart(item)],
  ];
}

// Where each part goes on the card: always visible = the meaning (part 2) and what
// to do (part 4), plus the evidence (part 3) when it is not "Not applicable".
// Under "Show details" = what we read (part 1). Returns { visible, details }.
export function partsLayout(item) {
  const parts = cardParts(item);
  const visible = parts.filter(([key, , text]) => key === 'meaning' || key === 'todo'
    || (key === 'evidence' && text !== EVIDENCE_NOT_APPLICABLE));
  const details = parts.filter(([key]) => key === 'read');
  return { visible, details };
}

// F2 point 6: the retraction line in plain words. null = nothing to show here
// (a retracted paper is shown in the note box; no matched paper = no line).
// Plain-words task: the same sentences as the plain notes (plainNotes.js), so the
// card can show each one once.
export const NOT_CHECKED_ARXIV = PLAIN_ARXIV;
export const NOT_CHECKED_OTHER_DOI = PLAIN_OTHER_DOI;
export const NOT_CHECKED_NO_DOI = PLAIN_NO_DOI;
// The two retraction notes that have their own sentence. An arXiv preprint is told
// apart by its DOI (10.48550/arxiv...), not by the words "for example an arXiv DOI",
// which the backend writes for every DOI that Crossref does not know.
const RETRACTION_NOTE = /^retraction not checked: (the doi \S+ is not registered with crossref|the matched paper has no doi)/i;

export function retractionText(item) {
  if (item.retracted === true) return null;
  if (item.retracted === false) return 'Retraction: not retracted';
  if (!item.matched_paper) return null;
  const note = (item.notes || []).find((n) => RETRACTION_NOTE.test(n));
  return note ? plainNote(note) : 'Retraction: not checked';
}

// Plain-words task: the "What the words mean" box (was "How to read this"), eight
// lines: [badge style or "" for plain words, label, meaning].
// One plain line per stamp (the words follow the stamp rules in stampOf), after one
// first line that says what "our model" means.
export const HOW_TO_READ_TITLE = 'What the words mean';
export const HOW_TO_READ_INTRO = 'Our model is the AI language model that Citevera uses to read '
  + 'the paper. It has nothing to do with any AI tool you used to write your draft.';
export const HOW_TO_READ = [
  ['supported', 'SUPPORTED', 'Our model says the paper supports your sentence. Any quote it gave '
    + "is in the paper's text."],
  ['supported', 'PROBABLY SUPPORTED', 'Our model says it is supported, but our quote check failed '
    + '(or it gave no quote), or the model said it was not sure.'],
  ['look', 'NEEDS A LOOK', 'Our model could not confirm your sentence from the text we could get '
    + '(or there was no text). It does not mean the citation is wrong.'],
  ['nomatch', 'COULD NOT VERIFY', 'We could not match the reference to one paper (the card says '
    + 'why). The paper may still be real.'],
  ['contradicted', 'CONTRADICTED', "Our model says the paper conflicts with your sentence, and the "
    + "quote it gave is in the paper's text."],
  ['retracted', 'RETRACTED', 'The paper was retracted (withdrawn). Do not rely on it.'],
  ['skipped', 'SKIPPED', 'Not looked at: table text, a book or other non-paper source, the '
    + 'per-run limit, the request budget, or done in an earlier run.'],
  ['nomatch', 'ERROR', 'Something went wrong for this citation (for example, no data source '
    + 'could be reached). Try again later.'],
  ['', 'Retraction: not checked', 'We have no retraction data for this paper. This is not the '
    + 'same as fine.'],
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
  // Part D: the ones skipped on purpose (earlier run) are named apart.
  const earlier = counts.skipped_earlier ?? 0;
  const earlierNote = earlier > 0 ? ` (${earlier} already checked in an earlier run)` : '';
  return `${total} citation${total === 1 ? '' : 's'} checked: `
    + `${counts.need_attention ?? 0} need attention, ${counts.look_fine ?? 0} look fine`
    + `${skipped > 0 ? `, ${skipped} skipped${earlierNote}` : ''}.`;
}

// F3: the "Why: ..." line of a compact card (the backend's review reason).
export function whyLine(item) {
  // Part E wording fix: the card's badge already says SKIPPED, so a reason like
  // "skipped: already checked ..." is shown without its "skipped:" start.
  // Plain-words task: no Finder counts in the line (plainReviewReason).
  const reason = plainReviewReason((item.review_reason || '').trim().replace(/^skipped:\s*/i, ''));
  if (!reason) return '';
  const text = reason.charAt(0).toUpperCase() + reason.slice(1);
  return `Why: ${/[.!?]$/.test(text) ? text : `${text}.`}`;
}

// Long drafts, Part C: the "where we stopped" block, from the backend's
// report.stop_summary (null when nothing was skipped by the limit or the budget).
// Citation numbers only: pasted text has no pages.
export const SKIP_REASON_WORDS = {
  cap: 'per-run limit',
  budget: 'request budget reached',
};

function plural(count, word) {
  return `${count} ${word}${count === 1 ? '' : 's'}`;
}

// The lines of the block: [earlier, range, reason, last checked] (empty ones are
// left out). Part D: "started_at" is the first citation this run checked (1 when
// "start from" was not used; older reports do not have it).
export function stopSummaryLines(stop) {
  if (!stop) return [];
  const start = stop.started_at ?? 1;
  let earlier = '';
  if (start === 2) {
    earlier = 'Citation 1 was skipped on purpose (already checked in an earlier run).';
  } else if (start > 2) {
    earlier = `Citations 1 to ${start - 1} were skipped on purpose `
      + '(already checked in an earlier run).';
  }
  const n = stop.checked_to;
  // Part E wording fix: when only ONE citation was checked and it is also the
  // last checked one, say it once: 'Checked citation 5 ("TEST five").'
  const lastIsOnly = n > 0 && n === start && stop.last_checked
    && stop.last_checked.number === n;
  let checked = 'No citations were checked.';
  if (lastIsOnly) checked = `Checked citation ${n} ("${stop.last_checked.start}").`;
  else if (n > 0) checked = n === start ? `Checked citation ${n}.` : `Checked citations ${start} to ${n}.`;
  let notChecked = '';
  if (stop.skipped_count > 0 && !stop.one_block) {
    // A gap (parallel budget stop): list the numbers instead of a range.
    notChecked = ` Not checked: ${plural(stop.skipped_count, 'citation')} `
      + `(numbers ${stop.skipped_numbers.join(', ')}).`;
  } else if (stop.skipped_count === 1) {
    notChecked = ` Not checked: citation ${stop.skipped_from} (1 citation).`;
  } else if (stop.skipped_count > 1) {
    notChecked = ` Not checked: ${stop.skipped_from} to ${stop.total} `
      + `(${stop.skipped_count} citations).`;
  }
  const reasons = (stop.reasons || []).map((r) => SKIP_REASON_WORDS[r] || r);
  const reason = reasons.length > 0 ? `Reason: ${reasons.join(' and ')}.` : '';
  const last = stop.last_checked && !lastIsOnly
    ? `Last checked: citation ${stop.last_checked.number}, "${stop.last_checked.start}"`
    : '';
  return [earlier, `${checked}${notChecked}`, reason, last].filter(Boolean);
}

// Part D: the citation the "Check the rest" button starts from, or null when
// nothing was cut at the end (by the per-run limit or the request budget).
export function checkRestFrom(stop) {
  return stop && stop.skipped_count > 0 ? stop.skipped_from : null;
}

export function checkRestWarning(from) {
  return `Starts at citation ${from}. Citations before it will show as skipped in the new `
    + 'results, so keep the earlier results page or a screenshot.';
}

// The text after "Skipped:" on a SKIPPED card. Part D: "earlier" skips have their
// own words (not the table text, not "request budget reached").
export function skippedText(item) {
  const reason = item.not_checkable_reason || '';
  if (item.skip_reason === 'earlier') return 'already checked in an earlier run.';
  // C6: a book or other non-paper source (not table text, not "no matching paper").
  if (item.unverified_reason === 'book') {
    return 'this is a book or other non-paper source. Paper databases cannot check it, so '
      + 'please check it yourself.';
  }
  // Over the per-run limit or the request budget (older reports: no skip_reason).
  if (item.skip_reason || reason.startsWith('over the limit')) {
    return `${reason}. It was not checked at all.`;
  }
  // Plain-words task: the Finder's reason without its counts (plainSkipReason).
  const plain = plainSkipReason(reason);
  return `this looks like table or figure text, not a sentence${plain ? ` (${plain})` : ''}.`;
}

// Part C: the run's own cost and the budget left, numbers only
// (report.requests_used and report.budget). "" for older reports without them.
const BUDGET_NAMES = { groq: 'model', external: 'lookup' };

function budgetLeft(budget, kind) {
  return Math.max(0, budget[kind].cap - budget[kind].used);
}

export function runCostLine(report) {
  const used = report.requests_used;
  const budget = report.budget;
  if (!used || !budget || !budget.groq || !budget.external) return '';
  return `This run used ${plural(used.groq ?? 0, 'model request')} and `
    + `${plural(used.external ?? 0, 'lookup request')}. `
    + `Budget left: ${budgetLeft(budget, 'groq')} model, ${budgetLeft(budget, 'external')} lookup.`;
}

// A plain warning when less than 10% of a budget is left ("" otherwise).
export function budgetWarning(report) {
  const budget = report.budget;
  if (!budget || !budget.groq || !budget.external) return '';
  const low = ['groq', 'external']
    .filter((kind) => budgetLeft(budget, kind) < 0.1 * budget[kind].cap)
    .map((kind) => BUDGET_NAMES[kind]);
  if (low.length === 0) return '';
  return `Warning: the ${low.join(' and ')} request budget is nearly used up (less than 10% `
    + 'left). A long draft may stop early.';
}
