import { useQuery } from "@tanstack/react-query";

import api from "../lib/api";
import type { Feasibility } from "../types/api";

/** The server takes this many players at once (feasibility/constants.py). */
const BATCH = 50;
// Short: it moves with his listing and the club's own budget.
const STALE = 60_000;

/** Null when there's nothing to say: a player already ours or being signed, or at a club off TransferEx. */
export function useFeasibility(playerId: string) {
  return useQuery<Feasibility | null>({
    queryKey: ["feasibility", playerId],
    queryFn: () => api.get<Feasibility | null>(`/players/${playerId}/feasibility`).then((r) => r.data),
    staleTime: STALE,
    retry: false,
  });
}

/** By player id. Players with nothing to say are left out. */
export function useFeasibilityBatch(playerIds: string[]) {
  const ids = [...new Set(playerIds)].sort();
  return useQuery<Record<string, Feasibility>>({
    queryKey: ["feasibility", "batch", ids.join(",")],
    queryFn: async () => {
      const pages = [];
      for (let i = 0; i < ids.length; i += BATCH) pages.push(ids.slice(i, i + BATCH));
      const answers = await Promise.all(pages.map((page) =>
        api.post<{ results: Record<string, Feasibility> }>("/players/feasibility/batch", { player_ids: page })
          .then((r) => r.data.results)));
      return Object.assign({}, ...answers);
    },
    enabled: ids.length > 0,
    staleTime: STALE,
    retry: false,
  });
}
