import { useEffect, useRef, useState } from 'react';
import HowToRead from '../components/citecheck/HowToRead';
import ResultCard from '../components/citecheck/ResultCard';
import SummaryPanel from '../components/citecheck/SummaryPanel';
import { VERDICT_FILTERS } from '../components/citecheck/verdicts';
import { BRAND } from '../brand';
import { getJob, getReport, startFileJob, startTextJob, wait } from '../services/citecheck';
import './CheckPage.css';

const NOTICE = 'These results are automatic flags for a human to review. They are not a '
  + 'judgement about any author, and a flag can be wrong.';
const PAGE_SIZE = 20;          // cards shown at first; "Show more" adds more
const POLL_MS = 1500;
const STEPS = ['Is it real?', 'Was it retracted?', 'Does it back you up?'];

export default function CheckPage() {
  const [text, setText] = useState('');
  const [file, setFile] = useState(null);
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

  function chooseFile(event) {
    setFile(event.target.files[0] || null);
  }

  function removeFile() {
    setFile(null);
    if (fileInput.current) fileInput.current.value = '';
  }

  async function start(event) {
    event.preventDefault();
    if (!file && !text.trim()) {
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
      const job = file ? await startFileJob(file) : await startTextJob(text);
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
            disabled={running || file !== null} />
          <input ref={fileInput} id="draft-file" className="visually-hidden" type="file"
            accept=".txt,.docx" disabled={running} onChange={chooseFile} tabIndex={-1} />
          {file && (
            <p className="file-chosen">
              File: <strong>{file.name}</strong>{' '}
              <button type="button" className="btn-link" onClick={removeFile} disabled={running}>
                Remove file
              </button>
            </p>
          )}
          <div className="draft-actions">
            <button type="button" className="btn btn-outline" disabled={running}
              onClick={() => fileInput.current && fileInput.current.click()}>
              Upload .docx or .txt
            </button>
            <button type="submit" className="btn btn-stamp" disabled={running}>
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
