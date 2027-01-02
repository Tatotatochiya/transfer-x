import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import { useToast } from "../../context/ToastContext";
import type {
  AgentDealInvitation,
  AgentPipelineResponse,
  AgentProfileResponse,
  RepresentedPlayerItem,
} from "../../types/api";
import Badge from "../../components/ui/Badge";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { formatCurrency, formatDate, getApiError } from "../../lib/utils";
import { positionVariant } from "../../lib/badges";
import type { PlayerPosition } from "../../types/enums";
import IntelligenceFeed from "../../components/agent/IntelligenceFeed";
import WaitingCard, { type WaitingRow } from "../../components/dashboard/WaitingCard";
import FigureCard from "../../components/dashboard/FigureCard";
import ReferencePanel from "../../components/dashboard/ReferencePanel";

// ── Client roster (full list, this page's core purpose — never capped) ───────

const CLIENT_STATUS_LABEL: Record<string, string> = {
  ACTIVE: "Active",
  SEEKING_MOVE: "Seeking move",
  LOAN_AVAILABLE: "Loan available",
  CONTRACT_EXTENSION: "Contract extension",
  UNAVAILABLE: "Unavailable",
};

const CLIENT_STATUS_COLOUR: Record<string, string> = {
  ACTIVE: "text-success-text",
  SEEKING_MOVE: "text-accent",
  LOAN_AVAILABLE: "text-accent",
  CONTRACT_EXTENSION: "text-warning-text",
  UNAVAILABLE: "text-text-muted",
};

function ClientCard({ client }: { client: RepresentedPlayerItem }) {
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [revoking, setRevoking] = useState(false);

  async function handleRevoke(e: React.MouseEvent) {
    e.preventDefault();
    setRevoking(true);
    try {
      await api.post(`/mandates/${client.mandate_id}/revoke`);
      queryClient.invalidateQueries({ queryKey: ["agents", "me", "players"] });
      queryClient.invalidateQueries({ queryKey: ["players", client.player_id, "representation"] });
    } catch (err) {
      addToast(getApiError(err, "Couldn't revoke that mandate."), "error");
    } finally {
      setRevoking(false);
    }
  }

  return (
    <Link to={`/agent/clients/${client.mandate_id}`} className="block">
      <Card hover>
        <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
          <div className="min-w-0 flex-1">
            <p className="text-body font-semibold text-text">{client.player_name}</p>
            <div className="mt-0.5 flex items-center gap-2 text-caption">
              {client.player_position && (
                <Badge variant={positionVariant(client.player_position as PlayerPosition)}>
                  {client.player_position}
                </Badge>
              )}
              <span className={CLIENT_STATUS_COLOUR[client.client_status] ?? "text-text-muted"}>
                · {CLIENT_STATUS_LABEL[client.client_status] ?? client.client_status}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2 text-caption shrink-0">
            {client.exclusive && <Badge variant="neutral">Exclusive</Badge>}
            {client.end_date && <span className="text-text-muted">Until {formatDate(client.end_date)}</span>}
            <button
              onClick={handleRevoke}
              disabled={revoking}
              className="rounded-lg bg-surface px-2.5 py-1 text-caption font-medium text-danger-text ring-1 ring-danger-border hover:bg-danger-bg transition-colors disabled:opacity-50"
            >
              {revoking ? "…" : "Revoke"}
            </button>
          </div>
        </div>
      </Card>
    </Link>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

const STAGE_LABEL: Record<string, string> = {
  AGREEMENT: "agreement",
  AGENT_NEGOTIATION: "agent negotiation",
  PERSONAL_TERMS: "personal terms",
  PAPERWORK: "paperwork",
  CONFIRMED: "confirmed",
  COMPLETED: "completed",
};

const EXPIRING_MANDATE_WITHIN_DAYS = 90;

function daysUntil(iso: string): number {
  return Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000);
}

export default function AgentDashboardPage() {
  const navigate = useNavigate();

  const { data: profile, isLoading: profileLoading } = useQuery<AgentProfileResponse>({
    queryKey: ["agents", "me"],
    queryFn: () => api.get<AgentProfileResponse>("/agents/me").then((r) => r.data),
  });

  const { data: clients = [], isLoading: clientsLoading } = useQuery<RepresentedPlayerItem[]>({
    queryKey: ["agents", "me", "players"],
    queryFn: () => api.get<RepresentedPlayerItem[]>("/agents/me/players").then((r) => r.data),
  });

  const { data: invitations = [] } = useQuery<AgentDealInvitation[]>({
    queryKey: ["agents", "me", "invitations"],
    queryFn: () => api.get<AgentDealInvitation[]>("/agents/me/invitations").then((r) => r.data),
  });

  const { data: pipeline } = useQuery<AgentPipelineResponse>({
    queryKey: ["agents", "me", "pipeline"],
    queryFn: () => api.get<AgentPipelineResponse>("/agents/me/pipeline").then((r) => r.data),
  });

  if (profileLoading || clientsLoading) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }

  const pipelineItems = pipeline?.items ?? [];
  const pendingInvitations = invitations.filter((inv) => inv.status === "PENDING");

  // ── Tier 1 ──
  const waitingRows: WaitingRow[] = [
    ...pendingInvitations.map((inv): WaitingRow => ({
      key: `invitation-${inv.id}`,
      name: inv.deal?.player_name ?? "Deal invitation",
      reason: "Invited to the deal room",
      party: `${inv.deal?.seller_club_name ?? "A club"} to ${inv.deal?.buyer_club_name ?? "another club"}`,
      amount: inv.deal?.agreed_fee ?? null,
      deadline: null,
      action: "Enter deal room",
      to: `/deals/${inv.deal_id}`,
    })),
    ...pipelineItems
      .filter((item) => item.action_required)
      .map((item): WaitingRow => ({
        key: `pipeline-${item.deal_id}`,
        name: item.player_name,
        reason: STAGE_LABEL[item.stage] ?? item.stage,
        party: `${item.seller_club_name ?? "A club"} to ${item.buyer_club_name ?? "another club"}`,
        amount: item.agreed_fee,
        deadline: null,
        action: "Open",
        to: `/deals/${item.deal_id}`,
      })),
  ];

  // ── Tier 3 (expiring mandates; active deals live in Pipeline) ──
  const activeDealCount = pipeline?.deals_in_progress ?? pipelineItems.length;

  // ── Tier 4 ──
  const expiringMandateRows = clients
    .filter((c) => c.end_date && daysUntil(c.end_date) >= 0 && daysUntil(c.end_date) <= EXPIRING_MANDATE_WITHIN_DAYS)
    .sort((a, b) => new Date(a.end_date!).getTime() - new Date(b.end_date!).getTime())
    .slice(0, 5)
    .map((c) => {
      const days = daysUntil(c.end_date!);
      return {
        key: c.mandate_id,
        onClick: () => navigate(`/agent/clients/${c.mandate_id}`),
        label: c.player_name,
        sub: formatDate(c.end_date),
        value: `${days}d`,
        valueColour: days <= 60 ? "text-warning-text" : "text-text-secondary",
      };
    });

  return (
    <div>
      <PageHeader
        title="My Roster"
        subtitle={profile ? `${profile.agency_name} · ${profile.country}` : ""}
      />

      <div className="mb-[18px]"><WaitingCard rows={waitingRows} /></div>

      <div className="mb-[18px] grid grid-cols-2 gap-3.5 sm:grid-cols-[repeat(auto-fit,minmax(230px,1fr))]">
        <FigureCard label="Active deals" value={String(pipeline?.deals_in_progress ?? 0)} />
        <FigureCard label="Completed (90d)" value={String(pipeline?.deals_completed_this_window ?? 0)} />
        <FigureCard
          label="Commission pipeline"
          value={pipeline && pipeline.total_commission_pipeline > 0 ? formatCurrency(pipeline.total_commission_pipeline) : "—"}
        />
        <FigureCard label="Active mandates" value={String(clients.length)} />
      </div>

      <div className="mb-[18px] space-y-4">
        <Link
          to="/agent/pipeline"
          className="flex items-center justify-between gap-3 rounded-xl bg-surface px-4 py-3 ring-1 ring-border hover:ring-accent transition-colors"
        >
          <span className="text-body font-semibold text-text">
            {activeDealCount} active {activeDealCount === 1 ? "deal" : "deals"} in Pipeline
          </span>
          <span className="text-small font-semibold text-accent shrink-0">Open pipeline →</span>
        </Link>
        <ReferencePanel title="Expiring mandates" rows={expiringMandateRows} />
      </div>

      <div className="mb-[18px]">
        <IntelligenceFeed />
      </div>

      {/* Client roster — this page's core purpose, always shown in full */}
      <div>
        {clients.length === 0 ? (
          <Card tier={4} className="text-center py-10">
            <p className="text-body font-medium text-text">No represented players yet</p>
            <p className="mt-1 text-small text-text-muted">Browse the market or import your existing roster.</p>
            <div className="mt-4 flex justify-center gap-3">
              <Link
                to="/players/market"
                className="rounded-lg bg-accent px-4 py-2 text-body font-semibold text-on-accent hover:bg-accent-hover transition-colors"
              >
                Browse players
              </Link>
              <button
                onClick={() => navigate("/agent/roster/import")}
                className="rounded-lg bg-surface-inset px-4 py-2 text-body font-semibold text-text ring-1 ring-border hover:ring-input-border transition-colors"
              >
                Import roster
              </button>
            </div>
          </Card>
        ) : (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-caption font-semibold text-text-secondary">
                {clients.length} active mandate{clients.length !== 1 ? "s" : ""}
              </p>
              <button
                onClick={() => navigate("/agent/roster/import")}
                className="text-small text-text-muted hover:text-text-secondary transition-colors"
              >
                + Import more
              </button>
            </div>
            {clients.map((c) => (
              <ClientCard key={c.mandate_id} client={c} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
