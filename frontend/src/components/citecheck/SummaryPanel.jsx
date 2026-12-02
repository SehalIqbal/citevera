import { summarySentence } from './verdicts';

// F3: the summary in one sentence, one small grey line (time, tokens, cost) and
// a plain yellow notice when a data source did not answer. The filter buttons
// with counts are on the page itself; there are no count tiles any more.
export default function SummaryPanel({ report }) {
  const seconds = report.seconds;
  const tokens = report.model_tokens;
  return (
    <section className="check-summary" aria-label="Summary">
      <p className="summary-sentence">{summarySentence(report)}</p>
      <p className="summary-line">
        Run time: {seconds === undefined || seconds === null ? 'n/a' : `${seconds} s`}
        {' · '}model tokens: {tokens ? tokens.toLocaleString() : 'not available'}
        {' · '}cost: {report.cost || 'price not set'}
      </p>
      {report.warning && <p className="notice" role="alert">{report.warning}</p>}
    </section>
  );
}
