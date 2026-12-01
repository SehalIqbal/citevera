import { useEffect, useRef, useState } from 'react';
import HowToRead from '../components/citecheck/HowToRead';
import ResultCard from '../components/citecheck/ResultCard';
import SummaryPanel from '../components/citecheck/SummaryPanel';
import { VERDICT_FILTERS } from '../components/citecheck/verdicts';
import { BRAND } from '../brand';
import { extractFileText, getJob, getReport, startTextJob, wait } from '../services/citecheck';
import './CheckPage.css';

const NOTICE = 'These results are automatic flags for a human to review. They are not a '
  + 'judgement about any author, and a flag can be wrong.';
const PAGE_SIZE = 20;          // cards shown at first; "Show more" adds more
const POLL_MS = 1500;
const STEPS = ['Is it real?', 'Was it retracted?', 'Does it back you up?'];

export default function CheckPage() {
  const [text, setText] = useState('');
  const [fileName, setFileName] = useState('');   // the label of a chosen file
  const [reading, setReading] = useState(false);   // a file is being read
  const [phase, setPhase] = useState('idle');   // idle | running | done | failed
  const [error, setError] = useState('');
  const [progress, setProgress] = useState({ done: 0, total: null });
  const [events, setEvents] = useState([]);
  const [report, setReport] = useState(null);
  const [filter, setFilter] = useState('all');
  const [shown, setShown] = useState(PAGE_SIZE);
  const stopped = useRef(false);   // set when the page is left, so polling stops
  const fileInput = useRef(null);  // the hidden file input behind the upload button

  useEffect(() => {
    stopped.current = false;
    return () => { stopped.current = true; };
  }, []);

  // F2 point 10: a chosen file is read on the server and its text is put INTO the
  // box, so the user can see and edit it before checking.
  async function chooseFile(event) {
    const chosen = event.target.files[0];
    if (!chosen) return;
    setError('');
    setReading(true);
    try {
      const answer = await extractFileText(chosen);
      setText(answer.text);
      setFileName(chosen.name);
    } catch (problem) {
      setError(problem.message);   // short messages only, never a traceback
    } finally {
      setReading(false);
      if (fileInput.current) fileInput.current.value = '';   // the same file can be chosen again
    }
  }

  // "Clear" starts again: it empties the box and the file label, and removes the
  // previous results and error message.
  function clearAll() {
    setText('');
    setFileName('');
    setError('');
    setReport(null);
    setEvents([]);
    setProgress({ done: 0, total: null });
    setFilter('all');
    setShown(PAGE_SIZE);
    setPhase('idle');
  }

  async function start(event) {
    event.preventDefault();
    if (!text.trim()) {
      setError('Please paste a draft or choose a .txt or .docx file.');
      return;
    }
    setError('');
    setReport(null);
    setEvents([]);
    setProgress({ done: 0, total: null });
    setShown(PAGE_SIZE);
    setPhase('running');
    try {
      const job = await startTextJob(text);   // what is in the box (a file's text too)
      // Poll the job until it is done or failed.
      while (!stopped.current) {
        const status = await getJob(job.job_id);
        setProgress(status.progress);
        setEvents(status.events);
        if (status.status === 'failed') throw new Error(status.error || 'the check failed');
        if (status.status === 'done') break;
        await wait(POLL_MS);
      }
      if (stopped.current) return;
      setReport(await getReport(job.job_id));
      setPhase('done');
    } catch (problem) {
      setError(problem.message);   // short messages only, never a traceback
      setPhase('failed');
    }
  }

  const items = report ? report.items.filter(
    (item) => filter === 'all' || (filter === 'retracted' ? item.retracted === true
      : filter === 'error' ? item.status === 'error' : item.verdict === filter),
  ) : [];
  const running = phase === 'running';
  const empty = !text.trim();

  return (
    <div className="check-page">
      <section className="hero">
        <div className="hero-text">
          <p className="mono-label">{BRAND.label}</p>
          <h1 className="hero-headline">{BRAND.headline}</h1>
          <p className="hero-intro">{BRAND.intro}</p>
          <ol className="hero-steps">
            {STEPS.map((step, i) => (
              <li key={step} className="pill"><span className="pill-number">{i + 1}</span>{step}</li>
            ))}
          </ol>
          <p className="check-notice" role="note">{NOTICE}</p>
        </div>

        <form className="draft-card" onSubmit={start}>
          <label htmlFor="draft-text" className="draft-label">Paste your draft and its reference list</label>
          <textarea id="draft-text" value={text} onChange={(e) => setText(e.target.value)} rows={11}
            placeholder="Your text … References [1] …"
            disabled={running || reading} />
          <input ref={fileInput} id="draft-file" className="visually-hidden" type="file"
            accept=".txt,.docx" disabled={running || reading} onChange={chooseFile} tabIndex={-1} />
          {reading && <p className="file-chosen" aria-live="polite">Reading the file…</p>}
          {/* Shown whenever the box has text or a file label. */}
          {(text || fileName) && !reading && (
            <p className="file-chosen">
              {fileName && (
                <>Text from <strong>{fileName}</strong> is in the box above. You can edit it.{' '}</>
              )}
              <button type="button" className="btn-link" onClick={clearAll} disabled={running}>
                Clear
              </button>
            </p>
          )}
          <div className="draft-actions">
            <button type="button" className="btn btn-outline" disabled={running || reading}
              onClick={() => fileInput.current && fileInput.current.click()}>
              Upload .docx or .txt
            </button>
            {/* Disabled only when the box is empty (and while a check runs). */}
            <button type="submit" className="btn btn-stamp" disabled={empty || running || reading}>
              {running ? 'Stamping…' : 'Stamp my citations'}
            </button>
          </div>
        </form>
      </section>

      {error && <p className="check-error" role="alert">{error}</p>}

      {running && (
        <section className="check-progress" aria-live="polite">
          <p>Checked {progress.done} of {progress.total ?? '…'} citations</p>
          <ul>
            {events.map((e) => (
              <li key={e.citation}>citation {e.citation}: {e.verdict || e.status}</li>
            ))}
          </ul>
        </section>
      )}

      {report && (
        <>
          {report.test_mode && (
            <p className="check-warning test-mode" role="alert">
              TEST MODE: these results come from FAKE services and are made up.
            </p>
          )}
          {report.limit_message && (
            <p className="check-warning" role="alert">{report.limit_message}</p>
          )}
          {report.citations === 0 ? (
            <p className="check-warning" role="alert">{report.message}</p>
          ) : (
            <>
          <HowToRead />
          <SummaryPanel report={report} />
          <section className="stamped" aria-labelledby="stamped-title">
            <h2 id="stamped-title" className="section-title">Your stamped citations</h2>
            <div className="check-filters" role="group" aria-label="Show citations">
              <span className="mono-label">Show</span>
              {VERDICT_FILTERS.map(([value, label]) => (
                <button key={value} type="button" aria-pressed={filter === value}
                  className={`filter ${filter === value ? 'active' : ''}`}
                  onClick={() => { setFilter(value); setShown(PAGE_SIZE); }}>{label}</button>
              ))}
            </div>
            <p className="check-order">Order: the citations that need attention first</p>
            {items.length === 0 && <p>No citations with this stamp.</p>}
            {items.slice(0, shown).map((item) => <ResultCard key={item.number} item={item} />)}
            {items.length > shown && (
              <button type="button" className="btn btn-outline check-more"
                onClick={() => setShown(shown + PAGE_SIZE)}>
                Show {Math.min(PAGE_SIZE, items.length - shown)} more of {items.length - shown}
              </button>
            )}
          </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
