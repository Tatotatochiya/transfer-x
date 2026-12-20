import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { formatDate, getApiError } from "../../lib/utils";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import CurrencyInput from "../../components/ui/CurrencyInput";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { positionVariant } from "../../lib/badges";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useToast } from "../../context/ToastContext";
import type { PlayerPosition } from "../../types/enums";

/**
 * Check your squad: inline-editable bulk grid to confirm each player's
 * contract end date, weekly wage, and internal valuation. Backend: clubs/squad_check.py.
 */

type Issue = "NO_CONTRACT" | "ENDED" | "NO_END_DATE" | "NO_WAGE" | "NO_VALUATION";

export interface SquadCheckPlayer {
  player_id: string;
  name: string;
  position: string | null;
  contract: {
    start_date: string | null;
    end_date: string | null;
    wage_weekly: string | number | null;
    club_valuation: string | number | null;
    confirmed_at: string | null;
    confirmed_by: string | null;
  } | null;
  issues: Issue[];
  confirmed: boolean;
}

interface SquadCheck {
  players: SquadCheckPlayer[];
  total: number;
  confirmed: number;
  without_contract: number;
  needs_attention: number;
}

interface Draft {
  start_date: string;
  end_date: string;
  wage_weekly: string;
  club_valuation: string;
}

const raw = (v: string | number | null | undefined) => (v == null ? "" : String(Math.round(Number(v))));

function draftFromPlayer(p: SquadCheckPlayer): Draft {
  return {
    start_date: p.contract?.start_date ?? "",
    end_date: p.contract?.end_date ?? "",
    wage_weekly: raw(p.contract?.wage_weekly),
    club_valuation: raw(p.contract?.club_valuation),
  };
}

function isReady(d: Draft | undefined): boolean {
  return !!d && !!d.end_date && Number(d.wage_weekly) > 0;
}

export default function SquadCheckPage() {
  const { can } = useClubCapabilities();
  const canConfirm = can("CLUB_ADMIN");
  const qc = useQueryClient();
  const { addToast } = useToast();

  const { data, isLoading, isError } = useQuery<SquadCheck>({
    queryKey: ["clubs", "me", "squad-check"],
    queryFn: () => api.get<SquadCheck>("/clubs/me/squad-check").then((r) => r.data),
  });

  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [rowError, setRowError] = useState<Record<string, string>>({});
  const [bulkProgress, setBulkProgress] = useState<{ done: number; total: number } | null>(null);

  useEffect(() => {
    if (!data) return;
    setDrafts((prev) => {
      const next = { ...prev };
      for (const p of data.players) {
        if (!next[p.player_id]) next[p.player_id] = draftFromPlayer(p);
      }
      return next;
    });
  }, [data]);

  function updateDraft(playerId: string, patch: Partial<Draft>) {
    setDrafts((prev) => ({
      ...prev,
      [playerId]: { ...prev[playerId], ...patch },
    }));
    setRowError((prev) => {
      if (!prev[playerId]) return prev;
      const copy = { ...prev };
      delete copy[playerId];
      return copy;
    });
  }

  const confirmOne = useMutation({
    mutationFn: async (p: SquadCheckPlayer) => {
      const d = drafts[p.player_id] ?? draftFromPlayer(p);
      return api.post<SquadCheckPlayer>(`/clubs/me/squad-check/${p.player_id}/confirm`, {
        start_date: d.start_date || null,
        end_date: d.end_date,
        wage_weekly: Number(d.wage_weekly),
        club_valuation: d.club_valuation ? Number(d.club_valuation) : null,
      }).then((r) => r.data);
    },
    onSuccess: (row) => {
      addToast(`${row.name} confirmed`, "success");
      setDrafts((prev) => ({ ...prev, [row.player_id]: draftFromPlayer(row) }));
      void qc.invalidateQueries({ queryKey: ["clubs", "me", "squad-check"] });
    },
    onError: (err, p) => {
      setRowError((prev) => ({ ...prev, [p.player_id]: getApiError(err, "Failed to confirm") }));
    },
  });

  const readyToBulk = (data?.players ?? []).filter((p) => !p.confirmed && isReady(drafts[p.player_id]));

  async function confirmFilledRows() {
    if (readyToBulk.length === 0 || bulkProgress) return;
    setBulkProgress({ done: 0, total: readyToBulk.length });
    let ok = 0;
    for (let i = 0; i < readyToBulk.length; i++) {
      const p = readyToBulk[i];
      const d = drafts[p.player_id];
      try {
        await api.post<SquadCheckPlayer>(`/clubs/me/squad-check/${p.player_id}/confirm`, {
          start_date: d.start_date || null,
          end_date: d.end_date,
          wage_weekly: Number(d.wage_weekly),
          club_valuation: d.club_valuation ? Number(d.club_valuation) : null,
        });
        ok++;
      } catch (err) {
        setRowError((prev) => ({ ...prev, [p.player_id]: getApiError(err, "Failed to confirm") }));
      }
      setBulkProgress({ done: i + 1, total: readyToBulk.length });
    }
    setBulkProgress(null);
    if (ok > 0) addToast(`Confirmed ${ok} player${ok === 1 ? "" : "s"}`, "success");
    void qc.invalidateQueries({ queryKey: ["clubs", "me", "squad-check"] });
  }

  const inputCls =
    "w-full rounded-lg bg-surface px-2.5 py-1.5 text-small text-text ring-1 ring-input-border tabular-nums focus:outline-none focus:ring-accent disabled:opacity-60";

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Check your squad"
        subtitle="Confirm each player's contract, wage and valuation. Buyers, budgets and approvals rely on them."
        actions={
          canConfirm && readyToBulk.length > 0 ? (
            <Button
              variant="primary"
              size="sm"
              loading={!!bulkProgress}
              onClick={confirmFilledRows}
            >
              {bulkProgress
                ? `Confirming ${bulkProgress.done}/${bulkProgress.total}…`
                : `Confirm filled rows (${readyToBulk.length})`}
            </Button>
          ) : undefined
        }
      />

      {isLoading ? (
        <div className="flex justify-center py-16"><Spinner size="lg" /></div>
      ) : isError || !data ? (
        <EmptyState title="Couldn't load your squad" body="Try again in a moment." />
      ) : data.total === 0 ? (
        <EmptyState title="No players yet" body="Players you add, or that TransferEx imports for your club, appear here." />
      ) : (
        <>
          <Card className="mb-4">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
              <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
                <p className="text-headline sm:text-title font-bold text-text tabular-nums">
                  {data.confirmed} of {data.total} confirmed
                </p>
                {data.without_contract > 0 && (
                  <p className="text-body font-semibold text-danger-text tabular-nums">
                    {data.without_contract} without a contract
                  </p>
                )}
                {data.needs_attention > 0 && (
                  <p className="text-small text-text-muted tabular-nums">{data.needs_attention} need a date or wage</p>
                )}
              </div>
              {!canConfirm && (
                <p className="text-small text-text-muted">The owner or sporting director confirms contracts.</p>
              )}
            </div>
            <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-border-quiet">
              <div className="h-full bg-success transition-all" style={{ width: `${(data.confirmed / data.total) * 100}%` }} />
            </div>
          </Card>

          {/* Desktop inline-editable grid */}
          <div className="hidden md:block overflow-x-auto rounded-xl bg-surface ring-1 ring-border">
            <table className="w-full min-w-[780px] text-small">
              <thead className="bg-surface-header text-left">
                <tr>
                  <th className="eyebrow px-4 py-2.5 text-text-secondary">Player</th>
                  <th className="eyebrow px-3 py-2.5 text-text-secondary">Contract expiry</th>
                  <th className="eyebrow px-3 py-2.5 text-text-secondary">Wage/wk (£)</th>
                  <th className="eyebrow px-3 py-2.5 text-text-secondary">Your valuation (£)</th>
                  <th className="eyebrow px-4 py-2.5 text-right text-text-secondary">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule-faint">
                {data.players.map((p) => {
                  const d = drafts[p.player_id] ?? draftFromPlayer(p);
                  const ready = isReady(d);
                  const saving = confirmOne.isPending && confirmOne.variables?.player_id === p.player_id;
                  const err = rowError[p.player_id];
                  return (
                    <tr key={p.player_id} className="align-top hover:bg-surface-inset">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-text">{p.name}</span>
                          {p.position && (
                            <Badge variant={positionVariant(p.position as PlayerPosition)}>{p.position}</Badge>
                          )}
                        </div>
                        {p.contract?.confirmed_at && (
                          <p className="mt-0.5 text-caption text-text-muted">
                            Confirmed {formatDate(p.contract.confirmed_at)}
                            {p.contract.confirmed_by ? ` by ${p.contract.confirmed_by}` : ""}
                          </p>
                        )}
                        {!p.contract && (
                          <p className="mt-0.5 text-caption text-danger-text">Missing contract</p>
                        )}
                        {err && <p className="mt-1 text-caption text-danger-text">{err}</p>}
                      </td>
                      <td className="px-3 py-2.5">
                        <input
                          type="date"
                          aria-label={`${p.name} contract expiry`}
                          disabled={!canConfirm}
                          value={d.end_date}
                          onChange={(e) => updateDraft(p.player_id, { end_date: e.target.value })}
                          className={inputCls}
                        />
                      </td>
                      <td className="px-3 py-2.5">
                        <CurrencyInput
                          aria-label={`${p.name} weekly wage`}
                          disabled={!canConfirm}
                          value={d.wage_weekly}
                          onChange={(v) => updateDraft(p.player_id, { wage_weekly: v })}
                          placeholder="e.g. 50000"
                          className={inputCls}
                        />
                      </td>
                      <td className="px-3 py-2.5">
                        <CurrencyInput
                          aria-label={`${p.name} valuation`}
                          disabled={!canConfirm}
                          value={d.club_valuation}
                          onChange={(v) => updateDraft(p.player_id, { club_valuation: v })}
                          placeholder="Optional"
                          className={inputCls}
                        />
                      </td>
                      <td className="px-4 py-2.5 text-right whitespace-nowrap">
                        <div className="flex items-center justify-end gap-2">
                          {p.confirmed && <Badge variant="success">Confirmed</Badge>}
                          {canConfirm && (
                            <Button
                              size="sm"
                              variant={p.confirmed ? "ghost" : "primary"}
                              disabled={!ready || saving}
                              onClick={() => confirmOne.mutate(p)}
                            >
                              {saving ? "Saving…" : p.confirmed ? "Update" : "Confirm"}
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile inline-editable cards */}
          <div className="md:hidden space-y-3">
            {data.players.map((p) => {
              const d = drafts[p.player_id] ?? draftFromPlayer(p);
              const ready = isReady(d);
              const saving = confirmOne.isPending && confirmOne.variables?.player_id === p.player_id;
              const err = rowError[p.player_id];
              return (
                <Card key={p.player_id} className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-body font-semibold text-text">{p.name}</p>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        {p.position && (
                          <Badge variant={positionVariant(p.position as PlayerPosition)}>{p.position}</Badge>
                        )}
                        {!p.contract && <Badge variant="danger">Missing contract</Badge>}
                      </div>
                    </div>
                    {p.confirmed && <Badge variant="success">Confirmed</Badge>}
                  </div>
                  <div className="grid grid-cols-1 gap-2.5">
                    <label className="text-caption text-text-secondary">
                      Contract expiry
                      <input
                        type="date"
                        disabled={!canConfirm}
                        value={d.end_date}
                        onChange={(e) => updateDraft(p.player_id, { end_date: e.target.value })}
                        className={`${inputCls} mt-1`}
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2.5">
                      <label className="text-caption text-text-secondary">
                        Wage/wk (£)
                        <CurrencyInput
                          disabled={!canConfirm}
                          value={d.wage_weekly}
                          onChange={(v) => updateDraft(p.player_id, { wage_weekly: v })}
                          placeholder="e.g. 50000"
                          className={`${inputCls} mt-1`}
                        />
                      </label>
                      <label className="text-caption text-text-secondary">
                        Valuation (£)
                        <CurrencyInput
                          disabled={!canConfirm}
                          value={d.club_valuation}
                          onChange={(v) => updateDraft(p.player_id, { club_valuation: v })}
                          placeholder="Optional"
                          className={`${inputCls} mt-1`}
                        />
                      </label>
                    </div>
                  </div>
                  {err && <p className="text-caption text-danger-text">{err}</p>}
                  {canConfirm && (
                    <Button
                      size="sm"
                      variant={p.confirmed ? "secondary" : "primary"}
                      disabled={!ready || saving}
                      onClick={() => confirmOne.mutate(p)}
                      className="w-full"
                    >
                      {saving ? "Saving…" : p.confirmed ? "Update" : "Confirm"}
                    </Button>
                  )}
                </Card>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
