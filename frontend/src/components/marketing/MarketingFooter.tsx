import { Link } from "react-router-dom";

import TransferExLogo from "../brand/TransferExLogo";
import { buttonClasses } from "../ui/Button";
import Container from "./Container";
import { FOOTER } from "./content";

/** The footer (marketing-page §6.12): brand, three link columns, and the © line. */
/** `home` prefixes the section links: "" on the landing page, "/welcome" elsewhere. */
export default function MarketingFooter({ home = "" }: { home?: string }) {
  const [platform, company, legal] = FOOTER.columns;
  const column = (c: (typeof FOOTER.columns)[number], className = "") => (
    <nav key={c.title} aria-labelledby={`footer-${c.title}`} className={className}>
      <h3 id={`footer-${c.title}`} className="mb-3 text-small font-bold text-text">{c.title}</h3>
      <ul className="space-y-1 sm:space-y-2">
        {c.links.map((l) => (
          <li key={l.label}>
            {l.href.startsWith("/")
              ? <Link to={l.href} className="flex min-h-11 items-center text-body text-text-secondary hover:text-text sm:min-h-0">{l.label}</Link>
              : <a href={`${home}${l.href}`} className="flex min-h-11 items-center text-body text-text-secondary hover:text-text sm:min-h-0">{l.label}</a>}
          </li>
        ))}
      </ul>
    </nav>
  );
  return (
    <footer className="border-t border-border bg-surface">
      <Container className="py-12 lg:py-16">
        <div className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 lg:grid-cols-[1.6fr_1fr_1fr_1fr] lg:gap-10">
          <div className="col-span-2 sm:col-span-3 lg:col-span-1">
            <TransferExLogo size={28} football />
            <p className="mt-4 max-w-[320px] text-body text-text-secondary">{FOOTER.tagline}</p>
            <Link to="/login" className={`${buttonClasses("secondary", "sm")} mt-5`}>Log in to the portal</Link>
          </div>
          {column(platform)}
          {column(company)}
          {column(legal, "col-span-2 sm:col-span-1")}
        </div>
        <div className="mt-12 flex flex-col gap-2 border-t border-border pt-6 text-small text-text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>© {new Date().getFullYear()} TransferEx</p>
          <p>{FOOTER.values}</p>
        </div>
      </Container>
    </footer>
  );
}
