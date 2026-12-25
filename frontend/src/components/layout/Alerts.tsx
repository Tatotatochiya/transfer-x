import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import api from "../../lib/api";
import type { UnreadCount } from "../../types/api";
import Icon from "./Icon";

/** One query, shared by the top bar's link and the phone header's bell. */
function useUnreadCount(): number {
  const { data } = useQuery<UnreadCount>({
    queryKey: ["notifications", "unread-count"],
    queryFn: () => api.get<UnreadCount>("/notifications/unread-count").then((r) => r.data),
    refetchInterval: 300_000,
    staleTime: 60_000,
  });
  return data?.count ?? 0;
}

const capped = (count: number) => (count > 99 ? "99+" : String(count));

/** "Alerts 13", in the top bar from 1024px. */
export function AlertsLink() {
  const count = useUnreadCount();
  return (
    <NavLink
      to="/notifications"
      aria-label={count > 0 ? `Alerts, ${count} unread` : "Alerts"}
      className={({ isActive }) =>
        `py-1.5 text-body font-medium no-underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
          isActive ? "text-accent" : "text-text-secondary hover:text-text"
        }`
      }
    >
      Alerts{count > 0 && <span className="tabular-nums text-text-muted"> {capped(count)}</span>}
    </NavLink>
  );
}

/** The bell in the header below 1024px. Its count is grey: news, not something to act on. */
export function NotificationBell() {
  const count = useUnreadCount();
  return (
    <NavLink
      to="/notifications"
      title="Notifications"
      aria-label={count > 0 ? `Notifications, ${count} unread` : "Notifications"}
      className={({ isActive }) =>
        `relative flex h-11 w-11 shrink-0 items-center justify-center ring-1 ring-inset transition-colors no-underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
          isActive ? "bg-accent-bg text-accent ring-accent-ring" : "text-text-secondary ring-border hover:bg-surface-inset"
        }`
      }
    >
      <Icon name="bell" className="h-5 w-5" />
      {count > 0 && (
        <span
          aria-hidden
          className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center bg-text-secondary px-1 text-caption font-bold leading-none text-surface tabular-nums"
        >
          {capped(count)}
        </span>
      )}
    </NavLink>
  );
}
