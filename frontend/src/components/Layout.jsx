import { BRAND } from '../brand';
import './Layout.css';

// The logo: a dotted circle with a red check mark (inline SVG, no image file).
function Logo() {
  return (
    <svg className="logo-mark" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <circle cx="24" cy="24" r="20" fill="none" stroke="currentColor" strokeWidth="3"
        strokeDasharray="5 4" />
      <path d="M14 25l7 7 13-15" fill="none" stroke="#B3261E" strokeWidth="5"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// Page frame (F4): the logo, the name and a small "Friends beta" pill, the page,
// the footer.
export default function Layout({ children }) {
  return (
    <div className="layout">
      <header className="site-header">
        <a className="brand" href="/" aria-label={`${BRAND.name} home`}>
          <Logo />
          <span className="wordmark">{BRAND.name}</span>
        </a>
        <span className="beta-tag">{BRAND.tag}</span>
      </header>

      <main className="main-content">
        {children}
      </main>

      <footer className="site-footer">
        <p>{BRAND.footer}</p>
      </footer>
    </div>
  );
}
