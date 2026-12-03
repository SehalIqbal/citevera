import { stopSummaryLines } from './verdicts';

// Long drafts, Part C: "where we stopped", shown at the top of the results only
// when some citations were skipped by the per-run limit or the request budget.
export default function StopSummary({ stop }) {
  const lines = stopSummaryLines(stop);
  if (lines.length === 0) return null;
  return (
    <section className="notice stop-summary" role="status" aria-label="Where the check stopped">
      <p><strong>Where the check stopped</strong></p>
      {lines.map((line) => <p key={line}>{line}</p>)}
    </section>
  );
}
