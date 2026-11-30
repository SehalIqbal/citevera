import { useState } from 'react';
import './ResultCard.css';

// The text label and colour class of each verdict. The label is always shown,
// so the meaning never depends on colour alone.
const VERDICTS = {
  supported: { label: 'Supported', css: 'ok' },
  contradicted: { label: 'Contradicted', css: 'bad' },
  'cannot tell': { label: 'Cannot tell', css: 'unsure' },
  'could not verify': { label: 'Could not verify', css: 'missing' },
  // U1: table text or a fragment, the Judge did not check it.
  'not checked: table or fragment': { label: 'Not checked: table or fragment', css: 'missing' },
};

function verdictOf(item) {
  if (item.status === 'error' && !item.verdict) return { label: 'Error', css: 'error' };
  return VERDICTS[item.verdict] || { label: 'Not judged', css: 'missing' };
}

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

function Retraction({ item }) {
  if (item.retracted === true) {
    return (
      <p className="card-retracted">
        RETRACTED{item.retraction_notice && (
          <> (notice: <a href={`https://doi.org/${item.retraction_notice}`} target="_blank"
            rel="noreferrer">{item.retraction_notice}</a>)</>
        )}
      </p>
    );
  }
  if (item.retracted === false) return <p className="card-meta">Retraction: not retracted</p>;
  if (item.matched_paper) return <p className="card-meta">Retraction: not checked</p>;
  return null;
}

// One card per citation: sentence, verdict, evidence, paper, retraction, notes.
export default function ResultCard({ item }) {
  const [showNotes, setShowNotes] = useState(false);
  const verdict = verdictOf(item);
  const paper = item.matched_paper;
  return (
    <article className={`result-card verdict-${verdict.css}`}>
      <header className="card-header">
        <span className="card-number">#{item.number}</span>
        <span className={`verdict-badge badge-${verdict.css}`}>{verdict.label}</span>
        {item.confidence && <span className="card-meta">confidence: {item.confidence}</span>}
        <span className="card-meta">rounds: {item.rounds}</span>
        {item.review_reason && <span className="card-review">Review: {item.review_reason}</span>}
      </header>

      <p className="card-sentence">{item.sentence}</p>

      {item.evidence_quote && (
        <blockquote className="card-quote">
          <span className="quote-label">Quote from the cited paper:</span>
          “{item.evidence_quote}”
        </blockquote>
      )}

      {paper ? (
        <div className="card-paper">
          <strong>{paper.title}</strong>
          <span className="card-meta">
            {(paper.authors || []).slice(0, 3).join(', ')}
            {(paper.authors || []).length > 3 ? ' et al.' : ''}
            {paper.year ? ` (${paper.year})` : ''} · found in {paper.source}
          </span>
          <Links links={paper.links} />
        </div>
      ) : (
        <p className="card-meta">Reference: {item.reference_text || 'no reference entry found'}</p>
      )}

      <Retraction item={item} />

      {item.notes && item.notes.length > 0 && (
        <div className="card-notes">
          <button type="button" onClick={() => setShowNotes(!showNotes)}>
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
