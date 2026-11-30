// The summary above the cards: counts, the "cannot tell" rate, requests, warnings.
const COUNT_LABELS = [
  ['supported', 'Supported'],
  ['contradicted', 'Contradicted'],
  ['cannot tell', 'Cannot tell'],
  ['could not verify', 'Could not verify'],
  ['not checked: table or fragment', 'Not checked: table or fragment'],
  ['retracted', 'Retracted'],
  ['retraction not checked', 'Retraction not checked'],
  ['error', 'Error'],
];

export default function SummaryPanel({ report }) {
  const counts = report.counts || {};
  const rate = report.cannot_tell_rate;
  const used = report.requests_used || {};
  return (
    <section className="check-summary">
      <h3>Summary: {report.citations} citation(s)</h3>
      <div className="summary-counts">
        {COUNT_LABELS.map(([key, label]) => (
          <div key={key} className="summary-count">
            <span className="summary-number">{counts[key] ?? 0}</span>
            <span className="summary-label">{label}</span>
          </div>
        ))}
      </div>
      <p className="summary-line">
        “Cannot tell” rate: {rate === null || rate === undefined ? 'n/a' : `${Math.round(rate * 100)}%`}
        {' · '}requests used: {used.groq ?? 0} model, {used.external ?? 0} external
      </p>
      {report.warning && <p className="check-warning">{report.warning}</p>}
    </section>
  );
}
