import { useQuery } from "@tanstack/react-query";
import api from "../lib/api";
import { useAuth } from "./useAuth";
import type { AgentProfileResponse, Club, PlayerDetail } from "../types/api";

export type IdentityRole = "CLUB" | "AGENT" | "PLAYER";

export interface Identity {
  role: IdentityRole | null;
  name: string | null;
  subLabel: string | null;
  crestUrl: string | null;
  /** The club's own primary colour, for the sidebar's crest ring only. */
  brandPrimary: string | null;
  isSuperuser: boolean;
  isLoading: boolean;
}

/**
 * Who the current user actually is, normalized across the three account
 * types — one shared fetch (cached by React Query, same keys the dedicated
 * profile pages already use) instead of every screen that needs identity
 * re-deriving it from scratch.
 */
export function useIdentity(): Identity {
  const { isAuthenticated, isSuperuser, isClub, isAgent, isPlayer, hasClub, isStaffAccount, user } = useAuth();

  const clubQuery = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: isAuthenticated && isClub && hasClub,
    staleTime: 60_000,
  });

  const agentQuery = useQuery<AgentProfileResponse>({
    queryKey: ["agents", "me"],
    queryFn: () => api.get<AgentProfileResponse>("/agents/me").then((r) => r.data),
    enabled: isAuthenticated && isAgent,
    staleTime: 60_000,
  });

  const playerQuery = useQuery<PlayerDetail>({
    queryKey: ["players", "me"],
    queryFn: () => api.get<PlayerDetail>("/players/me").then((r) => r.data),
    enabled: isAuthenticated && isPlayer,
    staleTime: 60_000,
  });

  // A TransferEx staff account has no club: say so, rather than ask for one.
  if (isStaffAccount) {
    return { role: null, name: user?.email ?? null, subLabel: "TransferEx staff", crestUrl: null, brandPrimary: null, isSuperuser, isLoading: false };
  }
  if (isClub) {
    // TRA-151: staff members see their role in the identity footer —
    // "Staff: Sporting Director" — the owner keeps a clean club label.
    const myRole = clubQuery.data?.my_role;
    const staffLabel =
      myRole && myRole !== "OWNER"
        ? `Staff: ${myRole.replace(/_/g, " ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())}`
        : null;
    return {
      role: "CLUB",
      name: clubQuery.data?.name ?? null,
      subLabel: staffLabel,
      crestUrl: clubQuery.data?.crest_url ?? null,
      brandPrimary: clubQuery.data?.brand_primary ?? null,
      isSuperuser,
      isLoading: clubQuery.isLoading,
    };
  }
  if (isAgent) {
    return {
      role: "AGENT",
      name: agentQuery.data?.display_name ?? null,
      subLabel: agentQuery.data?.agency_name ?? null,
      crestUrl: null,
      brandPrimary: null,
      isSuperuser,
      isLoading: agentQuery.isLoading,
    };
  }
  if (isPlayer) {
    return {
      role: "PLAYER",
      name: playerQuery.data?.name ?? null,
      subLabel: null,
      crestUrl: null,
      brandPrimary: null,
      isSuperuser,
      isLoading: playerQuery.isLoading,
    };
  }
  return { role: null, name: null, subLabel: null, crestUrl: null, brandPrimary: null, isSuperuser, isLoading: false };
}
