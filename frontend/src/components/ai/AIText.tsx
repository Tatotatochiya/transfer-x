import type { ReactNode } from "react";

import type { KeyFigure } from "../../types/api";
import { formatCompactCurrency, formatCompactIn, formatDate } from "../../lib/utils";

const MONTH = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|January|February|March|April|June|July|August|September|October|November|December)";
/** Amounts, percentages, dates and match statistics: what a reader scans for. */
const FIGURE = new RegExp(
  "(" + [
    "[£€$]\\s?\\d[\\d,]*(?:\\.\\d+)?\\s?(?:million|billion|thousand|bn|m|k)?(?![A-Za-z])(?: a week)?",
    "\\d+(?:\\.\\d+)?%",
    `\\d{1,2} ${MONTH}(?: \\d{4})?(?![A-Za-z])`,
    "\\d[\\d,]*(?:\\.\\d+)? (?:goals?|assists?|appearances|minutes)\\b",
  ].join("|") + ")", "gi");
const AMOUNT = /^([£€$])\s?(\d[\d,]*(?:\.\d+)?)\s?(million|billion|thousand|bn|m|k)?( a week)?$/i;
const UNIT: Record<string, number> = { m: 1e6, million: 1e6, k: 1e3, thousand: 1e3, bn: 1e9, billion: 1e9 };

/** "£12.9m" as the rest of the app writes it: "£12.9M". */
function asWritten(figure: string): string {
  const m = AMOUNT.exec(figure);
  if (!m) return figure;
  const [, symbol, number, unit, week] = m;
  if (!unit) return figure;
  // £37.5k a week keeps its half: rounded, two wages could read the same.
  if (/^k|^t/i.test(unit)) return `${symbol}${number}K${week ?? ""}`;
  return formatCompactIn(symbol, Number(number.replace(/,/g, "")) * UNIT[unit.toLowerCase()]) + (week ?? "");
}

/**
 * Words the AI wrote, as plain text with the figures in bold. The server
 * checks the figures (backend/app/ai/text.py); this only sets them. Use it for
 * every piece of AI text, so answers read the same everywhere.
 */
export default function AIText({ children }: { children: string | null | undefined }) {
  if (!children) return null;
  const parts: ReactNode[] = children.replace(/\*\*|__|`/g, "").split(FIGURE).map((part, i) =>
    i % 2 ? <strong key={i} className="font-semibold tabular-nums text-text">{asWritten(part)}</strong> : part);
  return <>{parts}</>;
}

/** A short list of AI sentences. */
export function AIPoints({ items, className = "" }: { items: string[] | undefined; className?: string }) {
  if (!items?.length) return null;
  return (
    <ul className={`list-disc space-y-1 pl-4 text-body text-text-secondary ${className}`}>
      {items.map((t) => <li key={t}><AIText>{t}</AIText></li>)}
    </ul>
  );
}

function value(f: KeyFigure): string {
  if (f.value == null) return "—";
  if (f.kind === "money") {
    return Array.isArray(f.value)
      ? f.value.map((v) => formatCompactCurrency(Number(v))).join("–")
      : formatCompactCurrency(Number(f.value));
  }
  if (f.kind === "percent") return `${f.value}%`;
  if (f.kind === "date") return formatDate(String(f.value));
  return typeof f.value === "number" ? f.value.toLocaleString("en-GB") : String(f.value);
}

/** The figures behind the words. TransferEx's own, never the model's. */
export function KeyFigures({ figures, className = "" }: { figures: KeyFigure[] | undefined; className?: string }) {
  if (!figures?.length) return null;
  return (
    <dl className={`grid grid-cols-2 gap-x-6 gap-y-3 sm:flex sm:flex-wrap ${className}`}>
      {figures.map((f) => (
        <div key={f.label} className="min-w-0">
          <dt className="text-small text-text-muted">{f.label}</dt>
          <dd className="text-section font-bold tabular-nums text-text">{value(f)}</dd>
          {f.note && <dd className="text-small text-text-secondary">{f.note}</dd>}
        </div>
      ))}
    </dl>
  );
}
