
const LINKS = [
  { label: "Home", path: "/" },
  { label: "Projects", path: "/#projects" },
  { label: "Photographs", path: "/photographs" },
  { label: "CV", path: "/cv" },
];

// site is the address of the portfolio
export function SiteHeader({ site }: { site: string }) {
  return (
    <header className="site-header">
      <a className="site-name" href={`${site}/`}>Abzal Amirbay</a>
      <nav className="site-nav" aria-label="Site">
        {LINKS.map(({ label, path }) => <a key={label} href={site + path}>{label}</a>)}
      </nav>
    </header>
  );
}
