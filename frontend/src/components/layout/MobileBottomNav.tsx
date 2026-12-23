import { useEffect } from "react";
import { NavLink } from "react-router-dom";

import { useMediaQuery } from "../../hooks/useMediaQuery";

import Icon, { type IconName } from "./Icon";

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  match?: (pathname: string) => boolean;
  badge?: number;
  ai?: boolean;
}

/**
 * Fixed 5-item bottom tab bar for signed-in club members on phones (< 768px).
 * Gives thumb-friendly access to Home, Transfers, Market, Club, and Ask
 * while keeping the mobile top bar clean and uncrowded.
 */
export default function MobileBottomNav({ yourMoveCount }: { yourMoveCount: number }) {
  // What's pinned to the bottom of the screen sits above this bar (--bottom-nav-h).
  const hidden = useMediaQuery("(min-width: 768px)");
  useEffect(() => {
    if (hidden) return;
    const root = document.documentElement;
    root.style.setProperty("--bottom-nav-h", "calc(51px + max(0.5rem, env(safe-area-inset-bottom)))");
    return () => { root.style.removeProperty("--bottom-nav-h"); };
  }, [hidden]);

  const items: NavItem[] = [
    { to: "/dashboard", label: "Home", icon: "layout-dashboard" },
    { to: "/board", label: "Transfers", icon: "arrow-right-left", badge: yourMoveCount },
    { to: "/players/market", label: "Market", icon: "users" },
    { to: "/club", label: "Club", icon: "shield" },
    { to: "/ask", label: "Ask", icon: "sparkles", ai: true },
  ];

  return (
    <nav
      aria-label="Primary mobile navigation"
      className="fixed bottom-0 left-0 right-0 z-40 grid grid-cols-5 border-t border-border bg-surface px-1 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] md:hidden"
    >
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          className={({ isActive }) =>
            `relative flex min-h-11 flex-col items-center justify-center gap-0.5 rounded-lg px-1 text-caption font-medium no-underline transition-colors ${
              isActive
                ? item.ai
                  ? "bg-ai-bg font-semibold text-ai-text"
                  : "font-semibold text-accent"
                : "text-text-muted hover:text-text"
            }`
          }
        >
          <span className="relative">
            <Icon name={item.icon} className={`h-5 w-5 ${item.ai ? "text-ai-text" : ""}`} />
            {item.badge != null && item.badge > 0 && (
              <span
                aria-label={`${item.badge} waiting on you`}
                className="absolute -right-2.5 -top-1.5 flex h-4 min-w-[1rem] items-center justify-center rounded-full bg-danger-bg-badge px-1 text-caption font-bold text-danger-heading tabular-nums"
              >
                {item.badge > 99 ? "99+" : item.badge}
              </span>
            )}
          </span>
          <span className="leading-none">{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
