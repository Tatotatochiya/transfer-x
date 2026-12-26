import { useMutation, useQuery } from "@tanstack/react-query";

import api from "../lib/api";
import type {
  MarketRecommendationsResponse,
  NLSearchResponse,
  PlayerFitResponse,
  ShortlistReviewResponse,
  SquadReport,
} from "../types/api";

/** `mutate(true)` writes it afresh; otherwise the server may answer with the last half hour's. */
export function useSquadReport() {
  return useMutation<SquadReport, Error, boolean>({
    mutationFn: (refresh) =>
      api.post<SquadReport>("/ai/squad-analysis", null, { params: { force_refresh: refresh } }).then((r) => r.data),
    retry: false,
  });
}

export function usePlayerFit(playerId: string, enabled: boolean) {
  return useQuery<PlayerFitResponse>({
    queryKey: ["ai", "player-fit", playerId],
    queryFn: () =>
      api.get<PlayerFitResponse>(`/ai/player-fit/${playerId}`).then((r) => r.data),
    enabled,
    staleTime: 60 * 60 * 1000,
    retry: false,
  });
}

export function useShortlistReview(shortlistId: string) {
  return useMutation<ShortlistReviewResponse, Error, boolean>({
    mutationFn: (refresh) =>
      api.get<ShortlistReviewResponse>(`/ai/shortlist-review/${shortlistId}`, { params: { force_refresh: refresh } }).then((r) => r.data),
    retry: false,
  });
}

export function useNLPlayerSearch() {
  return useMutation<NLSearchResponse, Error, { query: string; buyable: boolean }>({
    mutationFn: (body) =>
      api.post<NLSearchResponse>("/ai/player-search", body).then((r) => r.data),
    retry: false,
  });
}

export function useMarketRecommendations(
  filters: {
    position?: string;
    max_budget?: number;
    min_age?: number;
    max_age?: number;
  },
  enabled: boolean,
) {
  return useQuery<MarketRecommendationsResponse>({
    queryKey: ["ai", "recommendations", filters],
    queryFn: () =>
      api
        .get<MarketRecommendationsResponse>("/ai/recommendations", {
          params: {
            ...(filters.position && { position: filters.position }),
            ...(filters.max_budget && { max_budget: filters.max_budget }),
            ...(filters.min_age && { min_age: filters.min_age }),
            ...(filters.max_age && { max_age: filters.max_age }),
          },
        })
        .then((r) => r.data),
    enabled,
    staleTime: 30 * 60 * 1000,
    retry: false,
  });
}
