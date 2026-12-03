import { checkRestFrom, checkRestWarning, stopSummaryLines } from './verdicts';

// Long drafts, Part C: "where we stopped", shown at the top of the results only
// when some citations were skipped (per-run limit, request budget, or Part D:
// already checked in an earlier run).
// Part D: when citations were cut at the end, a "Check the rest" button starts a
// new run from the first of them, with the SAME draft text as this run.
export default function StopSummary({ stop, running, onCheckRest }) {
  const lines = stopSummaryLines(stop);
  if (lines.length === 0) return null;
  const from = checkRestFrom(stop);
  return (
    <section className="notice stop-summary" role="status" aria-label="Where the check stopped">
      <p><strong>Where the check stopped</strong></p>
      {lines.map((line) => <p key={line}>{line}</p>)}
      {from && onCheckRest && (
        <div className="check-rest">
          {/* Disabled while any check runs, so it cannot start twice. */}
          <button type="button" className="btn btn-secondary" disabled={running}
            onClick={() => onCheckRest(from)}>
            {running ? 'Checking…' : `Check the rest (from citation ${from})`}
          </button>
          <p className="check-rest-warning">{checkRestWarning(from)}</p>
        </div>
      )}
    </section>
  );
}
