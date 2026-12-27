import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import { useIdentity } from "../../hooks/useIdentity";
import TransferExLogo from "../brand/TransferExLogo";
import Sidebar from "./Sidebar";
import { AlertsLink, NotificationBell } from "./Alerts";
import MobileBottomNav, { hasBottomTabs } from "./MobileBottomNav";
import Icon from "./Icon";
import GlobalSearch from "./GlobalSearch";
import SellPlayerLink from "./SellPlayerLink";
import Avatar from "../ui/Avatar";
import PushSoftAsk from "../notifications/PushSoftAsk";
import ViewAsBanner from "./ViewAsBanner";
import NotPlayableBanner from "./NotPlayableBanner";
import TwoFactorPrompt from "./TwoFactorPrompt";
import DemoControl, { DemoPlayAsBanner } from "../demo/DemoControl";
import { useAuthStore } from "../../store/auth";
import { everythingWaiting, transfersWaiting, useClubDashboard } from "../../hooks/useClubDashboard";
import { hasMessages, useUnreadConversations } from "../../hooks/useConversations";
import { markOpenedFromUrl, setAppBadge, syncSubscription } from "../../lib/push";

interface AppShellProps {
  children: React.ReactNode;
}

export default function AppShell({ children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const { isAuthenticated, userType, hasClub, viewedBy } = useAuth();
  const identity = useIdentity();

  // Phone notifications (docs/feature_spec/mobile-notifications §7.2): once
  // signed in, re-send this device's subscription (renews a replaced one),
  // and mark read a push that opened the app without the service worker.
  useEffect(() => {
    // Not in a read-only view-as tab: it can't write, and this browser's
    // subscription belongs to the staff member, not the club.
    if (!isAuthenticated || useAuthStore.getState().viewAs) return;
    syncSubscription();
    markOpenedFromUrl(window.location.search);
  }, [isAuthenticated]);

  // The app icon's badge counts what is waiting on this person. Same query
  // as the sidebar, so no extra request; it refetches when the app regains focus.
  const { data: dashboard } = useClubDashboard(isAuthenticated && userType === "CLUB" && hasClub);
  useEffect(() => {
    if (dashboard) setAppBadge(everythingWaiting(dashboard.waiting_on_you));
  }, [dashboard]);

  // On the menu button below 1024px: Messages is in the menu, not in a tab.
  const unreadMessages = useUnreadConversations(isAuthenticated && hasMessages(userType, hasClub));

  // Close mobile menu on route change
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const showBottomNav = isAuthenticated && userType === "CLUB" && hasClub && hasBottomTabs(pathname);

  return (
    <div className="min-h-screen bg-page">
      {viewedBy && <ViewAsBanner />}
      {isAuthenticated && <DemoPlayAsBanner />}
      {isAuthenticated && <DemoControl />}
      {/* Sticky top app bar — tablet and mobile only (<1024px), per
          docs/design-system/RESPONSIVE.md */}
      <header className="fixed top-0 left-0 right-0 z-40 flex h-14 items-center gap-2 border-b border-border bg-surface px-3 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileOpen((o) => !o)}
          aria-label={unreadMessages > 0 ? `Toggle menu, ${unreadMessages} unread in Messages` : "Toggle menu"}
          aria-expanded={mobileOpen}
          className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-text-secondary hover:bg-surface-inset transition-colors"
        >
          <Icon name={mobileOpen ? "x" : "menu"} />
          {unreadMessages > 0 && !mobileOpen && (
            <span aria-hidden className="absolute right-0 top-0.5 flex h-4 min-w-4 items-center justify-center bg-text-secondary px-1 text-caption font-bold leading-none text-surface tabular-nums">
              {unreadMessages > 99 ? "99+" : unreadMessages}
            </span>
          )}
        </button>
        <span className="inline-flex shrink-0">
          <TransferExLogo size={20} />
        </span>
        <div className="flex-1" />
        <div className="shrink-0">
          <GlobalSearch />
        </div>
        {isAuthenticated && <NotificationBell />}
        {isAuthenticated && (
          <Avatar
            name={identity.name}
            crestUrl={identity.crestUrl}
            role={identity.role}
            isSuperuser={identity.isSuperuser}
            size="sm"
            className="shrink-0"
          />
        )}
      </header>

      <Sidebar mobileOpen={mobileOpen} onMobileClose={() => setMobileOpen(false)} />

      {/* "Get offers on this phone", for club members on phones and tablets */}
      {isAuthenticated && <PushSoftAsk />}

      {/* Main content */}
      <main className={`pt-14 lg:pt-0 lg:ml-[232px] ${showBottomNav ? "pb-[calc(5rem+var(--demo-pill-h,0px))]" : "pb-[var(--demo-pill-h,0px)]"} lg:pb-0`}>
        {/* Top bar, >=1024px: selling, alerts and search in their own bar,
            apart from the page below. None is a solid button: the page has
            that. ⌘K still opens search from anywhere. */}
        <header className="sticky top-0 z-30 hidden border-b border-border bg-surface lg:block">
          <div className="mx-auto flex h-14 max-w-[1280px] items-center justify-end gap-6 px-8">
            <SellPlayerLink className="py-1.5 text-body font-medium text-text-secondary no-underline hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent" />
            {isAuthenticated && <AlertsLink />}
            <GlobalSearch />
          </div>
        </header>
        <TwoFactorPrompt />
        <NotPlayableBanner />
        <div className="mx-auto max-w-[1280px] px-4 py-6 md:px-6 lg:px-8">
          {children}
        </div>
      </main>

      {showBottomNav && <MobileBottomNav transfersWaiting={transfersWaiting(dashboard?.waiting_on_you)} />}
    </div>
  );
}
