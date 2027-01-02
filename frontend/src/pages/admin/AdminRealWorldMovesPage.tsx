import { useMemo, useState } from "react";
import { SEGMENT_ON } from "../../components/ui/selected";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import type { RealWorldMove } from "../../types/api";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { formatDate, getApiError } from "../../lib/utils";
import { useAskReason } from "../../context/ConfirmContext";
import { useToast } from "../../context/ToastContext";
import { MOVE_KIND_LABEL } from "../../lib/realWorld";
import FallbackImage from "../../components/ui/FallbackImage";

interface MoveRow extends RealWorldMove {
  player_id: string;
  name: string;
  photo_url: string | null;
  position: string | null;
  /** Why staff can't apply it (in a deal, on loan, a loan move); null when they can. */
  apply_blocked: string | null;
}

interface ApplyResult {
  applied: { player_id: string; name: string }[];
  skipped: { player_id: string; reason: string }[];
}

interface MovesResponse {
  season: string;
  checked: number;
  mismatches: MoveRow[];
  counts: Record<
    RealWorldMove["kind"] | "to_transferx_club" | "in_deal" | "behind_transferx" | "arrivals" | "departures",
    number
  >;
}

type KindFilter = RealWorldMove["kind"] | "ALL";
type DirectionFilter = "ALL" | "DEPARTURES" | "ARRIVALS";
const KINDS: KindFilter[] = ["ALL", "transfer", "loan", "loan_return", "playing", "squad"];

const KIND_VARIANT: Record<RealWorldMove["kind"], "info" | "warning" | "neutral" | "success"> = {
  transfer: "info",
  loan: "warning",
  loan_return: "neutral",
  playing: "success",
  squad: "neutral",
};

function defaultLoanEndDate(): string {
  const now = new Date();
  const year = now.getMonth() >= 6 ? now.getFullYear() + 1 : now.getFullYear();
  return `${year}-06-30`;
}

function canRecordLoan(m: MoveRow): boolean {
  return m.kind === "loan" && m.case !== "behind_transferx" && !m.open_deal;
}

/**
 * Contracted players whose club in API-Football's data isn't the one
 * TransferEx has them registered to: real-world moves TransferEx doesn't have
 * yet. Staff can apply a move (his registration follows it: open offers and
 * listings close, his contract ends, and he joins the TransferEx club he went
 * to or becomes an outside player) or dismiss it. Both ask for a reason and
 * are audited; neither moves money.
 *
 * Two cases need more (2026-10-21): a player in an open TransferEx deal (the
 * deal can't complete until staff confirm his registration, or collapse the
 * deal and apply the move in one step), and a player still playing for the
 * club a TransferEx deal moved him from (confirm only: applying would undo a
 * paid transfer).
 */
export default function AdminRealWorldMovesPage() {
  const [direction, setDirection] = useState<DirectionFilter>("ALL");
  const [kind, setKind] = useState<KindFilter>("ALL");
  const [club, setClub] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [loanRows, setLoanRows] = useState<MoveRow[]>([]);
  const [loanEndDate, setLoanEndDate] = useState(defaultLoanEndDate);
  const [loanWagePct, setLoanWagePct] = useState("0");
  const [loanReason, setLoanReason] = useState("");
  // A loan in from an outside club: what the borrowing club pays a week (optional).
  const [loanWage, setLoanWage] = useState("");
  // Several loans at once are checked on a list before they're recorded.
  const [reviewingLoans, setReviewingLoans] = useState(false);
  const queryClient = useQueryClient();
  const askReason = useAskReason();
  const { addToast } = useToast();

  const { data, isLoading, isError } = useQuery<MovesResponse>({
    queryKey: ["admin", "real-world-moves"],
    queryFn: () => api.get<MovesResponse>("/admin/real-world-moves").then((r) => r.data),
    staleTime: 60_000,
  });

  const clubs = useMemo(() => {
    const names = new Set<string>();
    for (const m of data?.mismatches ?? []) {
      if (m.registered_club) names.add(m.registered_club);
      if (m.real_club_on_transferx_id && m.real_club) names.add(m.real_club);
    }
    return [...names].sort();
  }, [data]);
  const rows = (data?.mismatches ?? []).filter((m) =>
    (direction === "ALL"
      || (direction === "ARRIVALS" ? m.case === "arrival" : m.case !== "arrival"))
    && (kind === "ALL" || m.kind === kind)
    && (!club || m.registered_club === club || m.real_club === club)
    && (!q.trim() || m.name.toLowerCase().includes(q.trim().toLowerCase())),
  );
  const applicable = rows.filter((m) => !m.apply_blocked);
  const selectable = rows.filter((m) => !m.apply_blocked || canRecordLoan(m));
  const chosenApply = applicable.filter((m) => selected.has(m.player_id));
  const chosenLoans = rows.filter((m) => canRecordLoan(m) && selected.has(m.player_id));
  const chosen = selectable.filter((m) => selected.has(m.player_id));

  const refresh = () => {
    setSelected(new Set());
    queryClient.invalidateQueries({ queryKey: ["admin", "real-world-moves"] });
  };
  const apply = useMutation({
    mutationFn: (body: { player_ids: string[]; reason: string }) =>
      api.post<ApplyResult>("/admin/real-world-moves/apply", body).then((r) => r.data),
    onSuccess: (r) => {
      refresh();
      const done = `${r.applied.length} registration${r.applied.length === 1 ? "" : "s"} updated`;
      addToast(r.skipped.length ? `${done}; ${r.skipped.length} skipped: ${r.skipped[0].reason}` : done,
        r.skipped.length ? "warning" : "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't apply the moves."), "error"),
  });
  const collapseAndApply = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      api.post(`/admin/real-world-moves/${id}/collapse-and-apply`, { reason }),
    onSuccess: () => {
      refresh();
      queryClient.invalidateQueries({ queryKey: ["admin", "deals"] });
      addToast("Deal collapsed and registration updated. Both clubs have been told.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't collapse the deal and apply the move."), "error"),
  });
  const dismiss = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      api.post(`/admin/real-world-moves/${id}/dismiss`, { reason }),
    onSuccess: () => { refresh(); addToast("Registration confirmed. It won't be reported again unless he moves somewhere else.", "success"); },
    onError: (err) => addToast(getApiError(err, "Couldn't dismiss it."), "error"),
  });
  const recordLoan = useMutation({
    mutationFn: ({ ids, end_date, wage_split_pct, reason, loanee_wage_weekly }: {
      ids: string[]; end_date: string; wage_split_pct: number; reason: string; loanee_wage_weekly?: number | null;
    }) => {
      if (ids.length === 1) {
        return api.post(`/admin/real-world-moves/${ids[0]}/record-loan`, { end_date, wage_split_pct, reason, loanee_wage_weekly })
          .then((r) => ({ recorded: [r.data], skipped: [] as { player_id: string; reason: string }[] }));
      }
      return api.post<{ recorded: { player_id: string; name: string }[]; skipped: { player_id: string; reason: string }[] }>(
        "/admin/real-world-moves/record-loans",
        { player_ids: ids, end_date, wage_split_pct, reason },
      ).then((r) => r.data);
    },
    onSuccess: (r) => {
      setLoanRows([]);
      setLoanReason("");
      setLoanWagePct("0");
      setLoanWage("");
      setReviewingLoans(false);
      refresh();
      const done = `${r.recorded.length} loan${r.recorded.length === 1 ? "" : "s"} recorded. Ownership stays with each parent club.`;
      addToast(
        r.skipped.length ? `${done} ${r.skipped.length} skipped: ${r.skipped[0].reason}` : done,
        r.skipped.length ? "warning" : "success",
      );
    },
    onError: (err) => addToast(getApiError(err, "Couldn't record the loan."), "error"),
  });

  async function applyMoves(moves: MoveRow[]) {
    const one = moves.length === 1 ? moves[0] : null;
    const isSingleArrival = one?.case === "arrival";
    const reason = await askReason({
      title: isSingleArrival
        ? `Register ${one.name} at ${one.real_club ?? "his new club"}`
        : one
          ? `Move ${one.name} to ${one.real_club ?? "his new club"}`
          : `Apply ${moves.length} real-world moves`,
      message: isSingleArrival
        ? `${one.name} will be added to ${one.real_club ?? "the club"}'s TransferEx squad with an unconfirmed contract for the club to review. The club is told. No money moves.`
        : (one
          ? `${one.name} comes off ${one.registered_club ?? "his club"}'s squad. `
          : "Each player's TransferEx registration is updated to match API-Football. ")
          + "Open offers, listings and enquiries for departing players close, and any budget they held is released. "
          + "A player who joined a TransferEx club gets an unconfirmed contract there for that club to review; anyone else becomes an outside player. "
          + "Affected clubs are told. No money moves.",
      reasonLabel: "Why?",
      placeholder: "e.g. Confirmed summer transfers, 2026/27",
      confirmLabel: isSingleArrival ? "Register player" : one ? "Apply move" : `Apply ${moves.length} moves`,
    });
    if (reason) apply.mutate({ player_ids: moves.map((m) => m.player_id), reason });
  }

  async function dismissMove(m: MoveRow) {
    if (m.case === "arrival") {
      const reason = await askReason({
        title: `Keep ${m.name} unregistered on TransferEx`,
        message: `He stops being reported as an arrival at ${m.real_club ?? "that club"} until API-Football shows him at a different club.`,
        reasonLabel: "How did you check?",
        placeholder: "e.g. Not a first-team squad player",
        confirmLabel: "Dismiss arrival",
      });
      if (reason) dismiss.mutate({ id: m.player_id, reason });
      return;
    }
    const held = m.open_deal && m.case === "moved" && m.kind !== "loan";
    const reason = await askReason({
      title: `Confirm ${m.name} is ${m.registered_club ?? "his club"}'s player`,
      message: `His move to ${m.real_club ?? "another club"} stops being reported. It comes back only if he turns up at a different club.`
        + (held ? " His deal is no longer held and can complete." : ""),
      reasonLabel: "How did you check?",
      placeholder: m.case === "behind_transferx" ? "e.g. API-Football hasn't caught up; both clubs confirmed" : "e.g. Loan abroad; still their player",
      confirmLabel: "Confirm registration",
    });
    if (reason) dismiss.mutate({ id: m.player_id, reason });
  }

  async function collapseThenApply(m: MoveRow) {
    const reason = await askReason({
      title: `Collapse the deal for ${m.name} and move him to ${m.real_club ?? "his new club"}`,
      message: `${m.registered_club ?? "His club"} can't sell a player it no longer holds. The deal with ${m.open_deal?.buyer_club ?? "the buying club"} ends `
        + "and the budget it held is released; then his registration follows the move, as Apply does. Both clubs are told why. No money moves.",
      reasonLabel: "Why?",
      placeholder: "e.g. Confirmed: he joined Arsenal in the summer",
      confirmLabel: "Collapse and apply",
    });
    if (reason) collapseAndApply.mutate({ id: m.player_id, reason });
  }

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  return (
    <div>
      <PageHeader
        title="Real-world moves"
        subtitle="Players API-Football has at another club than the one TransferEx has them registered to. Apply a move to update his registration, or dismiss it."
      />

      {isLoading ? (
        <div className="flex justify-center py-12"><Spinner size="lg" /></div>
      ) : isError || !data ? (
        <p className="text-body text-danger-text">Couldn&rsquo;t load the check. Try again in a moment.</p>
      ) : (
        <>
          <p className="mb-4 text-body text-text-secondary">
            {data.counts.departures ?? 0} departures from {data.checked} contracted players
            {" · "}{data.counts.arrivals ?? 0} arrivals into TransferEx clubs
            {" "}({data.season}/{String((Number(data.season) + 1) % 100).padStart(2, "0")})
            {data.counts.in_deal ? ` · ${data.counts.in_deal} holding a deal` : ""}
            {data.counts.behind_transferx ? ` · ${data.counts.behind_transferx} playing on after a TransferEx move` : ""}.
          </p>

          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="flex w-fit max-w-full overflow-x-auto bg-surface ring-1 ring-border" role="group" aria-label="Move direction">
              {(["ALL", "DEPARTURES", "ARRIVALS"] as DirectionFilter[]).map((d) => (
                <button
                  key={d}
                  type="button"
                  aria-pressed={direction === d}
                  onClick={() => setDirection(d)}
                  className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-body font-medium transition-colors ${
                    direction === d ? SEGMENT_ON : "text-text-muted hover:text-text"
                  }`}
                >
                  {d === "ALL"
                    ? `All (${data.mismatches.length})`
                    : d === "DEPARTURES"
                      ? `Departures (${data.counts.departures ?? 0})`
                      : `Arrivals (${data.counts.arrivals ?? 0})`}
                </button>
              ))}
            </div>
            <div className="flex w-fit max-w-full overflow-x-auto bg-surface ring-1 ring-border">
              {KINDS.map((k) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={kind === k}
                  onClick={() => setKind(k)}
                  className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-body font-medium transition-colors ${
                    kind === k ? SEGMENT_ON : "text-text-muted hover:text-text"
                  }`}
                >
                  {k === "ALL" ? `All (${data.mismatches.length})` : `${MOVE_KIND_LABEL[k]} (${data.counts[k] ?? 0})`}
                </button>
              ))}
            </div>
            <select
              value={club}
              onChange={(e) => setClub(e.target.value)}
              aria-label="TransferEx club"
              className="rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border"
            >
              <option value="">All clubs</option>
              {clubs.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search players"
              aria-label="Search players"
              className="rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border placeholder:text-text-muted"
            />
            <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
              {chosenLoans.length > 0 && (
                <Button
                  variant="secondary"
                  size="sm"
                  loading={recordLoan.isPending}
                  onClick={() => {
                    setLoanRows(chosenLoans);
                    setLoanEndDate(defaultLoanEndDate());
                    setLoanWagePct("0");
                    setLoanReason("");
                    setLoanWage("");
                    setReviewingLoans(false);
                  }}
                >
                  Record {chosenLoans.length} loan{chosenLoans.length === 1 ? "" : "s"}
                </Button>
              )}
              <Button
                variant="primary"
                size="sm"
                disabled={chosenApply.length === 0}
                loading={apply.isPending}
                onClick={() => applyMoves(chosenApply)}
              >
                {chosenApply.length ? `Apply ${chosenApply.length} selected` : "Apply selected"}
              </Button>
            </div>
          </div>

          {rows.length === 0 ? (
            <div className="rounded-xl bg-surface px-5 py-12 text-center ring-1 ring-border">
              <p className="text-body font-medium text-text">No moves</p>
              <p className="mt-1 text-small text-text-muted">Every registration in this filter matches API-Football.</p>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl ring-1 ring-border">
              <table className="min-w-full text-small">
                <thead>
                  <tr className="border-b border-rule bg-surface-header text-left text-caption font-semibold text-text-secondary">
                    <th className="w-10 px-4 py-3">
                      <input
                        type="checkbox"
                        aria-label="Select every move that can be applied or recorded"
                        checked={selectable.length > 0 && chosen.length === selectable.length}
                        disabled={selectable.length === 0}
                        onChange={(e) => setSelected(e.target.checked ? new Set(selectable.map((m) => m.player_id)) : new Set())}
                      />
                    </th>
                    <th className="px-4 py-3">Player</th>
                    <th className="px-4 py-3">On TransferEx</th>
                    <th className="px-4 py-3">In real life</th>
                    <th className="px-4 py-3">What happened</th>
                    <th className="px-4 py-3">Last game there</th>
                    <th className="px-4 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((m) => (
                    <tr key={m.player_id} className="border-t border-rule-faint align-top">
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          aria-label={`Select ${m.name}`}
                          checked={selected.has(m.player_id)}
                          disabled={!!m.apply_blocked && !canRecordLoan(m)}
                          onChange={() => toggle(m.player_id)}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <Link to={`/players/market/${m.player_id}`} className="font-medium text-text hover:text-accent">{m.name}</Link>
                        {m.position && <span className="ml-2 text-small text-text-muted">{m.position}</span>}
                      </td>
                      <td className="px-4 py-3 text-text">
                        {m.case === "arrival" && !m.registered_club
                          ? <Badge variant="neutral">External</Badge>
                          : (m.registered_club ?? "—")}
                      </td>
                      <td className="px-4 py-3">
                        <span className="flex items-center gap-2 text-text">
                          {m.real_club_logo && <FallbackImage src={m.real_club_logo} name={m.real_club ?? "?"} kind="club" sizeClass="h-5 w-5 text-caption" colorClass="bg-surface-inset text-text-muted" />}
                          {m.real_club ?? "—"}
                        </span>
                        {m.real_club_on_transferx_id && <span className="text-small text-text-muted">on TransferEx</span>}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={KIND_VARIANT[m.kind]}>{MOVE_KIND_LABEL[m.kind]}</Badge>
                        <span className="ml-2 text-text-secondary">
                          {m.moved_on ? formatDate(m.moved_on) : "No transfer on record"}{m.fee ? ` · ${m.fee}` : ""}
                        </span>
                        {m.case === "behind_transferx" && m.transferx_move && (
                          <p className="mt-1 text-small text-warning-text">
                            TransferEx moved him from {m.transferx_move.from_club ?? "his old club"} on {formatDate(m.transferx_move.on)}.
                            Staff only: the clubs aren&rsquo;t told.
                          </p>
                        )}
                        {m.open_deal && m.case === "moved" && (
                          <p className="mt-1 text-small text-warning-text">
                            <Link to={`/deals/${m.open_deal.id}`} className="font-medium underline">
                              In a deal with {m.open_deal.buyer_club ?? "another club"}
                            </Link>
                            {" "}({m.open_deal.stage.replace(/_/g, " ").toLowerCase()})
                            {m.kind === "loan" ? "; a loan doesn't hold it." : ": it can't complete until you confirm or collapse."}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-text-muted">{m.last_played ? formatDate(m.last_played) : "—"}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-2">
                          {!m.apply_blocked && (
                            <Button variant="secondary" size="sm" disabled={apply.isPending} onClick={() => applyMoves([m])}>Apply</Button>
                          )}
                          {canRecordLoan(m) && (
                            <Button
                              variant="secondary"
                              size="sm"
                              disabled={recordLoan.isPending}
                              onClick={() => {
                                setLoanRows([m]);
                                setLoanEndDate(defaultLoanEndDate());
                                setLoanWagePct("0");
                                setLoanReason("");
                                setLoanWage("");
                                setReviewingLoans(false);
                              }}
                            >
                              Record loan
                            </Button>
                          )}
                          {m.open_deal && m.case === "moved" && m.kind !== "loan" && (
                            <Button variant="secondary" size="sm" disabled={collapseAndApply.isPending} onClick={() => collapseThenApply(m)}>
                              Collapse deal and apply
                            </Button>
                          )}
                          <Button variant="ghost" size="sm" disabled={dismiss.isPending} onClick={() => dismissMove(m)}>
                            {m.case === "behind_transferx" || m.open_deal ? "Confirm registration" : "Dismiss"}
                          </Button>
                        </div>
                        {m.apply_blocked && <p className="mt-1 max-w-[260px] text-small text-text-muted">{m.apply_blocked}</p>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {loanRows.length > 0 && (() => {
        const single = loanRows.length === 1 ? loanRows[0] : null;
        const showWageSplit = loanRows.some((r) => r.real_club_on_transferx_id && r.case !== "arrival");
        return (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={single ? `Record loan for ${single.name}` : `Record ${loanRows.length} loans`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="w-full max-w-md rounded-2xl bg-surface p-5 ring-1 ring-border shadow-xl">
            <h2 className="text-section font-bold text-text">
              {single ? `Record loan for ${single.name}` : `Record ${loanRows.length} loans`}
            </h2>
            <p className="mt-1 text-small text-text-secondary">
              {single
                ? single.case === "arrival"
                  ? `Adds ${single.name} to ${single.real_club ?? "the club"}'s squad on loan. They will not own or be able to sell him.`
                  : single.real_club_on_transferx_id
                    ? `Suspends ${single.registered_club ?? "the parent club"}'s contract and registers him at ${single.real_club ?? "the loanee club"} until the end date. ${single.registered_club ?? "The parent club"} still owns him.`
                    : `Keeps ${single.name} owned by ${single.registered_club ?? "his club"} and records his loan to ${single.real_club ?? "the outside club"}.`
                : `Records all ${loanRows.length} selected loans with the same end date and reason. Ownership stays with each parent club.`}
            </p>
            {reviewingLoans && !single ? (
              <div className="mt-4">
                <h3 className="text-body font-semibold text-text">Check before recording</h3>
                <ul className="mt-2 max-h-72 divide-y divide-border overflow-y-auto rounded-lg ring-1 ring-border" aria-label="Loans to record">
                  {loanRows.map((r) => (
                    <li key={r.player_id} className="px-3 py-2">
                      <p className="text-body font-medium text-text">{r.name}</p>
                      <p className="text-small text-text-secondary">
                        {r.registered_club ?? "Outside club"} → {r.real_club ?? "outside club"}, until {formatDate(loanEndDate)}
                        {r.real_club_on_transferx_id && r.case !== "arrival" && Number(loanWagePct) > 0 ? `, they pay ${Number(loanWagePct)}% of his wage` : ""}
                      </p>
                      {r.case === "arrival" && (
                        <p className="text-caption text-text-muted">No wage is recorded. To add one, record this loan on its own.</p>
                      )}
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-small text-text-secondary">Reason: {loanReason.trim()}</p>
                <div className="flex justify-end gap-2 pt-3">
                  <Button type="button" variant="ghost" size="sm" onClick={() => setReviewingLoans(false)}>Back</Button>
                  <Button type="button" variant="primary" size="sm" loading={recordLoan.isPending}
                    onClick={() => recordLoan.mutate({
                      ids: loanRows.map((r) => r.player_id),
                      end_date: loanEndDate,
                      wage_split_pct: Math.min(100, Math.max(0, Number(loanWagePct) || 0)) / 100,
                      reason: loanReason.trim(),
                    })}>
                    {`Record ${loanRows.length} loans`}
                  </Button>
                </div>
              </div>
            ) : (
            <form
              className="mt-4 space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (!loanReason.trim()) return;
                if (!single) {
                  setReviewingLoans(true);
                  return;
                }
                const pct = Math.min(100, Math.max(0, Number(loanWagePct) || 0)) / 100;
                recordLoan.mutate({
                  ids: [single.player_id],
                  end_date: loanEndDate,
                  wage_split_pct: pct,
                  reason: loanReason.trim(),
                  loanee_wage_weekly: single.case === "arrival" && loanWage.trim() ? Number(loanWage) : null,
                });
              }}
            >
              <div>
                <label htmlFor="loan-end-date" className="mb-1 block text-caption font-medium text-text-secondary">
                  Loan end date
                </label>
                <input
                  id="loan-end-date"
                  type="date"
                  required
                  value={loanEndDate}
                  onChange={(e) => setLoanEndDate(e.target.value)}
                  className="w-full rounded-lg bg-surface-inset px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                />
              </div>
              {showWageSplit && (
                <div>
                  <label htmlFor="loan-wage-pct" className="mb-1 block text-caption font-medium text-text-secondary">
                    Loanee wage share (%)
                  </label>
                  <input
                    id="loan-wage-pct"
                    type="number"
                    min="0"
                    max="100"
                    step="5"
                    value={loanWagePct}
                    onChange={(e) => setLoanWagePct(e.target.value)}
                    className="w-full rounded-lg bg-surface-inset px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                  />
                </div>
              )}
              {single?.case === "arrival" && (
                <div>
                  <label htmlFor="loan-wage" className="mb-1 block text-caption font-medium text-text-secondary">
                    Weekly wage {single.real_club ?? "the club"} pays (optional)
                  </label>
                  <input
                    id="loan-wage"
                    type="number"
                    min="0"
                    step="1000"
                    value={loanWage}
                    onChange={(e) => setLoanWage(e.target.value)}
                    className="w-full rounded-lg bg-surface-inset px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                  />
                  <p className="mt-1 text-caption text-text-muted">Held against their wage budget until the loan ends.</p>
                </div>
              )}
              <div>
                <label htmlFor="loan-reason" className="mb-1 block text-caption font-medium text-text-secondary">
                  Reason
                </label>
                <input
                  id="loan-reason"
                  type="text"
                  required
                  value={loanReason}
                  onChange={(e) => setLoanReason(e.target.value)}
                  placeholder="e.g. Season-long loan confirmed"
                  className="w-full rounded-lg bg-surface-inset px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border placeholder:text-text-muted focus:outline-none focus:ring-accent"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="ghost" size="sm" onClick={() => setLoanRows([])}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" loading={recordLoan.isPending} disabled={!loanReason.trim()}>
                  {single ? "Record loan" : "Check the loans"}
                </Button>
              </div>
            </form>
            )}
          </div>
        </div>
        );
      })()}
    </div>
  );
}
