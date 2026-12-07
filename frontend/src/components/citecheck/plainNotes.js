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
export const PLAIN_QUOTE_DROPPED_LESS_SURE = "Our model's quote could not be found in the paper's "
  + 'text, so we removed it and are less sure.';
export const PLAIN_QUOTE_DROPPED = "Our model's quote could not be found in the paper's text, so "
  + 'we removed it.';
export const PLAIN_NO_QUOTE_LESS_SURE = 'Our model gave no quote from the paper, so we are less sure.';
export const PLAIN_CONTRADICTED_NO_QUOTE = 'Our model said the paper disagrees but could not show '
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
  + 'full text), so our model had nothing to read.';
export const PLAIN_NO_ENTRY = 'We could not find this source in your reference list.';
export const PLAIN_EUROPEPMC = 'We read the abstract (from Europe PMC).';
export const PLAIN_EUROPEPMC_FAILED = 'The backup source for abstracts (Europe PMC) could not '
  + 'be asked.';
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
  if (low.startsWith('abstract from europe pmc')) return PLAIN_EUROPEPMC;
  if (low.startsWith('backup abstract not fetched from europe pmc')) return PLAIN_EUROPEPMC_FAILED;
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

// ---- Facts the card's "What we read" part is built from (only the backend's own
// notes and fields; nothing is guessed).

// Why there was no full text, from the Retriever's note: its reason code (Step C)
// first, then the older wording of the same notes. "too little text" has its own
// words (D8): the PDF was read, but it gave too little text.
const FULL_TEXT_WHY = [
  [/reason code: no_pdf_link|^full text not used: no open pdf/, 'no open full text is known for it'],
  [/reason code: too_large|^full text skipped: the pdf is larger/, 'its PDF is too large for us to read'],
  [/reason code: not_run|^full text not run/, 'the request budget was used up'],
  [/reason code: download_failed|^full text could not be downloaded/, 'its PDF could not be downloaded'],
  [/reason code: not_a_pdf|^full text not available/, 'its link did not give a PDF'],
  [/reason code: too_little_text|too little text in the pdf/, 'its PDF gave too little text to use'],
  [/reason code: parse_failed|^full text could not be read/, 'its PDF could not be read'],
];

// The notes in lower case (the rules below compare lower case).
export function lowerNotes(item) {
  return (item.notes || []).map((note) => String(note).toLowerCase());
}

// Why there was no full text ("" = no reason in the notes).
export function fullTextWhy(notes) {
  for (const note of notes) {
    if (!note.startsWith('full text')) continue;
    const found = FULL_TEXT_WHY.find(([pattern]) => pattern.test(note));
    if (found) return found[1];
  }
  return '';
}

// The Retriever's counts: "kept the K best of A abstract and F full-text passages"
// -> { kept, abstract, full }, or null when the note is not there (it is written
// only when something was left out).
export function readCounts(notes) {
  for (const note of notes) {
    const m = note.match(/^kept the (\d+) best of (\d+) abstract and (\d+) full-text passages/);
    if (m) return { kept: Number(m[1]), abstract: Number(m[2]), full: Number(m[3]) };
  }
  return null;
}

// The Critic's second look, from its note: { used: true, extra: M } when its
// answer replaced the first one, { used: false } when the first answer stayed,
// { none: true } when there was nothing more to read, null when there was none.
export function secondLook(notes) {
  for (const note of notes) {
    const m = note.match(/^critic: second round \(.*\) with (\d+) new passages gave .+ with a real quote/);
    if (m) return { used: true, extra: Number(m[1]) };
    if (note.startsWith('critic: second round')) return { used: false };
    if (note.startsWith('critic: wanted a second round')) return { none: true };
  }
  return null;
}

// The passages the Judge saw for the final answer. Older reports have no
// judge_passages: their "passages" field held the same list.
export function judgePassages(item) {
  if (Array.isArray(item.judge_passages)) return item.judge_passages;
  return Array.isArray(item.passages) ? item.passages : [];
}

// True when the model had no text at all (the Retriever or the Judge said so, or
// the card has an empty passage list).
export function hadNoText(item) {
  const notes = lowerNotes(item);
  if (notes.some((n) => n.startsWith('no evidence text available')
    || n.startsWith('no passages of the cited paper'))) return true;
  return (Array.isArray(item.judge_passages) || Array.isArray(item.passages))
    && judgePassages(item).length === 0;
}

// ---- "Cited as [6]": the citation marker as written in the draft. Numbered:
// the bracket in the sentence that holds this entry's number (or "[6]" from the
// reference list). Author-year: the brackets around the first author's surname,
// or "Surname ... (2023)". "" when it cannot be found (nothing is made up).
function bracketNumbers(text) {
  const numbers = [];
  for (const part of text.split(',')) {
    const range = part.trim().match(/^(\d+)\s*[-–]\s*(\d+)$/);
    if (range) {
      for (let n = Number(range[1]); n <= Number(range[2]) && n - Number(range[1]) < 200; n += 1) {
        numbers.push(n);
      }
    } else if (/^\d+$/.test(part.trim())) {
      numbers.push(Number(part.trim()));
    }
  }
  return numbers;
}

function escapeRegex(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function citedAs(item) {
  const sentence = String(item.sentence || '');
  const reference = String(item.reference_text || '').trim();
  const number = reference.match(/^\[(\d+)\]/);
  if (number) {
    const wanted = Number(number[1]);
    for (const m of sentence.matchAll(/\[([^\]]+)\]/g)) {
      if (bracketNumbers(m[1]).includes(wanted)) return m[0];
    }
    return `[${wanted}]`;
  }
  const surname = (reference.match(/^([A-Z][\p{L}'’-]+)/u) || [])[1];
  if (!surname) return '';
  const name = escapeRegex(surname);
  const inBrackets = sentence.match(new RegExp(`\\([^()]*\\b${name}\\b[^()]*\\)`, 'u'));
  if (inBrackets) return inBrackets[0];
  const narrative = sentence.match(new RegExp(`\\b${name}\\b[^()]{0,40}?\\(\\d{4}[a-z]?\\)`, 'u'));
  return narrative ? narrative[0] : '';
}

// The Notes list of a card: plainNotes(), plus "We read the abstract." when the
// card has passages but no "kept the ..." line. The Retriever leaves that line out
// when every abstract passage was used and no full text was read, so the passages
// came from the abstract (with no abstract it writes "no abstract: evidence from
// the full text only" or "no evidence text available" instead).
// A judged card (supported / contradicted / cannot tell) says what was read and
// what happened to the quote in its four parts (verdicts.js: cardParts), so
// those lines are left out of its Notes here (the originals stay in Technical details).
export const READ_ABSTRACT = 'We read the abstract.';
const JUDGED = ['supported', 'contradicted', 'cannot tell'];
const IN_THE_PARTS = new Set([
  "We read the abstract and the paper's text.", "We read the paper's text.", READ_ABSTRACT,
  PLAIN_QUOTE_DROPPED, PLAIN_QUOTE_DROPPED_LESS_SURE, PLAIN_NO_QUOTE_LESS_SURE,
  PLAIN_CONTRADICTED_NO_QUOTE, PLAIN_NO_SECOND_LOOK, PLAIN_NO_TEXT, PLAIN_EUROPEPMC,
]);

function hasPassages(item) {
  return Array.isArray(item.passages) ? item.passages.length > 0 : null;
}

export function cardNotes(item) {
  const lines = plainNotes(item.notes);
  if (JUDGED.includes(item.verdict)) {
    return lines.filter((line) => !IN_THE_PARTS.has(line) && !line.startsWith(PLAIN_SECOND_LOOK));
  }
  const notes = lowerNotes(item);
  const explained = notes.some((note) => note.startsWith('kept the ')
    || note.startsWith('no abstract: evidence from the full text only')
    || note.startsWith('no evidence text available')
    || note.startsWith('abstract from europe pmc'));
  if (hasPassages(item) && !explained && !lines.includes(READ_ABSTRACT)) {
    lines.unshift(READ_ABSTRACT);
  }
  return lines;
}

// A short name of the matched paper ("Smith et al. (2020)"), only for a sentence
// with several citations, so the cards of that sentence can be told apart.
const PARTICLES = ['van', 'von', 'de', 'der', 'den', 'da', 'di', 'du', 'le', 'la'];

function surnameOf(name) {
  const text = String(name || '').trim();
  if (text.includes(',')) return text.split(',')[0].trim();   // "Smith, Anna"
  const words = text.split(/\s+/);                            // "Anna van Smith"
  let start = words.length - 1;
  while (start > 0 && PARTICLES.includes(words[start - 1].toLowerCase())) start -= 1;
  return words.slice(start).join(' ');
}

export function shortPaperName(item) {
  const paper = item.matched_paper;
  const several = lowerNotes(item).some((note) => note.startsWith('several citations in one sentence'));
  if (!paper || !several) return '';
  const authors = (paper.authors || []).filter(Boolean);
  let name = authors.length ? surnameOf(authors[0]) : '';
  if (name && authors.length === 2) name += ` and ${surnameOf(authors[1])}`;
  if (name && authors.length > 2) name += ' et al.';
  if (!name) {
    const words = String(paper.title || '').split(/\s+/).filter(Boolean);
    name = words.slice(0, 6).join(' ') + (words.length > 6 ? ' …' : '');
  }
  return name && paper.year ? `${name} (${paper.year})` : name;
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
