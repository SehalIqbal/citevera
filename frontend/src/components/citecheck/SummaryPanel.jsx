// The summary tiles above the cards. Each citation is counted ONCE, in its most
// important category (backend "summary_counts", F2 point 4). The keys are the
// internal values from the backend report.
const TILES = [
  ['retracted', 'Retracted'],
  ['contradicted', 'Contradicted'],
  ['could not verify', 'Could not verify'],
  ['error', 'Error'],
  ['cannot tell', 'Needs a look'],
  ['supported', 'Supported'],
  ['not checked: table or fragment', 'Skipped'],
];

function plural(count, word) {
  return `${count} ${word}${count === 1 ? '' : 's'}`;
}

export default function SummaryPanel({ report }) {
  const counts = report.summary_counts || {};
  const skipped = counts.skipped ?? 0;
  const seconds = report.seconds;
  const tokens = report.model_tokens;
  return (
    <section className="check-summary" aria-label="Summary">
      <h2 className="section-title">Summary: {plural(report.citations, 'citation')}</h2>
      <p className="summary-attention">
        <strong>{counts.need_attention ?? 0} need attention</strong>, {counts.look_fine ?? 0} look fine
        {skipped > 0 ? `, ${skipped} skipped` : ''}.
      </p>
      <div className="summary-counts">
        {TILES.map(([key, label]) => (
          <div key={key} className="summary-count">
            <span className="summary-number">{counts[key] ?? 0}</span>
            <span className="summary-label">{label}</span>
          </div>
        ))}
      </div>
      <p className="summary-line">
        Run time: {seconds === undefined || seconds === null ? 'n/a' : `${seconds} s`}
        {' · '}model tokens: {tokens ? tokens.toLocaleString() : 'not available'}
        {' · '}cost: {report.cost || 'price not set'}
      </p>
      {report.warning && <p className="check-warning" role="alert">{report.warning}</p>}
    </section>
  );
}
