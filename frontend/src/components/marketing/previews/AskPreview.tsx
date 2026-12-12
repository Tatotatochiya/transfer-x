import { Icon } from "../icons";
import PreviewCard from "./PreviewCard";

const PLAYERS = [
  { name: "Rasmus Ege", sub: "Northgate Rovers · contract to Jun 2027", fee: "£2.1M" },
  { name: "Nils Bergström", sub: "Ashfield United · listed", fee: "£2.8M" },
  { name: "Owen Castillo", sub: "Meridian FC · contract to Jun 2027", fee: "£1.4M" },
];

/** Ask TransferEx answering a search in plain words (marketing-page §7.4). */
export default function AskPreview({ className = "" }: { className?: string }) {
  return (
    <PreviewCard className={className}
      caption="Ask TransferEx: a search for a left-back under £3M with a contract ending 2027 finds three players; Rasmus Ege of Northgate Rovers, £2.1M, is the closest match.">
      <p className="flex items-center gap-2 border-b border-ai-ring bg-ai-bg px-5 py-3 text-body font-semibold text-ai-text">
        <Icon name="sparkle" size={18} /> left-back under £3M, contract ending 2027
      </p>
      <p className="border-b border-rule-faint px-5 py-3 text-small text-text">
        3 players fit. Rasmus Ege is the closest match: two seasons as a starter, and his club has him valued below your limit.
      </p>
      <ul className="divide-y divide-rule-faint">
        {PLAYERS.map((p) => (
          <li key={p.name} className="flex items-center gap-3 px-5 py-3">
            <span className="grid h-[34px] w-[34px] shrink-0 place-items-center rounded-lg bg-surface-inset text-caption font-bold text-text-secondary">LB</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-body font-semibold text-text">{p.name}</span>
              <span className="block truncate text-small text-text-secondary">{p.sub}</span>
            </span>
            <span className="shrink-0 text-body font-bold tabular-nums text-text">{p.fee}</span>
          </li>
        ))}
      </ul>
    </PreviewCard>
  );
}
