import { useQuery } from "@tanstack/react-query";

import api from "../lib/api";
import type { ClubFacts, PlayerClubFacts } from "../types/api";

const STALE = 300_000;

/** For clubs' own staff only: the server refuses anyone else. */
export function useClubFacts(clubId: string) {
  return useQuery<ClubFacts>({
    queryKey: ["clubs", clubId, "facts"],
    queryFn: () => api.get<ClubFacts>(`/clubs/${clubId}/facts`).then((r) => r.data),
    staleTime: STALE,
    retry: false,
  });
}

/** Up to two lines about his club. Null for our own player, or one with no club on TransferEx. */
export function usePlayerClubFacts(playerId: string) {
  return useQuery<PlayerClubFacts | null>({
    queryKey: ["club-facts", "player", playerId],
    queryFn: () => api.get<PlayerClubFacts | null>(`/players/${playerId}/club-facts`).then((r) => r.data),
    staleTime: STALE,
    retry: false,
  });
}
