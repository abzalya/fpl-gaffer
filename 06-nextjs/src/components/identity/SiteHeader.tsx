
const LINKS = [
  { label: "Home", path: "/" },
  { label: "Projects", path: "/#projects" },
  { label: "Photographs", path: "/photographs" },
  { label: "CV", path: "/cv" },
];

// site is the address of the portfolio. Without it, the words have no link
export function SiteHeader({ site }: { site: string | undefined }) {
  return (
    <header className="site-header">
      {site
        ? <a className="site-name" href={`${site}/`}>Abzal Amirbay</a>
        : <span className="site-name">Abzal Amirbay</span>}
      <nav className="site-nav" aria-label="Site">
        {LINKS.map(({ label, path }) => site
          ? <a key={label} href={site + path}>{label}</a>
          : <span key={label}>{label}</span>)}
      </nav>
    </header>
  );
}
