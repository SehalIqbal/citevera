import { HOW_TO_READ } from './verdicts';

// "How to read this": a small box that opens and closes (a real <details>
// element, so it works with the keyboard), one plain line per badge.
export default function HowToRead() {
  return (
    <details className="how-to-read">
      <summary>How to read this</summary>
      <ul>
        {HOW_TO_READ.map(([css, label, text]) => (
          <li key={label}>
            <span className={`badge badge-${css}`}>{label}</span>
            <span>{text}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
