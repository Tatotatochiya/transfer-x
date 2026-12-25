import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type {
  Club, ExpiringContractItem, Paginated, PendingApproval, PlayerDetail, ShortlistHit, TransferWindowStatus,
} from "../../types/api";
import type { Board } from "../../components/board/types";
import Card from "../../components/ui/Card";
import Spinner from "../../components/ui/Spinner";
import TransferWindowBanner from "../../components/transfers/TransferWindowBanner";
import DeadlineBanner from "../../components/deadline/DeadlineBanner";
import SetupLine from "../../components/dashboard/SetupLine";
import ClubBand from "../../components/dashboard/ClubBand";
import ClubTransfers from "../../components/dashboard/ClubTransfers";
import AtAGlance from "../../components/dashboard/AtAGlance";
import { glanceFigures } from "../../components/dashboard/glance";
import ForYouCard from "../../components/dashboard/ForYouCard";
import { squadSummary } from "../../components/dashboard/squadSummary";
import { useAuth } from "../../hooks/useAuth";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useClubDashboard } from "../../hooks/useClubDashboard";
import { useOpenListings } from "../../hooks/useListing";
import { windowLine } from "../../components/dashboard/windowLine";

/**
 * The club's front door, answering three questions in order
 * (feature_spec/app-refresh section 5): what needs me (Waiting on you), where
 * do my transfers stand (In progress), how is the club (At a glance), and one
 * optional extra (For you); then setup while it's unfinished. Queries and
 * layout only; each block is its own component.
 *
 * One column below 1280px; from 1280px the transfers on the left, At a
 * glance and For you stacked on the right. Source order is visual order.
 */
export default function DashboardPage() {
  const { user } = useAuth();
  const { can } = useClubCapabilities();

  const { data: myClub, isLoading: clubLoading } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
  });
  const { data: windowStatus } = useQuery<TransferWindowStatus>({
    queryKey: ["transfer-window", "status"],
    queryFn: () => api.get<TransferWindowStatus>("/transfers/window/status").then((r) => r.data),
    staleTime: 60_000,
  });
  // The Transfers board's own query: same key, one cache entry.
  const { data: board } = useQuery<Board>({
    queryKey: ["board", "BOTH"],
    queryFn: () => api.get<Board>("/board", { params: { side: "BOTH" } }).then((r) => r.data),
    enabled: !!myClub,
  });
  const { data: squadData } = useQuery<Paginated<PlayerDetail>>({
    queryKey: ["clubs", myClub?.id, "squad"],
    queryFn: () => api.get<Paginated<PlayerDetail>>(`/clubs/${myClub!.id}/players`, { params: { page_size: 100 } }).then((r) => r.data),
    enabled: !!myClub,
  });
  const { data: shortlistHits } = useQuery<ShortlistHit[]>({
    queryKey: ["scouting", "market-hits"],
    queryFn: () => api.get<ShortlistHit[]>("/scouting/market-hits").then((r) => r.data),
    staleTime: 60_000,
  });
  const { data: expiringContracts } = useQuery<ExpiringContractItem[]>({
    queryKey: ["clubs", "me", "expiring-contracts"],
    queryFn: () => api.get<ExpiringContractItem[]>("/clubs/me/expiring-contracts", { params: { within_days: 180 } }).then((r) => r.data),
    staleTime: 300_000,
  });
  const isApprover = can("APPROVE_ACTIONS");
  // Someone who doesn't approve sees their own requests waiting on an approver.
  const { data: pendingApprovals } = useQuery<PendingApproval[]>({
    queryKey: ["clubs", "me", "approvals", "PENDING"],
    queryFn: () => api.get<PendingApproval[]>("/clubs/me/approvals", { params: { approval_status: "PENDING" } }).then((r) => r.data),
    enabled: !!myClub,
  });
  // Shares its cache entry with the sidebar's badges: same key, one request.
  const { data: dashboard } = useClubDashboard(!!myClub);
  const { byPlayer: listedIds } = useOpenListings(myClub?.id);

  if (clubLoading) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }
  if (!myClub) {
    return (
      <Card tier={4}>
        <p className="text-small text-text-muted">No club profile found. Contact TransferEx staff.</p>
      </Card>
    );
  }

  const myPending = isApprover ? 0 : (pendingApprovals ?? []).filter((a) => a.requested_by_user_id === user?.id).length;

  const figures = glanceFigures(myClub.finance, squadSummary(squadData?.items ?? [], expiringContracts ?? []),
    expiringContracts ?? [], listedIds, can("CLUB_ADMIN"),
    (squadData?.items ?? []).filter((p) => !p.active_contract?.end_date && !p.contract_expiry).length);

  return (
    <div className="space-y-4 xl:space-y-5">
      <ClubBand club={myClub} windowLine={windowLine(windowStatus)} />
      <SetupLine />
      {/* Unchanged, under the header; empty ones take no space. */}
      <div className="empty:hidden [&>*]:mb-0">
        <TransferWindowBanner />
        <DeadlineBanner />
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1.75fr)_minmax(0,1fr)] xl:items-start xl:gap-5">
        <ClubTransfers waiting={dashboard?.waiting_on_you} board={board} myPendingApprovals={myPending} />
        <div className="flex flex-col gap-4 xl:gap-5">
          <AtAGlance figures={figures} />
          <ForYouCard hits={shortlistHits ?? []} />
        </div>
      </div>
    </div>
  );
}
