import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import type { ClubFinance, FairValueSignal, Offer } from "../../types/api";
import type { OfferActions } from "../../hooks/useOfferActions";
import Button from "../ui/Button";
import StatusCardShell, { StatusCardFrame } from "../transfer/StatusCardShell";
import { useConfirm } from "../../context/ConfirmContext";
import { needsApprover, offerConfirmDetails } from "../../lib/offerConfirm";
import { isLoan, offerHeadline } from "../../lib/offerTerms";
import { getApiError } from "../../lib/utils";
import { acceptMessage, otherName, type OfferAction, type OfferStatusView } from "./offerStatus";

export const OFFER_HEADLINE_ID = "offer-status-headline";

/** Focus the status card's headline once the page has re-rendered after an action. */
export function focusOfferHeadline() {
  requestAnimationFrame(() => document.getElementById(OFFER_HEADLINE_ID)?.focus());
}

/**
 * The offer page's answer (offer-room-focus §5.5): whose move it is, what
 * they just changed and what you can do about it. Accept, Counter and Reject
 * keep their confirmations. From 1024px a counter or a raise replaces the
 * card's content (`editing`).
 */
export default function OfferStatusCard({
  view, offer, actions, desktop, editing, fairValue = null, side = null, other, finance = null, role = null, onCounter, onRaise, onOpenMessages, onShowAllChanges, reminder,
}: {
  view: OfferStatusView;
  /** From 1024px the changes are the card's middle column; below, under the body. */
  desktop: boolean;
  offer: Offer;
  actions: OfferActions;
  editing?: ReactNode;
  fairValue?: FairValueSignal | null;
  side?: "buyer" | "seller" | null;
  /** The other club, as this viewer may name it. */
  other?: string;
  /** The viewer's club finance and role, for the accept confirmation. */
  finance?: ClubFinance | null;
  role?: string | null;
  onCounter: () => void;
  onRaise: () => void;
  onOpenMessages: () => void;
  onShowAllChanges: () => void;
  /** Chasing whoever holds the move (MoveReminder), at the foot of the card. */
  reminder?: ReactNode;
}) {
  const confirm = useConfirm();
  const navigate = useNavigate();

  if (editing) {
    return <StatusCardFrame labelledBy={OFFER_HEADLINE_ID} ring="ring-2 ring-accent">{editing}</StatusCardFrame>;
  }

  async function run(a: OfferAction) {
    switch (a.kind) {
      case "accept":
        if (await confirm({
          title: isLoan(offer) ? "Accept loan" : `Accept ${offerHeadline(offer)} for ${offer.player?.name ?? "the player"}?`,
          message: needsApprover(role, offer, finance) ? `${acceptMessage(offer)} It goes to an approver at your club first.` : acceptMessage(offer),
          details: side ? offerConfirmDetails({
            terms: offer, player: offer.player?.name ?? "The player", other: other ?? otherName(offer, side), side, finance,
            held: Number(offer.held_from_your_budget ?? 0),
          }) : undefined,
          confirmLabel: isLoan(offer) ? "Accept" : `Accept ${offerHeadline(offer)}`,
        })) {
          actions.accept.mutate();
        }
        break;
      case "reject":
        if (await confirm({ message: "Reject this offer?", confirmLabel: "Reject", variant: "danger" })) {
          actions.reject.mutate(undefined, { onSuccess: () => focusOfferHeadline() });
        }
        break;
      case "counter": onCounter(); break;
      case "raise": onRaise(); break;
      case "open-messages": onOpenMessages(); break;
      case "view-deal": if (offer.deal) navigate(`/deals/${offer.deal.id}`); break;
      case "view-approvals": navigate("/club/approvals"); break;
    }
  }

  const shown = view.changes.slice(0, 4);
  const more = view.changes.length - shown.length;
  const changes = view.changes.length > 0 && (
    <ul aria-label="What they changed" className="rounded-lg bg-surface-inset px-3.5 py-2 ring-1 ring-border lg:w-[320px] lg:shrink-0">
      {shown.map((c, idx) => (
        <li key={c.label} className={`flex justify-between gap-2.5 py-1.5 text-body ${idx > 0 ? "border-t border-rule-faint" : ""}`}>
          <span className="text-text-secondary">{c.label}</span>
          <span className="text-right tabular-nums">
            <s className="text-text-muted">{c.was}</s> <span aria-hidden>→</span>
            <span className="sr-only">changed to</span> <strong className="text-text">{c.now}</strong>
          </span>
        </li>
      ))}
      {more > 0 && (
        <li className="border-t border-rule-faint">
          <button type="button" onClick={onShowAllChanges} className="min-h-11 text-body font-semibold text-accent lg:min-h-8">
            and {more} more change{more === 1 ? "" : "s"}
          </button>
        </li>
      )}
    </ul>
  );

  const feeNum = offer.fee_amount != null ? Number(offer.fee_amount) : null;
  const fvNum = fairValue?.fair_value != null ? Number(fairValue.fair_value) : null;
  const spreadPct = !isLoan(offer) && feeNum != null && feeNum > 0 && fvNum != null && fvNum > 0
    ? ((feeNum - fvNum) / fvNum) * 100
    : null;
  const spreadBadgeCls = spreadPct == null
    ? ""
    : side === "seller"
      ? (spreadPct >= 0 ? "bg-success-bg text-success-text ring-1 ring-success-ring" : spreadPct < -10 ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring" : "bg-surface-inset text-text-secondary ring-1 ring-border")
      : (spreadPct <= 0 ? "bg-success-bg text-success-text ring-1 ring-success-ring" : spreadPct > 10 ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring" : "bg-surface-inset text-text-secondary ring-1 ring-border");

  const mutError = actions.accept.isError ? getApiError(actions.accept.error, "Failed.")
    : actions.reject.isError ? getApiError(actions.reject.error, "Failed.")
    : actions.withdraw.isError ? getApiError(actions.withdraw.error, "Failed.")
    : null;

  const highlight = view.primary?.kind === "accept" && view.primary.highlight;
  const button = (a: OfferAction, variant: "primary" | "secondary") => (
    <Button
      variant={variant}
      size="lg"
      className={`w-full lg:min-h-11 ${a.kind === "accept" && highlight ? "ring-2 ring-accent ring-offset-2" : ""}`}
      loading={a.kind === "accept" ? actions.accept.isPending : false}
      onClick={() => run(a)}
    >
      {a.label}
    </Button>
  );

  const hasActions = view.primary || view.secondary || view.tertiary;
  const actionsNode = hasActions && (
    <>
      {highlight && <p className="text-body font-semibold text-accent">From your notification: accept this offer?</p>}
      <div className={`grid gap-2 ${view.primary && view.secondary ? "grid-cols-2 sm:grid-cols-1" : "grid-cols-1"}`}>
        {view.primary && button(view.primary, "primary")}
        {view.secondary && button(view.secondary, "secondary")}
      </div>
      {view.tertiary && (
        <button
          type="button"
          disabled={actions.reject.isPending}
          onClick={() => run(view.tertiary!)}
          className="min-h-11 w-full text-body font-semibold text-danger-text-alt hover:underline disabled:opacity-50 lg:min-h-8"
        >
          {view.tertiary.label}
        </button>
      )}
      {mutError && <p role="alert" className="text-body text-danger-text">{mutError}</p>}
    </>
  );

  return (
    <StatusCardShell
      tone={view.tone}
      overline={view.overline}
      overlineClassName={view.urgent ? "text-danger-text" : undefined}
      meta={view.meta}
      headline={view.headline}
      headlineId={OFFER_HEADLINE_ID}
      body={
        <>
          {view.body && <p className="mt-1.5 text-body leading-normal text-text-secondary">{view.body}</p>}
          {spreadPct != null && (
            <span className={`mt-2 inline-flex items-center rounded-md px-2 py-0.5 text-caption font-semibold tabular-nums ${spreadBadgeCls}`}>
              {spreadPct >= 0 ? "+" : "−"}{Math.abs(spreadPct).toFixed(1)}% vs model
            </span>
          )}
          {changes && !desktop && <div className="mt-3">{changes}</div>}
        </>
      }
      actions={actionsNode || undefined}
      footer={reminder ? <div className="mt-4 border-t border-rule pt-3 empty:hidden">{reminder}</div> : undefined}
    >
      {changes && desktop ? changes : null}
    </StatusCardShell>
  );
}
