import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useIdentity, type IdentityRole } from "../../hooks/useIdentity";
import { useUpdatePreferences } from "../../hooks/usePreferences";
import Avatar from "../ui/Avatar";
import { useFocusTrap } from "../../hooks/useFocusTrap";
import TransferExLogo from "../brand/TransferExLogo";
import Icon from "./Icon";
import SellPlayerLink from "./SellPlayerLink";
import { hasMessages, useUnreadConversations } from "../../hooks/useConversations";
import { countByKind, transfersWaiting, useClubDashboard } from "../../hooks/useClubDashboard";
import type { UserType } from "../../types/api";

const ROLE_LABEL: Record<IdentityRole, string> = { CLUB: "Club", AGENT: "Agent", PLAYER: "Player" };

interface NavItem {
  label: string;
  to: string;
  end?: boolean;      // exact match for active state (React Router NavLink `end`)
  // TRA-151: capability-gated items (server matrix via useClubCapabilities)
  gate?: "TEAM_MANAGE" | "APPROVALS";
  /** Hidden when signed out, in a group that also has public items. */
  authRequired?: boolean;
}

interface NavGroup {
  title: string;
  items: NavItem[];
  authRequired?: boolean;
  superuserOnly?: boolean;
}

const ADMIN_GROUP: NavGroup = {
  title: "Admin",
  authRequired: true,
  superuserOnly: true,
  items: [
    { label: "Admin panel", to: "/admin" },
  ],
};

/** A TransferEx staff account (superuser, no club): the admin panel's pages,
 *  instead of a club's nav that would only fail for them. */
const STAFF_GROUPS: NavGroup[] = [
  {
    title: "Admin",
    authRequired: true,
    items: [
      { label: "Overview",   to: "/admin", end: true },
      { label: "Users",      to: "/admin/users" },
      { label: "Clubs",      to: "/admin/clubs" },
      { label: "Players",    to: "/admin/players" },
      { label: "Real-world moves", to: "/admin/real-world-moves" },
      { label: "Demo", to: "/admin/demo" },
      { label: "Sales",      to: "/admin/sales" },
      { label: "Deals",      to: "/admin/deals" },
      { label: "Offers",     to: "/admin/offers" },
      { label: "Audit log",  to: "/admin/audit" },
    ],
  },
  {
    title: "Operations",
    authRequired: true,
    items: [
      { label: "Verification",     to: "/admin/verification" },
      { label: "Bring them in",    to: "/admin/bring-in" },
      { label: "Contact requests", to: "/admin/contact-requests" },
      { label: "Transfer windows", to: "/admin/windows" },
      { label: "Health",           to: "/admin/health" },
      { label: "Jobs",             to: "/admin/jobs" },
      { label: "Errors",           to: "/admin/errors" },
      { label: "Analytics",        to: "/admin/analytics" },
      { label: "AI",               to: "/admin/ai" },
      { label: "Vendor sync",      to: "/admin/vendor" },
      { label: "Import",           to: "/admin/import" },
    ],
  },
  {
    title: "Market",
    items: [
      { label: "Browse players",   to: "/players/market" },
      { label: "Recent transfers", to: "/transfers" },
    ],
  },
];

function getNavGroups(userType: UserType | null, staffAccount = false): NavGroup[] {
  if (staffAccount) return STAFF_GROUPS;
  if (userType === "AGENT") {
    return [
      {
        title: "Agency",
        authRequired: true,
        items: [
          { label: "Pipeline",     to: "/agent/pipeline", end: true },
          { label: "Messages",     to: "/messages" },
          { label: "My roster",   to: "/agent/dashboard",        end: true },
          { label: "Agent profile", to: "/agent/profile" },
        ],
      },
      {
        title: "Market",
        items: [
          { label: "Browse players", to: "/players/market" },
          { label: "Transfers",      to: "/transfers" },
        ],
      },
      ADMIN_GROUP,
    ];
  }

  if (userType === "PLAYER") {
    return [
      {
        title: "Market",
        items: [
          { label: "Browse players", to: "/players/market" },
          { label: "Transfers",      to: "/transfers" },
        ],
      },
      {
        title: "My profile",
        authRequired: true,
        items: [
          { label: "My profile", to: "/player/profile", end: true },
          { label: "Messages", to: "/messages" },
        ],
      },
      ADMIN_GROUP,
    ];
  }

  // CLUB / unauthenticated / STAFF / ADMIN
  //
  // Grouped by what the club is doing rather than by the platform's object
  // types (offers, sales, deals). Listings aren't here: Browse players has
  // them. A signed-out visitor sees only Find players' public items.
  return [
    {
      title: "Home",
      authRequired: true,
      items: [
        { label: "Dashboard", to: "/dashboard" },
        // Every player the club is buying or selling, once (product ADR 0008).
        { label: "Transfers", to: "/board" },
        // Everything said on them, in one list.
        { label: "Messages", to: "/messages" },
        // Ask TransferEx as an analyst (AI analyst spec, Phase A).
        { label: "Ask TransferEx", to: "/ask" },
      ],
    },
    {
      title: "Find players",
      items: [
        { label: "Browse players", to: "/players/market" },
        { label: "Shortlists",     to: "/scouting/shortlists", authRequired: true },
        { label: "Recent transfers", to: "/transfers" },
      ],
    },
    {
      title: "Club",
      authRequired: true,
      items: [
        { label: "My Club",   to: "/club", end: true },
        { label: "Finance",   to: "/club/finance" },
        { label: "Team",      to: "/club/team", gate: "TEAM_MANAGE" },
        { label: "Approvals", to: "/club/approvals", gate: "APPROVALS" },
      ],
    },
    ADMIN_GROUP,
  ];
}

interface SidebarProps {
  mobileOpen: boolean;
  onMobileClose: () => void;
}

// 32px rows on desktop; 48px touch rows in the drawer below 1024px.
const ROW = "relative flex min-h-12 items-center gap-2.5 px-2 text-body font-medium no-underline transition-colors lg:h-8 lg:min-h-0";
// An inset outline, so the nav's overflow-y-auto never clips it.
const FOCUS = "focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent";
const ROW_QUIET = "text-text-secondary hover:bg-surface-inset";
// The active page: a tint, and a bar down its left edge.
const ROW_ACTIVE = "bg-accent-bg font-semibold text-selected-text before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-accent";

function SidebarLink({ item, waiting = 0, unread = 0 }: { item: NavItem; waiting?: number; unread?: number }) {
  return (
    <NavLink
      to={item.to}
      end={item.end}
      className={({ isActive }) => `${ROW} ${FOCUS} ${isActive ? ROW_ACTIVE : ROW_QUIET}`}
    >
      <span className="whitespace-nowrap">{item.label}</span>
      {waiting > 0 && (
        <span
          className="ml-auto flex h-5 min-w-5 items-center justify-center bg-accent px-1 text-caption font-bold text-on-accent leading-none tabular-nums"
          aria-label={`${waiting} waiting on you`}
        >
          {waiting > 99 ? "99+" : waiting}
        </span>
      )}
      {/* Grey: news, not something waiting on you. */}
      {unread > 0 && (
        <span
          className="ml-auto flex h-5 min-w-5 items-center justify-center bg-text-secondary px-1 text-caption font-bold text-surface leading-none tabular-nums"
          aria-label={`${unread} unread`}
        >
          {unread > 99 ? "99+" : unread}
        </span>
      )}
    </NavLink>
  );
}

// ── Account menu (the footer) ────────────────────────────────────────────────

const MENU_ITEM = `flex min-h-12 w-full items-center rounded-lg px-2.5 text-left text-body text-text no-underline hover:bg-surface-inset disabled:opacity-50 lg:min-h-9 ${FOCUS}`;

/**
 * One button that opens upwards: Settings, Notification settings, Switch to
 * Lite mode (clubs only) and Log out. Keyboard: arrows, Home and End move
 * between items; Escape closes it and returns focus to the button. Escape
 * is stopped here, so inside the phone drawer it closes only the menu, not
 * the drawer behind it (whose focus trap also listens for Escape).
 */
function AccountMenu({ onLogout }: { onLogout: () => void }) {
  const { user, userType, hasClub } = useAuth();
  const identity = useIdentity();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const switchToLite = useUpdatePreferences();
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const focusFirst = useRef(false);

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const items = () =>
    Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([disabled])') ?? []);

  // Opened from the keyboard: focus the first item.
  useEffect(() => {
    if (open && focusFirst.current) items()[0]?.focus();
    focusFirst.current = false;
  }, [open]);

  function close() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function onButtonKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      focusFirst.current = true;
      setOpen(true);
    } else if (e.key === "Escape" && open) {
      e.stopPropagation();
      close();
    }
  }

  function onMenuKeyDown(e: React.KeyboardEvent) {
    const list = items();
    const i = list.indexOf(document.activeElement as HTMLElement);
    const go = (n: number) => { e.preventDefault(); list[(n + list.length) % list.length]?.focus(); };
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === "ArrowDown") go(i + 1);
    else if (e.key === "ArrowUp") go(i - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(list.length - 1);
    else if (e.key === "Tab") setOpen(false);
  }

  const name = identity.name ?? user?.email ?? "";
  const subLine = identity.subLabel ?? (identity.role ? ROLE_LABEL[identity.role] : null);

  return (
    <div ref={wrapperRef} className="relative border-t border-border px-2.5 py-2">
      {open && (
        <div
          ref={menuRef}
          role="menu"
          aria-label="Account"
          onKeyDown={onMenuKeyDown}
          className="absolute bottom-[calc(100%+6px)] left-2.5 right-2.5 z-50 rounded-xl bg-surface p-1.5 shadow-xl ring-1 ring-border"
        >
          <NavLink to="/account" role="menuitem" tabIndex={-1} className={MENU_ITEM}>Settings</NavLink>
          <Link to="/account#notifications" role="menuitem" tabIndex={-1} className={MENU_ITEM}>Notification settings</Link>
          {userType === "CLUB" && hasClub && (
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              disabled={switchToLite.isPending}
              onClick={() => switchToLite.mutate({ lite_mode: true }, { onSuccess: () => navigate("/lite") })}
              className={MENU_ITEM}
            >
              Switch to Lite mode
            </button>
          )}
          <div role="separator" className="my-1 h-px bg-rule" />
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            onClick={() => { setOpen(false); onLogout(); }}
            className={`${MENU_ITEM} text-danger-text-alt`}
          >
            Log out
          </button>
        </div>
      )}
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={(e) => {
          focusFirst.current = e.detail === 0; // Enter or Space, not a pointer
          setOpen((o) => !o);
        }}
        onKeyDown={onButtonKeyDown}
        className={`flex min-h-12 w-full items-center gap-2.5 rounded-lg bg-surface-inset px-2 text-left transition-colors hover:bg-border/40 lg:h-11 lg:min-h-0 ${FOCUS}`}
      >
        <Avatar
          name={name}
          crestUrl={identity.crestUrl}
          role={identity.role}
          isSuperuser={identity.isSuperuser}
          size="sm"
          ringColour={identity.brandPrimary}
        />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-caption font-semibold text-text">{name}</span>
          <span className="flex min-w-0 items-center gap-1.5">
            {subLine && <span className="truncate text-small text-text-muted">{subLine}</span>}
            {identity.isSuperuser && (
              <span className="shrink-0 rounded px-1.5 py-px text-caption font-semibold bg-surface-inset text-text-secondary">
                Staff
              </span>
            )}
          </span>
        </span>
        {/* Up while closed: the menu opens upwards. */}
        <Icon name="chevron-up" className={`h-3.5 w-3.5 shrink-0 text-text-muted transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
    </div>
  );
}

export default function Sidebar({ mobileOpen, onMobileClose }: SidebarProps) {
  const { user, isAuthenticated, logout, userType, hasClub, isStaffAccount } = useAuth();
  const { can, role } = useClubCapabilities();
  const navigate = useNavigate();

  // TRA-151: capability-gated items are hidden, not disabled (D3).
  // Approvals shows for deciders (owner/SD) and for MANAGERs, whose own
  // requests land there; scouts and read-only members never see it.
  const itemVisible = (item: NavItem) => {
    if (item.authRequired && !isAuthenticated) return false;
    if (!item.gate) return true;
    if (item.gate === "TEAM_MANAGE") return can("TEAM_MANAGE");
    return can("APPROVE_ACTIONS") || role === "MANAGER";
  };
  const navGroups = getNavGroups(userType, isStaffAccount)
    .map((g) => ({ ...g, items: g.items.filter(itemVisible) }))
    .filter((g) => g.items.length > 0);

  // B2: one aggregate call, counted per section. Club accounts only — agents
  // and player accounts have no club dashboard, and asking for one 403s.
  const { data: dashboard } = useClubDashboard(isAuthenticated && userType === "CLUB" && hasClub);
  const unreadMessages = useUnreadConversations(isAuthenticated && hasMessages(userType, hasClub));
  // Everything a transfer is waiting on shows on the Transfers board
  // (product ADR 0008); approvals keep their own page.
  const waitingByRoute: Record<string, number> = {
    "/board": transfersWaiting(dashboard?.waiting_on_you),
    "/club/approvals": countByKind(dashboard?.waiting_on_you).approval,
  };

  // Only meaningfully "traps" below 1024px, where the aside is the
  // off-canvas drawer — on desktop the aside is always open/persistent, so
  // Escape/Tab-cycling would be unwelcome there. mobileOpen is naturally
  // false on desktop under normal use (see AppShell's route-change effect).
  const drawerRef = useFocusTrap(mobileOpen, onMobileClose);

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  return (
    <>
      {/* Drawer backdrop — below 1024px only */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-ink/40 lg:hidden"
          onClick={onMobileClose}
        />
      )}

      {/* Persistent 232px sidebar at >=1024px; 280px off-canvas drawer below it.
          No icon-only collapsed state at any width — RESPONSIVE.md bans it.
          Compact rows (docs/feature_spec/compact-sidebar) so a club's whole
          nav fits a 13-inch laptop without scrolling. */}
      <aside
        ref={drawerRef as React.RefObject<HTMLElement>}
        className={`fixed top-0 left-0 z-50 flex h-full w-[280px] flex-col border-r border-border bg-surface transition-transform duration-200
          ${mobileOpen ? "translate-x-0" : "-translate-x-full"} lg:translate-x-0 lg:w-[232px]`}
      >
        {/* Logo. Alerts are in the top bar. */}
        <div className="flex h-[52px] shrink-0 items-center gap-2.5 border-b border-border pl-[18px] pr-3">
          <Link to="/" aria-label="TransferEx home" className={`flex-1 min-w-0 rounded no-underline ${FOCUS}`}>
            <TransferExLogo size={22} />
          </Link>
        </div>

        {/* Nav. It scrolls only when the window is shorter than the nav
            (Admin group, short laptop screens); focus outlines are inset so
            the scroll container never clips them. */}
        <nav className="flex flex-1 flex-col gap-3 overflow-y-auto px-2.5 py-2.5">
          {navGroups.map((group) => {
            if (group.authRequired && !isAuthenticated) return null;
            if (group.superuserOnly && !user?.is_superuser) return null;
            return (
              <div key={group.title}>
                <p className="flex h-[22px] items-center px-2 text-caption text-text-muted">
                  {group.title}
                </p>
                <div className="flex flex-col">
                  {group.items.map((item) => (
                    <SidebarLink key={item.to} item={item} waiting={waitingByRoute[item.to] ?? 0}
                      unread={item.to === "/messages" ? unreadMessages : 0} />
                  ))}
                  {/* In the top bar from 1024px. */}
                  {group.title === "Club" && <SellPlayerLink className={`${ROW} ${ROW_QUIET} ${FOCUS} lg:hidden`} />}
                </div>
              </div>
            );
          })}
        </nav>

        {/* Footer: the account menu, or Login when signed out */}
        {isAuthenticated ? (
          <AccountMenu onLogout={handleLogout} />
        ) : (
          <div className="border-t border-border px-2.5 py-2">
            <NavLink to="/login" className={`${ROW} ${FOCUS} ${ROW_QUIET}`}>
              Login
            </NavLink>
          </div>
        )}
      </aside>
    </>
  );
}
