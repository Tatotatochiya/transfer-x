import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type { Club } from "../../types/api";
import { useAuth } from "../../hooks/useAuth";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";

/**
 * "Sell a player", in the top bar from 1024px and in the drawer below it.
 * Nothing for a role that can't trade, a view-as tab, or a club that isn't
 * on TransferEx yet.
 */
export default function SellPlayerLink({ className = "" }: { className?: string }) {
  const { isAuthenticated, userType, hasClub, viewedBy } = useAuth();
  const { can } = useClubCapabilities();
  const eligible = isAuthenticated && userType === "CLUB" && hasClub && !viewedBy && can("MARKET_WRITE");
  const { data: myClub } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: eligible,
    staleTime: 60_000,
    retry: false,
  });
  if (!eligible || myClub?.playable === false) return null;
  return <Link to="/sales/new" className={className}>Sell a player</Link>;
}
