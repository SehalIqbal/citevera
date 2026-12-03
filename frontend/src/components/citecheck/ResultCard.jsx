import { useState } from 'react';
import {
  COULD_NOT_VERIFY_NOTE, LOW_CONFIDENCE_NOTE, VERDICT_WORDS, isLowConfidenceSupport,
  retractionText, stampOf, whyLine,
} from './verdicts';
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

// What the details show about the evidence: the retraction text, why it was
// skipped, could-not-verify, low confidence, and the quote from the paper.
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
    // Skipped before any step ran: over the per-run limit, or (Part B) the request
    // budget was reached. Older reports have no skip_reason, so the text is checked too.
    const overLimit = Boolean(item.skip_reason)
      || (item.not_checkable_reason || '').startsWith('over the limit');
    lines.push(
      <p key="skipped">
        <strong>Skipped:</strong>{' '}
        {overLimit
          ? `${item.not_checkable_reason}. It was not checked at all.`
          : 'this looks like table or figure text, not a sentence'
            + `${item.not_checkable_reason ? ` (${item.not_checkable_reason})` : ''}.`}
      </p>,
    );
  }
  if (item.verdict === 'could not verify' && item.retracted !== true) {
    lines.push(<p key="unverified">{COULD_NOT_VERIFY_NOTE}</p>);
  }
  if (isLowConfidenceSupport(item)) {
    lines.push(<p key="low">{LOW_CONFIDENCE_NOTE}</p>);
  }
  if (item.evidence_quote) {
    lines.push(
      <blockquote key="quote" className="card-quote">
        Quote from the cited paper: “{item.evidence_quote}”
      </blockquote>,
    );
  }
  return lines.length ? <div className="card-evidence">{lines}</div> : null;
}

// One compact card per citation: badge, the user's sentence, one "Why:" line.
// Everything else is under "Show details" (closed at first).
export default function ResultCard({ item }) {
  const [open, setOpen] = useState(false);
  const stamp = stampOf(item);
  const paper = item.matched_paper;
  const why = whyLine(item);
  const retraction = retractionText(item);
  const detailsId = `details-${item.number}`;
  return (
    <article className="result-card">
      <div className="card-top">
        <span className={`badge badge-${stamp.css}`}>{stamp.label}</span>
        <span className="card-number">Citation {item.number}</span>
      </div>
      <p className="card-sentence">{item.sentence}</p>
      {why && <p className="card-why">{why}</p>}

      <button type="button" className="details-toggle" aria-expanded={open}
        aria-controls={detailsId} onClick={() => setOpen(!open)}>
        {open ? 'Hide details' : 'Show details'}
      </button>

      {open && (
        <div id={detailsId} className="card-details">
          <Evidence item={item} />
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
          <p className="detail-meta">
            {item.retracted === true && item.verdict
              ? `Support check: ${VERDICT_WORDS[item.verdict] || item.verdict} · ` : ''}
            {item.confidence ? `Confidence: ${item.confidence} · ` : ''}
            Rounds: {item.rounds}
          </p>
          {item.notes && item.notes.length > 0 && (
            <>
              <span className="detail-label">Notes</span>
              <ul className="card-notes">{item.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
            </>
          )}
        </div>
      )}
    </article>
  );
}
