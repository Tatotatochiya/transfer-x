import type { ReactNode } from "react";

export type StatusCardTone = "you" | "wait" | "info" | "hold" | "done" | "collapsed" | "closed";

const TONE: Record<StatusCardTone, { bar: string; overline: string }> = {
  you: { bar: "border-t-accent", overline: "text-accent" },
  wait: { bar: "border-t-text-secondary", overline: "text-text-secondary" },
  info: { bar: "border-t-text-secondary", overline: "text-text-secondary" },
  closed: { bar: "border-t-text-secondary", overline: "text-text-secondary" },
  hold: { bar: "border-t-warning-fill", overline: "text-warning-text" },
  done: { bar: "border-t-success", overline: "text-success-text" },
  collapsed: { bar: "border-t-danger", overline: "text-danger-text" },
};

/** The card's box alone: for a status card whose content is replaced (the offer page's inline counter). */
export function StatusCardFrame({ labelledBy, tone, className = "", children }: {
  labelledBy: string; tone: StatusCardTone; className?: string; children: ReactNode;
}) {
  return (
    <section
      aria-labelledby={labelledBy}
      className={`border border-t-[3px] border-border bg-surface p-4 sm:px-5 sm:py-[18px] ${TONE[tone].bar} ${className}`}
    >
      {children}
    </section>
  );
}

/**
 * The one place a transfer page says what happens next and who does it,
 * shared by the deal room and the offer page (deal-room-focus §5.3,
 * offer-room-focus §5.1, app-refresh 3.4). The bar along the top is the
 * tone's colour; "your move" is blue however short the time is, which is the
 * tag's job to say. Text on the left, an optional middle column (`children`),
 * the buttons on the right (`actions`), and anything that spans the card
 * underneath (`footer`). The headline takes focus after an action succeeds,
 * so it has tabIndex -1 and the id `headlineId`.
 */
export default function StatusCardShell({
  tone, overline, meta, tag, headline, headlineId, body, children, actions, footer, stacked = false, className,
}: {
  tone: StatusCardTone;
  overline: string;
  meta?: string;
  /** Top right: how long the viewer has left (a TimeTag). */
  tag?: ReactNode;
  headline: string;
  headlineId: string;
  body?: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
  footer?: ReactNode;
  /** The buttons in a row under the text, for a card that shares its row (the deal page). */
  stacked?: boolean;
  className?: string;
}) {
  return (
    <StatusCardFrame labelledBy={headlineId} tone={tone} className={className}>
      <div className="flex min-h-[22px] flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p className="text-small text-text-secondary">
          <span className={`font-semibold ${TONE[tone].overline}`}>{overline}</span>
          {meta && <>{" · "}{meta}</>}
        </p>
        {tag}
      </div>
      <div className={`mt-1 flex flex-col gap-4 ${stacked ? "" : "sm:flex-row sm:flex-wrap sm:gap-5 lg:flex-nowrap lg:items-start lg:gap-7"}`}>
        <div className={`min-w-0 ${stacked ? "" : "sm:flex-[1_1_360px] lg:flex-1"}`}>
          <h2 id={headlineId} tabIndex={-1} className="text-headline font-bold text-text focus:outline-none">
            {headline}
          </h2>
          {body}
        </div>
        {children}
        {actions && (
          <div className={`flex flex-col gap-2 ${stacked
            ? "sm:flex-row sm:flex-wrap sm:items-center sm:gap-2.5 sm:[&_a]:w-auto sm:[&_button]:w-auto"
            : "sm:mt-1 sm:flex-[0_0_220px] lg:w-[200px] lg:flex-none"}`}>
            {actions}
          </div>
        )}
      </div>
      {footer}
    </StatusCardFrame>
  );
}
