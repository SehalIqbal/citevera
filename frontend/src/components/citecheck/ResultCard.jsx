import { useState } from 'react';
import {
  VERDICT_WORDS, couldNotVerifyNote, partsLayout, retractionText, skippedText, stampOf, whyLine,
} from './verdicts';
import {
  cardNotes, citedAs, idWarningLine, judgePassages, shortPaperName, showConfidence,
  technicalLines,
} from './plainNotes';
import './ResultCard.css';

// The Retraction Checker's note for a DOI that belongs to a retracted paper even
// though the reference itself did not match (backend section 12).
const DOI_RETRACTED_NOTE = 'the DOI in your reference belongs to a retracted paper';

function Links({ links }) {
  const names = { doi: 'DOI', openalex: 'OpenAlex', arxiv: 'arXiv' };
  const shown = Object.entries(links || {});
  if (shown.length === 0) return null;
  return (
    <span className="card-links">
      {shown.map(([key, url]) => (
        <a key={key} href={url} target="_blank" rel="noreferrer">{names[key] || key}</a>
      ))}
    </span>
  );
}

function NoticeLink({ doi }) {
  if (!doi) return null;
  return (
    <> (notice: <a href={`https://doi.org/${doi}`} target="_blank" rel="noreferrer">{doi}</a>)</>
  );
}

// What the details show for a card that was NOT judged: the retraction text, why
// it was skipped, and could-not-verify. (A judged card explains itself in its four
// parts, which also show the quote.)
function Evidence({ item }) {
  const lines = [];
  if (item.retracted === true) {
    const doiNote = (item.notes || []).find((note) => note.includes(DOI_RETRACTED_NOTE));
    lines.push(
      <p key="retracted">
        <strong>Retracted.</strong>{' '}
        {doiNote ? `${doiNote.charAt(0).toUpperCase()}${doiNote.slice(1)}.` : 'The cited paper was retracted.'}
        <NoticeLink doi={item.retraction_notice} />
      </p>,
    );
  }
  if (item.verdict === 'not checked: table or fragment') {
    // The words depend on why it was skipped (rules in verdicts.js: skippedText).
    lines.push(
      <p key="skipped">
        <strong>Skipped:</strong> {skippedText(item)}
      </p>,
    );
  }
  if (item.verdict === 'could not verify' && item.retracted !== true) {
    lines.push(<p key="unverified">{couldNotVerifyNote(item)}</p>);   // C7: says why
  }
  return lines.length ? <div className="card-evidence">{lines}</div> : null;
}

// One labelled part of a judged card's explanation.
function Part({ title, text }) {
  return (
    <p>
      <span className="detail-label">{title}</span>
      {text}
    </p>
  );
}

// The passages the Judge saw for the final answer, closed at first.
function JudgePassages({ item }) {
  const passages = judgePassages(item);
  if (passages.length === 0) return null;
  return (
    <details className="card-technical">
      <summary>Passages we gave the model ({passages.length})</summary>
      <ol className="card-notes">{passages.map((text, i) => <li key={i}>{text}</li>)}</ol>
    </details>
  );
}

// One compact card per citation: badge, how it was cited, the user's sentence. A
// judged card then shows parts 2 and 4 of its explanation (and part 3 when it is not
// "Not applicable"); any other card shows one "Why:" line. Everything else, part 1
// included, is under "Show details" (closed at first).
export default function ResultCard({ item }) {
  const [open, setOpen] = useState(false);
  const stamp = stampOf(item);
  const paper = item.matched_paper;
  const layout = partsLayout(item);           // both lists are [] when the card was not judged
  const judged = layout.visible.length > 0;
  const why = judged ? '' : whyLine(item);
  const cited = citedAs(item);
  const paperName = shortPaperName(item);     // only for a sentence with several citations
  const idWarning = idWarningLine(item);      // any verdict: the arXiv ID was found nowhere
  const retraction = retractionText(item);
  // Plain sentences for the notes (plainNotes.js); a sentence that is already the
  // retraction line is not repeated. The original notes go under "Technical details".
  const plain = cardNotes(item).filter((line) => line !== retraction);   // + "We read the abstract." when needed
  const technical = technicalLines(item);
  const detailsId = `details-${item.number}`;
  return (
    <article className="result-card">
      <div className="card-top">
        <span className={`badge badge-${stamp.css}`}>{stamp.label}</span>
        <span className="card-number">
          Citation {item.number}{cited ? ` · Cited as ${cited}` : ''}
          {paperName ? ` · Paper: ${paperName}` : ''}
        </span>
      </div>
      {idWarning && <p className="card-next">{idWarning}</p>}
      <p className="card-sentence">{item.sentence}</p>
      {layout.visible.map(([key, title, text]) => (
        <Part key={key} title={title} text={text} />
      ))}
      {why && <p className="card-why">{why}</p>}

      <button type="button" className="details-toggle" aria-expanded={open}
        aria-controls={detailsId} onClick={() => setOpen(!open)}>
        {open ? 'Hide details' : 'Show details'}
      </button>

      {open && (
        <div id={detailsId} className="card-details">
          <Evidence item={item} />
          {layout.details.map(([key, title, text]) => (
            <Part key={key} title={title} text={text} />
          ))}
          {judged && <JudgePassages item={item} />}
          {paper ? (
            <div className="card-paper">
              <span className="detail-label">Matched paper</span>
              <strong>{paper.title}</strong>
              <span>
                {(paper.authors || []).slice(0, 3).join(', ')}
                {(paper.authors || []).length > 3 ? ' et al.' : ''}
                {paper.year ? ` (${paper.year})` : ''} · found in {paper.source}
              </span>
              <Links links={paper.links} />
            </div>
          ) : (
            <p><span className="detail-label">Reference</span>{item.reference_text || 'no reference entry found'}</p>
          )}
          {retraction && <p>{retraction}</p>}
          {/* Confidence only on Supported and Contradicted cards; the Judge rounds
              moved to the technical details. */}
          {((item.retracted === true && item.verdict) || showConfidence(item)) && (
            <p className="detail-meta">
              {[item.retracted === true && item.verdict
                ? `Support: ${VERDICT_WORDS[item.verdict] || item.verdict}` : '',
              showConfidence(item) ? `Confidence: ${item.confidence}` : '']
                .filter(Boolean).join(' · ')}
            </p>
          )}
          {plain.length > 0 && (
            <>
              <span className="detail-label">Notes</span>
              <ul className="card-notes">{plain.map((line) => <li key={line}>{line}</li>)}</ul>
            </>
          )}
          {technical.length > 0 && (
            <details className="card-technical">
              <summary>Technical details</summary>
              <ul className="card-notes">{technical.map((line, i) => <li key={i}>{line}</li>)}</ul>
            </details>
          )}
        </div>
      )}
    </article>
  );
}
