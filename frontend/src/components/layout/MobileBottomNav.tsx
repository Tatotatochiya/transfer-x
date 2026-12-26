import { useEffect } from "react";
import { NavLink } from "react-router-dom";

import { useMediaQuery } from "../../hooks/useMediaQuery";

const TABS = [
  { to: "/dashboard", label: "Home" },
  { to: "/board", label: "Transfers" },
  { to: "/players/market", label: "Market" },
  { to: "/club", label: "Club" },
  { to: "/ask", label: "Ask" },
];

/** An offer, a deal, a player and an open conversation: one job each, with a Back link, and their own buttons at the bottom. */
const NO_TABS = /^\/(offers\/(?!new\/?$)|deals\/|players\/market\/|messages\/[^/]+\/)[^/]+\/?$/;
export const hasBottomTabs = (pathname: string) => !NO_TABS.test(pathname);

/**
 * The five tabs for signed-in club members below 1024px. AppShell leaves this
 * out altogether where it's hidden, so that --bottom-nav-h goes too.
 */
export default function MobileBottomNav({ transfersWaiting }: { transfersWaiting: number }) {
  // What's pinned to the bottom of the screen sits above this bar (--bottom-nav-h).
  const desktop = useMediaQuery("(min-width: 1024px)");
  useEffect(() => {
    if (desktop) return;
    const root = document.documentElement;
    root.style.setProperty("--bottom-nav-h", "calc(45px + env(safe-area-inset-bottom, 0px))");
    return () => { root.style.removeProperty("--bottom-nav-h"); };
  }, [desktop]);

  return (
    <nav
      aria-label="Primary mobile navigation"
      className="fixed bottom-0 left-0 right-0 z-40 grid grid-cols-5 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      {TABS.map(({ to, label }) => (
        <NavLink
          key={to}
          to={to}
          className={({ isActive }) =>
            `relative flex min-h-11 items-center justify-center text-caption no-underline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent ${
              isActive
                ? "font-semibold text-accent before:absolute before:inset-x-0 before:-top-px before:h-0.5 before:bg-accent"
                : "font-medium text-text-secondary hover:text-text"
            }`
          }
        >
          <span className="relative">
            {label}
            {to === "/board" && transfersWaiting > 0 && (
              <span
                aria-label={`${transfersWaiting} waiting on you`}
                className="absolute left-full -top-3 -ml-1.5 flex h-4 min-w-4 items-center justify-center bg-accent px-1 text-caption font-bold leading-none text-on-accent tabular-nums"
              >
                {transfersWaiting > 99 ? "99+" : transfersWaiting}
              </span>
            )}
          </span>
        </NavLink>
      ))}
    </nav>
  );
}
