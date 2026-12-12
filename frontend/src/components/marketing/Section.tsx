import type { ReactNode } from "react";
import Container from "./Container";

/**
 * A full-width band (marketing-page §5): white (`surface`) or grey (`page`,
 * with a border top and bottom), 64 / 80 / 96px of padding, and an optional
 * kicker, title and lead above the content.
 */
export default function Section({ id, band = "surface", kicker, kickerClassName = "text-accent", title, lead, center = false, children }: {
  id?: string;
  band?: "surface" | "page";
  kicker?: string;
  kickerClassName?: string;
  title?: string;
  lead?: string;
  center?: boolean;
  children: ReactNode;
}) {
  const head = title ? (
    <SectionHeading id={id ? `${id}-title` : undefined} kicker={kicker} kickerClassName={kickerClassName}
      title={title} lead={lead} className={`mb-10 lg:mb-12 ${center ? "mx-auto max-w-[760px] text-center" : "max-w-[760px]"}`} />
  ) : null;
  return (
    <section id={id} aria-labelledby={title && id ? `${id}-title` : undefined}
      className={`py-16 sm:py-20 lg:py-24 ${band === "page" ? "border-y border-border bg-page" : "bg-surface"}`}>
      <Container>
        {head}
        {children}
      </Container>
    </section>
  );
}

/** A section's kicker, h2 and lead; also used where the heading sits beside art. */
export function SectionHeading({ id, kicker, kickerClassName = "text-accent", title, lead, className = "" }: {
  id?: string;
  kicker?: string;
  kickerClassName?: string;
  title: string;
  lead?: string;
  className?: string;
}) {
  return (
    <div className={className}>
      {kicker && <p className={`mb-3 text-body font-semibold ${kickerClassName}`}>{kicker}</p>}
      <h2 id={id} className="text-section-sm font-bold tracking-[-0.02em] text-text sm:text-section-md lg:text-section-lg">{title}</h2>
      {lead && <p className="mt-4 text-lead text-text-secondary">{lead}</p>}
    </div>
  );
}

/** "Book a demo" links (marketing-page §6.8): an anchor to #demo that also tells the form which mode to open in. */
export const DEMO_EVENT = "transferex:demo";
export type DemoMode = "demo" | "contact";

export function openDemo(mode: DemoMode) {
  window.dispatchEvent(new CustomEvent<DemoMode>(DEMO_EVENT, { detail: mode }));
}
