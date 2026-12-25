/** A deal still running: in progress, or confirmed and waiting to complete
 *  (a closed window, a real-world move). The player is spoken for until it
 *  completes or falls through (backend deals/service.OPEN_DEAL_STATUSES). */
export function isOpenDeal(deal: { status: string } | null | undefined): boolean {
  return deal?.status === "IN_PROGRESS" || deal?.status === "PENDING_COMPLETION";
}

/** An open deal that stops new offers, listings and approaches. Talks with a
 *  free agent, or a pre-contract, don't until the player agrees terms
 *  (backend Deal.blocks_offers). */
export function blocksOffers(deal: { status: string; blocks_offers?: boolean } | null | undefined): boolean {
  return isOpenDeal(deal) && deal?.blocks_offers !== false;
}
