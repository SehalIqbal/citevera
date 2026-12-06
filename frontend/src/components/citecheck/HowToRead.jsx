import { HOW_TO_READ, HOW_TO_READ_INTRO, HOW_TO_READ_TITLE } from './verdicts';

// "What the words mean" (was "How to read this"): a small box that opens and
// closes (a real <details> element, so it works with the keyboard). First one
// line on what "our model" means, then one plain line per word. A line without
// a badge style shows its words in bold instead.
export default function HowToRead() {
  return (
    <details className="how-to-read">
      <summary>{HOW_TO_READ_TITLE}</summary>
      <p>{HOW_TO_READ_INTRO}</p>
      <ul>
        {HOW_TO_READ.map(([css, label, text]) => (
          <li key={label}>
            <span className={css ? `badge badge-${css}` : 'how-to-read-term'}>{label}</span>
            <span>{text}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
