import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import TransferExLogo from "../brand/TransferExLogo";
import { buttonClasses } from "../ui/Button";
import Container from "./Container";
import { NAV_LINKS } from "./content";
import { Icon } from "./icons";
import { openDemo } from "./Section";

/**
 * The sticky header (marketing-page §6.1): logo, section links from 1024px,
 * Log in at every width, Book a demo (in the menu on phones), and below
 * 1024px a menu panel that closes on a link, Escape or a click outside.
 */
/** `home` prefixes the section links: "" on the landing page, "/welcome" elsewhere. */
export default function MarketingHeader({ home = "" }: { home?: string }) {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const close = (returnFocus: boolean) => {
      setOpen(false);
      if (returnFocus) menuButton.current?.focus();
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(true); };
    const onClick = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!panel.current?.contains(t) && !menuButton.current?.contains(t)) close(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("mousedown", onClick); };
  }, [open]);

  const closeMenu = () => { setOpen(false); menuButton.current?.focus(); };

  return (
    <header data-scrolled={scrolled || undefined}
      className="sticky top-0 z-30 border-b border-transparent bg-surface/95 backdrop-blur data-[scrolled]:border-border">
      <Container className="flex h-16 items-center gap-4 lg:h-[72px]">
        <a href={home || "#top"} aria-label="TransferEx home" className="shrink-0 rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
          <span className="sm:hidden"><TransferExLogo size={24} /></span>
          <span className="hidden sm:inline lg:hidden"><TransferExLogo size={26} /></span>
          <span className="hidden lg:inline"><TransferExLogo size={30} /></span>
        </a>
        <nav aria-label="Sections" className="ml-auto hidden items-center gap-7 lg:flex">
          {NAV_LINKS.map((l) => (
            <a key={l.href} href={`${home}${l.href}`} className="text-body font-medium text-text-secondary hover:text-text">{l.label}</a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2 lg:ml-6">
          {/* Which size shows is set on a wrapper: buttonClasses() carries its
              own display, which would override a hidden on the same element. */}
          <span className="contents lg:hidden">
            <Link to="/login" className={`${buttonClasses("secondary", "sm")} whitespace-nowrap`}>Log in</Link>
          </span>
          <span className="hidden lg:contents">
            <Link to="/login" className={`${buttonClasses("secondary", "md")} whitespace-nowrap`}>Log in</Link>
          </span>
          <span className="hidden sm:contents lg:hidden">
            <a href={`${home}#demo`} onClick={() => openDemo("demo")} className={`${buttonClasses("primary", "sm")} whitespace-nowrap`}>Book a demo</a>
          </span>
          <span className="hidden lg:contents">
            <a href={`${home}#demo`} onClick={() => openDemo("demo")} className={`${buttonClasses("primary", "md")} whitespace-nowrap`}>Book a demo</a>
          </span>
          <button ref={menuButton} type="button" onClick={() => setOpen((o) => !o)}
            aria-expanded={open} aria-controls="marketing-menu" aria-label={open ? "Close menu" : "Open menu"}
            className="grid h-11 w-11 place-items-center rounded-lg text-text ring-1 ring-input-border hover:bg-surface-inset lg:hidden">
            <Icon name={open ? "close" : "menu"} size={20} />
          </button>
        </div>
      </Container>
      {open && (
        <div ref={panel} id="marketing-menu" className="border-t border-border bg-surface lg:hidden">
          <Container className="flex flex-col py-2">
            {NAV_LINKS.map((l) => (
              <a key={l.href} href={`${home}${l.href}`} onClick={closeMenu}
                className="flex min-h-12 items-center text-body font-medium text-text hover:text-accent">{l.label}</a>
            ))}
            <span className="contents sm:hidden">
              <a href={`${home}#demo`} onClick={() => { openDemo("demo"); closeMenu(); }}
                className={`${buttonClasses("primary", "lg")} mt-2 mb-2 w-full`}>Book a demo</a>
            </span>
          </Container>
        </div>
      )}
    </header>
  );
}
