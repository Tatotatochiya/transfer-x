import { useEffect, useId, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { getApiError } from "../../lib/utils";
import { useConfirm } from "../../context/ConfirmContext";
import type { Deal } from "../../types/api";
import Button from "../ui/Button";
import Modal from "../ui/Modal";

/**
 * Cancelling a confirmed transfer (TX-17). After both clubs sign, neither can
 * call it off alone (D3): one asks, with a reason, and the other agrees or
 * declines. Agreeing collapses the deal and releases the buyer's budget.
 * Pre-contracts, release-clause buyouts and signings with no selling club
 * stay with TransferEx staff.
 */
export function canAskToCancel(deal: Deal, isParty: boolean, canDealWrite: boolean): boolean {
  const active = deal.status === "IN_PROGRESS" || deal.status === "PENDING_COMPLETION";
  const confirmed = deal.status === "PENDING_COMPLETION" || deal.stage === "CONFIRMED";
  return isParty && canDealWrite && active && confirmed && !!deal.seller_club_id
    && deal.deal_type !== "PRE_CONTRACT" && !deal.is_release_clause && !deal.cancellation_requested_by_club_id;
}

function useCancellation(dealId: string) {
  const qc = useQueryClient();
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["deals", dealId] });
    void qc.invalidateQueries({ queryKey: ["deals"] });
    void qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  return {
    ask: useMutation({ mutationFn: (reason: string) => api.post(`/deals/${dealId}/cancellation`, { reason }), onSuccess: done }),
    answer: useMutation({
      mutationFn: (v: { agree: boolean; note?: string }) => api.post(`/deals/${dealId}/cancellation/answer`, v),
      onSuccess: done,
    }),
    withdraw: useMutation({ mutationFn: () => api.delete(`/deals/${dealId}/cancellation`), onSuccess: done }),
  };
}

export function AskToCancelDialog({ deal, open, onClose }: { deal: Deal; open: boolean; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const id = useId();
  const { ask } = useCancellation(deal.id);
  useEffect(() => { if (open) { setReason(""); ask.reset(); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Modal open={open} onClose={onClose} title="Ask to cancel this transfer?" size="md">
      <div className="px-6 py-5">
        <p className="text-body text-text-secondary">
          The transfer is confirmed, so it's cancelled only if the other club agrees. If they do, it falls through and the
          buying club's budget is released.
        </p>
        <label htmlFor={id} className="mt-4 block text-small font-semibold text-text">Reason</label>
        <textarea
          id={id}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={500}
          rows={3}
          placeholder="e.g. His work permit was refused"
          className="mt-1.5 w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-2 focus:ring-accent"
        />
        <p className="mt-1 text-small text-text-muted">The other club sees this, and it's kept with the deal.</p>
        {ask.isError && <p className="mt-2 text-small text-danger-text">{getApiError(ask.error)}</p>}
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="danger" loading={ask.isPending} disabled={reason.trim().length < 3}
                  onClick={() => ask.mutate(reason.trim(), { onSuccess: onClose })}>
            Ask the other club
          </Button>
        </div>
      </div>
    </Modal>
  );
}

/** The request, while it waits: the asking club can take it back, the other club answers. */
export function CancellationRequestBanner({ deal, myClubId, canDealWrite }: {
  deal: Deal; myClubId: string | undefined; canDealWrite: boolean;
}) {
  const { answer, withdraw } = useCancellation(deal.id);
  const confirm = useConfirm();
  if (!deal.cancellation_requested_by_club_id || !myClubId) return null;
  const mine = deal.cancellation_requested_by_club_id === myClubId;
  const other = (mine
    ? (myClubId === deal.buyer_club_id ? deal.seller_club : deal.buyer_club)
    : (deal.cancellation_requested_by_club_id === deal.buyer_club_id ? deal.buyer_club : deal.seller_club))?.name ?? "The other club";
  const error = answer.error ?? withdraw.error;

  return (
    <div role="status" className="rounded-xl bg-danger-bg px-4 py-3 ring-1 ring-danger-border">
      <p className="text-body font-semibold text-danger-text">
        {mine ? `You asked ${other} to cancel this transfer` : `${other} asks to cancel this transfer`}
      </p>
      <p className="mt-0.5 text-small text-text-secondary">Reason: {deal.cancellation_reason}</p>
      {canDealWrite && (
        <div className="mt-3 flex flex-wrap gap-2">
          {mine ? (
            <Button size="sm" variant="secondary" loading={withdraw.isPending} onClick={() => withdraw.mutate()}>
              Take back the request
            </Button>
          ) : (
            <>
              <Button
                size="sm" variant="danger" loading={answer.isPending && answer.variables?.agree === true}
                onClick={async () => {
                  const ok = await confirm({
                    message: "Cancel the transfer? It falls through for both clubs and can't be undone.",
                    confirmLabel: "Cancel the transfer", variant: "danger",
                  });
                  if (ok) answer.mutate({ agree: true });
                }}
              >
                Agree to cancel
              </Button>
              <Button size="sm" variant="secondary" loading={answer.isPending && answer.variables?.agree === false}
                      onClick={() => answer.mutate({ agree: false })}>
                Keep the transfer
              </Button>
            </>
          )}
        </div>
      )}
      {error && <p className="mt-2 text-small text-danger-text">{getApiError(error)}</p>}
    </div>
  );
}
