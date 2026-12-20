import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type { Club } from "../../types/api";
import { useAuth } from "../../hooks/useAuth";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";

/**
 * Buy a player and Sell a player in the full app's top bar on every page:
 * buying and selling are what TransferEx is for, so both are always one click
 * away. Styled with semantic directional tints (dir-buy-* / dir-sell-*) so
 * they stand out and match BUY/SELL badges across the app without competing
 * with a page's single solid primary blue CTA (bg-accent).
 */
export default function MarketActions({ compact = false, divider = false }: { compact?: boolean; divider?: boolean }) {
  const { isAuthenticated, userType, hasClub, viewedBy } = useAuth();
  const { can } = useClubCapabilities();
  const eligible = isAuthenticated && userType === "CLUB" && hasClub && !viewedBy && can("MARKET_WRITE");
  const { data: myClub } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: eligible,
    staleTime: 60_000,
    retry: false,
  });
  if (!eligible) return null;
  const canSell = myClub?.playable !== false;
  const base = `inline-flex items-center gap-1.5 rounded-lg font-semibold no-underline transition-all hover:brightness-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent whitespace-nowrap ${
    compact ? "h-9 px-2.5 text-caption" : "h-9 px-3 text-small"
  }`;
  const buyCls = `${base} bg-dir-buy-bg text-dir-buy-text ring-1 ring-dir-buy-ring`;
  const sellCls = `${base} bg-dir-sell-bg text-dir-sell-text ring-1 ring-dir-sell-ring`;

  return (
    <div className="flex shrink-0 items-center gap-2">
      <Link to="/players/market" aria-label="Buy a player" className={buyCls}>
        <svg aria-hidden className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
          <circle cx="9" cy="8" r="3.5" />
          <path strokeLinecap="round" d="M2.5 20c.6-3.4 3.3-5.5 6.5-5.5s5.9 2.1 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M18.5 14.8c1.6.8 2.7 2.6 3 5.2" />
        </svg>
        {compact ? "Buy" : "Buy a player"}
      </Link>
      {canSell && (
        <Link to="/sales/new" aria-label="Sell a player" className={sellCls}>
          <svg aria-hidden className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinejoin="round" d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9-9-9Z" />
            <circle cx="7.5" cy="7.5" r="1.5" />
          </svg>
          {compact ? "Sell" : "Sell a player"}
        </Link>
      )}
      {/* Sets them apart from search, in the desktop top bar. */}
      {divider && <div aria-hidden className="ml-1 h-6 w-px bg-border" />}
    </div>
  );
}
