import { useCompare } from "../../context/CompareContext";

/** Adds a player to the comparison, or takes him out. A 44px icon below 1024px. */
export default function CompareButton({ playerId, name }: { playerId: string; name: string }) {
  const { toggle, has } = useCompare();
  const on = has(playerId);
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={`Compare ${name}`}
      title={on ? "Remove from comparison" : "Add to comparison"}
      onClick={() => toggle(playerId)}
      className={`flex h-11 w-11 items-center justify-center transition-colors lg:h-8 lg:w-8 ${on ? "text-accent" : "text-text-muted hover:text-text"}`}
    >
      <svg aria-hidden className="h-[18px] w-[18px] lg:h-4 lg:w-4" fill={on ? "currentColor" : "none"} stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
      </svg>
    </button>
  );
}
