import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import api from "../lib/api";
import { useAuth } from "../hooks/useAuth";
import { useClubCapabilities } from "../hooks/useClubCapabilities";
import Icon from "./layout/Icon";
import type {
  AgentProfileResponse,
  Club,
  Paginated,
  PlayerDetail,
  Sale,
  TeamResponse,
  Offer,
  VerificationRequest,
} from "../types/api";

/**
 * Per-persona first-run checklist (Phase 6, D8): entirely stateless — every
 * done-state derives from data the app already fetches, or a localStorage
 * visited-flag for "go look at X" steps. Dismissal is localStorage, keyed by
 * user id. Zero new backend endpoints.
 */

export interface Step {
  id: string;
  label: string;
  /** For the Dashboard's setup line: "Crest and colours", "Your name". */
  short?: string;
  done: boolean;
  to: string;
  /** Steps whose completion is "you went and looked" — marked done on click. */
  visitFlag?: boolean;
}

function flagKey(userId: string, stepId: string) {
  return `onboarding-${userId}-${stepId}`;
}

function readFlag(userId: string, stepId: string): boolean {
  try {
    return localStorage.getItem(flagKey(userId, stepId)) === "1";
  } catch {
    return false;
  }
}

function ChecklistShell({
  userId,
  title,
  steps,
  onDismiss,
}: {
  userId: string;
  title: string;
  steps: Step[];
  onDismiss?: () => void;
}) {
  const navigate = useNavigate();
  const dismissKey = `onboarding-dismissed-${userId}`;
  const [dismissed, setDismissed] = useState(() => {
    try {
      return localStorage.getItem(dismissKey) === "1";
    } catch {
      return false;
    }
  });
  const [, forceRender] = useState(0);

  const doneCount = steps.filter((s) => s.done).length;
  if (dismissed || steps.length === 0 || doneCount === steps.length) return null;

  function dismiss() {
    try {
      localStorage.setItem(dismissKey, "1");
    } catch {
      /* ignore */
    }
    setDismissed(true);
    onDismiss?.();
  }

  function open(step: Step) {
    if (step.visitFlag) {
      try {
        localStorage.setItem(flagKey(userId, step.id), "1");
      } catch {
        /* ignore */
      }
      forceRender((n) => n + 1);
    }
    navigate(step.to);
  }

  return (
    <div className="mb-6 rounded-xl bg-surface ring-1 ring-success-ring overflow-hidden">
      <div className="flex items-center justify-between border-b border-rule px-5 py-3">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-success-bg">
            <Icon name="bolt" className="h-3.5 w-3.5 text-success-text" />
          </span>
          <p className="text-body font-semibold text-text">{title}</p>
          <span className="text-small text-text-muted">
            {doneCount}/{steps.length}
          </span>
        </div>
        <button
          onClick={dismiss}
          className="text-small text-text-muted hover:text-text-secondary transition-colors"
        >
          Dismiss
        </button>
      </div>
      <div className="divide-y divide-rule-faint">
        {steps.map((step) => (
          <button
            key={step.id}
            onClick={() => open(step)}
            className="flex w-full items-center gap-3 px-5 py-2.5 text-left transition-colors hover:bg-surface-inset"
          >
            <span
              className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full ring-1 ${
                step.done
                  ? "bg-success-bg ring-success-ring text-success-text"
                  : "bg-surface-inset ring-input-border text-transparent"
              }`}
            >
              <Icon name="check" className="h-3 w-3" />
            </span>
            <span className={`text-small ${step.done ? "text-text-muted line-through" : "text-text-secondary"}`}>
              {step.label}
            </span>
            {!step.done && <span className="ml-auto text-small text-text-muted">→</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

// ── Club (owner + staff, on the dashboard) ────────────────────────────────────

export interface Onboarding {
  userId: string;
  title: string;
  steps: Step[];
  done: number;
  /** Hides it for good, as the checklist's own Dismiss does. */
  dismiss: () => void;
}

/**
 * The club checklist's steps, for the checklist and for the Dashboard's
 * "Finish setting up" row (feature_spec/club-dashboard §4.2). Null when
 * there's nothing to show: not a club member, READONLY, all done, or dismissed.
 */
export function useOnboardingSteps(): Onboarding | null {
  const { user, isClub, isSuperuser } = useAuth();
  const { role } = useClubCapabilities();
  const userId = user?.id ?? "";
  const onClub = !!user && isClub && !isSuperuser;
  const isOwner = onClub && role === "OWNER";
  const isScout = onClub && role === "SCOUT";
  const dismissKey = `onboarding-dismissed-${userId}`;
  const [dismissed, setDismissed] = useState(() => {
    try { return localStorage.getItem(dismissKey) === "1"; } catch { return false; }
  });

  const { data: club } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: onClub,
    staleTime: 60_000,
  });
  const { data: team } = useQuery<TeamResponse>({
    queryKey: ["clubs", "me", "staff"],
    queryFn: () => api.get<TeamResponse>("/clubs/me/staff").then((r) => r.data),
    enabled: isOwner,
    staleTime: 60_000,
  });
  const { data: verifications } = useQuery<VerificationRequest[]>({
    queryKey: ["verification", "mine"],
    queryFn: () => api.get<VerificationRequest[]>("/verification/requests/mine").then((r) => r.data),
    enabled: isOwner,
    staleTime: 60_000,
  });
  const { data: mySales } = useQuery<Paginated<Sale>>({
    queryKey: ["sales", { sellerClubId: club?.id, forOnboarding: true }],
    queryFn: () =>
      api
        .get<Paginated<Sale>>("/sales", { params: { seller_club_id: club!.id, page_size: 1 } })
        .then((r) => r.data),
    enabled: isOwner && !!club?.id,
    staleTime: 60_000,
  });
  const { data: sentOffers } = useQuery<Paginated<Offer>>({
    queryKey: ["offers", "sent", { forOnboarding: true }],
    queryFn: () =>
      api.get<Paginated<Offer>>("/offers/sent", { params: { page_size: 1 } }).then((r) => r.data),
    enabled: isOwner,
    staleTime: 60_000,
  });
  const { data: squadCheck } = useQuery<{ total: number; needs_attention: number; confirmed: number }>({
    queryKey: ["clubs", "me", "squad-check"],
    queryFn: () => api.get("/clubs/me/squad-check").then((r) => r.data),
    enabled: isOwner,
    staleTime: 60_000,
  });
  const { data: shortlists } = useQuery<{ id: string }[]>({
    queryKey: ["scouting", "shortlists"],
    queryFn: () => api.get<{ id: string }[]>("/scouting/shortlists").then((r) => r.data),
    enabled: isScout,
    staleTime: 60_000,
  });

  const dismiss = () => {
    try { localStorage.setItem(dismissKey, "1"); } catch { /* ignore */ }
    setDismissed(true);
  };
  const built = (title: string, steps: Step[]): Onboarding | null => {
    const done = steps.filter((s) => s.done).length;
    if (dismissed || steps.length === 0 || done === steps.length) return null;
    return { userId, title, steps, done, dismiss };
  };

  if (!onClub || !club || !role) return null;

  // Every checklist ends with your name, so your team sees who did what. It
  // replaces the Dashboard's name prompt (club-dashboard/simplified.md §4.5).
  const nameStep: Step = {
    id: "your-name", label: "Add your name, so your team sees who did what", short: "Your name",
    done: !!user?.full_name, to: "/account#name",
  };

  if (isOwner) {
    if (!team || !verifications) return null;
    return built("Get your club set up", [
      {
        // Colours are optional, so they don't count towards done; once the
        // crest and country are in, the step goes straight to them.
        id: "club-profile",
        label: "Complete your club profile: crest, country and colours",
        short: "Crest and colours",
        done: !!club.crest_url && !!club.country,
        to: club.crest_url && club.country && !club.brand_primary ? "/club#club-colours" : "/club",
      },
      {
        id: "club-squad",
        label: "Check your squad: each player's contract, wage and valuation",
        short: "Your squad",
        done: !!squadCheck && squadCheck.total > 0 && squadCheck.confirmed === squadCheck.total,
        to: "/club/squad-check",
      },
      {
        id: "club-budgets",
        label: "Review your budgets",
        short: "Budgets",
        done:
          Number(club.finance?.transfer_budget_total ?? 0) > 0 ||
          Number(club.finance?.wage_budget_total_weekly ?? 0) > 0,
        to: "/club/finance",
      },
      {
        id: "club-team",
        label: "Invite your team: scouts, managers, your sporting director",
        short: "Your team",
        done: (team.staff.length + team.invitations.length) > 0,
        to: "/club/team",
      },
      {
        id: "club-verify",
        label: "Request verification",
        short: "Verification",
        done: club.verified || verifications.length > 0,
        to: "/club",
      },
      {
        id: "club-market",
        label: "Make your first market move: a listing, bid, or offer",
        short: "First market move",
        done: (mySales?.total ?? 0) > 0 || (sentOffers?.total ?? 0) > 0,
        to: "/players/market",
      },
      nameStep,
    ]);
  }

  // Staff personas: role-appropriate; READONLY gets no checklist at all.
  if (isScout) {
    if (!shortlists) return null;
    return built("Start scouting", [
      {
        id: "scout-shortlist",
        label: "Create your first shortlist",
        short: "A shortlist",
        done: shortlists.length > 0,
        to: "/scouting/shortlists",
      },
      {
        id: "scout-market",
        label: "Browse the player market",
        short: "The market",
        done: readFlag(userId, "scout-market"),
        to: "/players/market",
        visitFlag: true,
      },
      nameStep,
    ]);
  }
  if (role === "MANAGER" || role === "SPORTING_DIRECTOR") {
    return built("Find your way around", [
      {
        id: "staff-market",
        label: "Tour the player market",
        short: "The market",
        done: readFlag(userId, "staff-market"),
        to: "/players/market",
        visitFlag: true,
      },
      {
        id: "staff-deals",
        label: "See where your club's deals stand",
        short: "Your deals",
        done: readFlag(userId, "staff-deals"),
        to: "/board",
        visitFlag: true,
      },
      nameStep,
    ]);
  }
  return null;
}

/** The club checklist as a card; the Dashboard shows it in a sheet. */
export function ClubChecklist({ onDismiss }: { onDismiss?: () => void } = {}) {
  const ob = useOnboardingSteps();
  if (!ob) return null;
  return (
    <ChecklistShell userId={ob.userId} title={ob.title} steps={ob.steps}
      onDismiss={() => { ob.dismiss(); onDismiss?.(); }} />
  );
}

// ── Agent ─────────────────────────────────────────────────────────────────────

function AgentChecklist({ userId }: { userId: string }) {
  const { data: profile } = useQuery<AgentProfileResponse>({
    queryKey: ["agents", "me"],
    queryFn: () => api.get<AgentProfileResponse>("/agents/me").then((r) => r.data),
    staleTime: 60_000,
  });
  const { data: roster } = useQuery<unknown[]>({
    queryKey: ["agents", "me", "players"],
    queryFn: () => api.get<unknown[]>("/agents/me/players").then((r) => r.data),
    staleTime: 60_000,
  });
  const { data: verifications } = useQuery<VerificationRequest[]>({
    queryKey: ["verification", "mine"],
    queryFn: () => api.get<VerificationRequest[]>("/verification/requests/mine").then((r) => r.data),
    staleTime: 60_000,
  });

  if (!profile || !roster || !verifications) return null;
  const steps: Step[] = [
    {
      id: "agent-profile",
      label: "Complete your agency profile (licence number)",
      done: !!profile.licence_no,
      to: "/agent/profile",
    },
    {
      id: "agent-verify",
      label: "Request verification",
      done: profile.verified || verifications.length > 0,
      to: "/agent/profile",
    },
    {
      id: "agent-client",
      label: "Add your first client",
      done: roster.length > 0,
      to: "/agent/dashboard",
    },
    {
      id: "agent-alerts",
      label: "Review your client alert preferences",
      done: readFlag(userId, "agent-alerts"),
      to: "/agent/dashboard",
      visitFlag: true,
    },
  ];
  return <ChecklistShell userId={userId} title="Set up your agency" steps={steps} />;
}

// ── Player ────────────────────────────────────────────────────────────────────

function PlayerChecklist({ userId }: { userId: string }) {
  const { data: me } = useQuery<PlayerDetail>({
    queryKey: ["players", "me"],
    queryFn: () => api.get<PlayerDetail>("/players/me").then((r) => r.data),
    staleTime: 60_000,
  });
  if (!me) return null;
  const steps: Step[] = [
    {
      id: "player-visibility",
      label: "Choose who can see your profile",
      done: readFlag(userId, "player-visibility"),
      to: "/player/profile",
      visitFlag: true,
    },
    // A player at a club is made available by his club listing him, so only
    // a free agent sets this himself.
    ...(me.current_club ? [] : [{
      id: "player-openness",
      label: "Set whether you're open to offers",
      done: readFlag(userId, "player-openness") || !!me.open_to_offers,
      to: "/player/profile",
      visitFlag: true,
    }]),
    {
      id: "player-representation",
      label: "Review your representation",
      done: readFlag(userId, "player-representation"),
      to: "/player/profile",
      visitFlag: true,
    },
  ];
  return <ChecklistShell userId={userId} title="Set up your profile" steps={steps} />;
}

// ── Entry point ───────────────────────────────────────────────────────────────

export default function OnboardingChecklist() {
  const { user, isClub, isAgent, isPlayer, isSuperuser } = useAuth();
  if (!user || isSuperuser) return null;
  if (isClub) return <ClubChecklist />;
  if (isAgent) return <AgentChecklist userId={user.id} />;
  if (isPlayer) return <PlayerChecklist userId={user.id} />;
  return null;
}
