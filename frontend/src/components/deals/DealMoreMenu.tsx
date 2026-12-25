import MoreMenu, { type MoreMenuItem } from "../transfer/MoreMenu";
import { askAboutPath } from "../../lib/ask";

/**
 * The deal room's secondary actions (deal-room-focus §5.7): asking TransferEx
 * about the deal, hiding its fee, and collapsing it, kept away from the main action (D6).
 */
export default function DealMoreMenu({ dealId, playerName, canAsk, canCollapse, onCollapse, canAskToCancel = false, onAskToCancel, feeUndisclosed = false, onToggleFeeVisibility }: {
  dealId: string;
  playerName: string;
  canAsk: boolean;
  canCollapse: boolean;
  onCollapse: () => void;
  /** A confirmed transfer: ask the other club to cancel it together (TX-17). */
  canAskToCancel?: boolean;
  onAskToCancel?: () => void;
  feeUndisclosed?: boolean;
  /** Hides the fee on the transfer feed, or shows it again; given only to someone who may. */
  onToggleFeeVisibility?: () => void;
}) {
  const items: MoreMenuItem[] = [];
  if (canAsk) items.push({ label: "Ask TransferEx about this deal", to: askAboutPath("deal", dealId, playerName) });
  if (onToggleFeeVisibility) items.push({ label: feeUndisclosed ? "Disclose fee" : "Mark fee undisclosed", onSelect: onToggleFeeVisibility });
  if (canCollapse) items.push({ label: "Collapse deal…", onSelect: onCollapse, danger: true, dividerBefore: true });
  if (canAskToCancel && onAskToCancel) {
    items.push({ label: "Ask to cancel the transfer…", onSelect: onAskToCancel, danger: true, dividerBefore: true });
  }
  return <MoreMenu items={items} label="More" triggerClassName="min-h-11 px-2.5 text-body font-semibold text-accent hover:underline" />;
}
