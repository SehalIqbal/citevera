// Plain words for the result cards. The backend writes short technical notes
// (record.notes, the review reason, the skip reason). The card shows a plain
// sentence for the notes we know, and keeps EVERY original note, unchanged,
// under "Technical details". A note we do not know gets no plain sentence.
// Only wording: no verdict, score or rule changes here.
// Pure functions, so scripts/check_display.mjs can test them.

// ---- Retraction "not checked" (also used for the retraction line, verdicts.js)
export const PLAIN_ARXIV = 'This is an arXiv preprint. Preprints have no retraction records, so '
  + 'retraction was not checked. This does not mean it is fine or retracted.';
export const PLAIN_OTHER_DOI = 'This DOI is not in the retraction database we use, so retraction '
  + 'was not checked. This does not mean it is fine or retracted.';
export const PLAIN_NO_DOI = 'No DOI was found for this paper, so retraction was not checked.';

// ---- Plain sentences for the other notes
export const PLAIN_QUOTE_DROPPED_LESS_SURE = "The AI's quote could not be found in the paper's "
  + 'text, so we removed it and are less sure.';
export const PLAIN_QUOTE_DROPPED = "The AI's quote could not be found in the paper's text, so "
  + 'we removed it.';
export const PLAIN_NO_QUOTE_LESS_SURE = 'The AI gave no quote from the paper, so we are less sure.';
export const PLAIN_CONTRADICTED_NO_QUOTE = 'The AI said the paper disagrees but could not show '
  + 'where, so we marked it as needing a look.';
export const PLAIN_SECOND_LOOK = 'We looked at more of the paper a second time.';
export const PLAIN_NO_SECOND_LOOK = 'We wanted a second look, but there was no more of the paper '
  + 'to read.';
export const PLAIN_YEAR = 'The year of the paper we found differs from your reference. Please '
  + 'check that it is the right paper.';
export const PLAIN_AUTHOR = 'The first author of your reference is not among the first authors '
  + 'of the paper we found. Please check that it is the right paper.';
export const PLAIN_NOT_CLOSE = 'The closest paper we found was not close enough to your '
  + 'reference, so we did not use it. The paper may still be real.';
export const PLAIN_TITLE_FOUND = 'We found a paper with this title, but the author or the year '
  + 'in your reference does not fit. Please check the reference.';
export const PLAIN_AMBIGUOUS = 'Several different papers fit your reference about equally well, '
  + 'so we did not pick one.';
export const PLAIN_SOURCES_DISAGREE = 'Two sources pointed to different papers, so we did not '
  + 'pick one.';
export const PLAIN_NO_TEXT = 'We could not get any text of this paper (no abstract or open '
  + 'text), so the check could not decide.';
export const PLAIN_NO_ENTRY = 'We could not find this source in your reference list.';
export const PLAIN_ID_UNKNOWN = 'The arXiv ID in your reference was not found in any source. '
  + 'We matched the paper by its title only, so please check the reference.';
export const PLAIN_RETRACTION_BUSY = 'The retraction database was busy or could not be reached, '
  + 'so retraction was not checked.';

// Source names as people know them.
const SOURCE_NAMES = {
  openalex: 'OpenAlex', crossref: 'Crossref', semanticscholar: 'Semantic Scholar', arxiv: 'arXiv',
};
// Verdict words for "changed the answer from X to Y" (lower case inside a sentence).
const ANSWER_WORDS = {
  supported: 'supported', contradicted: 'contradicted', 'cannot tell': 'needs a look',
};

function readBest(abstract, full) {
  if (abstract > 0 && full > 0) return "We read the abstract and the paper's text.";
  if (full > 0) return "We read the paper's text.";
  return 'We read the abstract.';
}

// The plain sentence for ONE note, "" = no plain sentence (technical details only).
// The rules are checked in order; the first that fits is used.
export function plainNote(note) {
  const text = String(note || '').trim();
  const low = text.toLowerCase();
  let m = low.match(/^kept the \d+ best of (\d+) abstract and (\d+) full-text passages/);
  if (m) return readBest(Number(m[1]), Number(m[2]));     // the numbers are not shown
  if (low.startsWith("the judge's quote is not in the passages")) return PLAIN_QUOTE_DROPPED;
  if (low.startsWith("'supported' without a quote: confidence lowered")) return PLAIN_NO_QUOTE_LESS_SURE;
  if (low.startsWith("'contradicted' without a real conflicting quote")) return PLAIN_CONTRADICTED_NO_QUOTE;
  m = low.match(/^critic: second round \(.*\) with \d+ new passages gave (.+) with a real quote \(was (.+)\)$/);
  if (m) {
    const [, now, was] = m;
    if (now === was || !ANSWER_WORDS[now] || !ANSWER_WORDS[was]) return PLAIN_SECOND_LOOK;
    return `${PLAIN_SECOND_LOOK} The second look changed the answer from `
      + `${ANSWER_WORDS[was]} to ${ANSWER_WORDS[now]}.`;
  }
  if (low.startsWith('critic: second round')) return PLAIN_SECOND_LOOK;   // first answer kept
  if (low.startsWith('critic: wanted a second round')) return PLAIN_NO_SECOND_LOOK;
  m = low.match(/^retraction not checked: the doi (\S+) is not registered with crossref/);
  if (m) return m[1].includes('arxiv') ? PLAIN_ARXIV : PLAIN_OTHER_DOI;
  if (low.startsWith('retraction not checked: the matched paper has no doi')) return PLAIN_NO_DOI;
  if (/^retraction not checked: (not run|crossref rate limit|crossref lookup failed)/.test(low)) {
    return PLAIN_RETRACTION_BUSY;
  }
  if (low.startsWith('matched paper: year differs')) return PLAIN_YEAR;
  if (low.startsWith('matched paper: first author not found')) return PLAIN_AUTHOR;
  m = low.match(/^matcher: (\w+): (not run|rate limit|network or server error)/);
  if (m) {
    const name = SOURCE_NAMES[m[1]] || m[1];
    return m[2] === 'network or server error'
      ? `One source (${name}) could not be reached and was skipped.`
      : `One source (${name}) was busy and skipped.`;
  }
  if (/^no paper in .* matches well enough/.test(low)) return PLAIN_NOT_CLOSE;
  if (low.startsWith('found a paper with this title in')) return PLAIN_TITLE_FOUND;
  if (low.startsWith('ambiguous:')) return PLAIN_AMBIGUOUS;
  if (low.startsWith('sources disagree')) return PLAIN_SOURCES_DISAGREE;
  if (low.startsWith('no passages of the cited paper')
    || low.startsWith('no evidence text available')) return PLAIN_NO_TEXT;
  if (low.startsWith('no reference entry')) return PLAIN_NO_ENTRY;
  if (low.startsWith('the arxiv id in your reference was not found in any source')) {
    return PLAIN_ID_UNKNOWN;
  }
  return '';   // e.g. "openalex has 2 versions ...": technical details only
}

// The plain lines of one card: one per known note, the two Judge quote notes
// joined into one line, and no line twice.
export function plainNotes(notes) {
  const all = (notes || []).map((note) => String(note));
  const dropped = all.some((n) => n.toLowerCase().startsWith("the judge's quote is not in the passages"));
  const lowered = all.some((n) => n.toLowerCase().startsWith("'supported' without a quote: confidence lowered"));
  const lines = [];
  for (const note of all) {
    let line = plainNote(note);
    if (dropped && lowered) {
      // Both together: one line instead of two.
      if (line === PLAIN_QUOTE_DROPPED) line = PLAIN_QUOTE_DROPPED_LESS_SURE;
      if (line === PLAIN_NO_QUOTE_LESS_SURE) line = '';
    }
    if (line && !lines.includes(line)) lines.push(line);
  }
  return lines;
}

// The Finder's reasons for "not a sentence we can check", without counts and
// percentages (the original stays in the technical details).
export function plainSkipReason(reason) {
  const text = String(reason || '').trim();
  if (/^\d+ check or cross marks/.test(text)) return 'many check or cross marks, as in a table';
  if (/^\d+ citation brackets in one sentence/.test(text)) {
    return 'very many citations at once, as in a table or list';
  }
  if (/^\d+ numbers \(\d+% of the words\)/.test(text)) return 'mostly numbers, as in a table of results';
  if (/^\d+ words, too long for one sentence/.test(text)) {
    return 'far too long for one sentence; it may be table or figure text';
  }
  return text;   // other reasons (for example the per-run limit) are already plain
}

// A "Why:" reason with the Finder's counts replaced ("not a checkable claim: 11
// numbers (65% of the words), ..." -> "not a checkable claim: mostly numbers, ...").
export function plainReviewReason(reason) {
  const text = String(reason || '').trim();
  const m = text.match(/^not a checkable claim: (.+)$/i);
  return m ? `not a checkable claim: ${plainSkipReason(m[1])}` : text;
}

// The lines under "Technical details": every original note, unchanged, and the
// number of Judge rounds (moved here from the card: it means nothing to most readers).
export function technicalLines(item) {
  const lines = (item.notes || []).map((note) => String(note));
  if (item.rounds) lines.push(`Judge rounds: ${item.rounds}`);
  return lines;
}

// F: show "Confidence: ..." only on Supported and Contradicted cards (on a
// "Needs a look" card it confuses more than it helps).
export function showConfidence(item) {
  return Boolean(item.confidence)
    && (item.verdict === 'supported' || item.verdict === 'contradicted');
}

// ---- One plain sentence under the stamp of a NEEDS A LOOK or PROBABLY SUPPORTED
// card: what happened and what to do. Chosen ONLY from the notes the backend
// already writes; display only (no verdict changes). Checked in this order, the
// first that fits is used.
export const NEXT_NO_TEXT = (why) => `We could not get any text of this paper (${why}). `
  + 'Please read the paper to check this sentence.';
export const NEXT_NO_QUOTE = 'The AI could not show an exact quote from the paper for this '
  + 'sentence. Please find the supporting part in the paper yourself.';
export const NEXT_SEVERAL = 'This sentence cites several papers, and we could not clearly see '
  + 'which part comes from this one. Please check that this paper supports its part.';
export const NEXT_ABSTRACT_ONLY = (why) => `We could only read the abstract (${why}). `
  + 'Please check the full paper for this sentence.';
export const NEXT_DEFAULT = 'The text we read does not clearly show this sentence. Please check '
  + 'the paper.';

// Why there was no full text, from the Retriever's note: its reason code (Step C)
// first, then the older wording of the same notes.
const FULL_TEXT_WHY = [
  [/reason code: no_pdf_link|^full text not used: no open pdf/, 'no open full text is known for it'],
  [/reason code: too_large|^full text skipped: the pdf is larger/, 'its PDF is too large for us to read'],
  [/reason code: not_run|^full text not run/, 'the request budget was used up'],
  [/reason code: download_failed|^full text could not be downloaded/, 'its PDF could not be downloaded'],
  [/reason code: not_a_pdf|^full text not available/, 'its link did not give a PDF'],
  [/reason code: (parse_failed|too_little_text)|^full text could not be read/, 'its PDF could not be read'],
];

function fullTextWhy(notes) {
  for (const note of notes) {
    if (!note.startsWith('full text')) continue;
    const found = FULL_TEXT_WHY.find(([pattern]) => pattern.test(note));
    if (found) return found[1];
  }
  return '';
}

// Only these two badges get the sentence (NEEDS A LOOK, PROBABLY SUPPORTED).
// A PROBABLY SUPPORTED card without a quote already shows "Probably supported. We
// could not show an exact quote, ..." (verdicts.js), so it gets no second sentence.
function needsNextStep(item) {
  if (item.retracted === true) return false;
  if (item.verdict === 'cannot tell') return true;
  return item.verdict === 'supported' && item.confidence === 'low' && Boolean(item.evidence_quote);
}

// The card's passages: true / false, or null for an older report without them.
function hasPassages(item) {
  return Array.isArray(item.passages) ? item.passages.length > 0 : null;
}

export function nextStepSentence(item) {
  if (!needsNextStep(item)) return '';
  const notes = (item.notes || []).map((note) => String(note).toLowerCase());
  const has = (start) => notes.some((note) => note.startsWith(start));
  const fullWhy = fullTextWhy(notes);
  // "No text at all" ONLY when the Judge got no passages (or the Retriever / Judge
  // said so). A missing "kept the ..." line does NOT mean no text: the Retriever
  // writes that line only when it left something out.
  if (hasPassages(item) === false || has('no evidence text available')
    || has('no passages of the cited paper')) {
    let why = 'no abstract and no open full text';
    if (has('the paper was found, but its text could not be fetched')) {
      why = 'a data source may have been busy';
    } else if (fullWhy) {
      why = `no abstract, and ${fullWhy}`;
    }
    return NEXT_NO_TEXT(why);
  }
  if (has("the judge's quote is not in the passages") || has("'supported' without a quote")
    || has("'contradicted' without a real conflicting quote")) return NEXT_NO_QUOTE;
  if (has('several citations in one sentence')) return NEXT_SEVERAL;
  // Abstract only: passages, a full-text skipped/failed note, and no full-text
  // passages used (with or without a "kept the ..." line).
  const readFull = notes.some((note) => /^kept the \d+ best of \d+ abstract and [1-9]\d* full-text/.test(note))
    || has('no abstract: evidence from the full text only');
  if (fullWhy && !readFull) return NEXT_ABSTRACT_ONLY(fullWhy);
  return NEXT_DEFAULT;
}

// The Notes list of a card: plainNotes(), plus "We read the abstract." when the
// card has passages but no "kept the ..." line. The Retriever leaves that line out
// when every abstract passage was used and no full text was read, so the passages
// came from the abstract (with no abstract it writes "no abstract: evidence from
// the full text only" or "no evidence text available" instead).
export const READ_ABSTRACT = 'We read the abstract.';

export function cardNotes(item) {
  const lines = plainNotes(item.notes);
  const notes = (item.notes || []).map((note) => String(note).toLowerCase());
  const explained = notes.some((note) => note.startsWith('kept the ')
    || note.startsWith('no abstract: evidence from the full text only')
    || note.startsWith('no evidence text available'));
  if (hasPassages(item) && !explained && !lines.includes(READ_ABSTRACT)) {
    lines.unshift(READ_ABSTRACT);
  }
  return lines;
}

// A visible line under the stamp (any verdict, also SUPPORTED) when the Matcher
// wrote that the arXiv ID in the reference was not found in any source and the
// paper was matched by its title only. Display only.
export const ID_UNKNOWN_LINE = 'The paper was found by its title, but the arXiv ID in your '
  + 'reference was not found anywhere. Please check the reference.';

export function idWarningLine(item) {
  const notes = (item.notes || []).map((note) => String(note).toLowerCase());
  return notes.some((note) => note.startsWith(
    'the arxiv id in your reference was not found in any source')) ? ID_UNKNOWN_LINE : '';
}
