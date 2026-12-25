import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { formText } from "../../lib/form";
import { parseValuation } from "../../lib/money";
import { blocksOffers, isOpenDeal } from "../../lib/openDeal";
import { formatCompact, formatCurrency } from "../../lib/utils";
import type { ActiveDealStub, ActiveLoanStub, FairValueSignal, Player, PlayerDetail } from "../../types/api";
import { POSITION_TARGETS } from "../dashboard/squadSummary";
import MoreMenu, { type MoreMenuItem } from "../transfer/MoreMenu";
import FallbackImage from "../ui/FallbackImage";
import PlayerLink from "../ui/PlayerLink";
import TimeTag from "../ui/TimeTag";
import { CHIP_ON } from "../ui/selected";
import { byUrgency, type InPlay } from "./inPlay";
import { compareSquad, readSquadSort, saveSquadSort, SQUAD_SORTS, type SquadSort } from "./squadSort";

/**
 * A squad by position (app-refresh 8.3). On My Club (`showContractDetails`)
 * the players with something going on come first in their own card, with what
 * it is and whose move it is, and aren't repeated below. Other clubs' squads
 * and world teams have no such card and no actions, and never show wages or
 * the club's own valuations. Columns depend on the card's width, not the
 * window's, so nothing scrolls sideways; below 768px each player is two lines.
 */

type FormScore = { score: number; trend: number | null };
type PlayerRef = { id: string; name: string };

type SquadPlayer = Player & {
  active_contract?: PlayerDetail["active_contract"];
  active_deal?: ActiveDealStub | null;
  active_loan?: ActiveLoanStub | null;
};

interface Props {
  players: SquadPlayer[];
  /** Our own squad: wages, our valuations, In play and the actions. */
  showContractDetails?: boolean;
  formScores?: Record<string, FormScore>;
  fairValues?: Record<string, FairValueSignal>;
  onUnlist?: (saleId: string, player: PlayerRef) => void;
  unlistingIds?: Set<string>;
  onSetValuation?: (playerId: string, value: number | null) => void;
  /** Player id to his open listing's id. */
  openListings?: Map<string, string>;
  onList?: (player: PlayerRef) => void;
  loanedIn?: Map<string, { endDate: string; parentClubName: string | null }>;
  /** From the Transfers board's selling side. */
  inPlay?: Map<string, InPlay>;
  /** Where a missing contract is added, for someone who may add it. */
  addContractTo?: string;
}

type ChipKey = "all" | "inplay" | "risk";

const YEAR = 365 * 86_400_000;
const endsWithinYear = (iso: string | null) => iso != null && Date.parse(iso) - Date.now() < YEAR;
const monthYear = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric" });

const LINK = "font-semibold text-accent hover:underline disabled:opacity-50";
/** A text button in a row: a full-height target on touch screens. */
const TARGET = "inline-flex min-h-11 items-center lg:min-h-0 lg:py-1.5";
const MUTED = "text-text-muted";

// ── Facts ─────────────────────────────────────────────────────────────────────

interface Facts {
  player: SquadPlayer;
  contractEnd: string | null;
  wage: number | null;
  model: number | null;
  lowConfidence: boolean;
  yours: number | null;
  form: number | null;
  /** "On loan from Leeds until Jun 2027". */
  loan: string | null;
  /** When a player we've borrowed goes back: his contract here is only the loan. */
  loanEnd: string | null;
  state?: InPlay;
}

function loanOf(player: SquadPlayer, loanedIn: Props["loanedIn"]): { out: boolean; club: string | null; end: string } | null {
  const ours = loanedIn?.get(player.id);
  if (ours) return { out: false, club: ours.parentClubName, end: ours.endDate };
  const l = player.active_loan;
  if (!l) return null;
  const out = (l.parent_club?.id != null && l.parent_club.id === player.current_club?.id)
    || (l.loanee_world_team != null && l.loanee_club == null);
  const club = out ? l.loanee_club?.name ?? l.loanee_world_team?.name : l.parent_club?.name ?? l.parent_world_team?.name;
  return { out, club: club ?? null, end: l.end_date };
}

/** What's going on with him: the board first, then a listing or a deal it doesn't show. */
function stateOf(player: SquadPlayer, inPlay?: Map<string, InPlay>, listingId?: string): InPlay | undefined {
  const onBoard = inPlay?.get(player.id);
  if (onBoard) return onBoard;
  if (listingId) return { text: "Listed", link: `/sales/${listingId}`, yourMove: false, listingId };
  if (!isOpenDeal(player.active_deal)) return undefined;
  const club = player.active_deal?.buyer_club?.name;
  return blocksOffers(player.active_deal)
    ? { text: club ? `Transfer to ${club} pending` : "Transfer pending", yourMove: false }
    : { text: `${club ?? "A club"} in pre-contract talks`, yourMove: false, canSell: true };
}

// ── Cells ─────────────────────────────────────────────────────────────────────

function Photo({ player, size = "h-8 w-8" }: { player: SquadPlayer; size?: string }) {
  return <FallbackImage src={player.photo_url} name={player.name} sizeClass={`${size} text-caption`} colorClass="bg-surface-inset text-text-secondary" />;
}

function Name({ facts: { player, loan }, position = false }: { facts: Facts; position?: boolean }) {
  const extra = [position ? player.position : null, player.age].filter(Boolean).join(", ");
  return (
    <div className="min-w-0">
      <p className="flex min-w-0 items-baseline gap-1.5">
        <PlayerLink id={player.id} name={player.name} title={player.name} className="min-w-0 truncate text-body font-semibold text-text" />
        {extra && <span className={`shrink-0 text-body ${MUTED}`}>{extra}</span>}
      </p>
      {loan && <p className={`text-small ${MUTED}`}>{loan}</p>}
    </div>
  );
}

function Form({ value }: { value: number | null }) {
  return value == null ? <span className={MUTED}>None yet</span>
    : <span className={`${value >= 65 || value < 40 ? "font-semibold" : ""} ${formText(value)}`}>{value.toFixed(0)}</span>;
}

function Model({ facts: { model, lowConfidence } }: { facts: Facts }) {
  return model == null ? <span className={MUTED}>None yet</span>
    : <span className={lowConfidence ? MUTED : "text-text"} title={`${formatCurrency(model)}${lowConfidence ? ", low confidence" : ""}`}>{formatCompact(model)}</span>;
}

/** Editing our own valuation in place: "18" and "18m" both mean £18M. */
function useValueEditor(facts: Facts, onSet: Props["onSetValuation"]) {
  const [draft, setDraft] = useState<string | null>(null);
  const { player, model, yours } = facts;
  function commit() {
    const value = parseValuation(draft ?? "");
    if (value !== undefined) onSet?.(player.id, value);
    setDraft(null);
  }
  return {
    editable: !!onSet && !facts.loan,
    start: () => setDraft(yours != null ? `${+(yours / 1e6).toFixed(2)}m` : ""),
    input: draft == null ? null : (
      <input
        autoFocus
        type="text"
        inputMode="decimal"
        aria-label={`Your valuation of ${player.name}`}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => { if (e.key === "Enter") commit(); if (e.key === "Escape") setDraft(null); }}
        placeholder={model != null ? formatCompact(model) : "e.g. 18m"}
        className="h-8 w-full bg-surface px-1.5 text-right text-input text-text ring-1 ring-inset ring-accent focus:outline-none lg:text-body"
      />
    ),
  };
}

function YourValue({ facts, onSet }: { facts: Facts; onSet: Props["onSetValuation"] }) {
  const { editable, start, input } = useValueEditor(facts, onSet);
  const { player, yours, model } = facts;
  if (input) return input;
  if (!editable) return yours != null ? <>{formatCompact(yours)}</> : null;
  const gap = yours != null && model ? Math.round(((yours - model) / model) * 100) : null;
  return (
    <button type="button" onClick={start} aria-label={yours != null ? `Change your value of ${player.name}, ${formatCompact(yours)}` : `Set your value of ${player.name}`}
      title={yours == null ? undefined : `${formatCurrency(yours)}${gap ? `, ${Math.abs(gap)}% ${gap > 0 ? "above" : "below"} the model` : ""}`}
      className={`${TARGET} ${yours != null ? "text-text hover:text-accent hover:underline" : LINK}`}>
      {yours != null ? formatCompact(yours) : "Set"}
    </button>
  );
}

function Contract({ facts: { player, contractEnd, loanEnd }, addTo, own }: { facts: Facts; addTo?: string; own: boolean }) {
  if (loanEnd) return <span className={MUTED}>{monthYear(loanEnd)}</span>;
  if (contractEnd) {
    return <span className={endsWithinYear(contractEnd) ? "font-semibold text-warning-text" : "text-text"}>{monthYear(contractEnd)}</span>;
  }
  if (own && addTo) return <Link to={addTo} aria-label={`Add ${player.name}'s contract`} className={`${TARGET} ${LINK}`}>Add</Link>;
  return <span className={MUTED}>Not known</span>;
}

function SellButton({ player, onList }: { player: SquadPlayer; onList: NonNullable<Props["onList"]> }) {
  return (
    <button type="button" aria-label={`Sell ${player.name}`} onClick={() => onList({ id: player.id, name: player.name })} className={`${TARGET} ${LINK}`}>
      Sell
    </button>
  );
}

// ── In play ───────────────────────────────────────────────────────────────────

function InPlayRow({ facts, onUnlist, unlisting, onList }: {
  facts: Facts & { state: InPlay };
  onUnlist: Props["onUnlist"]; unlisting: boolean; onList: Props["onList"];
}) {
  const { player, state } = facts;
  const words = `min-w-0 text-body ${state.yourMove ? "font-medium text-accent" : "text-text-secondary"}`;
  return (
    <li className="grid grid-cols-[32px_minmax(0,1fr)] items-start gap-x-3.5 border-t border-rule px-3.5 py-2.5 text-body tabular-nums sm:px-[18px] md:min-h-[47px] md:grid-cols-[32px_minmax(0,1fr)_minmax(0,auto)] md:items-center md:py-1.5 @4xl:grid-cols-[32px_minmax(0,1fr)_120px_90px_330px]">
      <Photo player={player} />
      <Name facts={facts} position />
      <span className={`hidden text-right @4xl:block ${MUTED}`}>{facts.model != null && <>Model <Model facts={facts} /></>}</span>
      <span className={`hidden text-right @4xl:block ${MUTED}`}>{facts.form != null && <>Form <Form value={facts.form} /></>}</span>
      <div className="col-start-2 flex min-w-0 flex-wrap items-center justify-between gap-x-3 max-md:-my-1.5 md:col-start-auto md:justify-end">
        {state.link
          ? <Link to={state.link} className={`${TARGET} ${words} hover:underline`}>{state.yourMove && <span className="sr-only">Your move:</span>}{" "}{state.text}</Link>
          : <span className={words}>{state.text}</span>}
        {state.yourMove && state.deadline && <TimeTag at={state.deadline} first={state.first} />}
        {state.listingId && onUnlist && (
          <button type="button" disabled={unlisting} aria-label={`Unlist ${player.name}`}
            onClick={() => onUnlist(state.listingId!, { id: player.id, name: player.name })} className={`${TARGET} shrink-0 ${LINK}`}>
            {unlisting ? "Unlisting…" : "Unlist"}
          </button>
        )}
        {state.canSell && onList && <SellButton player={player} onList={onList} />}
      </div>
    </li>
  );
}

// ── The rest ──────────────────────────────────────────────────────────────────

/** Ours: player, contract, wage (from 896px), model, yours, form, action. */
const COLS = "grid-cols-[32px_minmax(0,1fr)_92px_80px_80px_68px_36px] @4xl:grid-cols-[32px_minmax(0,1fr)_110px_100px_100px_90px_70px_44px]";
/** Anyone else's: player, contract, model, form, and a status if anyone has one. */
const PUBLIC_COLS = "grid-cols-[32px_minmax(0,1fr)_92px_80px_68px]";
const STATUS_COLS = "grid-cols-[32px_minmax(0,1fr)_92px_80px_68px_144px]";
const ROW = "grid items-center gap-x-2.5 px-[18px] @4xl:gap-x-3.5";

function TableRow({ facts, own, cols, addTo, onSetValuation, onList }: {
  facts: Facts; own: boolean; cols: string; addTo?: string; onSetValuation: Props["onSetValuation"]; onList: Props["onList"];
}) {
  const { player, wage, state } = facts;
  return (
    <div role="row" className={`${ROW} ${cols} min-h-[47px] border-t border-rule text-body tabular-nums`}>
      <div role="cell"><Photo player={player} /></div>
      <div role="cell" className="min-w-0"><Name facts={facts} /></div>
      <div role="cell" className="whitespace-nowrap"><Contract facts={facts} addTo={addTo} own={own} /></div>
      {own && (
        <div role="cell" className="hidden whitespace-nowrap text-right text-text @4xl:block">
          {wage != null ? formatCompact(wage)
            : facts.contractEnd && !facts.loanEnd ? (addTo
              ? <Link to={addTo} aria-label={`Add ${player.name}'s wage`} className={`${TARGET} ${LINK}`}>Add</Link>
              : <span className={MUTED}>Not known</span>)
            : null}
        </div>
      )}
      <div role="cell" className="whitespace-nowrap text-right"><Model facts={facts} /></div>
      {own && <div role="cell" className="whitespace-nowrap text-right text-text"><YourValue facts={facts} onSet={onSetValuation} /></div>}
      <div role="cell" className="whitespace-nowrap text-right"><Form value={facts.form} /></div>
      {cols !== PUBLIC_COLS && (
        <div role="cell" className="whitespace-nowrap text-right">
          {own ? onList && !facts.loan && <SellButton player={player} onList={onList} />
            : state && <span className="text-small text-text-secondary">{publicState(player)}</span>}
        </div>
      )}
    </div>
  );
}

/** On someone else's squad: that he's spoken for, without who by. */
const publicState = (player: SquadPlayer) => (blocksOffers(player.active_deal) ? "Transfer pending" : "In pre-contract talks");

function PhoneRow({ facts, own, addTo, onSetValuation, onList }: {
  facts: Facts; own: boolean; addTo?: string; onSetValuation: Props["onSetValuation"]; onList: Props["onList"];
}) {
  const { player, model, form, contractEnd, yours, loan, state } = facts;
  const { editable, start, input } = useValueEditor(facts, onSetValuation);
  const bits: ReactNode[] = [
    model != null && <>Model {formatCompact(model)}</>,
    <>{model != null ? "form" : "Form"} {form == null ? "none yet" : <Form value={form} />}</>,
    // A date to act on, or on another club's squad the only place it shows.
    !facts.loanEnd && contractEnd && (!own || endsWithinYear(contractEnd))
      && <span className={endsWithinYear(contractEnd) ? "text-warning-text" : ""}>contract ends {monthYear(contractEnd)}</span>,
    !own && state && publicState(player).toLowerCase(),
  ].filter(Boolean);
  const items: MoreMenuItem[] = [];
  if (own && onList && !loan) items.push({ label: "Sell", onSelect: () => onList({ id: player.id, name: player.name }) });
  if (own && editable) items.push({ label: yours != null ? `Change your value (${formatCompact(yours)})` : "Set your value", onSelect: start });
  if (own && addTo && !facts.loanEnd && !contractEnd) items.push({ label: "Add contract", to: addTo });
  return (
    <div className="flex min-h-[58px] items-center gap-3.5 border-t border-rule px-3.5 py-1.5 tabular-nums">
      <Photo player={player} />
      <div className="min-w-0 flex-1">
        <Name facts={facts} />
        <p className={`text-small ${MUTED}`}>{bits.map((b, i) => <span key={i}>{i > 0 && ", "}{b}</span>)}</p>
      </div>
      {input ? <div className="w-24 shrink-0">{input}</div>
        : <MoreMenu items={items} label="More" triggerAriaLabel={`More for ${player.name}`} triggerClassName={`min-h-11 px-1 text-body ${LINK}`} />}
    </div>
  );
}

function PositionHeading({ label, total, min }: { label: string; total: number; min: number }) {
  return (
    <h4 className="border-t border-rule bg-surface-quiet px-3.5 py-1.5 text-small font-semibold text-text sm:px-[18px]">
      {label}{" "}
      {total < min
        ? <span className="ml-1 text-warning-text">{total} of {min} needed</span>
        : <span className={`ml-1 font-normal ${MUTED}`}>{total}</span>}
    </h4>
  );
}

// ── Loading ───────────────────────────────────────────────────────────────────

export function SquadTableSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading squad" className="bg-surface ring-1 ring-inset ring-border">
      {Array.from({ length: 9 }, (_, i) => (
        <div key={i} className="flex h-[47px] items-center border-t border-rule px-[18px] first:border-t-0">
          <div className="h-3 w-full bg-surface-inset" />
        </div>
      ))}
    </div>
  );
}

// ── Main ──────────────────────────────────────────────────────────────────────

export default function SquadTable({
  players, showContractDetails: own = false, formScores, fairValues,
  onUnlist, unlistingIds, onSetValuation, openListings, loanedIn, inPlay, onList, addContractTo,
}: Props) {
  const isTabletUp = useMediaQuery("(min-width: 768px)");
  const [chip, setChip] = useState<ChipKey>("all");
  const [sort, setSort] = useState<SquadSort>(readSquadSort);

  if (players.length === 0) return <p className={`py-8 text-center text-small ${MUTED}`}>No players in squad.</p>;

  const squad: Facts[] = players.map((player) => {
    const fair = fairValues?.[player.id];
    const contract = player.active_contract;
    const loan = loanOf(player, loanedIn);
    const isLoanedIn = !!loan && !loan.out;
    const score = formScores?.[player.id]?.score;
    return {
      player,
      contractEnd: contract?.end_date ?? (own ? null : player.contract_expiry) ?? null,
      wage: contract?.wage_weekly != null ? Number(contract.wage_weekly) : null,
      model: fair ? Number(fair.fair_value) : player.market_value != null ? Number(player.market_value) : null,
      lowConfidence: fair?.confidence === "LOW",
      yours: own && contract?.club_valuation != null ? Number(contract.club_valuation) : null,
      form: score ? score : null,
      loan: loan && `${loan.out ? "Out on loan" : "On loan"}${loan.club ? ` ${loan.out ? "at" : "from"} ${loan.club}` : ""} until ${monthYear(loan.end)}`,
      loanEnd: loan && !loan.out ? loan.end : null,
      // A player we've borrowed isn't ours to sell.
      state: isLoanedIn ? undefined : stateOf(player, inPlay, openListings?.get(player.id)),
    };
  });

  const atRisk = (f: Facts) => !f.loanEnd && endsWithinYear(f.contractEnd);
  const matches = (f: Facts) => (chip === "inplay" ? !!f.state : chip === "risk" ? atRisk(f) : true);
  const shown = squad.filter(matches);
  const playing = own
    ? shown.filter((f): f is Facts & { state: InPlay } => !!f.state).sort((a, b) => byUrgency(a.state, b.state)) : [];
  const needYou = playing.filter((f) => f.state.yourMove).length;
  const sortFacts = (f: Facts) => ({ name: f.player.name, age: f.player.age, contractEnd: f.loanEnd ?? f.contractEnd, form: f.form, model: f.model });
  const rest = shown.filter((f) => !own || !f.state).sort((a, b) => compareSquad(sort, sortFacts(a), sortFacts(b)));

  const targets: { pos: string | null; label: string; min: number }[] = [...POSITION_TARGETS, { pos: null, label: "No position", min: 0 }];
  const groups = targets
    .map((t) => ({
      ...t,
      // Everyone in the position, those in play included.
      total: squad.filter((f) => (f.player.position ?? null) === t.pos).length,
      rows: rest.filter((f) => (f.player.position ?? null) === t.pos),
    }))
    // A filter shows only what matches; the whole squad shows its gaps too.
    .filter((g) => g.rows.length > 0 || (chip === "all" && g.pos != null));

  const chips: { key: ChipKey; label: string; count: number }[] = [
    { key: "all", label: "All", count: squad.length },
    { key: "inplay", label: "In play", count: squad.filter((f) => f.state).length },
    { key: "risk", label: "Contract risk", count: squad.filter(atRisk).length },
  ].filter((c) => own || c.key === "all" || c.count > 0) as { key: ChipKey; label: string; count: number }[];
  const right = "text-right";
  const cols = own ? COLS : squad.some((f) => f.state) ? STATUS_COLS : PUBLIC_COLS;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show">
          {chips.map((c) => (
            <button key={c.key} type="button" onClick={() => setChip(c.key)} aria-pressed={chip === c.key}
              className={`min-h-11 whitespace-nowrap px-3 text-small lg:min-h-9 ${
                chip === c.key ? CHIP_ON : "bg-surface font-medium text-text ring-1 ring-inset ring-input-border hover:ring-accent"}`}>
              {c.label} {c.count}
            </button>
          ))}
        </div>
        <div className="w-full sm:w-auto">
          <MoreMenu
            menuLabel="Sort by"
            label={`Sort: ${SQUAD_SORTS.find((s) => s.key === sort)!.label}`}
            triggerClassName="min-h-11 w-full whitespace-nowrap bg-surface px-3 text-small font-semibold text-text ring-1 ring-inset ring-input-border hover:ring-accent lg:min-h-9"
            items={SQUAD_SORTS.map((s) => ({ label: s.label, checked: s.key === sort, onSelect: () => { setSort(s.key); saveSquadSort(s.key); } }))}
          />
        </div>
      </div>

      {playing.length > 0 && (
        <section aria-labelledby="squad-in-play" className="@container border border-border bg-surface">
          <h3 id="squad-in-play" className="px-3.5 pb-2.5 pt-3.5 text-section font-semibold text-text sm:px-[18px]">
            In play{" "}{needYou > 0 && <span className={`ml-1.5 text-small font-normal ${MUTED}`}>{needYou} need{needYou === 1 ? "s" : ""} you</span>}
          </h3>
          <ul>
            {playing.map((f) => (
              <InPlayRow key={f.player.id} facts={f} onUnlist={onUnlist} unlisting={!!unlistingIds?.has(f.player.id)} onList={onList} />
            ))}
          </ul>
        </section>
      )}

      {shown.length === 0 && (
        <p className={`bg-surface px-[18px] py-6 text-body ring-1 ring-inset ring-border ${MUTED}`}>
          {chip === "inplay" ? "Nobody is in play." : "No known contract ends in the next year."}
        </p>
      )}

      {groups.length > 0 && (
        <section aria-labelledby="squad-rest" className="@container border border-border bg-surface">
          <h3 id="squad-rest" className="px-3.5 pb-2.5 pt-3.5 text-section font-semibold text-text sm:px-[18px]">
            {playing.length > 0 ? "The rest of the squad" : "Squad"}
          </h3>
          {isTabletUp ? (
            <div role="table" aria-label="Squad">
              <div role="row" className={`${ROW} ${cols} pb-2 text-caption text-text-muted`}>
                <span role="columnheader" className="col-span-2 pl-[42px] @4xl:pl-[46px]">Player</span>
                <span role="columnheader">Contract ends</span>
                {own && <span role="columnheader" className="hidden text-right @4xl:block">Wage a week</span>}
                <span role="columnheader" className={right}>Model value</span>
                {own && <span role="columnheader" className={right}>Your value</span>}
                <span role="columnheader" className={right}>Form</span>
                {cols !== PUBLIC_COLS && <span role="columnheader" className="sr-only">{own ? "Action" : "Status"}</span>}
              </div>
              {groups.map((g) => (
                <div key={g.label} role="rowgroup" aria-label={g.label}>
                  <PositionHeading label={g.label} total={g.total} min={g.min} />
                  {g.rows.map((f) => (
                    <TableRow key={f.player.id} facts={f} own={own} cols={cols} addTo={addContractTo} onSetValuation={onSetValuation} onList={onList} />
                  ))}
                </div>
              ))}
            </div>
          ) : groups.map((g) => (
            <div key={g.label}>
              <PositionHeading label={g.label} total={g.total} min={g.min} />
              {g.rows.map((f) => (
                <PhoneRow key={f.player.id} facts={f} own={own} addTo={addContractTo} onSetValuation={onSetValuation} onList={onList} />
              ))}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
