import { Link } from "react-router-dom";

import { buttonClasses } from "../ui/Button";
import Container from "./Container";
import { HERO } from "./content";
import { Icon } from "./icons";
import OrderBookPreview from "./previews/OrderBookPreview";
import YourMovePreview from "./previews/YourMovePreview";
import { openDemo } from "./Section";

/** Faint pitch markings behind the previews, laptops only (marketing-page §6.2). */
function Pitch() {
  return (
    <svg aria-hidden="true" viewBox="0 0 680 520" preserveAspectRatio="xMidYMid slice"
      className="pointer-events-none absolute -inset-y-10 -left-10 -right-24 hidden h-[calc(100%+80px)] w-[calc(100%+136px)] text-border lg:block"
      fill="none" stroke="currentColor" strokeWidth="2">
      <rect x="1" y="1" width="678" height="518" />
      <path d="M340 1v518" />
      <circle cx="340" cy="260" r="70" />
      <rect x="1" y="150" width="110" height="220" />
      <rect x="569" y="150" width="110" height="220" />
      <rect x="1" y="210" width="40" height="100" />
      <rect x="639" y="210" width="40" height="100" />
    </svg>
  );
}

/**
 * The hero (marketing-page §6.2): the eyebrow, the banner's headline, the lead,
 * Book a demo and See the platform, the member line; then the order book with
 * the "waiting on you" card overlapping its lower edge.
 */
export default function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden bg-surface">
    <Container className="grid items-center gap-10 pt-7 pb-14 sm:pt-12 sm:pb-20 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-14 lg:py-[72px]">
      <div>
        <p className="inline-flex items-center gap-2 rounded-full bg-surface-inset px-3.5 py-1.5 text-small font-semibold text-text-secondary">
          <span aria-hidden="true" className="h-2 w-2 rounded-full bg-brand-mark" />
          {HERO.eyebrow}
        </p>
        <h1 id="hero-title" className="mt-5 max-w-[620px] text-hero-sm font-bold tracking-[-0.02em] text-text sm:text-hero-md lg:text-hero lg:tracking-[-0.025em]">
          {HERO.headline}
        </h1>
        <p className="mt-5 max-w-[580px] text-lead text-text-secondary">{HERO.lead}</p>
        <div className="mt-8 flex flex-col gap-3 sm:flex-row">
          <a href="#demo" onClick={() => openDemo("demo")} className={`${buttonClasses("primary", "lg")} lg:min-h-12`}>
            Book a demo <Icon name="arrowRight" size={18} />
          </a>
          <a href="#platform" className={`${buttonClasses("secondary", "lg")} lg:min-h-12`}>Explore the platform</a>
        </div>
        <p className="mt-6 text-body text-text-muted">
          Already on TransferEx?{" "}
          <Link to="/login" className="font-semibold text-accent hover:text-accent-hover">Log in to the portal →</Link>
        </p>
      </div>

      <div className="relative mx-auto w-full max-w-[560px] lg:max-w-none">
        <Pitch />
        <div className="relative lg:pb-20">
          <OrderBookPreview className="mx-auto lg:mx-0 lg:ml-auto" />
          <YourMovePreview className="mt-3 sm:-mt-6 sm:ml-auto sm:w-[88%] lg:absolute lg:left-[14%] lg:top-auto lg:bottom-0 lg:mt-0 lg:w-full lg:max-w-[400px]" />
        </div>
      </div>
    </Container>
    </section>
  );
}
