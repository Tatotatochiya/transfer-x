import type { ReactNode } from "react";
import type { Deal } from "../../types/api";
import { useNow } from "../../hooks/useNow";
import { expiryWhen, timeLabel, timeTone } from "../../lib/timeLeft";
import type { RealWorld } from "./dealStatus";

const DAY = 86_400_000;

/** "1 January", with the year only when it's most of one away. */
function day(iso: string | number, now: number, time = false): string {
  const d = new Date(iso);
  const far = Math.abs(d.getTime() - now) > 300 * DAY;
  const text = d.toLocaleDateString("en-GB", { day: "numeric", month: "long", ...(far && { year: "numeric" }) });
  return time ? `${text}, ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}` : text;
}

const LEFT = { urgent: "font-semibold text-danger-text", soon: "font-semibold text-warning-text", plain: "" } as const;

interface KeyDate { key: string; label: string; title?: string; text: ReactNode }

/**
 * What the calendar does to an open deal (app-refresh 8.2): today, when the
 * buying club's window opens, and when the deal collapses. Everyone on the
 * deal sees the buying club's window, whichever country they're in. Nothing
 * at all when the deal waits for no date.
 */
export default function DealKeyDates({ deal, realWorld, yours }: {
  deal: Deal;
  realWorld: RealWorld | undefined;
  /** It's the viewer's move, so a short deadline is coloured. */
  yours: boolean;
}) {
  const now = useNow();
  if (deal.status !== "IN_PROGRESS" && deal.status !== "PENDING_COMPLETION") return null;
  const dates: KeyDate[] = [];

  const country = realWorld?.window_country;
  if (realWorld?.window && realWorld.window_opens_at) {
    const opens = country ? `${country}${country.endsWith("s") ? "’" : "’s"} window opens.` : "The transfer window opens.";
    dates.push({
      key: "opens", label: day(realWorld.window_opens_at, now), title: expiryWhen(realWorld.window_opens_at),
      // A hold can outlast the window's opening.
      text: realWorld.hold ? opens : `${opens} The deal can complete from here.`,
    });
  } else if (realWorld?.window) {
    dates.push({ key: "opens", label: "No date yet", text: realWorld.window });
  }
  if (deal.expires_at) {
    const passed = new Date(deal.expires_at).getTime() <= now;
    dates.push({
      key: "expires", label: day(deal.expires_at, now, true), title: expiryWhen(deal.expires_at),
      text: <><span className={yours ? LEFT[timeTone(deal.expires_at, now)] : ""}>{timeLabel(deal.expires_at, { now })}.</span>{" "}
        {passed ? "The deal is about to collapse." : "The deal collapses if it isn’t complete by then."}</>,
    });
  }
  if (dates.length === 0) return null;

  return (
    <section aria-labelledby="deal-dates-heading" className="@container bg-surface p-4 ring-1 ring-inset ring-border sm:px-5 sm:py-[18px]">
      <h2 id="deal-dates-heading" className="text-section font-semibold text-text">Key dates</h2>
      <ol className="mt-2.5">
        {[{ key: "today", label: "Today", text: day(now, now) } as KeyDate, ...dates].map((d, i) => (
          <li key={d.key} className="group relative flex gap-2.5 pb-3 text-body last:pb-0">
            <span aria-hidden className="absolute bottom-0 left-[6.5px] top-5 w-px bg-input-border group-last:hidden" />
            <span aria-hidden className={`relative mt-[5px] h-3.5 w-3.5 shrink-0 border-2 border-text ${i === 0 ? "bg-text" : "bg-surface"}`} />
            <div className="min-w-0 flex-1 @sm:flex @sm:gap-3">
              <p title={d.title} className="font-semibold text-text @sm:w-[150px] @sm:shrink-0">{d.label}</p>
              <p className="min-w-0 text-text-secondary">{d.text}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
