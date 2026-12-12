import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuthStore } from "../../store/auth";
import { useEffect } from "react";

const NAV_LINKS = [
  { to: "/admin",            label: "Dashboard",   icon: "⬛" },
  { to: "/admin/users",      label: "Users",       icon: "👤" },
  { to: "/admin/clubs",      label: "Clubs",       icon: "🏟" },
  { to: "/admin/players",    label: "Players",     icon: "⚽" },
  { to: "/admin/real-world-moves", label: "Real-world moves", icon: "⇄" },
  { to: "/admin/bring-in", label: "Bring them in", icon: "➕" },
  { to: "/admin/demo", label: "Demo", icon: "◐" },
  { to: "/admin/contact-requests", label: "Contact requests", icon: "✉" },
  { to: "/admin/sales",      label: "Sales",       icon: "🏷" },
  { to: "/admin/deals",      label: "Deals",       icon: "🤝" },
  { to: "/admin/offers",     label: "Offers",      icon: "💬" },
  { to: "/admin/import",     label: "Import",      icon: "📥" },
  { to: "/admin/vendor",     label: "Vendor Sync", icon: "🔄" },
  { to: "/admin/analytics",  label: "Analytics",   icon: "📊" },
  { to: "/admin/windows",    label: "TW Windows",  icon: "🗓" },
  { to: "/admin/verification", label: "Verification", icon: "✅" },
  { to: "/admin/health",     label: "Health",      icon: "🩺" },
  { to: "/admin/jobs",       label: "Jobs",        icon: "⏱" },
  { to: "/admin/errors",     label: "Errors",      icon: "⚠" },
  { to: "/admin/ai",         label: "AI",          icon: "✦"  },
  { to: "/admin/audit",      label: "Audit log",   icon: "📜" },
];

export default function AdminLayout() {
  const { user } = useAuthStore();
  const navigate = useNavigate();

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
      {/* Admin sub-nav — horizontal scroller below 1024px, persistent sidebar at and above */}
      <nav className="flex lg:hidden gap-1.5 overflow-x-auto pb-1 -mx-4 px-4 sm:mx-0 sm:px-0">
        {NAV_LINKS.map(({ to, label, icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/admin"}
            className={({ isActive }) =>
              `flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-body font-medium whitespace-nowrap transition-colors ${
                isActive
                  ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
                  : "text-text-muted hover:bg-surface-inset hover:text-text"
              }`
            }
          >
            <span className="text-caption">{icon}</span>
            {label}
          </NavLink>
        ))}
      </nav>

      <aside className="hidden lg:block w-44 shrink-0">
        <div className="sticky top-6">
          <p className="mb-3 px-2 text-caption font-semibold text-text-secondary">
            Admin panel
          </p>
          <nav className="space-y-0.5">
            {NAV_LINKS.map(({ to, label, icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/admin"}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-3 py-2 text-body font-medium transition-colors ${
                    isActive
                      ? "bg-warning-bg text-warning-text ring-1 ring-warning-ring"
                      : "text-text-muted hover:bg-surface-inset hover:text-text"
                  }`
                }
              >
                <span className="text-caption">{icon}</span>
                {label}
              </NavLink>
            ))}
          </nav>

          <div className="mt-6 rounded-lg bg-warning-bg px-3 py-2 ring-1 ring-warning-ring">
            <p className="text-caption font-semibold text-warning-text">SUPERUSER MODE</p>
            <p className="mt-0.5 text-small text-text-muted">{user.email}</p>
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
