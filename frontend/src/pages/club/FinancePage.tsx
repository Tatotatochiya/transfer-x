import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { ApprovalPolicy, Club, CommitmentItem, CommitmentsResponse } from "../../types/api";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import ResponsiveTable, { type ResponsiveColumn } from "../../components/ui/ResponsiveTable";
import Spinner from "../../components/ui/Spinner";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useToast } from "../../context/ToastContext";
import { wageBudgetWarning, yearlyFromWeekly } from "../../lib/budgetSanity";
import { formatCompact, formatCurrency, formatWage, getApiError } from "../../lib/utils";

// ── Budget card — four-segment bar (spent / committed / reserved / free) ─────

interface FinanceSectionProps {
  title: string;
  total: number;
  remaining: number;
  reserved: number;
  committed: number;
  spent?: number;
  formatFn: (v: number) => string;
  /** The hero figure and its total: compact. The breakdown rows stay full. */
  heroFn: (v: number) => string;
  /** The total another way, e.g. a year's wages. */
  totalNote?: string;
  warning?: string | null;
}

function FinanceSection({ title, total, remaining, reserved, committed, spent, formatFn, heroFn, totalNote, warning }: FinanceSectionProps) {
  const pct = (v: number) => (total > 0 ? Math.min((v / total) * 100, 100) : 0);
  const legend = [
    ...(spent !== undefined ? [{ label: "Spent", value: spent, swatch: "bg-text" }] : []),
    { label: "Committed", value: committed, swatch: "bg-text-secondary" },
    { label: "Reserved", value: reserved, swatch: "bg-text-muted" },
  ];

  return (
    <Card>
      <p className="text-caption font-semibold text-text-secondary">{title}</p>
      <p className="mt-2 text-display-sm sm:text-display font-bold text-text tabular-nums">{heroFn(remaining)}</p>
      <p className="text-small text-text-muted">left of {heroFn(total)}{totalNote && ` · ${totalNote}`}</p>
      {warning && <p className="mt-3 rounded-lg bg-warning-bg px-3 py-2 text-small text-warning-text ring-1 ring-warning-ring">{warning}</p>}

      <div className="mt-3 flex h-2.5 w-full overflow-hidden rounded-full bg-border-quiet">
        {spent !== undefined && <div className="h-full bg-text" style={{ width: `${pct(spent)}%` }} />}
        <div className="h-full bg-text-secondary" style={{ width: `${pct(committed)}%` }} />
        <div className="h-full bg-text-muted" style={{ width: `${pct(reserved)}%` }} />
      </div>

      <div className="mt-4 space-y-2 border-t border-rule pt-4">
        {legend.map((row) => (
          <div key={row.label} className="flex items-center justify-between text-caption">
            <span className="flex items-center gap-2 text-text-secondary">
              <span className={`h-[9px] w-[9px] rounded-[2px] ${row.swatch}`} />
              {row.label}
            </span>
            <span className="font-semibold text-text">{formatFn(row.value)}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

// ── Approval threshold card ───────────────────────────────────────────────────

function ApprovalPolicyCard() {
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");

  const { data: policy } = useQuery<ApprovalPolicy>({
    queryKey: ["clubs", "me", "approval-policy"],
    queryFn: () => api.get<ApprovalPolicy>("/clubs/me/approval-policy").then((r) => r.data),
  });

  const mutation = useMutation({
    mutationFn: (approval_threshold: number | null) =>
      api.patch<ApprovalPolicy>("/clubs/me/approval-policy", { approval_threshold }).then((r) => r.data),
    onSuccess: (data) => {
      queryClient.setQueryData(["clubs", "me", "approval-policy"], data);
      queryClient.invalidateQueries({ queryKey: ["clubs", "me"] });
      setEditing(false);
      addToast(
        data.approval_threshold != null
          ? `Approval threshold set to ${formatCurrency(Number(data.approval_threshold))}`
          : "Approval threshold cleared — manager actions execute directly",
        "success",
      );
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to update policy."), "error"),
  });

  const threshold = policy?.approval_threshold;

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-6">
        <p className="max-w-[560px] text-body leading-[1.6] text-text-secondary">
          A transfer manager's offer or acceptance at or above this amount waits for sign-off from you,
          a sporting director, or finance instead of executing.
        </p>
        {!editing ? (
          <div className="shrink-0 text-right">
            <p className="text-small text-text-muted">Threshold</p>
            <p className="text-display-sm sm:text-display font-bold text-text tabular-nums">
              {threshold != null ? formatCurrency(Number(threshold)) : "Off"}
            </p>
            <div className="mt-2 flex justify-end gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setValue(threshold != null ? String(Number(threshold)) : "");
                  setEditing(true);
                }}
              >
                {threshold != null ? "Change" : "Set threshold"}
              </Button>
              {threshold != null && (
                <Button variant="ghost" size="sm" loading={mutation.isPending} onClick={() => mutation.mutate(null)}>
                  Turn off
                </Button>
              )}
            </div>
          </div>
        ) : (
          <form
            className="flex shrink-0 flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = Number(value);
              if (!Number.isFinite(parsed) || parsed < 0) {
                addToast("Enter a valid amount", "warning");
                return;
              }
              mutation.mutate(parsed);
            }}
          >
            <input
              type="number"
              min="0"
              step="100000"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              placeholder="e.g. 5000000"
              className="w-44 rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent"
            />
            <Button type="submit" variant="primary" size="sm" loading={mutation.isPending}>Save</Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>Cancel</Button>
          </form>
        )}
      </div>
    </Card>
  );
}

// ── Commitments table (backed by GET /clubs/me/commitments) ───────────────────

function CommitmentsTable() {
  const navigate = useNavigate();

  const { data } = useQuery<CommitmentsResponse>({
    queryKey: ["finance", "commitments"],
    queryFn: () => api.get<CommitmentsResponse>("/clubs/me/commitments").then((r) => r.data),
  });

  if (data === undefined || data.items.length === 0) return null;

  const rows = [...data.items].sort(
    (a, b) => Number(b.transfer_amount) - Number(a.transfer_amount) || Number(b.wage_weekly_amount ?? 0) - Number(a.wage_weekly_amount ?? 0),
  );
  const totalTransfer = Number(data.total_transfer_committed) + Number(data.total_transfer_reserved);
  const totalWageCommitted = Number(data.total_wage_committed_weekly);

  const labelFor = (item: CommitmentItem) =>
    `${item.kind === "deal" ? "Deal" : "Offer"} · ${item.status === "committed" ? "Committed" : "Reserved"}`;

  const columns: ResponsiveColumn<CommitmentItem>[] = [
    {
      key: "name",
      header: "Commitment",
      priority: 1,
      render: (r) => (
        <span className="font-medium text-text">
          {r.player_name ?? (r.kind === "deal" ? "Deal" : "Offer")}
        </span>
      ),
    },
    { key: "type", header: "Status", priority: 3, render: (r) => <span className="text-text-muted">{labelFor(r)}</span> },
    {
      key: "amount",
      header: "Amount",
      priority: 2,
      className: "text-right",
      render: (r) => (
        <div className="text-right">
          <span className="font-bold text-text">{formatCurrency(Number(r.transfer_amount))}</span>
          {r.wage_weekly_amount != null && Number(r.wage_weekly_amount) > 0 && (
            <span className="block text-small text-text-muted">{formatWage(Number(r.wage_weekly_amount))}</span>
          )}
        </div>
      ),
    },
    { key: "releases", header: "Releases when", priority: 4, render: (r) => <span className="text-text-muted">{r.releases_when}</span> },
  ];

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-body font-bold text-text">Where the money is committed</h2>
        <span className="text-small text-text-muted">
          {formatCurrency(totalTransfer)}
          {totalWageCommitted > 0 ? ` · ${formatWage(totalWageCommitted)} committed` : ""}
          {` across ${rows.length} commitment${rows.length === 1 ? "" : "s"}`}
        </span>
      </div>
      <ResponsiveTable
        columns={columns}
        rows={rows}
        rowKey={(r) => `${r.kind}-${r.id}`}
        onRowClick={(r) => navigate(r.link)}
        renderCard={(r) => (
          <div className="px-4 py-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-body font-semibold text-text">
                {r.player_name ?? (r.kind === "deal" ? "Deal" : "Offer")}
              </span>
              <div className="text-right tabular-nums">
                <span className="text-body font-bold text-text">{formatCurrency(Number(r.transfer_amount))}</span>
                {r.wage_weekly_amount != null && Number(r.wage_weekly_amount) > 0 && (
                  <span className="block text-small text-text-muted">{formatWage(Number(r.wage_weekly_amount))}</span>
                )}
              </div>
            </div>
            <div className="mt-0.5 flex items-center justify-between text-small text-text-muted">
              <span>{labelFor(r)}</span>
              <span>{r.releases_when}</span>
            </div>
          </div>
        )}
      />
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-surface-inset px-4 py-2.5 text-small ring-1 ring-border">
        <span className="font-semibold text-text">Total held</span>
        <span className="font-bold text-text tabular-nums">
          {formatCurrency(totalTransfer)}
          {totalWageCommitted > 0 ? ` · ${formatWage(totalWageCommitted)}` : ""}
        </span>
      </div>
      <p className="mt-2 text-small text-text-muted">
        Outgoing offers reserve your last bid amount until you counter higher or accept.
      </p>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function FinancePage() {
  const { can } = useClubCapabilities();
  const { data: club, isLoading } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
  });

  if (isLoading) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }

  const finance = club?.finance;
  const wageBudget = Number(finance?.wage_budget_total_weekly ?? 0);
  // Ten times, not the staff form's three: a club still adding contracts holds few wages.
  const wageWarning = wageBudgetWarning(
    wageBudget, Number(finance?.wage_reserved_weekly ?? 0) + Number(finance?.wage_committed_weekly ?? 0), 10);

  return (
    <div>
      <PageHeader title="Finance" subtitle="Transfer and wage budget overview" />

      {!finance ? (
        <Card tier={4} className="text-center py-8">
          <p className="text-small text-text-muted">No finance data available. Contact TransferEx staff.</p>
        </Card>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))" }}>
            <FinanceSection
              title="Transfer budget"
              total={Number(finance.transfer_budget_total)}
              remaining={Number(finance.transfer_remaining)}
              reserved={Number(finance.transfer_reserved)}
              committed={Number(finance.transfer_committed)}
              spent={Number(finance.transfer_spent)}
              formatFn={formatCurrency}
              heroFn={formatCompact}
            />
            <FinanceSection
              title="Wages a week"
              total={Number(finance.wage_budget_total_weekly)}
              remaining={Number(finance.wage_remaining_weekly)}
              reserved={Number(finance.wage_reserved_weekly)}
              committed={Number(finance.wage_committed_weekly)}
              formatFn={formatWage}
              heroFn={(v) => `${formatCompact(v)}/wk`}
              totalNote={wageBudget > 0 ? `${formatCompact(yearlyFromWeekly(wageBudget))} a year` : undefined}
              warning={wageWarning && `${wageWarning} If this budget is wrong, ask TransferEx staff to correct it.`}
            />
          </div>

          {can("TEAM_MANAGE") && <ApprovalPolicyCard />}

          {club && <CommitmentsTable />}
        </div>
      )}
    </div>
  );
}
