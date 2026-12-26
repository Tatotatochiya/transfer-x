import { Link } from "react-router-dom";

import Spinner from "../../components/ui/Spinner";
import Direction from "../../components/transfer/Direction";
import { useClubDashboard } from "../../hooks/useClubDashboard";
import { liteMoney } from "../../lib/liteMoney";
import { timeTone } from "../../lib/timeLeft";
import type { DashboardItem } from "../../types/api";
import FallbackImage from "../../components/ui/FallbackImage";

const DUE_COLOUR = { urgent: "text-danger-text", soon: "text-warning-text", plain: "text-text-secondary" };

const KIND_WORD: Record<DashboardItem["kind"], string> = {
  offer: "Offer", approval: "Your approval", deal: "Transfer", enquiry: "Enquiry",
};

function deadlineText({ deadline: iso, kind }: DashboardItem): string | null {
  if (!iso) return null;
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return "Due now";
  const days = Math.floor(ms / 86_400_000);
  return days >= 1 ? `${days} day${days === 1 ? "" : "s"} left${kind === "deal" ? "" : " to answer"}` : "Less than a day left";
}

/**
 * Answer offers (README "Screen 1" destination): what is waiting, straight
 * from the Dashboard's list. Offers open as Lite action cards (L4); approvals
 * open /lite/approvals/:id; the rest open their full-app pages.
 *
 * Full-width tappable cards with clean mobile hierarchy so player/club names
 * never wrap vertically on 390px phones.
 */
export default function LiteOffersPage() {
  const { data, isLoading } = useClubDashboard(true);
  const items = data?.waiting_on_you ?? [];

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-lite-title font-extrabold tracking-[-0.02em] text-text sm:text-lite-title-lg">Answer offers</h1>
        <p className="mt-1 text-lite-section text-text-secondary">
          {items.length ? `${items.length} item${items.length === 1 ? "" : "s"} waiting for you. Tap one to open it.` : ""}
        </p>
      </div>
      {isLoading ? (
        <div className="flex justify-center py-12"><Spinner size="lg" /></div>
      ) : items.length === 0 ? (
        <p className="rounded-3xl bg-surface px-8 py-10 text-lite-section text-text ring-1 ring-border">
          Nothing needs you today.
        </p>
      ) : (
        <ul className="flex flex-col gap-4">
          {items.map((item, i) => {
            const due = deadlineText(item);
            return (
              <li key={`${item.kind}-${item.id}`}>
                <Link
                  to={
                    item.kind === "offer"
                      ? `/lite/offers/${item.id}`
                      : item.kind === "approval"
                        ? `/lite/approvals/${item.id}`
                        : item.link
                  }
                  className="block rounded-3xl bg-surface px-5 py-5 sm:px-7 sm:py-6 no-underline ring-1 ring-border transition-transform hover:ring-accent active:scale-[0.99]"
                >
                  {/* Row 1: status pills + mobile chevron */}
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      {item.side && (
                        <Direction side={item.side} detail={KIND_WORD[item.kind].toLowerCase()} className="text-lite-caption font-semibold" />
                      )}
                      {!item.side && (
                        <span className="bg-surface-inset px-3 py-0.5 text-lite-caption font-semibold text-text-secondary">
                          {KIND_WORD[item.kind]}
                        </span>
                      )}
                      <span className="bg-accent-bg px-3 py-0.5 text-lite-caption font-bold text-accent">
                        Your move
                      </span>
                    </div>
                    <span aria-hidden className="text-lite-headline font-bold text-text-muted sm:hidden">›</span>
                  </div>

                  {/* Row 2: photo + name + fee (+ desktop Open pill) */}
                  <div className="mt-3 flex items-center gap-3.5 sm:gap-4">
                    {item.player_name && (
                      <FallbackImage
                        src={item.player_photo_url}
                        name={item.player_name}
                        sizeClass="h-12 w-12 sm:h-16 sm:w-16 text-lite-section sm:text-lite-headline"
                        colorClass="bg-surface-inset text-text-muted"
                        className="shrink-0 font-extrabold"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-baseline justify-between gap-3">
                        <span className="truncate text-lite-section sm:text-lite-headline font-extrabold text-text">
                          {item.player_name ?? "—"}
                        </span>
                        {item.amount != null && (
                          <span className="shrink-0 text-lite-section sm:text-lite-headline font-extrabold tabular-nums text-text">
                            {liteMoney(Number(item.amount))}
                          </span>
                        )}
                      </div>
                      {item.club_name && (
                        <span className="block truncate text-lite-caption text-text-muted">{item.club_name}</span>
                      )}
                    </div>
                    <span className={`hidden sm:flex min-h-[3.25rem] shrink-0 items-center rounded-xl px-6 text-lite-body font-bold ${
                      i === 0 ? "bg-accent text-on-accent" : "text-text ring-1 ring-border"}`}>
                      Open →
                    </span>
                  </div>

                  {/* Row 3: reason + deadline */}
                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                    <span className="text-lite-caption sm:text-lite-body text-text-secondary">{item.reason}</span>
                    {due && item.deadline && <span className={`text-lite-caption font-semibold tabular-nums ${DUE_COLOUR[timeTone(item.deadline)]}`}>{due}</span>}
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
