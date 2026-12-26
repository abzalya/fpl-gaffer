import { SITE_URL } from "@/lib/sites";

const LINKS = [
  { label: "Home", path: "/" },
  { label: "Projects", path: "/#projects" },
  { label: "Photographs", path: "/photographs" },
  { label: "CV", path: "/cv" },
];

export function SiteHeader() {
  return (
    <header className="site-header">
      {SITE_URL
        ? <a className="site-name" href={`${SITE_URL}/`}>Abzal Amirbay</a>
        : <span className="site-name">Abzal Amirbay</span>}
      <nav className="site-nav" aria-label="Site">
        {LINKS.map(({ label, path }) => SITE_URL
          ? <a key={label} href={SITE_URL + path}>{label}</a>
          : <span key={label}>{label}</span>)}
      </nav>
    </header>
  );
}
