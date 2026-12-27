import { useRef } from "react";
import { SEGMENT_ON } from "./selected";

export interface SegmentItem {
  key: string;
  label: string;
  /** A count beside the label, e.g. unread messages; hidden at 0. */
  badge?: number;
  badgeLabel?: string;
}

interface SegmentedControlProps {
  items: SegmentItem[];
  active: string;
  onChange: (key: string) => void;
  size?: "md" | "sm";
  ariaLabel: string;
  /** Prefix for tab and panel ids: tab `${idPrefix}-tab-${key}` controls `${idPrefix}-panel-${key}`. */
  idPrefix: string;
}

/**
 * A row of equal segments with tab semantics (Left/Right move between them).
 * The deal room's sections on phones and tablets, and its rail on desktop.
 */
export default function SegmentedControl({ items, active, onChange, size = "md", ariaLabel, idPrefix }: SegmentedControlProps) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKeyDown(e: React.KeyboardEvent, i: number) {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (i + step + items.length) % items.length;
    onChange(items[next].key);
    refs.current[next]?.focus();
  }

  const sizing = size === "sm" ? "min-h-9 text-small" : "min-h-12 text-body";
  return (
    <div role="tablist" aria-label={ariaLabel} className={`grid grid-flow-col bg-surface ring-1 ring-border ${
      // Past four, equal widths leave no room for a count on a phone.
      items.length > 4 ? "auto-cols-auto" : "auto-cols-fr"}`}>
      {items.map((item, i) => {
        const selected = item.key === active;
        return (
          <button
            key={item.key}
            ref={(el) => { refs.current[i] = el; }}
            id={`${idPrefix}-tab-${item.key}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`${idPrefix}-panel-${item.key}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(item.key)}
            onKeyDown={(e) => onKeyDown(e, i)}
            aria-label={item.badge ? `${item.label}, ${item.badge} ${item.badgeLabel ?? "new"}` : undefined}
            className={`${sizing} px-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
              selected
                ? SEGMENT_ON
                : "font-medium text-text-secondary hover:text-text"
            }`}
          >
            {item.label}
            {!!item.badge && item.badge > 0 && (
              <span aria-hidden className="ml-1.5 tabular-nums">
                {item.badge > 99 ? "99+" : item.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
