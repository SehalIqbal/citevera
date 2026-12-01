import { HOW_TO_READ } from './verdicts';

// F2 point 7: a small box that opens and closes (a real <details> element, so it
// works with the keyboard), one plain line per stamp.
export default function HowToRead() {
  return (
    <details className="how-to-read">
      <summary>How to read this</summary>
      <ul>
        {HOW_TO_READ.map(([css, label, text]) => (
          <li key={label}>
            <span className={`stamp stamp-small stamp-${css}`}>{label}</span>
            <span>{text}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
