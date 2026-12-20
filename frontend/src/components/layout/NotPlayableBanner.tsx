import { useQuery } from "@tanstack/react-query";
import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import type { Club } from "../../types/api";

/**
 * For a club that isn't taking part this season (relegated out of the leagues
 * TransferEx runs): it can still see its squad and history, but the server
 * refuses offers, listings, enquiries and deal actions. Said once, up front,
 * rather than as an error on every button.
 */
export default function NotPlayableBanner() {
  const { isAuthenticated, isClub, hasClub } = useAuth();
  const { data: club } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: isAuthenticated && isClub && hasClub,
    staleTime: 60_000,
  });
  if (!club || club.playable !== false) return null;
  return (
    <div role="status" className="border-b border-warning-ring bg-warning-bg px-4 py-2.5 text-small text-warning-text lg:px-8">
      <span className="font-semibold">{club.name} isn't taking part in transfers on TransferEx this season</span>
      {club.league_name ? ` (${club.league_name}).` : "."} You can still see your squad, history and finances.
    </div>
  );
}
