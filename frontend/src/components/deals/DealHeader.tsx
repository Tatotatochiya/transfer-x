import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import type { Deal } from "../../types/api";
import { positionLabel } from "../../lib/badges";
import { formatDate } from "../../lib/utils";
import ClubLink from "../ui/ClubLink";
import FallbackImage from "../ui/FallbackImage";
import Money from "../ui/Money";
import PlayerLink from "../ui/PlayerLink";

/** What kind of move it is, after where he's going: "then they must buy". */
export function dealKind(deal: Deal, side: "buyer" | "seller" | null): string | null {
  if (deal.deal_type === "LOAN") {
    const who = side === "buyer" ? "you" : "they";
    if (deal.option_to_buy == null) return deal.loan_end ? `until ${formatDate(deal.loan_end)}` : null;
    if (!deal.obligation_to_buy) return `then ${who} can buy`;
    return `then ${who} must buy${deal.obligation_conditions ? " if the conditions are met" : ""}`;
  }
  if (deal.deal_type === "FREE_TRANSFER") return "free transfer";
  if (deal.deal_type === "PRE_CONTRACT") return "pre-contract";
  return deal.is_release_clause ? "permanent, by release clause" : "permanent";
}

/**
 * Who the deal is for (app-refresh 8.2): the player as the page's only h1,
 * where he's going and on what terms, and the amount. No status: the panel
 * says it. The selling club is named to everyone but itself.
 */
export default function DealHeader({ deal, side, moreMenu }: {
  deal: Deal;
  side: "buyer" | "seller" | null;
  moreMenu: ReactNode;
}) {
  const navigate = useNavigate();
  const loan = deal.deal_type === "LOAN";
  const name = deal.player?.name ?? null;
  const kind = dealKind(deal, side);
  const about = [
    deal.player?.position && positionLabel(deal.player.position),
    deal.agent && `agent ${deal.agent.display_name}`,
    deal.is_auction_deal && "agreed at auction",
  ].filter(Boolean).join(", ");

  return (
    <header>
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="-ml-2.5 inline-flex min-h-11 items-center px-2.5 text-body font-medium text-text-secondary hover:text-text"
        >
          ← Back
        </button>
        <div className="-mr-2.5">{moreMenu}</div>
      </div>
      <div className="mt-1 flex items-start gap-4 sm:items-center">
        <div className="hidden sm:block">
          <FallbackImage src={deal.player?.photo_url ?? null} name={name ?? "?"} sizeClass="h-[60px] w-[60px] text-headline" colorClass="bg-surface-inset text-text-secondary" />
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="text-title font-bold tracking-[-0.01em] text-text">
            <PlayerLink id={deal.player_id} name={name} fallback="Unknown player" />
          </h1>
          <p className="text-body text-text-secondary">
            <b className="font-semibold text-text">
              {loan ? "Loan to " : "To "}
              <ClubLink id={deal.buyer_club?.id} name={deal.buyer_club?.name} fallback="the buying club" />
            </b>
            {side !== "seller" && deal.seller_club_id && (
              <> from <ClubLink id={deal.seller_club?.id} name={deal.seller_club?.name} fallback="the selling club" /></>
            )}
            {kind && `, ${kind}`}
          </p>
          {about && <p className="text-body text-text-muted">{about}</p>}
        </div>
        <div className="shrink-0 text-right">
          <p className="text-title font-bold tabular-nums tracking-[-0.01em] text-text"><Money value={deal.agreed_fee} compact stacked /></p>
          <p className="text-small text-text-secondary">{loan ? "loan fee" : "fee"}</p>
        </div>
      </div>
    </header>
  );
}
