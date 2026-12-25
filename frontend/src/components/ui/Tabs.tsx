export interface TabItem {
  key: string;
  label: string;
  /** Beside the label, as plain text: "Listings 1". Hidden at 0. */
  count?: number;
}

interface TabsProps {
  tabs: TabItem[];
  active: string;
  onChange: (key: string) => void;
  className?: string;
  ariaLabel?: string;
}

/**
 * Underline tab bar — replaces the hand-rolled tab-state pattern duplicated
 * across MyClubPage and others.
 * Controlled: the caller owns the active key.
 */
export default function Tabs({ tabs, active, onChange, className = "", ariaLabel }: TabsProps) {
  return (
    <div className={`flex gap-1 overflow-x-auto border-b border-border [scrollbar-width:none] [&::-webkit-scrollbar]:hidden ${className}`} role="tablist" aria-label={ariaLabel}>
      {tabs.map((tab) => {
        const isActive = tab.key === active;
        return (
          <button
            key={tab.key}
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(tab.key)}
            className={`min-h-11 focus-visible:outline-offset-[-2px] lg:min-h-0 shrink-0 whitespace-nowrap border-b-[3px] px-2.5 py-2.5 sm:px-4 text-body transition-colors ${
              isActive
                ? "border-accent font-semibold text-selected-text"
                : "border-transparent font-medium text-text-secondary hover:text-text"
            }`}
          >
            {tab.label}{!!tab.count && <span className="ml-1.5 tabular-nums">{tab.count}</span>}
          </button>
        );
      })}
    </div>
  );
}
