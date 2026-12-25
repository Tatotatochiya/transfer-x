import { useState } from "react";
import { Link } from "react-router-dom";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import type { ActiveDealStub, ActiveLoanStub, FairValueSignal, Player, PlayerDetail } from "../../types/api";
import { parseValuation } from "../../lib/money";
import { formatCompactCurrency, formatCurrency } from "../../lib/utils";
import PlayerLink from "../ui/PlayerLink";
import FallbackImage from "../ui/FallbackImage";
import { blocksOffers, isOpenDeal } from "../../lib/openDeal";

/**
 * The squad view (docs/feature_spec/ui-ux-overhaul-and-fixes §3 P1-C):
 * - Below 768px (mobile): stacked player cards grouped by position with ZERO
 *   horizontal scroll, keeping Contract, Wage/wk, Model and Yours visible.
 * - From 768px up (tablet/laptop): compact table combining Model & Yours into
 *   one Valuation column (~680px min width) so My Club's table and right rail
 *   sit side-by-side cleanly on a 1280px laptop.
 * - On other clubs' & world teams' squads (`showContractDetails=false`):
 *   shows public Contract expiry and Model value while keeping wages and
 *   internal club valuations strictly private.
 */

const POSITION_TARGETS = [
  { pos: "GK", min: 2, label: "Goalkeepers" },
  { pos: "DEF", min: 4, label: "Defenders" },
  { pos: "MID", min: 4, label: "Midfielders" },
  { pos: "FWD", min: 3, label: "Forwards" },
];

const POSITION_COLOUR: Record<string, string> = {
  GK: "bg-pos-gk-bg text-pos-gk-text",
  DEF: "bg-pos-def-bg text-pos-def-text",
  MID: "bg-pos-mid-bg text-pos-mid-text",
  FWD: "bg-pos-fwd-bg text-pos-fwd-text",
};

/** Own club: Player · Contract · Wage/wk · Valuation (Yours / Model) · Form · Status. */
export const SQUAD_COLS = "minmax(190px,2.1fr) 92px 72px 128px 54px 126px";
/** Other clubs / world teams: Player · Contract · Model · Form · Status. */
export const SQUAD_COLS_PUBLIC = "minmax(190px,2.1fr) 92px 84px 54px 120px";

export type SquadDensity = "compact" | "comfortable";

export interface InPlay {
  label: string;
  detail: string;
  link: string;
  yourMove: boolean;
  listingOnly: boolean;
}

type SquadPlayer = Player & {
  active_contract?: PlayerDetail["active_contract"];
  active_deal?: ActiveDealStub | null;
  active_loan?: ActiveLoanStub | null;
};

interface Props {
  players: SquadPlayer[];
  showContractDetails?: boolean;
  formScores?: Record<string, { score: number; trend: number | null }>;
  fairValues?: Record<string, FairValueSignal>;
  onUnlist?: (saleId: string, player: { id: string; name: string }) => void;
  unlistingIds?: Set<string>;
  onSetValuation?: (playerId: string, value: number | null) => void;
  openListings?: Map<string, string>;
  onList?: (player: { id: string; name: string }) => void;
  loanedIn?: Map<string, { endDate: string; parentClubName: string | null }>;
  inPlay?: Map<string, InPlay>;
  density?: SquadDensity;
  onDensityChange?: (density: SquadDensity) => void;
}

type ChipKey = "all" | "risk" | "inplay";

function monthsUntil(iso: string): number {
  return (new Date(iso).getTime() - Date.now()) / (30 * 86_400_000);
}

const monthYear = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric" });

function valuationGap(pct: number): "in-line" | "notable" | "wide" {
  const p = Math.round(pct * 10) / 10;
  if (p <= -25 || p >= 30) return "wide";
  if (p <= -10 || p >= 10) return "notable";
  return "in-line";
}

const ROW_HEIGHT: Record<SquadDensity, string> = {
  compact: "min-h-11 pointer-coarse:min-h-12",
  comfortable: "min-h-12",
};

const HIT = "-my-1.5 py-1.5";

function InPlayLink({ inPlay }: { inPlay: InPlay }) {
  return (
    <Link
      to={inPlay.link}
      title={inPlay.detail}
      className={`${HIT} flex min-w-0 items-center gap-1.5 font-semibold hover:underline ${inPlay.yourMove ? "text-accent" : "text-warning-text"}`}
    >
      {inPlay.yourMove && <span className="h-2 w-2 shrink-0 rounded-full bg-accent" aria-label="Your move" />}
      <span className="truncate">{inPlay.label}</span>
      <span aria-hidden>→</span>
    </Link>
  );
}

type LoanInfo = {
  direction: "in" | "out";
  endDate: string;
  parentClubName: string | null;
  clubName: string | null;
};

function resolveLoan(
  player: SquadPlayer,
  loanedIn?: Map<string, { endDate: string; parentClubName: string | null }>,
): LoanInfo | undefined {
  const fromMap = loanedIn?.get(player.id);
  if (fromMap) {
    return {
      direction: "in",
      endDate: fromMap.endDate,
      parentClubName: fromMap.parentClubName,
      clubName: fromMap.parentClubName,
    };
  }
  const al = player.active_loan;
  if (!al) return undefined;
  const loaneeName = al.loanee_club?.name ?? al.loanee_world_team?.name ?? null;
  const parentName = al.parent_club?.name ?? al.parent_world_team?.name ?? null;
  const isOut =
    (al.parent_club?.id != null && al.parent_club.id === player.current_club?.id) ||
    (al.loanee_world_team != null && al.loanee_club == null);
  return {
    direction: isOut ? "out" : "in",
    endDate: al.end_date,
    parentClubName: parentName,
    clubName: isOut ? loaneeName : parentName,
  };
}

function LoanPill({ loan }: { loan: LoanInfo }) {
  if (loan.direction !== "out") return null;
  const end = new Date(loan.endDate).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  return (
    <span
      className="shrink-0 rounded-full bg-warning-bg px-2 py-0.5 text-caption font-semibold text-warning-text"
      title={`Out on loan${loan.clubName ? ` at ${loan.clubName}` : ""} until ${end}.`}
    >
      Out on loan
    </span>
  );
}

function StatusAction({
  player, listingId, loan, inPlay, onUnlist, unlisting, onList, flag,
}: {
  player: SquadPlayer;
  listingId?: string;
  loan?: LoanInfo;
  inPlay?: InPlay;
  onUnlist?: (saleId: string, player: { id: string; name: string }) => void;
  unlisting?: boolean;
  onList?: (player: { id: string; name: string }) => void;
  flag: { label: string; colour: string } | null;
}) {
  const isLoanedIn = loan?.direction === "in";
  if (!isLoanedIn && inPlay && !inPlay.listingOnly) return <InPlayLink inPlay={inPlay} />;
  if (isLoanedIn) {
    return (
      <span
        className="font-semibold text-accent"
        title={`On loan${loan.parentClubName ? ` from ${loan.parentClubName}` : ""} until ${new Date(loan.endDate).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}. He is not ours to sell.`}
      >
        On loan
      </span>
    );
  }
  if (onUnlist) {
    if (onList) {
      if (listingId) {
        return (
          <>
            <Link to={`/sales/${listingId}`} className={`${HIT} font-semibold text-accent hover:underline`}>Listed →</Link>
            <button
              type="button"
              disabled={unlisting}
              onClick={() => onUnlist(listingId, { id: player.id, name: player.name })}
              className={`${HIT} font-semibold text-text-muted hover:text-text disabled:opacity-50`}
            >
              {unlisting ? "Unlisting…" : "Unlist"}
            </button>
          </>
        );
      }
      if (blocksOffers(player.active_deal)) {
        return <span className="font-semibold text-warning-text">Transfer pending</span>;
      }
      return (
        <button
          type="button"
          title={`Sell ${player.name}: list him for sale`}
          onClick={() => onList({ id: player.id, name: player.name })}
          className="rounded-lg bg-surface px-2.5 py-[3px] text-caption font-semibold text-text-secondary ring-1 ring-inset ring-input-border hover:bg-surface-inset disabled:cursor-not-allowed disabled:opacity-50"
        >
          Sell
        </button>
      );
    }
    return flag ? <span className={`font-semibold ${flag.colour}`}>{flag.label}</span> : null;
  }
  return flag ? <span className={`font-semibold ${flag.colour}`}>{flag.label}</span> : <span className="text-text-muted">—</span>;
}

// ── Shared row/card logic ─────────────────────────────────────────────────────

function usePlayerFacts(
  player: SquadPlayer,
  fairValue?: FairValueSignal,
  loan?: LoanInfo,
  listingId?: string,
) {
  const isLoanedIn = loan?.direction === "in";
  const contractEnd = player.active_contract?.end_date ?? player.contract_expiry ?? null;
  const contractMonths = contractEnd ? monthsUntil(contractEnd) : null;
  const contractColour = contractMonths == null ? "text-text-muted"
    : contractMonths < 6 ? "text-danger-text"
    : contractMonths < 12 ? "text-warning-text"
    : "text-text-secondary";

  const market = (fairValue ? Number(fairValue.fair_value) : null) ?? (player.market_value != null ? Number(player.market_value) : null);
  const valuation = player.active_contract?.club_valuation != null ? Number(player.active_contract.club_valuation) : null;
  const pct = market && valuation ? ((valuation - market) / market) * 100 : null;
  const gap = pct != null && valuationGap(pct) !== "in-line" ? { pct, wide: valuationGap(pct) === "wide" } : null;
  const wage = player.active_contract?.wage_weekly != null ? Number(player.active_contract.wage_weekly) : null;

  const flag = isLoanedIn
    ? { label: "On loan", colour: "text-accent" }
    : loan?.direction === "out"
    ? { label: "Out on loan", colour: "text-warning-text" }
    : blocksOffers(player.active_deal)
    ? { label: "Transfer pending", colour: "text-warning-text" }
    : listingId
    ? { label: "Listed", colour: "text-accent" }
    : isOpenDeal(player.active_deal)
    ? { label: "In pre-contract talks", colour: "text-warning-text" }
    : null;

  const meta = [player.age ? `${player.age}` : null, player.nationality].filter(Boolean).join(" · ");
  return { contractEnd, contractColour, market, valuation, gap, wage, flag, meta };
}

// ── Desktop/Tablet Row (≥ 768px) ──────────────────────────────────────────────

function PlayerRow({
  player, showContractDetails, formScore, fairValue, listingId, loan, inPlay,
  onUnlist, unlisting, onSetValuation, onList, density, cols,
}: {
  player: SquadPlayer;
  showContractDetails: boolean;
  formScore?: { score: number; trend: number | null };
  fairValue?: FairValueSignal;
  listingId?: string;
  loan?: LoanInfo;
  inPlay?: InPlay;
  onUnlist?: (saleId: string, player: { id: string; name: string }) => void;
  unlisting?: boolean;
  onSetValuation?: (playerId: string, value: number | null) => void;
  onList?: (player: { id: string; name: string }) => void;
  density: SquadDensity;
  cols: string;
}) {
  const [editingValuation, setEditingValuation] = useState(false);
  const [draft, setDraft] = useState("");
  const { contractEnd, contractColour, market, valuation, gap, wage, flag, meta } = usePlayerFacts(player, fairValue, loan, listingId);

  function commitValuation() {
    if (!onSetValuation) return;
    const value = parseValuation(draft);
    if (value !== undefined) onSetValuation(player.id, value);
    setEditingValuation(false);
  }

  const editable = !!onSetValuation && !loan;
  const valuationButton = "rounded font-bold underline decoration-dotted decoration-1 underline-offset-[3px] transition-colors";

  return (
    <div
      role="row"
      style={{ gridTemplateColumns: cols }}
      className={`grid items-center gap-x-3 px-4 py-1 text-small tabular-nums whitespace-nowrap shadow-[inset_0_-1px_0_var(--color-rule-faint)] transition-colors duration-150 hover:bg-surface-inset ${ROW_HEIGHT[density]}`}
    >
      {/* Player */}
      <div role="cell" className="flex min-w-0 items-center gap-2.5">
        <FallbackImage
          src={player.photo_url}
          name={player.name}
          sizeClass="h-[26px] w-[26px] text-caption"
          colorClass={player.position ? POSITION_COLOUR[player.position] : "bg-surface-inset text-text-muted"}
          className={player.photo_url ? "ring-1 ring-border" : ""}
        />
        <PlayerLink id={player.id} name={player.name} title={player.name} className="min-w-0 truncate text-body font-semibold text-text" />
        {loan && <LoanPill loan={loan} />}
        {meta && <span className="hidden shrink-0 text-text-muted xl:inline">{meta}</span>}
      </div>

      {/* Contract (public expiry for all clubs) */}
      <div role="cell" className={loan ? "text-text-secondary" : `font-semibold ${contractColour}`}>
        {loan ? `Loan · ${monthYear(loan.endDate)}` : contractEnd ? monthYear(contractEnd) : "—"}
      </div>

      {showContractDetails ? (
        <>
          {/* Wage/wk (own club only) */}
          <div role="cell" className="text-right text-text">{wage ? formatCompactCurrency(wage) : "—"}</div>

          {/* Valuation (combined Yours + Model so table + rail fit 1280px) */}
          <div role="cell" className="flex flex-col items-end justify-center leading-tight">
            {loan ? (
              <span className="text-text-muted">—</span>
            ) : editingValuation ? (
              <input
                autoFocus
                type="text"
                inputMode="decimal"
                aria-label={`Your valuation of ${player.name}`}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onBlur={commitValuation}
                onKeyDown={(e) => { if (e.key === "Enter") commitValuation(); if (e.key === "Escape") setEditingValuation(false); }}
                placeholder={market != null ? formatCompactCurrency(market) : "e.g. 18m"}
                className="w-20 rounded-md bg-surface px-1.5 py-[3px] text-right text-caption text-text ring-1 ring-inset ring-accent focus:outline-none"
              />
            ) : (
              <>
                <div className="flex items-center gap-1.5">
                  {gap && valuation != null && (
                    <span
                      className={`text-caption font-semibold ${gap.wide ? "text-warning-text" : "text-text-secondary"}`}
                      title={`Your valuation is ${Math.abs(Math.round(gap.pct))}% ${gap.pct >= 0 ? "above" : "below"} the model`}
                    >
                      {gap.pct >= 0 ? "▲" : "▼"}{Math.abs(Math.round(gap.pct))}%
                    </span>
                  )}
                  {valuation != null ? (
                    editable ? (
                      <button
                        type="button"
                        onClick={() => { setEditingValuation(true); setDraft(String(+(valuation / 1e6).toFixed(2)) + "m"); }}
                        title={`Edit — currently ${formatCurrency(valuation)}`}
                        className={`${HIT} ${valuationButton} text-text hover:text-accent`}
                      >
                        {formatCompactCurrency(valuation)}
                      </button>
                    ) : (
                      <span className="font-bold text-text">{formatCompactCurrency(valuation)}</span>
                    )
                  ) : editable ? (
                    <button
                      type="button"
                      onClick={() => { setEditingValuation(true); setDraft(""); }}
                      title={market != null ? `Set your valuation — the model says ${formatCurrency(market)}` : "Set your valuation"}
                      className={`${HIT} ${valuationButton} font-semibold text-accent`}
                    >
                      + set
                    </button>
                  ) : (
                    <span className="text-text-muted">—</span>
                  )}
                </div>
                {market != null && (
                  <span
                    className="text-caption text-text-muted"
                    title={fairValue ? `Model ${formatCurrency(market)} · ${fairValue.confidence.toLowerCase()} confidence` : `Market ${formatCurrency(market)}`}
                  >
                    Model {formatCompactCurrency(market)}
                  </span>
                )}
              </>
            )}
          </div>
        </>
      ) : (
        /* Public Model Value (other clubs / world teams) */
        <div role="cell" className="text-right">
          {market != null ? (
            <span
              className="font-medium text-text-secondary"
              title={fairValue ? `${formatCurrency(market)} · ${fairValue.confidence.toLowerCase()} confidence` : formatCurrency(market)}
            >
              {formatCompactCurrency(market)}
            </span>
          ) : (
            <span className="text-text-muted">—</span>
          )}
        </div>
      )}

      {/* Form */}
      <div role="cell" className="text-right">
        {formScore != null ? (
          <span className="font-semibold text-text">
            {formScore.score.toFixed(0)}
            {formScore.trend != null && formScore.trend > 0 && <span className="ml-[3px] text-success-text" aria-label="rising">▲</span>}
            {formScore.trend != null && formScore.trend < 0 && <span className="ml-[3px] text-danger-text" aria-label="falling">▼</span>}
          </span>
        ) : (
          <span className="text-text-muted">—</span>
        )}
      </div>

      {/* Status */}
      <div role="cell" className="flex min-w-0 items-center justify-end gap-2">
        <StatusAction
          player={player}
          listingId={listingId}
          loan={loan}
          inPlay={inPlay}
          onUnlist={onUnlist}
          unlisting={unlisting}
          onList={onList}
          flag={flag}
        />
      </div>
    </div>
  );
}

// ── Mobile Card (< 768px) — zero horizontal scroll, all key figures visible ──

function PlayerCard({
  player, showContractDetails, formScore, fairValue, listingId, loan, inPlay,
  onUnlist, unlisting, onSetValuation, onList,
}: {
  player: SquadPlayer;
  showContractDetails: boolean;
  formScore?: { score: number; trend: number | null };
  fairValue?: FairValueSignal;
  listingId?: string;
  loan?: LoanInfo;
  inPlay?: InPlay;
  onUnlist?: (saleId: string, player: { id: string; name: string }) => void;
  unlisting?: boolean;
  onSetValuation?: (playerId: string, value: number | null) => void;
  onList?: (player: { id: string; name: string }) => void;
}) {
  const [editingValuation, setEditingValuation] = useState(false);
  const [draft, setDraft] = useState("");
  const { contractEnd, contractColour, market, valuation, wage, flag, meta } = usePlayerFacts(player, fairValue, loan, listingId);
  const editable = !!onSetValuation && !loan;

  function commitValuation() {
    if (!onSetValuation) return;
    const value = parseValuation(draft);
    if (value !== undefined) onSetValuation(player.id, value);
    setEditingValuation(false);
  }

  return (
    <div className="space-y-2.5 px-4 py-3.5 shadow-[inset_0_-1px_0_var(--color-rule-faint)] tabular-nums">
      {/* Row 1: Identity + Form + Action */}
      <div className="flex items-start justify-between gap-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <FallbackImage
            src={player.photo_url}
            name={player.name}
            sizeClass="h-9 w-9 text-caption"
            colorClass={player.position ? POSITION_COLOUR[player.position] : "bg-surface-inset text-text-muted"}
            className={player.photo_url ? "ring-1 ring-border" : ""}
          />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <PlayerLink id={player.id} name={player.name} className="truncate text-body font-semibold text-text" />
              {loan && <LoanPill loan={loan} />}
            </div>
            <p className="truncate text-caption text-text-muted">
              {meta || "—"}
              {formScore != null && (
                <span className="ml-1.5 font-semibold text-text-secondary">
                  · Form {formScore.score.toFixed(0)}
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2 text-small">
          <StatusAction
            player={player}
            listingId={listingId}
            loan={loan}
            inPlay={inPlay}
            onUnlist={onUnlist}
            unlisting={unlisting}
            onList={onList}
            flag={flag}
          />
        </div>
      </div>

      {/* Row 2: Asset metrics strip */}
      <div className={`grid gap-2 rounded-lg bg-surface-inset px-3 py-2 text-small ${showContractDetails ? "grid-cols-3" : "grid-cols-2"}`}>
        <div>
          <p className="text-caption text-text-muted">Contract</p>
          <p className={`font-semibold ${loan ? "text-text-secondary" : contractColour}`}>
            {loan ? `Loan · ${monthYear(loan.endDate)}` : contractEnd ? monthYear(contractEnd) : "—"}
          </p>
        </div>

        {showContractDetails ? (
          <>
            <div>
              <p className="text-caption text-text-muted">Wage/wk</p>
              <p className="font-semibold text-text">{wage ? formatCompactCurrency(wage) : "—"}</p>
            </div>
            <div>
              <p className="text-caption text-text-muted">Valuation</p>
              {editingValuation ? (
                <input
                  autoFocus
                  type="text"
                  inputMode="decimal"
                  aria-label={`Your valuation of ${player.name}`}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onBlur={commitValuation}
                  onKeyDown={(e) => { if (e.key === "Enter") commitValuation(); if (e.key === "Escape") setEditingValuation(false); }}
                  placeholder={market != null ? formatCompactCurrency(market) : "e.g. 18m"}
                  className="w-full rounded bg-surface px-1.5 py-0.5 text-input text-text ring-1 ring-inset ring-accent focus:outline-none"
                />
              ) : (
                <div className="leading-tight">
                  {valuation != null ? (
                    editable ? (
                      <button
                        type="button"
                        onClick={() => { setEditingValuation(true); setDraft(String(+(valuation / 1e6).toFixed(2)) + "m"); }}
                        className="font-bold text-text underline decoration-dotted underline-offset-[3px]"
                      >
                        {formatCompactCurrency(valuation)}
                      </button>
                    ) : (
                      <span className="font-bold text-text">{formatCompactCurrency(valuation)}</span>
                    )
                  ) : editable ? (
                    <button
                      type="button"
                      onClick={() => { setEditingValuation(true); setDraft(""); }}
                      className="font-semibold text-accent underline decoration-dotted underline-offset-[3px]"
                    >
                      + set
                    </button>
                  ) : (
                    <span className="font-semibold text-text-secondary">
                      {market != null ? formatCompactCurrency(market) : "—"}
                    </span>
                  )}
                  {market != null && (valuation != null || editable) && (
                    <p className="text-caption text-text-muted">Model {formatCompactCurrency(market)}</p>
                  )}
                </div>
              )}
            </div>
          </>
        ) : (
          <div>
            <p className="text-caption text-text-muted">Model value</p>
            <p className="font-semibold text-text">{market != null ? formatCompactCurrency(market) : "—"}</p>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Position group header ─────────────────────────────────────────────────────

function PositionBand({ label, min, total }: { label: string; min: number; total: number }) {
  const covered = total >= min;
  return (
    <div role="row" className="flex min-h-8 flex-wrap items-center gap-x-2.5 gap-y-0.5 bg-surface-quiet px-4 py-1 shadow-[inset_0_-1px_0_var(--color-rule)]">
      <span className="text-caption font-bold text-text">{label}</span>
      <span className={`text-caption font-semibold ${covered ? "text-success-text" : "text-danger-text"}`}>
        {total} of {min} minimum — {covered ? "covered" : "priority gap"}
      </span>
    </div>
  );
}

// ── Loading ───────────────────────────────────────────────────────────────────

export function SquadTableSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading squad" className="overflow-hidden rounded-xl bg-surface ring-1 ring-border">
      <div className="h-[34px] bg-surface-header shadow-[inset_0_-1px_0_var(--color-rule)]" />
      {Array.from({ length: 8 }, (_, i) => (
        <div key={i} className="flex h-10 items-center px-4 shadow-[inset_0_-1px_0_var(--color-rule-faint)]">
          <div className="h-3 w-full rounded bg-surface-inset" />
        </div>
      ))}
    </div>
  );
}

// ── Main ──────────────────────────────────────────────────────────────────────

export default function SquadTable({
  players, showContractDetails = false, formScores, fairValues,
  onUnlist, unlistingIds, onSetValuation, openListings, loanedIn, inPlay, onList,
  density = "compact", onDensityChange,
}: Props) {
  const isTabletUp = useMediaQuery("(min-width: 768px)");
  const [chip, setChip] = useState<ChipKey>("all");
  const listed = openListings ?? new Map<string, string>();
  const isInPlay = (p: SquadPlayer) => listed.has(p.id) || !!inPlay?.has(p.id) || isOpenDeal(p.active_deal);

  if (players.length === 0) {
    return <p className="py-8 text-center text-small text-text-muted">No players in squad.</p>;
  }

  const counts = {
    all: players.length,
    risk: players.filter((p) => p.active_contract?.end_date && monthsUntil(p.active_contract.end_date) < 12).length,
    inplay: players.filter(isInPlay).length,
  };

  const filtered = players.filter((p) => {
    if (chip === "risk") return p.active_contract?.end_date && monthsUntil(p.active_contract.end_date) < 12;
    if (chip === "inplay") return isInPlay(p);
    return true;
  });

  const byContract = (a: SquadPlayer, b: SquadPlayer) => {
    const am = a.active_contract?.end_date ? monthsUntil(a.active_contract.end_date) : Infinity;
    const bm = b.active_contract?.end_date ? monthsUntil(b.active_contract.end_date) : Infinity;
    return am - bm;
  };

  const groups = POSITION_TARGETS.map((t) => ({
    key: t.pos, label: t.label, min: t.min,
    total: players.filter((p) => p.position === t.pos).length,
    players: filtered.filter((p) => p.position === t.pos).sort(byContract),
  }));
  const unpositioned = filtered.filter((p) => !p.position);
  if (unpositioned.length > 0) {
    groups.push({
      key: "none", label: "Unpositioned", min: 0,
      total: players.filter((p) => !p.position).length,
      players: [...unpositioned].sort(byContract),
    });
  }

  const chips: { key: ChipKey; label: string }[] = [
    { key: "all", label: `All ${counts.all}` },
    { key: "risk", label: `Contract risk ${counts.risk}` },
    { key: "inplay", label: `In play ${counts.inplay}` },
  ];

  const cols = showContractDetails ? SQUAD_COLS : SQUAD_COLS_PUBLIC;
  const headers = showContractDetails
    ? ["Player", "Contract", "Wage/wk", "Valuation", "Form", "Status"]
    : ["Player", "Contract", "Model", "Form", "Status"];
  const rightFrom = 2;

  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2 overflow-x-auto pb-0.5">
          {chips.map((c) => (
            <button
              key={c.key}
              onClick={() => setChip(c.key)}
              aria-pressed={chip === c.key}
              className={`shrink-0 whitespace-nowrap rounded-[20px] px-3 py-[5px] text-caption font-semibold transition-colors ${
                chip === c.key ? "bg-ink text-white" : "bg-surface text-text-secondary ring-1 ring-inset ring-input-border hover:ring-accent"
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <span className="whitespace-nowrap text-small text-text-muted">Sorted by contract risk</span>
          {onDensityChange && (
            <div role="group" aria-label="Row height" className="hidden md:flex rounded-lg bg-surface-inset p-0.5">
              {(["compact", "comfortable"] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  aria-pressed={density === d}
                  onClick={() => onDensityChange(d)}
                  className={`rounded-md px-2 py-0.5 text-caption font-semibold capitalize transition-colors ${
                    density === d ? "bg-surface text-text shadow-sm" : "text-text-muted hover:text-text"
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Desktop & tablet table (≥ 768px) or mobile stacked cards (< 768px) */}
      {isTabletUp ? (
      <div className="overflow-x-auto rounded-xl bg-surface ring-1 ring-border">
        <div role="table" aria-label="Squad" className={showContractDetails ? "min-w-[660px]" : "min-w-[540px]"}>
          <div
            role="row"
            style={{ gridTemplateColumns: cols }}
            className="grid h-[34px] items-center gap-x-3 bg-surface-header px-4 eyebrow text-text-secondary shadow-[inset_0_-1px_0_var(--color-rule)]"
          >
            {headers.map((h, i) => (
              <span key={h} role="columnheader" className={i >= rightFrom ? "text-right" : ""}>{h}</span>
            ))}
          </div>

          {groups.map((g) => (
            <div key={g.key} role="rowgroup">
              <PositionBand label={g.label} min={g.min} total={g.total} />
              {g.players.length === 0 ? (
                <div role="row" className={`flex items-center px-4 text-small text-text-muted shadow-[inset_0_-1px_0_var(--color-rule-faint)] ${ROW_HEIGHT[density]}`}>
                  {g.total === 0 ? `No ${g.label.toLowerCase()} in the squad.` : `No ${g.label.toLowerCase()} match this filter.`}
                </div>
              ) : (
                g.players.map((p) => (
                  <PlayerRow
                    key={p.id}
                    player={p}
                    showContractDetails={showContractDetails}
                    formScore={formScores?.[p.id]}
                    fairValue={fairValues?.[p.id]}
                    listingId={listed.get(p.id)}
                    inPlay={inPlay?.get(p.id)}
                    loan={resolveLoan(p, loanedIn)}
                    onUnlist={onUnlist}
                    unlisting={unlistingIds?.has(p.id)}
                    onSetValuation={onSetValuation}
                    onList={onList}
                    density={density}
                    cols={cols}
                  />
                ))
              )}
            </div>
          ))}
        </div>
      </div>
      ) : (
      <div className="overflow-hidden rounded-xl bg-surface ring-1 ring-border">
        {groups.map((g) => (
          <div key={g.key}>
            <PositionBand label={g.label} min={g.min} total={g.total} />
            {g.players.length === 0 ? (
              <p className="px-4 py-3 text-small text-text-muted shadow-[inset_0_-1px_0_var(--color-rule-faint)]">
                {g.total === 0 ? `No ${g.label.toLowerCase()} in the squad.` : `No ${g.label.toLowerCase()} match this filter.`}
              </p>
            ) : (
              g.players.map((p) => (
                <PlayerCard
                  key={p.id}
                  player={p}
                  showContractDetails={showContractDetails}
                  formScore={formScores?.[p.id]}
                  fairValue={fairValues?.[p.id]}
                  listingId={listed.get(p.id)}
                  inPlay={inPlay?.get(p.id)}
                  loan={resolveLoan(p, loanedIn)}
                  onUnlist={onUnlist}
                  unlisting={unlistingIds?.has(p.id)}
                  onSetValuation={onSetValuation}
                  onList={onList}
                />
              ))
            )}
          </div>
        ))}
      </div>
      )}
    </div>
  );
}
