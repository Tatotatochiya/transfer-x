import { useState, type ReactNode } from "react";

import { CHIP_ON } from "../../ui/selected";
import type { LedgerInjury, LedgerSeason, LedgerStats, PlayerLedger } from "../../../types/api";
import { ClubCell, MUTED, SeasonLedger, type LedgerColumn, type LedgerRowSpec } from "./SeasonLedger";

/**
 * The profile's three tabs over one ledger (HANDOFF.md "Tab contents"):
 * Overview (column sets: Output, Passing, Defending), Career (with transfers
 * under their season) and Injuries (summary tiles, injuries under their
 * season). All figures come from GET /players/market/{id}/ledger.
 */

const n = (v: number) => v.toLocaleString("en-GB");
const per90 = (v: number, minutes: number) => (minutes > 0 ? ((v / minutes) * 90).toFixed(2) : "—");
const pct = (won: number, total: number) => (total > 0 ? `${Math.round((won / total) * 100)}%` : "—");
const rating = (r: number | null) => (r == null ? "—" : r.toFixed(2));
const appsStarts = (s: LedgerStats) => `${s.apps} (${s.starts})`;

export type StatSet = "output" | "passing" | "defending";

const APPS: LedgerColumn = { label: "Apps (starts)", phone: true, phoneLabel: "Apps" };
const MINUTES: LedgerColumn = { label: "Minutes" };
const RATING: LedgerColumn = { label: "Rating", phone: true };

const SETS: Record<StatSet, { label: string; columns: LedgerColumn[]; cells: (s: LedgerStats) => ReactNode[] }> = {
  output: {
    label: "Output",
    columns: [APPS, MINUTES, { label: "Goals", phone: true }, { label: "Assists", phone: true }, { label: "G+A per\u00a090" }, { label: "Shots per\u00a090" }, RATING],
    cells: (s) => [appsStarts(s), n(s.minutes), s.goals, s.assists, per90(s.goals + s.assists, s.minutes),
      per90(s.shots, s.minutes), rating(s.rating)],
  },
  passing: {
    label: "Passing",
    columns: [APPS, MINUTES, { label: "Key passes", phone: true }, { label: "Key passes per\u00a090" }, { label: "Pass %", phone: true }, { label: "Assists" }, RATING],
    cells: (s) => [appsStarts(s), n(s.minutes), s.key_passes, per90(s.key_passes, s.minutes),
      s.pass_accuracy == null ? "—" : `${Math.round(s.pass_accuracy)}%`, s.assists, rating(s.rating)],
  },
  defending: {
    label: "Defending",
    columns: [APPS, MINUTES, { label: "Tackles", phone: true }, { label: "Interceptions" }, { label: "Both per\u00a090" }, { label: "Duels won", phone: true }, { label: "Yellow cards", phone: true }],
    cells: (s) => [appsStarts(s), n(s.minutes), s.tackles, s.interceptions,
      per90(s.tackles + s.interceptions, s.minutes), pct(s.duels_won, s.duels_total), s.yellow_cards],
  },
};
/** Every set starts with appearances; a phone leaves out the starts. */
const both = (set: (typeof SETS)[StatSet], s: LedgerStats) => ({ cells: set.cells(s), phoneCells: [s.apps] as ReactNode[] });

const rowId = (s: LedgerSeason) => `${s.season}:${s.club}`;

function useExpanded(initial: string[]) {
  const [set, setSet] = useState(() => new Set(initial));
  return [set, (id: string) => setSet((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  })] as const;
}

// ── Overview ──────────────────────────────────────────────────────────────────

export function OverviewLedger({ ledger, statSet, onStatSet }: {
  ledger: PlayerLedger; statSet: StatSet; onStatSet: (s: StatSet) => void;
}) {
  // The current season starts open; the rest folded.
  const [expanded, toggle] = useExpanded(ledger.seasons.slice(0, 1).map(rowId));
  const set = SETS[statSet];
  const clubs = new Set(ledger.seasons.map((s) => s.club)).size;
  const rows: LedgerRowSpec[] = ledger.seasons.map((s) => ({
    id: rowId(s), season: s.label,
    club: <ClubCell name={s.club} logo={s.club_logo} loan={s.is_loan} />,
    ...both(set, s.totals),
    sub: s.competitions.length > 1 ? s.competitions.map((c) => ({
      id: `${rowId(s)}:${c.name}`, club: c.name, ...both(set, c),
    })) : undefined,
  }));
  return (
    <div className="flex flex-col gap-4">
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-2.5">
          <h2 className="text-section font-semibold text-text">Season stats</h2>
          <div className="flex gap-1.5" role="tablist" aria-label="Statistics">
            {(Object.keys(SETS) as StatSet[]).map((k) => (
              <button
                key={k}
                role="tab"
                aria-selected={statSet === k}
                onClick={() => onStatSet(k)}
                className={`min-h-11 px-2.5 text-small lg:min-h-8 ${
                  statSet === k ? CHIP_ON : "bg-surface font-semibold text-text-secondary ring-1 ring-inset ring-input-border hover:text-text"
                }`}
              >
                {SETS[k].label}
              </button>
            ))}
          </div>
        </div>
        <SeasonLedger
          caption={`Season stats: ${set.label.toLowerCase()}`} columns={set.columns} rows={rows} expanded={expanded} onToggle={toggle}
          footer={ledger.career ? { label: "Career", sub: `${clubs} club${clubs === 1 ? "" : "s"}`, ...both(set, ledger.career) } : undefined}
          empty="No club seasons on record yet."
        />
      </div>
      <RecentGames games={ledger.form.recent} />
      {ledger.internationals.length > 0 && <Internationals seasons={ledger.internationals} set={set} />}
    </div>
  );
}

function Internationals({ seasons, set }: { seasons: LedgerSeason[]; set: (typeof SETS)[StatSet] }) {
  const [expanded, toggle] = useExpanded([]);
  return (
    <details className="border-t border-rule pt-1">
      <summary className="min-h-11 cursor-pointer py-2.5 text-body font-semibold text-text-secondary">
        International ({seasons.reduce((a, s) => a + s.totals.apps, 0)} apps)
      </summary>
      <SeasonLedger
        caption={`International stats: ${set.label.toLowerCase()}`} columns={set.columns} expanded={expanded} onToggle={toggle}
        rows={seasons.map((s) => ({
          id: rowId(s), season: s.label, club: <ClubCell name={s.club} logo={s.club_logo} />, ...both(set, s.totals),
          sub: s.competitions.length > 1 ? s.competitions.map((c) => ({ id: `${rowId(s)}:${c.name}`, club: c.name, ...both(set, c) })) : undefined,
        }))}
      />
    </details>
  );
}

/** The last five games he played, oldest first; one he wasn't rated in arrives as 0 or nothing. The form score they make is in the facts above. */
function RecentGames({ games }: { games: PlayerLedger["form"]["recent"] }) {
  if (games.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-rule pt-3">
      <h3 className="text-small font-semibold text-text-secondary">Ratings, last {games.length} game{games.length === 1 ? "" : "s"}</h3>
      <ul className="flex flex-wrap gap-1.5">
        {[...games].reverse().map((g, i) => (
          <li
            key={i}
            title={`${g.opponent ?? "?"}${g.competition ? ` · ${g.competition}` : ""}${g.date ? ` · ${new Date(g.date).toLocaleDateString("en-GB")}` : ""}${g.minutes != null ? ` · ${g.minutes} min` : ""}`}
            className="bg-surface px-2 py-1 text-center ring-1 ring-border"
          >
            <span className={`block text-caption font-bold tabular-nums ${
              !g.rating ? "text-text-muted" : g.rating >= 7.5 ? "text-success-text" : g.rating >= 7 ? "text-text" : "text-warning-text"
            }`}>
              {!g.rating ? "—" : g.rating.toFixed(1)}
            </span>
            <span className="block text-caption text-text-muted">{(g.opponent ?? "?").replace(/[^A-Za-z]/g, "").slice(0, 3).toUpperCase()}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ── Career ────────────────────────────────────────────────────────────────────

export function CareerLedger({ ledger }: { ledger: PlayerLedger }) {
  const [expanded, toggle] = useExpanded([]);
  const cells = (s: LedgerStats) => [s.apps, s.starts, n(s.minutes), s.goals, s.assists];
  const placed = new Set<number>();
  const last = ledger.seasons.length - 1;
  const rows: LedgerRowSpec[] = ledger.seasons.map((s, idx) => {
    // Each move under the first row of its season.
    const moves = ledger.transfers
      .map((t, i) => ({ t, i }))
      .filter(({ t, i }) => t.season === s.season && !placed.has(i));
    moves.forEach(({ i }) => placed.add(i));
    // Moves from before the seasons on record go under the oldest one.
    const earlier = idx === last
      ? ledger.transfers.map((t, i) => ({ t, i })).filter(({ i }) => !placed.has(i) && !moves.some((m) => m.i === i))
      : [];
    return {
      id: rowId(s), season: s.label,
      club: <ClubCell name={s.club} logo={s.club_logo} loan={s.is_loan} />,
      cells: cells(s.totals),
      after: moves.length || earlier.length ? (
        <>
          {moves.map(({ t, i }) => <TransferRow key={i} move={t} />)}
          {earlier.length > 0 && (
            <p className="border-t border-rule-faint px-1 py-1.5 text-caption font-semibold text-text-secondary">
              Earlier moves
            </p>
          )}
          {earlier.map(({ t, i }) => <TransferRow key={i} move={t} />)}
        </>
      ) : undefined,
    };
  });
  const fees = ledger.transfers.filter((t) => t.fee && /\d/.test(t.fee)).length;
  return (
    <SeasonLedger
      caption="Career"
      columns={[{ label: "Apps", phone: true }, { label: "Starts" }, { label: "Minutes" }, { label: "Goals", phone: true }, { label: "Assists", phone: true }]}
      rows={rows} expanded={expanded} onToggle={toggle}
      footer={ledger.career ? {
        label: "Career",
        sub: `${ledger.transfers.length} move${ledger.transfers.length === 1 ? "" : "s"}${fees ? `, ${fees} fee${fees === 1 ? "" : "s"}` : ""}`,
        cells: cells(ledger.career),
      } : undefined}
      empty="No club seasons on record yet."
    />
  );
}

function TransferRow({ move }: { move: PlayerLedger["transfers"][number] }) {
  const loan = (move.type ?? "").toLowerCase() === "loan";
  const known = move.fee && move.fee.toLowerCase() !== "n/a";
  return (
    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 border-t border-rule-faint px-1 py-2 text-small text-text-secondary">
      <span className="min-w-[68px] whitespace-nowrap font-semibold tabular-nums text-text">
        {move.date ? new Date(move.date).toLocaleDateString("en-GB", { month: "short", year: "numeric" }) : "—"}
      </span>
      <span className={`px-2 py-0.5 text-caption font-semibold ${loan ? "bg-warning-bg text-warning-text" : "bg-accent-bg text-accent"}`}>
        {loan ? "Loan" : "Transfer"}
      </span>
      <span className="min-w-0">
        {move.from ?? "Unknown club"} to{" "}
        <span className="font-semibold text-text">{move.to ?? "unknown club"}</span>
      </span>
      <span className={`ml-auto font-semibold tabular-nums ${known ? "text-success-text" : "text-text-muted"}`}>
        {loan ? "" : known ? move.fee : "Undisclosed"}
      </span>
    </div>
  );
}

// ── Injuries ──────────────────────────────────────────────────────────────────

export function InjuriesLedger({ ledger }: { ledger: PlayerLedger }) {
  const injuries = ledger.injuries;
  const seasons = ledger.seasons;
  const covered = new Set(seasons.map((s) => s.season));
  const periods = (injuries?.periods ?? []).filter((p) => covered.has(p.season));
  // Open the latest season with an injury that cost games.
  const firstHurt = seasons.find((s) => periods.some((p) => p.season === s.season && (p.games_missed ?? 0) > 0));
  const [expanded, toggle] = useExpanded(firstHurt ? [rowId(firstHurt)] : []);
  if (!injuries) return <p className="text-small text-text-muted">Sign in to see his injury record.</p>;

  // One season can have two rows (a mid-season move); injuries go on the first.
  const seen = new Set<string>();
  const rows: LedgerRowSpec[] = seasons.map((s) => {
    const first = !seen.has(s.season);
    seen.add(s.season);
    const by = first ? injuries.by_season[s.season] : undefined;
    const own = first ? periods.filter((p) => p.season === s.season) : [];
    const unrecorded = by?.recorded === false;
    return {
      id: rowId(s), season: s.label,
      club: <ClubCell name={s.club} logo={s.club_logo} loan={s.is_loan} />,
      cells: [
        by?.injuries ? by.injuries : MUTED,
        unrecorded ? NOT_RECORDED : by?.games_missed ? <MissedCell games={by.games_missed} /> : MUTED,
        unrecorded ? NOT_RECORDED : by?.availability == null ? MUTED : <AvailCell pct={by.availability} />,
        unrecorded ? NOT_RECORDED : by?.longest ? games(by.longest) : MUTED,
        <span className="text-text-secondary">{s.totals.apps}</span>,
      ],
      sub: own.length ? own.map((p, i) => ({
        id: `${rowId(s)}:${i}`,
        season: p.end ? `${day(p.start)} to ${day(p.end)}` : `From ${day(p.start)}`,
        club: <InjuryName injury={p} />,
        cells: ["", p.games_missed == null ? NOT_RECORDED : p.games_missed || "—", "", "", ""],
      })) : undefined,
    };
  });

  const total = periods.length;
  const missed = periods.reduce((a, p) => a + (p.games_missed ?? 0), 0);
  const last = [...periods].sort((a, b) => b.start.localeCompare(a.start))[0];
  const longest = [...periods].sort((a, b) => (b.games_missed ?? 0) - (a.games_missed ?? 0))[0];
  const known = seasons.map((s) => injuries.by_season[s.season]).filter((b) => b?.availability != null);
  const since = seasons.length ? seasons[seasons.length - 1].label : null;
  const anyUnrecorded = seasons.some((s) => injuries.by_season[s.season]?.recorded === false);
  return (
    <div className="flex flex-col gap-3.5">
      <div className="grid grid-cols-2 gap-px bg-rule ring-1 ring-border sm:grid-cols-4">
        <Tile label="Injuries" value={String(total)} sub={since ? `Since ${since}` : ""} />
        <Tile label="Games missed" value={String(missed)} sub={seasons.length ? `About ${Math.round(missed / new Set(seasons.map((s) => s.season)).size)} per season` : ""} />
        <Tile label="Last injury" value={last ? new Date(last.start).toLocaleDateString("en-GB", { month: "short", year: "numeric" }) : "—"}
          sub={last ? `${last.type ?? "Injury"}${last.games_missed ? `, ${games(last.games_missed)}` : ""}` : "None on record"} />
        <Tile label="Longest" value={longest?.games_missed ? games(longest.games_missed) : "—"} warn={!!longest?.games_missed && longest.games_missed >= 10}
          sub={longest?.games_missed ? `${longest.type ?? "Injury"}, ${new Date(longest.start).getFullYear()}` : ""} />
      </div>
      <SeasonLedger
        caption="Injuries by season"
        columns={[{ label: "Injuries", phone: true }, { label: "Games missed", phone: true }, { label: "Available", phone: true }, { label: "Longest" }, { label: "Apps" }]}
        rows={rows}
        expanded={expanded} onToggle={toggle}
        footer={{
          label: "Career", sub: since ? `Since ${since}` : undefined,
          cells: [total || MUTED, missed ? <MissedCell games={missed} /> : MUTED,
            known.length ? <AvailCell pct={Math.round(known.reduce((a, b) => a + (b!.availability ?? 0), 0) / known.length)} /> : MUTED,
            longest?.games_missed ? games(longest.games_missed) : MUTED, ledger.career?.apps ?? 0],
        }}
        empty="No club seasons on record yet."
      />
      <p className="text-small text-text-muted">
        Availability is the share of his clubs&rsquo; matches he wasn&rsquo;t missing through injury, where the match count is known.
        From API-Football&rsquo;s public injury records; this isn&rsquo;t medical data.
      </p>
      {anyUnrecorded && (
        <p className="text-small text-text-muted">
          n/a: API-Football doesn&rsquo;t record matches missed in League One or League Two, so those seasons
          show his injuries but no games missed or availability.
        </p>
      )}
    </div>
  );
}

const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const games = (n: number) => `${n} game${n === 1 ? "" : "s"}`;
const NOT_RECORDED = <span className="text-text-muted" title="Not recorded in this league">n/a</span>;

function Tile({ label, value, sub, warn }: { label: string; value: string; sub: string; warn?: boolean }) {
  return (
    <div className="bg-surface px-3 py-2.5">
      <p className="text-caption font-semibold text-text-secondary">{label}</p>
      <p className={`text-section font-bold tabular-nums ${warn ? "text-warning-text" : "text-text"}`}>{value}</p>
      <p className="text-small text-text-muted">{sub}</p>
    </div>
  );
}

function MissedCell({ games }: { games: number }) {
  return <span className={games >= 10 ? "font-semibold text-warning-text" : ""}>{games}</span>;
}

function AvailCell({ pct }: { pct: number }) {
  return <span className={pct >= 90 ? "text-success-text" : pct >= 75 ? "text-text" : "text-warning-text"}>{pct}%</span>;
}

function InjuryName({ injury }: { injury: LedgerInjury }) {
  return (
    <span className={injury.severe ? "font-semibold text-warning-text" : ""}>
      {injury.type ?? "Injury"}
    </span>
  );
}
