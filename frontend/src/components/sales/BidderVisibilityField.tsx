import type { BidderVisibility } from "../../types/enums";

const OPTIONS: { value: BidderVisibility; label: string }[] = [
  { value: "NOTHING", label: "Nothing" },
  { value: "INTEREST", label: "That there is other interest" },
  { value: "RANKING", label: "Where their offer ranks" },
];

const HINT: Record<BidderVisibility, string> = {
  NOTHING: "Bidders learn nothing about other offers.",
  INTEREST: "Bidders are told when another club has made an offer, not how many or how much.",
  RANKING: "Bidders see their place, how many offers there are and their price ranges. Low bids see only that there is other interest.",
};

/** The seller's choice of what bidders learn about the other offers (review R-05). */
export default function BidderVisibilityField({ id, value, onChange, disabled, className }: {
  id: string;
  value: BidderVisibility;
  onChange: (v: BidderVisibility) => void;
  disabled?: boolean;
  className: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-small font-semibold text-text-secondary">What bidders see about other offers</label>
      <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as BidderVisibility)} className={className}>
        {OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      <p className="mt-1 text-small text-text-muted">{HINT[value]} Nobody is told they&rsquo;re the only bidder, and names are never shown.</p>
    </div>
  );
}
