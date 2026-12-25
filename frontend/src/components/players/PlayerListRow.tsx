import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { FairValueSignal, Player, PlayerDetail } from "../../types/api";
import Badge from "../ui/Badge";
import ClubLink from "../ui/ClubLink";
import PlayerLink from "../ui/PlayerLink";
import FormBadge from "./FormBadge";
import { positionVariant, playerStatusVariant, playerStatusLabel } from "../../lib/badges";
import AddToShortlistButton from "../scouting/AddToShortlistButton";
import { useCompare } from "../../context/CompareContext";
import { formatCompactCurrency, formatCurrency } from "../../lib/utils";
import { modelGap } from "../../lib/modelGap";
import FallbackImage from "../ui/FallbackImage";
import { askingPrice } from "../../lib/playerPrice";

interface PlayerListRowProps {
  player: Player;
  formScore?: number | null;
  fairValueSignal?: FairValueSignal | null;
  /** Hide the Make offer / Shortlist actions for viewers who can't act (agents, players, logged out). */
  canAct?: boolean;
}

export default function PlayerListRow({ player, formScore, fairValueSignal, canAct = true }: PlayerListRowProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { toggle, has } = useCompare();
  const comparing = has(player.id);
  const divergence = fairValueSignal?.divergence ?? null;
  const gap = divergence && modelGap(divergence.pct, "buyer", fairValueSignal?.confidence);
  const asking = askingPrice(player, fairValueSignal);
  const bargain = divergence?.band === "WELL_BELOW" || divergence?.band === "BELOW";

  function prefetch() {
    queryClient.prefetchQuery({
      queryKey: ["players", "market", player.id],
      queryFn: () => api.get<PlayerDetail>(`/players/market/${player.id}`).then((r) => r.data),
      staleTime: 60_000,
    });
  }

  const displayStatus = (player.current_club || player.world_team || player.team_name)
    ? { variant: "neutral" as const, label: "Contracted" }
    : { variant: playerStatusVariant(player.status), label: playerStatusLabel(player.status) };

  return (
    <div
      onMouseEnter={prefetch}
      onClick={() => navigate(`/players/market/${player.id}`)}
      className={`cursor-pointer bg-surface ring-1 px-5 py-4 transition-all hover:ring-accent ${
        bargain ? "ring-success-ring" : "ring-border"
      }`}
    >
      <div className="flex flex-wrap items-center gap-5">
        {/* Avatar + identity */}
        <div className="flex flex-1 basis-[200px] items-center gap-3 min-w-0">
          <FallbackImage src={player.photo_url} name={player.name} sizeClass="h-11 w-11 text-small" colorClass="bg-surface-inset text-text-muted" className="ring-1 ring-border" />
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 truncate text-body font-semibold text-text">
              <PlayerLink id={player.id} name={player.name} className="truncate" />
              {player.position && <Badge variant={positionVariant(player.position)} className="!text-caption">{player.position}</Badge>}
            </p>
            <p className="truncate text-small text-text-muted">
              <ClubLink id={player.current_club?.id} worldTeamId={player.world_team?.id} name={player.current_club?.name ?? player.world_team?.name ?? player.team_name} fallback="Free Agent" />
              {(player.age || player.nationality) && ` · ${[player.age ? `${player.age}y` : null, player.nationality].filter(Boolean).join(" · ")}`}
            </p>
          </div>
        </div>

        {/* Value — the model leads, because it is the figure a row actually has:
            ~30% of players carry a model valuation and 0% carry the legacy
            `market_value` this cell used to label "asking", so "Asking vs fair
            value" compared a number that usually exists against one that never
            does, and bailed entirely when the second was missing. Same two
            aligned rows as the squad table, and the 14px/600 weight goes to
            whichever figure answers "what would he cost" — the asking price
            where there is one, the model otherwise.

            The asking row is simply absent when there is none, unlike the
            squad's "yours": you cannot set another club's price, so an empty
            row would be inert rather than an invitation.

            Colour is from the buyer's side: this is another club's price, so under
            the model is good news (modelGap, shared with the card's badge). */}
        <div className="basis-[170px] shrink">
          <div className="flex items-baseline gap-x-1.5">
            <span className="w-[46px] shrink-0 text-small text-text-muted">model</span>
            {fairValueSignal ? (
              <span
                className={`tabular-nums ${asking == null ? "text-body font-semibold text-text" : "text-caption text-text-secondary"}`}
                title={`${formatCurrency(fairValueSignal.fair_value)} · ${fairValueSignal.confidence.toLowerCase()} confidence · range ${formatCompactCurrency(fairValueSignal.fair_value_low)}–${formatCompactCurrency(fairValueSignal.fair_value_high)}`}
              >
                {formatCompactCurrency(fairValueSignal.fair_value)}
              </span>
            ) : (
              <span
                className="text-small text-text-muted"
                title="No model valuation. The model needs a position, vendor stats and 450+ minutes played, and never estimates without them."
              >
                —
              </span>
            )}
          </div>

          {fairValueSignal?.last_transfer && (
            <div className="flex items-baseline gap-x-1.5" title={`Last transfer: ${fairValueSignal.last_transfer.from ?? "?"} → ${fairValueSignal.last_transfer.to ?? "?"}${fairValueSignal.last_transfer.fee_display ? ` (${fairValueSignal.last_transfer.fee_display})` : ""}`}>
              <span className="w-[46px] shrink-0 text-small text-text-muted">last fee</span>
              <span className="text-caption tabular-nums text-text-secondary">
                {formatCompactCurrency(fairValueSignal.last_transfer.fee_gbp)}
                <span className="ml-1 text-text-muted">{new Date(fairValueSignal.last_transfer.date).getFullYear()}</span>
              </span>
            </div>
          )}

          {asking != null && (
            <div className="flex flex-wrap items-baseline gap-x-1.5">
              <span className="w-[46px] shrink-0 text-small text-text-muted">asking</span>
              <span className="text-body font-semibold text-text tabular-nums">{formatCompactCurrency(asking)}</span>
              {gap && <span className={`text-caption font-semibold tabular-nums ${gap.colour}`}>{gap.text}</span>}
            </div>
          )}
        </div>

        {/* Form */}
        <div className="shrink-0 basis-[96px]">
          <FormBadge score={formScore} />
        </div>

        {/* Wage */}
        <div className="shrink-0 basis-[110px]">
          <p className="text-small text-text-muted">Wage / wk</p>
          <p className="text-body font-semibold text-text">{player.wage_weekly != null ? formatCurrency(player.wage_weekly) : "—"}</p>
        </div>

        {/* Status */}
        <div className="hidden shrink-0 items-center gap-1.5 sm:flex">
          <Badge variant={displayStatus.variant}>{displayStatus.label}</Badge>
          {player.open_to_offers && (
            <span className="flex items-center gap-0.5 bg-success-bg px-1.5 py-0.5 ring-1 ring-success-ring" title="Listed by his club">
              <span className="text-caption font-semibold text-success-text">Listed</span>
            </span>
          )}
        </div>

        {/* Actions */}
        <div className="flex shrink-0 items-center gap-2" onClick={(e) => e.stopPropagation()}>
          {canAct && (
            <button
              onClick={() => navigate(`/players/market/${player.id}`)}
              className="rounded-lg bg-accent px-3.5 py-1.5 text-caption font-semibold text-on-accent hover:bg-accent-hover transition-colors"
            >
              Make offer
            </button>
          )}
          <AddToShortlistButton playerId={player.id} size="compact" />
          <button
            onClick={() => toggle(player.id)}
            title={comparing ? "Remove from comparison" : "Compare"}
            className={`rounded p-1 transition-colors ${comparing ? "text-accent" : "text-text-muted hover:text-text-secondary"}`}
          >
            <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
