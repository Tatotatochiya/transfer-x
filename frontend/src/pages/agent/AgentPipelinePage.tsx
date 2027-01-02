import { useEffect, useState, type ReactNode } from "react";
import { CHIP_ON, SEGMENT_ON } from "../../components/ui/selected";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import OnboardingChecklist from "../../components/OnboardingChecklist";
import { Link, useNavigate } from "react-router-dom";
import ClubLink from "../../components/ui/ClubLink";
import PlayerLink from "../../components/ui/PlayerLink";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type {
  AgentCommission,
  AgentCommissionsResponse,
  AgentPipelineResponse,
  CommissionStatus,
  PipelineDealItem,
} from "../../types/api";
import Spinner from "../../components/ui/Spinner";
import PageHeader from "../../components/ui/PageHeader";
import { formatCompact, formatCurrency } from "../../lib/utils";
import { useToast } from "../../context/ToastContext";

// ── Stage config ──────────────────────────────────────────────────────────────

const PIPELINE_STAGES = [
  { key: "AGENT_NEGOTIATION", label: "Agent Negotiation" },
  { key: "PERSONAL_TERMS",    label: "Personal Terms"    },
  { key: "PAPERWORK",         label: "Paperwork"         },
  { key: "CONFIRMED",         label: "Confirmed"         },
  { key: "COMPLETED",         label: "Completed"         },
] as const;

type StageKey = typeof PIPELINE_STAGES[number]["key"];

// Stages are categories, so the columns are neutral: the headings say which.
// Only a completed deal is "done" green.
const COLUMN_HEADER: Record<StageKey, string> = {
  AGENT_NEGOTIATION: "text-text-secondary",
  PERSONAL_TERMS:    "text-text-secondary",
  PAPERWORK:         "text-text-secondary",
  CONFIRMED:         "text-text-secondary",
  COMPLETED:         "text-success-text",
};

const COLUMN_CARD: Record<StageKey, string> = {
  AGENT_NEGOTIATION: "ring-border bg-surface",
  PERSONAL_TERMS:    "ring-border bg-surface",
  PAPERWORK:         "ring-border bg-surface",
  CONFIRMED:         "ring-border bg-surface",
  COMPLETED:         "ring-border bg-surface",
};

// A whole card that opens the deal, with real links inside it (a link can't
// sit inside another link, so the card navigates on click instead).
function CardLink({ to, children }: { to: string; children: ReactNode }) {
  const navigate = useNavigate();
  return (
    <div
      role="link"
      tabIndex={0}
      onClick={() => navigate(to)}
      onKeyDown={(e) => { if (e.key === "Enter") navigate(to); }}
      className="block cursor-pointer rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      {children}
    </div>
  );
}

function DealParties({ item, className = "" }: { item: PipelineDealItem; className?: string }) {
  return (
    <p className={`flex min-w-0 items-center gap-1.5 text-small text-text-muted ${className}`}>
      <ClubLink id={item.seller_club_id} name={item.seller_club_name} crestUrl={item.seller_club_crest ?? null} fallback="?" />
      <span aria-hidden="true">→</span>
      <ClubLink id={item.buyer_club_id} name={item.buyer_club_name} crestUrl={item.buyer_club_crest ?? null} fallback="?" />
    </p>
  );
}

// ── Kanban card ───────────────────────────────────────────────────────────────

function DealCard({ item, stageKey }: { item: PipelineDealItem; stageKey: StageKey }) {
  return (
    <CardLink to={`/deals/${item.deal_id}`}>
      <div
        className={`rounded-xl px-4 py-3 ring-1 transition-all hover:ring-accent ${
          item.action_required
            ? "ring-accent bg-accent-bg"
            : COLUMN_CARD[stageKey]
        }`}
      >
        <div className="flex items-start justify-between gap-2 mb-1.5">
          <p className="flex items-center gap-1.5 text-body font-semibold text-text truncate">
            <PlayerLink id={item.player_id} name={item.player_name} className="truncate" />
            {item.has_unread_messages && (
              <span className="h-1.5 w-1.5 shrink-0 bg-accent" title="New messages" />
            )}
          </p>
          {item.action_required && (
            <span className="shrink-0 bg-tag-act-bg px-1.5 py-0.5 text-caption font-semibold text-tag-act-text">
              Action needed
            </span>
          )}
        </div>
        <DealParties item={item} />
        {item.agreed_fee != null && (
          <p className="mt-1.5 text-caption font-semibold text-text tabular-nums">
            {formatCompact(item.agreed_fee)}
          </p>
        )}
        {item.commission_amount != null && (
          <p className="text-caption text-success-text tabular-nums mt-0.5">
            Commission: {formatCompact(item.commission_amount)}
          </p>
        )}
      </div>
    </CardLink>
  );
}

// ── Commission status config ───────────────────────────────────────────────────

const COMMISSION_STATUS_COLORS: Record<CommissionStatus, string> = {
  PENDING:   "bg-surface-inset text-text-secondary",
  CONFIRMED: "bg-surface-inset text-text-secondary",
  INVOICED:  "bg-warning-bg text-warning-text",
  PAID:      "bg-success-bg text-success-text",
  CANCELLED: "bg-danger-bg text-danger-text",
};

const COMMISSION_STATUS_LABEL: Record<CommissionStatus, string> = {
  PENDING: "Pending", CONFIRMED: "Confirmed", INVOICED: "Invoiced", PAID: "Paid", CANCELLED: "Cancelled",
};

// P2.3: agents can invoice a confirmed commission, but only the paying club or
// TransferEx staff may confirm receipt as PAID.
const NEXT_STATUS: Partial<Record<CommissionStatus, CommissionStatus>> = {
  CONFIRMED: "INVOICED",
};

const NEXT_STATUS_LABEL: Partial<Record<CommissionStatus, string>> = {
  CONFIRMED: "Mark invoiced",
};

// ── Commission row ─────────────────────────────────────────────────────────────

function CommissionRow({
  commission,
  onAdvance,
  advancing,
}: {
  commission: AgentCommission;
  onAdvance: (id: string, status: CommissionStatus) => void;
  advancing: boolean;
}) {
  const next = NEXT_STATUS[commission.status];
  return (
    <tr className="border-t border-rule-faint hover:bg-surface-inset">
      <td className="px-4 py-3">
        <Link to={`/deals/${commission.deal_id}`} className="text-body font-medium text-text hover:text-accent transition-colors">
          {commission.player_name ?? `Deal ${commission.deal_id.slice(0, 8)}`}
        </Link>
        {(commission.seller_club_name || commission.buyer_club_name) && (
          <p className="text-small text-text-muted">
            {[commission.seller_club_name, commission.buyer_club_name].filter(Boolean).join(" → ")}
          </p>
        )}
      </td>
      <td className="px-4 py-3 text-right text-small font-semibold text-text tabular-nums">
        {formatCurrency(commission.amount)}
      </td>
      <td className="px-4 py-3 text-right text-caption text-text-muted tabular-nums">
        {commission.pct != null ? `${(commission.pct * 100).toFixed(2)}%` : "—"}
      </td>
      <td className="px-4 py-3 text-caption text-text-muted">
        {commission.payer ?? "—"}
      </td>
      <td className="px-4 py-3 text-caption text-text-muted">
        {commission.window_label ?? "—"}
      </td>
      <td className="px-4 py-3">
        <span className={`px-2 py-0.5 text-caption font-semibold ${COMMISSION_STATUS_COLORS[commission.status]}`}>
          {COMMISSION_STATUS_LABEL[commission.status]}
        </span>
      </td>
      <td className="px-4 py-3 text-right">
        {next ? (
          <button
            onClick={() => onAdvance(commission.id, next)}
            disabled={advancing}
            className="rounded-lg bg-surface-inset px-2.5 py-1 text-caption font-medium text-text-secondary hover:bg-border hover:text-text transition-colors disabled:opacity-40"
          >
            {NEXT_STATUS_LABEL[commission.status]}
          </button>
        ) : commission.status === "INVOICED" ? (
          <span className="text-small text-text-muted">Awaiting club payment</span>
        ) : null}
      </td>
    </tr>
  );
}

// ── Commissions tab ────────────────────────────────────────────────────────────

function CommissionsTab() {
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [advancing, setAdvancing] = useState<string | null>(null);

  const { data, isLoading } = useQuery<AgentCommissionsResponse>({
    queryKey: ["agents", "me", "commissions"],
    queryFn: () => api.get<AgentCommissionsResponse>("/agents/me/commissions").then((r) => r.data),
  });

  const advanceMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: CommissionStatus }) =>
      api.patch(`/agents/me/commissions/${id}/status`, { status }).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agents", "me", "commissions"] });
      addToast("Commission status updated.", "success");
      setAdvancing(null);
    },
    onError: () => {
      addToast("Failed to update status.", "error");
      setAdvancing(null);
    },
  });

  const handleAdvance = (id: string, status: CommissionStatus) => {
    setAdvancing(id);
    advanceMutation.mutate({ id, status });
  };

  if (isLoading) return <div className="flex justify-center py-10"><Spinner size="lg" /></div>;

  const summary = data?.summary;
  const commissions = data?.commissions ?? [];

  return (
    <div>
      {/* First-run checklist (Phase 6) */}
      <OnboardingChecklist />

      {/* Summary cards */}
      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
          <p className="text-section sm:text-headline font-bold text-success-text tabular-nums break-words">
            {summary ? formatCurrency(summary.earned) : "—"}
          </p>
          <p className="mt-0.5 text-small text-text-muted">Earned (paid)</p>
        </div>
        <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
          <p className="text-section sm:text-headline font-bold text-warning-text tabular-nums break-words">
            {summary ? formatCurrency(summary.outstanding) : "—"}
          </p>
          <p className="mt-0.5 text-small text-text-muted">Outstanding (invoiced)</p>
        </div>
        <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
          <p className="text-section sm:text-headline font-bold text-text tabular-nums break-words">
            {summary ? formatCurrency(summary.pipeline) : "—"}
          </p>
          <p className="mt-0.5 text-small text-text-muted">Pipeline (pending)</p>
        </div>
      </div>

      {commissions.length === 0 ? (
        <div className="rounded-xl bg-surface px-5 py-12 text-center ring-1 ring-border">
          <p className="text-body font-medium text-text">No commissions yet</p>
          <p className="mt-1 text-small text-text-muted">
            Commission records appear when agent negotiation terms are agreed.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl ring-1 ring-border">
          <table className="w-full text-small">
            <thead className="bg-surface-header">
              <tr>
                <th className="eyebrow px-4 py-2.5 text-left text-text-secondary">Deal</th>
                <th className="eyebrow px-4 py-2.5 text-right text-text-secondary">Amount</th>
                <th className="eyebrow px-4 py-2.5 text-right text-text-secondary">%</th>
                <th className="eyebrow px-4 py-2.5 text-text-secondary">Payer</th>
                <th className="eyebrow px-4 py-2.5 text-text-secondary">Window</th>
                <th className="eyebrow px-4 py-2.5 text-text-secondary">Status</th>
                <th className="eyebrow px-4 py-2.5 text-right text-text-secondary">Action</th>
              </tr>
            </thead>
            <tbody>
              {commissions.map((c) => (
                <CommissionRow
                  key={c.id}
                  commission={c}
                  onAdvance={handleAdvance}
                  advancing={advancing === c.id}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function AgentPipelinePage() {
  const isTabletUp = useMediaQuery("(min-width: 768px)");
  const [tab, setTab] = useState<"pipeline" | "commissions">("pipeline");
  const [view, setView] = useState<"kanban" | "list">(() => (isTabletUp ? "kanban" : "list"));
  const [stageFilter, setStageFilter] = useState<"all" | StageKey>("all");

  useEffect(() => {
    if (!isTabletUp && view === "kanban") setView("list");
  }, [isTabletUp]); // eslint-disable-line react-hooks/exhaustive-deps

  const { data: pipeline, isLoading } = useQuery<AgentPipelineResponse>({
    queryKey: ["agents", "me", "pipeline"],
    queryFn: () => api.get<AgentPipelineResponse>("/agents/me/pipeline").then((r) => r.data),
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Spinner size="lg" />
      </div>
    );
  }

  const items = pipeline?.items ?? [];
  const grouped = Object.fromEntries(
    PIPELINE_STAGES.map((s) => [s.key, items.filter((i) => i.stage === s.key)])
  ) as Record<StageKey, PipelineDealItem[]>;

  return (
    <div>
      {/* Header */}
      <div className="mb-4 flex items-start justify-between gap-4">
        <PageHeader
          title="Deal Pipeline"
          subtitle="All active and recent deals across your client roster"
        />
        {tab === "pipeline" && (
          <div className="flex shrink-0 items-center bg-surface ring-1 ring-border">
            <button
              aria-pressed={view === "kanban"}
              onClick={() => setView("kanban")}
              className={`rounded px-3 py-1.5 text-caption font-medium transition-colors ${
                view === "kanban" ? SEGMENT_ON : "text-text-muted hover:text-text"
              }`}
            >
              Kanban
            </button>
            <button
              aria-pressed={view === "list"}
              onClick={() => setView("list")}
              className={`rounded px-3 py-1.5 text-caption font-medium transition-colors ${
                view === "list" ? SEGMENT_ON : "text-text-muted hover:text-text"
              }`}
            >
              List
            </button>
          </div>
        )}
      </div>

      {/* Tab nav */}
      <div className="mb-6 flex gap-1 border-b border-rule pb-0">
        {(["pipeline", "commissions"] as const).map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-body font-medium capitalize transition-colors border-b-2 -mb-px ${
              tab === t
                ? "border-accent text-text"
                : "border-transparent text-text-muted hover:text-text"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "commissions" ? (
        <CommissionsTab />
      ) : (
      <>

      {/* Summary strip */}
      {pipeline && (
        <div className="mb-6 grid grid-cols-3 gap-3">
          <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
            <p className="text-headline sm:text-title font-bold text-text tabular-nums">
              {pipeline.deals_in_progress}
            </p>
            <p className="mt-0.5 text-small text-text-muted">Active deals</p>
          </div>
          <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
            <p className="text-headline sm:text-title font-bold text-text tabular-nums">
              {pipeline.deals_completed_this_window}
            </p>
            <p className="mt-0.5 text-small text-text-muted">Completed (90 days)</p>
          </div>
          <div className="rounded-xl bg-surface px-4 py-3 text-center ring-1 ring-border">
            <p className="text-headline sm:text-title font-bold text-success-text tabular-nums break-words">
              {pipeline.total_commission_pipeline > 0
                ? formatCompact(pipeline.total_commission_pipeline)
                : "—"}
            </p>
            <p className="mt-0.5 text-small text-text-muted">Commission pipeline</p>
          </div>
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl bg-surface px-5 py-12 text-center ring-1 ring-border">
          <p className="text-body font-medium text-text">No active deals</p>
          <p className="mt-1 text-small text-text-muted">
            Deals for your clients will appear here once clubs make offers.
          </p>
        </div>
      ) : view === "kanban" ? (
        /* Kanban */
        <div className="overflow-x-auto pb-4">
          <div className="grid min-w-[900px] gap-4" style={{ gridTemplateColumns: `repeat(${PIPELINE_STAGES.length}, 1fr)` }}>
            {PIPELINE_STAGES.map(({ key, label }) => {
              const colItems = grouped[key];
              return (
                <div key={key}>
                  <div className="mb-2 flex items-center justify-between">
                    <p className={`text-caption font-semibold ${COLUMN_HEADER[key]}`}>
                      {label}
                    </p>
                    {colItems.length > 0 && (
                      <span className="bg-surface-inset px-1.5 py-0.5 text-caption font-bold tabular-nums text-text-muted">
                        {colItems.length}
                      </span>
                    )}
                  </div>
                  <div className="space-y-2">
                    {colItems.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-border px-3 py-5 text-center">
                        <p className="text-small text-text-muted">—</p>
                      </div>
                    ) : (
                      colItems.map((item) => (
                        <DealCard key={item.deal_id} item={item} stageKey={key} />
                      ))
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        /* List with scrollable stage filter chips */
        <div className="space-y-3">
          <div className="flex gap-1.5 overflow-x-auto pb-1">
            <button
              type="button"
              aria-pressed={stageFilter === "all"}
              onClick={() => setStageFilter("all")}
              className={`shrink-0 whitespace-nowrap px-3 py-1.5 text-caption font-semibold transition-colors ${
                stageFilter === "all"
                  ? CHIP_ON
                  : "bg-surface text-text-secondary ring-1 ring-inset ring-input-border hover:ring-accent"
              }`}
            >
              All ({items.length})
            </button>
            {PIPELINE_STAGES.map((s) => (
              <button
                key={s.key}
                type="button"
                aria-pressed={stageFilter === s.key}
                onClick={() => setStageFilter(s.key)}
                className={`shrink-0 whitespace-nowrap px-3 py-1.5 text-caption font-semibold transition-colors ${
                  stageFilter === s.key
                    ? CHIP_ON
                    : "bg-surface text-text-secondary ring-1 ring-inset ring-input-border hover:ring-accent"
                }`}
              >
                {s.label} ({grouped[s.key].length})
              </button>
            ))}
          </div>
          <div className="space-y-2">
          {(stageFilter === "all" ? items : grouped[stageFilter]).map((item) => (
            <CardLink key={item.deal_id} to={`/deals/${item.deal_id}`}>
              <div
                className={`rounded-xl px-4 py-3 ring-1 transition-all hover:ring-accent ${
                  item.action_required
                    ? "bg-accent-bg ring-accent"
                    : "bg-surface ring-border"
                }`}
              >
                <div className="flex items-center justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <p className="truncate text-body font-semibold text-text">
                        <PlayerLink id={item.player_id} name={item.player_name} />
                      </p>
                      {item.has_unread_messages && (
                        <span className="h-1.5 w-1.5 shrink-0 bg-accent" title="New messages" />
                      )}
                      {item.action_required && (
                        <span className="shrink-0 bg-tag-act-bg px-1.5 py-0.5 text-caption font-semibold text-tag-act-text">
                          Action needed
                        </span>
                      )}
                    </div>
                    <DealParties item={item} className="mt-0.5" />
                  </div>
                  <div className="shrink-0 text-right">
                    <p className="text-small font-medium text-text-muted">
                      {item.stage.replace(/_/g, " ")}
                    </p>
                    {item.agreed_fee != null && (
                      <p className="mt-0.5 text-body font-semibold text-text tabular-nums">
                        {formatCompact(item.agreed_fee)}
                      </p>
                    )}
                  </div>
                </div>
              </div>
            </CardLink>
          ))}
          </div>
        </div>
      )}
      </>
      )}
    </div>
  );
}
