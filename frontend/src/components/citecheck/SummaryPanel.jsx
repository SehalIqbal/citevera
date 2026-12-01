// The summary tiles above the cards: counts, the "needs a look" rate, requests,
// warnings. The keys are the internal values from the backend report.
const COUNT_LABELS = [
  ['supported', 'Supported'],
  ['contradicted', 'Contradicted'],
  ['cannot tell', 'Needs a look'],
  ['could not verify', 'Could not verify'],
  ['not checked: table or fragment', 'Skipped (table or fragment)'],
  ['retracted', 'Retracted'],
  ['retraction not checked', 'Retraction not checked'],
  ['error', 'Error'],
];

export default function SummaryPanel({ report }) {
  const counts = report.counts || {};
  const rate = report.cannot_tell_rate;   // internal name: the "cannot tell" share
  const used = report.requests_used || {};
  return (
    <section className="check-summary" aria-label="Summary">
      <h2 className="section-title">Summary: {report.citations} citation(s)</h2>
      <div className="summary-counts">
        {COUNT_LABELS.map(([key, label]) => (
          <div key={key} className="summary-count">
            <span className="summary-number">{counts[key] ?? 0}</span>
            <span className="summary-label">{label}</span>
          </div>
        ))}
      </div>
      <p className="summary-line">
        “Needs a look” rate: {rate === null || rate === undefined ? 'n/a' : `${Math.round(rate * 100)}%`}
        {' · '}requests used: {used.groq ?? 0} model, {used.external ?? 0} external
      </p>
      {report.warning && <p className="check-warning" role="alert">{report.warning}</p>}
    </section>
  );
}
