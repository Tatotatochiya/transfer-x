import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import { formatCompact, formatCompactCurrency, formatDate } from "../../lib/utils";
import { useAuthStore } from "../../store/auth";
import type { FairValueSignal, PlayerDetail, PlayerLedger, Sale } from "../../types/api";
import { monthsRemaining, monthYear, timeLeft } from "../players/ledger/FactsStrip";
import FallbackImage from "../ui/FallbackImage";
import PlayerLink from "../ui/PlayerLink";

function Fact({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="min-w-0 border-t border-rule-faint px-4 py-2.5">
      <dt className="text-caption font-semibold text-text-secondary">{label}</dt>
      <dd className="text-body font-bold tabular-nums text-text">{value}</dd>
      {sub && <dd className="text-small text-text-muted">{sub}</dd>}
    </div>
  );
}

/**
 * Who the offer is for, and the four figures a club prices him from: what his
 * club asks, the model's value, the last fee and how long his contract has
 * left (review R-12). They were all on the page before this one.
 */
export default function PricingContext({ player, sale, listingLoading }: {
  player: PlayerDetail;
  /** His open listing, if he has one. */
  sale: Sale | null;
  listingLoading: boolean;
}) {
  const isAuthenticated = !!useAuthStore((s) => s.accessToken);
  // The same keys as the player page and the listing, so coming from there
  // costs no request.
  const { data: fairValue, isLoading: valueLoading } = useQuery<FairValueSignal | null>({
    queryKey: ["valuation", player.id],
    queryFn: () => api.get<FairValueSignal>(`/valuation/players/${player.id}`).then((r) => r.data).catch(() => null),
    staleTime: 300_000,
  });
  const { data: ledger, isLoading: ledgerLoading } = useQuery<PlayerLedger>({
    queryKey: ["players", player.id, "ledger", isAuthenticated],
    queryFn: () => api.get<PlayerLedger>(`/players/market/${player.id}/ledger`).then((r) => r.data),
    staleTime: 300_000,
  });

  const last = ledger?.last_transfer;
  const end = player.active_contract?.end_date ?? player.contract_expiry ?? null;
  // Fall through the real-world club before "Free agent": an outside player
  // has no TransferEx club but is under contract elsewhere (ADR 0003).
  const club = player.current_club?.name ?? player.world_team?.name ?? player.team_name ?? "Free agent";

  return (
    <section aria-label={`About ${player.name}`} className="mb-6 overflow-hidden rounded-xl bg-surface ring-1 ring-border">
      <div className="flex items-center gap-3 px-4 py-3">
        <FallbackImage src={player.photo_url} name={player.name} sizeClass="h-12 w-12 text-section" colorClass="bg-surface-inset text-text-muted" />
        <div className="min-w-0">
          <PlayerLink id={player.id} name={player.name} className="block truncate text-body font-semibold text-text" />
          <p className="mt-0.5 text-small text-text-muted">
            {[player.position ?? "No position", player.age != null ? `${player.age}` : null, club].filter(Boolean).join(" · ")}
          </p>
        </div>
      </div>
      <dl className="grid grid-cols-2 sm:grid-cols-4">
        <Fact
          label="Asking price"
          value={listingLoading ? "…" : !sale ? "Not listed" : sale.availability === "LOAN" ? "Loan only"
            : sale.asking_price != null ? formatCompact(Number(sale.asking_price)) : "Not given"}
          sub={sale?.deadline ? `Offers by ${formatDate(sale.deadline)}` : undefined}
        />
        <Fact
          label="Model value"
          value={valueLoading ? "…" : fairValue ? formatCompactCurrency(Number(fairValue.fair_value)) : "None yet"}
          sub={fairValue ? `${formatCompactCurrency(Number(fairValue.fair_value_low))}–${formatCompactCurrency(Number(fairValue.fair_value_high))}` : undefined}
        />
        <Fact
          label="Last fee"
          value={ledgerLoading ? "…" : last ? formatCompact(last.fee_gbp) : "Not on record"}
          sub={last ? [monthYear(last.date), last.to ? `to ${last.to}` : null].filter(Boolean).join(", ") : undefined}
        />
        <Fact label="Contract until" value={end ? formatDate(end) : "Not on record"} sub={end ? timeLeft(monthsRemaining(end)) : undefined} />
      </dl>
    </section>
  );
}
