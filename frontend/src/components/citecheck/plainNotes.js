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
