import type { ReactNode } from "react";

/** Which way a player goes, from the viewer's side. */
export interface DirectionProps {
  side: "BUYING" | "SELLING";
  /** The other club, as the API names it ("A Premier League club" when hidden). */
  club?: string | null;
  loan?: boolean;
  /** Added after the words: "listed", "offer". */
  detail?: string | null;
}

/** "Buying from Tottenham", "Loan to Fulham": also the words for an aria-label. */
export function directionText({ side, club, loan = false, detail }: DirectionProps): string {
  const buying = side === "BUYING";
  const words = loan
    ? club ? `Loan ${buying ? "from" : "to"} ${club}` : buying ? "Loan in" : "Loan out"
    : `${buying ? "Buying" : "Selling"}${club ? ` ${buying ? "from" : "to"} ${club}` : ""}`;
  return detail ? `${words} · ${detail}` : words;
}

/**
 * Buying, selling or a loan (app-refresh 3.2): the logo's arrow and words, no
 * colour. The arrow points left for a player coming in, right for one going.
 */
export default function Direction({ className = "text-small", clubNode, ...props }: DirectionProps & {
  /** Shown in place of the club's name, which is still needed: a link to it. */
  clubNode?: ReactNode;
  /** The text role; Lite passes its own. */
  className?: string;
}) {
  const text = directionText(props);
  return (
    <span className={`inline-flex min-w-0 max-w-full items-center gap-1.5 text-text-secondary ${className}`}>
      <svg aria-hidden="true" viewBox="0 0 15 10" className={`h-2.5 w-[15px] shrink-0 text-text ${props.side === "BUYING" ? "rotate-180" : ""}`}>
        <path d="M0 3h8V0l7 5-7 5V7H0z" fill="currentColor" />
      </svg>
      <span className="truncate">{clubNode && props.club ? <>{text.slice(0, text.lastIndexOf(props.club))}{clubNode}</> : text}</span>
    </span>
  );
}
