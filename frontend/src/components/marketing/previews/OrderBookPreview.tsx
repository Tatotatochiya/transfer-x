import PreviewCard, { Initials } from "./PreviewCard";

const MARKERS = [
  { label: "Model £4.0M", at: 50, below: true, dot: "h-2.5 w-2.5 bg-text-muted ring-2 ring-surface" },
  { label: "Best bid £4.2M", at: 66, below: false, dot: "h-3 w-3 bg-text ring-2 ring-surface" },
  { label: "Asking £4.5M", at: 88, below: true, dot: "h-3.5 w-3.5 bg-surface ring-2 ring-text-secondary" },
];

const ROWS = [
  { club: "Ashfield United", initials: "AU", status: "Countered · your move", yours: true, fee: "£4.2M", best: true },
  { club: "Castlebrook", initials: "CB", status: "New offer", yours: false, fee: "£3.9M", best: false },
  { club: "A Championship club", initials: "?", status: "Anonymous · new offer", yours: false, fee: "£3.6M", best: false },
];

/** The order book for a listed player (marketing-page §7.1). */
export default function OrderBookPreview({ className = "" }: { className?: string }) {
  return (
    <PreviewCard className={className}
      caption="Order book for Marcus Webb: three offers, best £4.2M from Ashfield United, against a model value of £4.0M and an asking price of £4.5M.">
      <div className="flex items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <p className="text-body font-bold text-text">Marcus Webb</p>
          <p className="text-small text-text-muted">MID · Meridian FC</p>
        </div>
        <span className="shrink-0 rounded-full bg-surface-inset px-2.5 py-1 text-caption font-semibold text-text-secondary">Order book · 3</span>
      </div>
      {/* The price ladder: labels alternate above and below so they never overlap. */}
      <div className="relative mx-5 mt-2 mb-1 h-[68px]">
        <div className="absolute inset-x-0 top-[31px] h-1.5 rounded-full bg-surface-inset" />
        <div className="absolute top-[31px] h-1.5 rounded-full bg-border" style={{ left: "50%", width: "38%" }} />
        {MARKERS.map((m) => (
          <span key={m.label} className="absolute top-[34px] -translate-x-1/2 -translate-y-1/2" style={{ left: `${m.at}%` }}>
            <span className={`block rounded-full ${m.dot}`} />
            <span className={`absolute left-1/2 -translate-x-1/2 whitespace-nowrap text-caption font-semibold text-text-secondary ${m.below ? "top-4" : "bottom-4"}`}>
              {m.label}
            </span>
          </span>
        ))}
      </div>
      <ul className="divide-y divide-rule-faint border-t border-rule-faint">
        {ROWS.map((r) => (
          <li key={r.club} className="flex items-center gap-3 px-5 py-3">
            <Initials text={r.initials} />
            <span className="min-w-0 flex-1">
              <span className="flex items-center gap-2">
                <span className="truncate text-body font-semibold text-text">{r.club}</span>
                {r.best && <span className="shrink-0 rounded-md bg-success-bg px-1.5 text-caption font-semibold text-success-text">Best</span>}
              </span>
              <span className={`block truncate text-small ${r.yours ? "font-semibold text-danger-text" : "text-text-secondary"}`}>{r.status}</span>
            </span>
            <span className="shrink-0 text-body font-bold tabular-nums text-text">{r.fee}</span>
          </li>
        ))}
      </ul>
    </PreviewCard>
  );
}
