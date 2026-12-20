import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuthStore } from "../../store/auth";
import { useEffect, useState } from "react";

interface AdminNavGroup {
  id: string;
  title: string;
  links: { to: string; label: string }[];
}

const NAV_GROUPS: AdminNavGroup[] = [
  {
    id: "overview",
    title: "Overview & marketplace",
    links: [
      { to: "/admin", label: "Dashboard" },
      { to: "/admin/sales", label: "Sales" },
      { to: "/admin/deals", label: "Deals" },
      { to: "/admin/offers", label: "Offers" },
      { to: "/admin/contact-requests", label: "Contact requests" },
    ],
  },
  {
    id: "directory",
    title: "Directory",
    links: [
      { to: "/admin/users", label: "Users" },
      { to: "/admin/clubs", label: "Clubs" },
      { to: "/admin/players", label: "Players" },
      { to: "/admin/real-world-moves", label: "Real-world moves" },
      { to: "/admin/bring-in", label: "Bring them in" },
      { to: "/admin/demo", label: "Demo" },
    ],
  },
  {
    id: "operations",
    title: "Operations",
    links: [
      { to: "/admin/verification", label: "Verification" },
      { to: "/admin/windows", label: "Transfer windows" },
      { to: "/admin/audit", label: "Audit log" },
      { to: "/admin/import", label: "Import" },
    ],
  },
  {
    id: "system",
    title: "System",
    links: [
      { to: "/admin/health", label: "Health" },
      { to: "/admin/jobs", label: "Jobs" },
      { to: "/admin/errors", label: "Errors" },
      { to: "/admin/analytics", label: "Analytics" },
      { to: "/admin/ai", label: "AI" },
      { to: "/admin/vendor", label: "Vendor sync" },
    ],
  },
];

const ALL_NAV_LINKS = NAV_GROUPS.flatMap((g) => g.links);

export default function AdminLayout() {
  const { user } = useAuthStore();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (user && !user.is_superuser) {
      navigate("/dashboard", { replace: true });
    }
  }, [user, navigate]);

  if (!user?.is_superuser) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="rounded-xl bg-danger-bg px-8 py-6 text-center ring-1 ring-danger-border">
          <p className="text-section font-semibold text-danger-text">Staff access required</p>
          <p className="mt-1 text-small text-text-muted">This area is restricted to superusers.</p>
        </div>
      </div>
    );
  }

  // A staff account's main sidebar already lists these pages (Sidebar
  // STAFF_GROUPS), so a second menu here would only repeat it. A superuser
  // who also belongs to a club keeps it: their sidebar is the club's.
  if (!user.has_club) {
    return <div className="min-h-[calc(100vh-4rem)]"><Outlet /></div>;
  }

  return (
    <div className="flex flex-col lg:flex-row gap-6 min-h-[calc(100vh-4rem)]">
      {/* Admin sub-nav — horizontal scroller below 1024px, grouped collapsible sidebar at and above */}
      <nav className="flex lg:hidden gap-1.5 overflow-x-auto pb-1 -mx-4 px-4 sm:mx-0 sm:px-0">
        {ALL_NAV_LINKS.map(({ to, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/admin"}
            className={({ isActive }) =>
              `flex shrink-0 items-center rounded-lg px-3 py-2 text-body font-medium whitespace-nowrap transition-colors ${
                isActive
                  ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
                  : "text-text-muted hover:bg-surface-inset hover:text-text"
              }`
            }
          >
            {label}
          </NavLink>
        ))}
      </nav>

      <aside className="hidden lg:block w-52 shrink-0">
        <div className="sticky top-6 space-y-4">
          <p className="px-2 text-caption font-semibold text-text-secondary">
            Admin panel
          </p>
          <nav className="space-y-3" aria-label="Admin navigation">
            {NAV_GROUPS.map((group) => {
              const isCollapsed = !!collapsed[group.id];
              return (
                <div key={group.id}>
                  <button
                    type="button"
                    aria-expanded={!isCollapsed}
                    onClick={() => setCollapsed((prev) => ({ ...prev, [group.id]: !prev[group.id] }))}
                    className="flex w-full items-center justify-between px-2 py-1 text-caption font-semibold text-text-muted hover:text-text transition-colors"
                  >
                    <span>{group.title}</span>
                    <span aria-hidden="true">{isCollapsed ? "▸" : "▾"}</span>
                  </button>
                  {!isCollapsed && (
                    <div className="mt-0.5 space-y-0.5">
                      {group.links.map(({ to, label }) => (
                        <NavLink
                          key={to}
                          to={to}
                          end={to === "/admin"}
                          className={({ isActive }) =>
                            `block rounded-lg px-3 py-1.5 text-small font-medium transition-colors ${
                              isActive
                                ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
                                : "text-text-muted hover:bg-surface-inset hover:text-text"
                            }`
                          }
                        >
                          {label}
                        </NavLink>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>

          <div className="rounded-lg bg-warning-bg px-3 py-2 ring-1 ring-warning-ring">
            <p className="text-caption font-semibold text-warning-text">Superuser mode</p>
            <p className="mt-0.5 text-small text-text-muted break-all">{user.email}</p>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 min-w-0">
        <Outlet />
      </div>
    </div>
  );
}
