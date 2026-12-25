import type { ReactNode } from "react";
import type { Offer } from "../../types/api";
import ClubLink from "../ui/ClubLink";
import TransferHeader from "../transfer/TransferHeader";
import Direction from "../transfer/Direction";
import { buyerLabel, isBuyerMasked } from "../../lib/buyerIdentity";
import { offerStatusLabel } from "../../lib/badges";
import { isLoan, loanPeriod, offerHeadline } from "../../lib/offerTerms";
import { formatCompact, formatDate } from "../../lib/utils";

/**
 * Who the offer is for (offer-room-focus §5.11): the player, which way he goes,
 * seller → buyer, and the amount. A masked buyer is plain
 * text with the "Anonymous" badge, never a link.
 */
export default function OfferHeader({
  offer,
  side = null,
  amountLabel,
  moreMenu,
}: {
  offer: Offer;
  side?: "buyer" | "seller" | null;
  /** Whose figure it is: "Your offer", "They ask" (review R-11). */
  amountLabel?: string;
  moreMenu: ReactNode;
}) {
  const payment = isLoan(offer) ? loanPeriod(offer)
    : (offer.instalments ?? []).length > 0 ? `${offer.instalments.length} instalments` : "On completion";

  return (
    <TransferHeader
      player={{
        id: offer.player?.id ?? offer.player_id,
        name: offer.player?.name ?? null,
        position: offer.player?.position ?? null,
        photoUrl: offer.player?.photo_url ?? null,
      }}
      sub={
        <div className="mt-1 flex flex-wrap items-center gap-2 text-small text-text-secondary">
          {offer.player?.position && <span className="font-semibold text-text-muted">{offer.player.position}</span>}
          {side && <Direction side={side === "buyer" ? "BUYING" : "SELLING"} loan={isLoan(offer)} />}
          <span>
            <ClubLink id={offer.to_club?.id} name={offer.to_club?.name} crestUrl={offer.to_club?.crest_url ?? null} />
            {" → "}
            {isBuyerMasked(offer) ? (
              <>
                {buyerLabel(offer)}
                <span className="ml-1.5 bg-surface-inset px-2 py-0.5 text-caption font-semibold text-text-muted ring-1 ring-border">
                  Anonymous
                </span>
              </>
            ) : (
              <ClubLink id={offer.from_club?.id} name={offer.from_club?.name} crestUrl={offer.from_club?.crest_url ?? null} />
            )}
          </span>
          <span className="hidden lg:inline text-text-muted">· offer made {formatDate(offer.created_at)}</span>
        </div>
      }
      amount={offerHeadline(offer, formatCompact)}
      facts={
        <>
          {amountLabel && <><span className="font-semibold text-text-secondary">{amountLabel}</span> · </>}
          {isLoan(offer) ? "Loan" : "Permanent"} · {payment}
          {offer.deal && <span className="ml-2">· Offer {offerStatusLabel(offer.status).toLowerCase()}</span>}
        </>
      }
      moreMenu={moreMenu}
    />
  );
}
