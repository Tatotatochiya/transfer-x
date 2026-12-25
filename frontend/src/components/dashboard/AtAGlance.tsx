import { Link } from "react-router-dom";

import type { GlanceFigure } from "./glance";

/**
 * How the club is, in four figures (app-refresh 5.2), each a link: rows on
 * phones and laptops, one row of four from 640 to 1279px. Figures come from
 * `glanceFigures`.
 */
export default function AtAGlance({ figures }: { figures: GlanceFigure[] }) {
  return (
    <section aria-labelledby="glance-heading" className="bg-surface pb-1 ring-1 ring-border">
      <h2 id="glance-heading" className="px-4 pb-1.5 pt-4 text-section font-bold text-text sm:px-5">At a glance</h2>
      <ul className="px-4 sm:px-5 sm:max-xl:grid sm:max-xl:grid-cols-4 sm:max-xl:gap-4 sm:max-xl:pb-3">
        {figures.map((f) => (
          <li key={f.key} className="min-w-0 border-t border-rule first:border-t-0 sm:max-xl:border-t-0">
            <Link to={f.to}
              className="group flex min-h-11 items-center gap-3 py-2.5 no-underline sm:max-xl:h-full sm:max-xl:flex-col sm:max-xl:items-start sm:max-xl:gap-0 sm:max-xl:py-1">
              <span className="min-w-0 flex-1">
                <span className="block text-body text-text group-hover:underline">{f.label}</span>
                <span className={`block text-small ${f.warn ? "font-semibold text-warning-text" : "text-text-muted"}`}>{f.sub}</span>
              </span>
              <span className="shrink-0 text-section font-bold tabular-nums text-text sm:max-xl:order-first">{f.value}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
