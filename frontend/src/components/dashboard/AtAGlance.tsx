import { Link } from "react-router-dom";

import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { GlanceFigure } from "./glance";

const valueTone = (f: GlanceFigure) => (f.tone === "warning" ? "text-warning-text" : "text-text");
const subTone = (f: GlanceFigure) => (f.tone === "danger" ? "font-semibold text-danger-text" : "text-text-muted");

/**
 * How the club is, in four figures (club-dashboard/simplified.md §4.3), each
 * a link: on laptops a card of rows, below that a grid of tiles (two by two
 * on phones, four in a row from 768px). No header link: the figures are the
 * links. Figures come from `glanceFigures`.
 */
export default function AtAGlance({ figures }: { figures: GlanceFigure[] }) {
  const laptop = useMediaQuery("(min-width: 1280px)");
  const phone = !useMediaQuery("(min-width: 640px)");

  if (laptop) {
    return (
      <section aria-labelledby="glance-heading" className="overflow-hidden rounded-2xl bg-surface ring-1 ring-border">
        <h2 id="glance-heading" className="px-4 pt-4 pb-2 text-section font-bold text-text">At a glance</h2>
        <ul className="divide-y divide-rule">
          {figures.map((f) => (
            <li key={f.key}>
              <Link to={f.to} className="flex min-h-[60px] items-center gap-3 px-4 py-3 hover:bg-surface-inset">
                <span className="min-w-0 flex-1">
                  <span className="block text-caption font-semibold text-text-secondary">{f.label}</span>
                  <span className={`block truncate text-small ${subTone(f)}`}>{f.sub}</span>
                </span>
                <span className={`shrink-0 text-headline font-bold tabular-nums ${valueTone(f)}`}>{f.value}</span>
                <span aria-hidden="true" className="text-text-muted">›</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    );
  }

  return (
    <section aria-labelledby="glance-heading">
      <h2 id="glance-heading" className="mb-2 text-section font-bold text-text">At a glance</h2>
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {figures.map((f) => (
          <li key={f.key} className="min-w-0">
            <Link to={f.to} className="block h-full rounded-2xl bg-surface px-3.5 py-3 ring-1 ring-border hover:ring-accent">
              <span className="block text-caption font-semibold text-text-secondary">{phone ? f.short : f.label}</span>
              <span className={`block text-headline font-bold tabular-nums ${valueTone(f)}`}>{f.value}</span>
              <span className={`block text-small ${subTone(f)}`}>{f.sub}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
