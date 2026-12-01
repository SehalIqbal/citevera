import { useState } from 'react';
import {
  COULD_NOT_VERIFY_NOTE, LOW_CONFIDENCE_NOTE, VERDICT_WORDS, isLowConfidenceSupport,
  retractionText, stampOf,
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

// Does the note box have text of its own (else it shows the review reason)?
function noteHasOwnText(item) {
  return item.retracted === true || item.verdict === 'not checked: table or fragment'
    || item.verdict === 'could not verify' || isLowConfidenceSupport(item)
    || Boolean(item.evidence_quote);
}

// The tinted note box: the retraction text, the reason a row was skipped, the
// evidence quote, or (if none of these) why it needs a human.
function NoteBox({ item, stamp }) {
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
    const overLimit = (item.not_checkable_reason || '').startsWith('over the limit');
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
        <span className="quote-label">Quote from the cited paper</span>
        “{item.evidence_quote}”
      </blockquote>,
    );
  }
  if (lines.length === 0 && item.review_reason) {
    lines.push(<p key="reason">{item.review_reason.charAt(0).toUpperCase() + item.review_reason.slice(1)}.</p>);
  }
  if (lines.length === 0) return null;
  return <div className={`card-note note-${stamp.css}`}>{lines}</div>;
}

// The retraction line in plain words (F2 point 6). A retracted paper is shown in
// the note box instead.
function RetractionLine({ item }) {
  const text = retractionText(item);
  return text ? <p className="card-meta">{text}</p> : null;
}

// One card per citation: stamp, citing sentence, reference, note box, notes.
export default function ResultCard({ item }) {
  const [showNotes, setShowNotes] = useState(false);
  const stamp = stampOf(item);
  const paper = item.matched_paper;
  return (
    <article className="result-card">
      <header className="card-top">
        <span className={`stamp stamp-${stamp.css}`}>{stamp.label}</span>
        <span className="card-number">CITATION {item.number}</span>
        {item.retracted === true && item.verdict && (
          <span className="card-meta">Support check: {VERDICT_WORDS[item.verdict] || item.verdict}</span>
        )}
        {item.confidence && <span className="card-meta">confidence: {item.confidence}</span>}
        <span className="card-meta">rounds: {item.rounds}</span>
      </header>

      <p className="card-sentence">{item.sentence}</p>

      {paper ? (
        <div className="card-paper">
          <span className="card-ref-label">Matched paper</span>
          <strong>{paper.title}</strong>
          <span className="card-meta">
            {(paper.authors || []).slice(0, 3).join(', ')}
            {(paper.authors || []).length > 3 ? ' et al.' : ''}
            {paper.year ? ` (${paper.year})` : ''} · found in {paper.source}
          </span>
          <Links links={paper.links} />
        </div>
      ) : (
        <p className="card-reference">
          <span className="card-ref-label">Reference</span>
          {item.reference_text || 'no reference entry found'}
        </p>
      )}

      <NoteBox item={item} stamp={stamp} />
      <RetractionLine item={item} />
      {/* The review reason, unless the note box already shows it (no other note text). */}
      {item.review_reason && noteHasOwnText(item) && (
        <p className="card-review">Why a human should look: {item.review_reason}</p>
      )}

      {item.notes && item.notes.length > 0 && (
        <div className="card-notes">
          <button type="button" aria-expanded={showNotes} onClick={() => setShowNotes(!showNotes)}>
            {showNotes ? 'Hide' : 'Show'} notes ({item.notes.length})
          </button>
          {showNotes && (
            <ul>{item.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
          )}
        </div>
      )}
    </article>
  );
}
