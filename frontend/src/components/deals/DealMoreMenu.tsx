import MoreMenu, { type MoreMenuItem } from "../transfer/MoreMenu";
import { askAboutPath } from "../../lib/ask";

/**
 * The deal room's secondary actions (deal-room-focus §5.7): asking TransferEx
 * about the deal, and collapsing it, kept away from the main action (D6).
 */
export default function DealMoreMenu({ dealId, playerName, canAsk, canCollapse, onCollapse, canAskToCancel = false, onAskToCancel }: {
  dealId: string;
  playerName: string;
  canAsk: boolean;
  canCollapse: boolean;
  onCollapse: () => void;
  /** A confirmed transfer: ask the other club to cancel it together (TX-17). */
  canAskToCancel?: boolean;
  onAskToCancel?: () => void;
}) {
  const items: MoreMenuItem[] = [];
  if (canAsk) items.push({ label: "Ask TransferEx about this deal", to: askAboutPath("deal", dealId, playerName) });
  if (canCollapse) items.push({ label: "Collapse deal…", onSelect: onCollapse, danger: true, dividerBefore: true });
  if (canAskToCancel && onAskToCancel) {
    items.push({ label: "Ask to cancel the transfer…", onSelect: onAskToCancel, danger: true, dividerBefore: true });
  }
  return <MoreMenu items={items} />;
}
