import { useState } from "react";
import { SEGMENT_ON } from "../../components/ui/selected";
import { useNavigate, Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { AdminDeal, Paginated } from "../../types/api";
import Badge from "../../components/ui/Badge";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import DateRangeFilter, { EMPTY_DATE_RANGE, type DateRange } from "../../components/ui/DateRangeFilter";
import Pagination from "../../components/ui/Pagination";
import Spinner from "../../components/ui/Spinner";
import ObligationDecisionsPanel from "../../components/admin/ObligationDecisionsPanel";
import { useAskReason } from "../../context/ConfirmContext";
import { formatCurrency, formatDate, getApiError } from "../../lib/utils";

const DEAL_STATUSES = ["IN_PROGRESS", "PENDING_COMPLETION", "COMPLETED", "COLLAPSED"];

const STATUS_VARIANT: Record<string, "success" | "info" | "warning" | "neutral" | "danger"> = {
  IN_PROGRESS:         "warning",
  PENDING_COMPLETION:  "info",
  COMPLETED:           "success",
  COLLAPSED:           "danger",
};

const STAGE_VARIANT: Record<string, "success" | "info" | "warning" | "neutral"> = {
  AGREEMENT:  "warning",
  PAPERWORK:  "info",
  CONFIRMED:  "info",
  COMPLETED:  "success",
};

// ── Action buttons (shared between views) ─────────────────────────────────────

function DealActions({
  deal,
  onAdvance,
  onComplete,
  onCollapse,
  isPending,
}: {
  deal: AdminDeal;
  onAdvance: (id: string) => void;
  onComplete: (id: string) => void;
  onCollapse: (id: string) => void;
  isPending: boolean;
}) {
  const isActive = deal.status === "IN_PROGRESS" || deal.status === "PENDING_COMPLETION";
  if (!isActive) return null;
  return (
    <div className="flex gap-1.5 flex-wrap">
      {deal.stage === "PAPERWORK" && (
        <button
          disabled={isPending}
          onClick={(e) => { e.stopPropagation(); onAdvance(deal.id); }}
          className="rounded bg-accent-bg px-2 py-1 text-caption text-accent hover:bg-accent-bg-strong transition-colors disabled:opacity-40"
        >
          Advance
        </button>
      )}
      <button
        disabled={isPending}
        onClick={(e) => { e.stopPropagation(); onComplete(deal.id); }}
        className="rounded bg-success-bg px-2 py-1 text-caption text-success-text hover:brightness-95 transition-colors disabled:opacity-40"
        title="Force complete"
      >
        Complete
      </button>
      <button
        disabled={isPending}
        onClick={(e) => { e.stopPropagation(); onCollapse(deal.id); }}
        className="rounded bg-danger-bg px-2 py-1 text-caption text-danger-text hover:brightness-95 transition-colors disabled:opacity-40"
      >
        Collapse
      </button>
    </div>
  );
}

// ── Pipeline card ──────────────────────────────────────────────────────────────

function PipelineCard({
  deal,
  onAdvance,
  onComplete,
  onCollapse,
  isPending,
}: {
  deal: AdminDeal;
  onAdvance: (id: string) => void;
  onComplete: (id: string) => void;
  onCollapse: (id: string) => void;
  isPending: boolean;
}) {
  const now = Date.now();
  const ageDays = Math.floor((now - new Date(deal.updated_at ?? deal.created_at).getTime()) / 86_400_000);
  const isStale = ageDays > (deal.stage === "AGREEMENT" ? 3 : 7);

  return (
    <Link
      to={`/deals/${deal.id}`}
      onClick={(e) => e.stopPropagation()}
      className="block rounded-xl bg-surface ring-1 ring-border p-4 hover:ring-input-border transition-all space-y-2"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-body font-semibold text-text">
            {deal.player?.name ?? "Unknown"}
            {deal.player?.position && (
              <span className="ml-1.5 text-small font-normal text-text-muted">{deal.player.position}</span>
            )}
          </p>
          <p className="mt-0.5 text-small text-text-muted">
            {deal.buyer_club?.name ?? "?"} ← {deal.seller_club?.name ?? "?"}
          </p>
        </div>
        <p className="shrink-0 text-body font-semibold text-text-secondary">{formatCurrency(deal.agreed_fee)}</p>
      </div>

      <div className="flex items-center gap-2">
        <Badge variant={STATUS_VARIANT[deal.status] ?? "neutral"}>{deal.status.replace("_", " ")}</Badge>
        {isStale && (
          <span className="bg-warning-bg px-2 py-0.5 text-caption font-semibold text-warning-text ring-1 ring-warning-ring">
            {ageDays}d stale
          </span>
        )}
      </div>

      <p className="text-small text-text-muted">{formatDate(deal.created_at)}</p>

      <div onClick={(e) => e.preventDefault()}>
        <DealActions
          deal={deal}
          onAdvance={onAdvance}
          onComplete={onComplete}
          onCollapse={onCollapse}
          isPending={isPending}
        />
      </div>
    </Link>
  );
}

// ── Pipeline view ─────────────────────────────────────────────────────────────

const PIPELINE_STAGES = [
  { key: "AGENT_NEGOTIATION", label: "Agent negotiation", color: "text-warning-text", border: "border-warning-ring" },
  { key: "PERSONAL_TERMS",    label: "Personal terms",    color: "text-warning-text", border: "border-warning-ring" },
  { key: "PAPERWORK",         label: "Paperwork",         color: "text-accent",       border: "border-accent-ring"  },
  { key: "CONFIRMED",         label: "Ready to execute",  color: "text-success-text", border: "border-success-ring" },
];

function PipelineView({
  onAdvance, onComplete, onCollapse, isPending,
}: {
  onAdvance: (id: string) => void;
  onComplete: (id: string) => void;
  onCollapse: (id: string) => void;
  isPending: boolean;
}) {
  // Only open deals belong here, and the API returns at most 100 at a time.
  const { data, isLoading, isError } = useQuery<AdminDeal[]>({
    queryKey: ["admin", "deals", "pipeline"],
    queryFn: async () => {
      const pages = await Promise.all(["IN_PROGRESS", "PENDING_COMPLETION"].map((status) =>
        api.get<Paginated<AdminDeal>>("/admin/deals", { params: { status, page: 1, page_size: 100 } })));
      return pages.flatMap((r) => r.data.items);
    },
  });

  if (isLoading) return <div className="flex justify-center py-12"><Spinner size="lg" /></div>;

  if (isError) return <p className="py-8 text-center text-small text-danger-text">We couldn't load the deals. Try again in a minute.</p>;

  const byStage: Record<string, AdminDeal[]> = {
    AGENT_NEGOTIATION: [],
    PERSONAL_TERMS: [],
    PAPERWORK: [],
    CONFIRMED: [],
  };
  for (const d of data ?? []) {
    // Map legacy AGREEMENT rows into PERSONAL_TERMS column so they stay visible.
    const bucket = d.stage === "AGREEMENT" ? "PERSONAL_TERMS" : d.stage;
    if (bucket in byStage) byStage[bucket].push(d);
  }

  return (
    <div className="grid gap-4 lg:grid-cols-4">
      {PIPELINE_STAGES.map(({ key, label, color, border }) => (
        <div key={key} className={`rounded-xl bg-surface ring-1 ring-border overflow-hidden`}>
          <div className={`border-b ${border} px-4 py-3 flex items-center justify-between`}>
            <p className={`text-caption font-semibold ${color}`}>{label}</p>
            <span className="bg-surface-inset px-2 py-0.5 text-caption font-bold text-text">
              {byStage[key].length}
            </span>
          </div>
          <div className="p-3 space-y-3 min-h-[200px]">
            {byStage[key].length === 0 ? (
              <p className="py-8 text-center text-small text-text-muted">No deals in this stage</p>
            ) : (
              byStage[key].map((d) => (
                <PipelineCard
                  key={d.id}
                  deal={d}
                  onAdvance={onAdvance}
                  onComplete={onComplete}
                  onCollapse={onCollapse}
                  isPending={isPending}
                />
              ))
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function AdminDealsPage() {
  const navigate = useNavigate();
  const isPhone = useMediaQuery("(max-width: 767px)");
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [dateRange, setDateRange] = useState<DateRange>(EMPTY_DATE_RANGE);
  const [page, setPage] = useState(1);
  const [view, setView] = useState<"table" | "pipeline">("table");

  const { data, isLoading } = useQuery<Paginated<AdminDeal>>({
    queryKey: ["admin", "deals", { status, ...dateRange, page }],
    queryFn: () =>
      api
        .get<Paginated<AdminDeal>>("/admin/deals", {
          params: {
            page, page_size: 30,
            ...(status && { status }),
            ...(dateRange.dateFrom && { date_from: dateRange.dateFrom }),
            ...(dateRange.dateTo && { date_to: dateRange.dateTo }),
          },
        })
        .then((r) => r.data),
    enabled: view === "table",
  });

  function handleDateRangeChange(range: DateRange) {
    setDateRange(range);
    setPage(1);
  }

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["admin", "deals"] });
    queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
  };

  // The admin deal tools (backend admin/deal_tools.py): each needs a reason,
  // is in the admin audit log, and tells both clubs why.
  type Act = { id: string; reason: string };
  const advanceMutation  = useMutation({ mutationFn: ({ id, reason }: Act) => api.post(`/admin/deals/${id}/advance`, { reason }),  onSuccess: invalidate });
  const completeMutation = useMutation({ mutationFn: ({ id, reason }: Act) => api.post(`/admin/deals/${id}/complete`, { reason }), onSuccess: invalidate });
  const collapseMutation = useMutation({ mutationFn: ({ id, reason }: Act) => api.post(`/admin/deals/${id}/collapse`, { reason }), onSuccess: invalidate });

  // A test transfer (made while trying TransferEx) is left out of valuations,
  // comparable transfers and Recent Transfers; nothing else about it changes.
  const testMutation = useMutation({
    mutationFn: ({ id, is_test, reason }: Act & { is_test: boolean }) => api.post(`/admin/deals/${id}/test`, { is_test, reason }),
    onSuccess: invalidate,
  });
  async function markTest(d: AdminDeal) {
    const on = !d.is_test;
    const reason = await askReason({
      title: on ? "Mark as a test transfer" : "Not a test transfer",
      message: on
        ? `${d.player?.name ?? "This"} transfer stops counting in valuations, comparable transfers and Recent Transfers. The player, the money and the clubs' records don't change.`
        : "It counts in valuations, comparable transfers and Recent Transfers again.",
      reasonLabel: "Why?",
      placeholder: on ? "e.g. Made while testing in October" : "e.g. Marked by mistake",
      confirmLabel: on ? "Mark as test" : "Unmark",
    });
    if (reason) testMutation.mutate({ id: d.id, is_test: on, reason });
  }

  const isPending = advanceMutation.isPending || completeMutation.isPending || collapseMutation.isPending || testMutation.isPending;

  // Each of these moves a live deal for both clubs (completing it moves the
  // money and the player), so ask why first. Paperwork, the medical and the
  // completion deadline are on the deal page's Staff tools.
  const askReason = useAskReason();
  const ACTIONS = {
    advance: { run: advanceMutation, title: "Move this deal on", message: "Move the deal to its next stage for both clubs.", label: "Move on", danger: false },
    complete: { run: completeMutation, title: "Complete this transfer", message: "The fee settles and the player joins the buying club now, skipping any steps left. This can't be undone.", label: "Complete transfer", danger: true },
    collapse: { run: collapseMutation, title: "Collapse this deal", message: "The deal ends for both clubs and the buyer's committed budget is released. This can't be undone.", label: "Collapse deal", danger: true },
  } as const;
  async function act(kind: keyof typeof ACTIONS, id: string) {
    const a = ACTIONS[kind];
    const reason = await askReason({
      title: a.title, message: `${a.message} Both clubs are told, with your reason.`, reasonLabel: "Why?",
      placeholder: "e.g. Both clubs confirmed by phone", confirmLabel: a.label, danger: a.danger,
    });
    if (reason) a.run.mutate({ id, reason });
  }

  return (
    <div>
      <ObligationDecisionsPanel />
      {/* Header */}
      <div className="mb-6 flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-title-sm sm:text-title font-bold text-text">Deals</h1>
          {view === "table" && data && (
            <p className="mt-1 text-small text-text-muted">{data.total} total</p>
          )}
        </div>
        <div className="flex items-center gap-3">
          {/* View toggle */}
          <div className="flex bg-surface ring-1 ring-border">
            {(["table", "pipeline"] as const).map((v) => (
              <button
                key={v}
                aria-pressed={view === v}
                onClick={() => setView(v)}
                className={`rounded-md px-3 py-1.5 text-caption font-medium capitalize transition-colors ${
                  view === v ? SEGMENT_ON : "text-text-muted hover:text-text-secondary"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
          {/* Status filter (table only) */}
          {view === "table" && (
            <select
              value={status}
              onChange={(e) => { setStatus(e.target.value); setPage(1); }}
              className="rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-warning-fill"
            >
              <option value="">All statuses</option>
              {DEAL_STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
            </select>
          )}
        </div>
      </div>

      {view === "table" && (
        <div className="mb-6">
          <DateRangeFilter value={dateRange} onChange={handleDateRangeChange} accent="amber" />
        </div>
      )}

      {/* Error banners */}
      {(advanceMutation.isError || completeMutation.isError || collapseMutation.isError) && (
        <div className="mb-4 rounded-lg bg-danger-bg px-4 py-2 text-caption text-danger-text ring-1 ring-danger-border">
          {getApiError(advanceMutation.error ?? completeMutation.error ?? collapseMutation.error, "Action failed.")}
        </div>
      )}

      {/* Pipeline view */}
      {view === "pipeline" && (
        <PipelineView
          onAdvance={(id) => act("advance", id)}
          onComplete={(id) => act("complete", id)}
          onCollapse={(id) => act("collapse", id)}
          isPending={isPending}
        />
      )}

      {/* Table view */}
      {view === "table" && (
        <>
          {isLoading && <div className="flex justify-center py-12"><Spinner size="lg" /></div>}
          {data && (
            <>
              {isPhone ? (
              <div className="divide-y divide-rule-faint rounded-xl bg-surface ring-1 ring-border">
                {data.items.map((d) => (
                  <div
                    key={d.id}
                    onClick={() => navigate(`/deals/${d.id}`)}
                    className="cursor-pointer p-4 space-y-2 hover:bg-surface-inset transition-colors"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-body font-semibold text-text">
                          {d.player?.name ?? "—"}
                          {d.player?.position && (
                            <span className="ml-1.5 text-small font-normal text-text-muted">{d.player.position}</span>
                          )}
                        </p>
                        <p className="truncate text-caption text-text-muted">
                          {d.seller_club?.name ?? "—"} → {d.buyer_club?.name ?? "—"}
                        </p>
                      </div>
                      <p className="shrink-0 text-body font-bold tabular-nums text-text">{formatCurrency(d.agreed_fee)}</p>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={STATUS_VARIANT[d.status] ?? "neutral"}>
                          {d.status.replace("_", " ")}
                        </Badge>
                        <Badge variant={STAGE_VARIANT[d.stage] ?? "neutral"}>{d.stage}</Badge>
                        {d.is_test && <Badge variant="neutral">Test</Badge>}
                      </div>
                      <span className="text-caption text-text-muted">{formatDate(d.created_at)}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                      <DealActions
                        deal={d}
                        onAdvance={(id) => act("advance", id)}
                        onComplete={(id) => act("complete", id)}
                        onCollapse={(id) => act("collapse", id)}
                        isPending={isPending}
                      />
                      {d.status === "COMPLETED" && (
                        <button
                          disabled={isPending}
                          onClick={() => markTest(d)}
                          className="rounded bg-surface-inset px-2 py-1 text-caption text-text-secondary hover:text-text transition-colors disabled:opacity-40"
                        >
                          {d.is_test ? "Not a test" : "Mark as test"}
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
              ) : (
              <div className="overflow-x-auto rounded-xl ring-1 ring-border">
                <table className="min-w-full text-small">
                  <thead>
                    <tr className="border-b border-rule bg-surface-header text-left text-caption font-semibold text-text-secondary">
                      <th className="px-4 py-3">Player</th>
                      <th className="px-4 py-3">Buyer</th>
                      <th className="px-4 py-3">Seller</th>
                      <th className="px-4 py-3">Fee</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Stage</th>
                      <th className="px-4 py-3">Created</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-rule-faint">
                    {data.items.map((d) => (
                      <tr
                        key={d.id}
                        onClick={() => navigate(`/deals/${d.id}`)}
                        className="cursor-pointer bg-surface hover:bg-surface-inset transition-colors"
                      >
                        <td className="px-4 py-3 font-medium text-text">
                          {d.player?.name ?? "—"}
                          {d.player?.position && (
                            <span className="ml-1.5 text-small text-text-muted">{d.player.position}</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-caption text-text-muted">{d.buyer_club?.name ?? "—"}</td>
                        <td className="px-4 py-3 text-caption text-text-muted">{d.seller_club?.name ?? "—"}</td>
                        <td className="px-4 py-3 text-text-secondary">{formatCurrency(d.agreed_fee)}</td>
                        <td className="px-4 py-3">
                          <Badge variant={STATUS_VARIANT[d.status] ?? "neutral"}>
                            {d.status.replace("_", " ")}
                          </Badge>
                          {d.is_test && <Badge variant="neutral" className="ml-1.5">Test</Badge>}
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={STAGE_VARIANT[d.stage] ?? "neutral"}>{d.stage}</Badge>
                        </td>
                        <td className="px-4 py-3 text-caption text-text-muted">{formatDate(d.created_at)}</td>
                        <td className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                          <DealActions
                            deal={d}
                            onAdvance={(id) => act("advance", id)}
                            onComplete={(id) => act("complete", id)}
                            onCollapse={(id) => act("collapse", id)}
                            isPending={isPending}
                          />
                          {d.status === "COMPLETED" && (
                            <button
                              disabled={isPending}
                              onClick={() => markTest(d)}
                              className="rounded bg-surface-inset px-2 py-1 text-caption text-text-secondary hover:text-text transition-colors disabled:opacity-40"
                            >
                              {d.is_test ? "Not a test" : "Mark as test"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              )}
              <Pagination page={data.page} total={data.total} pageSize={data.page_size} onChange={setPage} />
            </>
          )}
        </>
      )}
    </div>
  );
}
