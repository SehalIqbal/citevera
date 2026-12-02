import { BRAND } from '../brand';
import './Layout.css';

// Page frame (F3 plain look): the name and a small "Beta", the page, the footer.
export default function Layout({ children }) {
  return (
    <div className="layout">
      <header className="site-header">
        <a className="brand" href="/">{BRAND.name}</a>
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
