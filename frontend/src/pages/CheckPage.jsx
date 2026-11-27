import { useEffect, useRef, useState } from 'react';
import ResultCard from '../components/citecheck/ResultCard';
import SummaryPanel from '../components/citecheck/SummaryPanel';
import { VERDICT_FILTERS } from '../components/citecheck/verdicts';
import { getJob, getReport, startFileJob, startTextJob, wait } from '../services/citecheck';
import './CheckPage.css';

const NOTICE = 'These results are automatic flags for a human to review. They are not a '
  + 'judgement about any author, and a flag can be wrong.';
const PAGE_SIZE = 20;          // cards shown at first; "Show more" adds more
const POLL_MS = 1500;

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

  useEffect(() => {
    stopped.current = false;
    return () => { stopped.current = true; };
  }, []);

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

  return (
    <div className="check-page">
      <header className="check-header">
        <h2>Check citations</h2>
        <p>Paste a draft or upload a .txt/.docx file. Each citation is matched to a real paper,
          checked for retraction, and compared with the paper's text.</p>
      </header>

      <p className="check-notice" role="note">{NOTICE}</p>

      <form className="check-form" onSubmit={start}>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={10}
          placeholder="Paste your draft here, including its reference list"
          disabled={phase === 'running' || file !== null} />
        <div className="check-actions">
          <label className="check-file">
            or upload a file:{' '}
            <input type="file" accept=".txt,.docx" disabled={phase === 'running'}
              onChange={(e) => setFile(e.target.files[0] || null)} />
          </label>
          <button type="submit" disabled={phase === 'running'}>
            {phase === 'running' ? 'Checking…' : 'Check citations'}
          </button>
        </div>
      </form>

      {error && <p className="check-error" role="alert">{error}</p>}

      {phase === 'running' && (
        <section className="check-progress">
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
            <p className="check-warning">TEST MODE: these results come from FAKE services and are made up.</p>
          )}
          <SummaryPanel report={report} />
          <div className="check-filters">
            <span>Show:</span>
            {VERDICT_FILTERS.map(([value, label]) => (
              <button key={value} type="button" className={filter === value ? 'active' : ''}
                onClick={() => { setFilter(value); setShown(PAGE_SIZE); }}>{label}</button>
            ))}
            <span className="check-order">Order: needs review first</span>
          </div>
          {items.length === 0 && <p>No citations with this verdict.</p>}
          {items.slice(0, shown).map((item) => <ResultCard key={item.number} item={item} />)}
          {items.length > shown && (
            <button type="button" className="check-more" onClick={() => setShown(shown + PAGE_SIZE)}>
              Show {Math.min(PAGE_SIZE, items.length - shown)} more of {items.length - shown}
            </button>
          )}
        </>
      )}
    </div>
  );
}
