import type { ReactNode } from "react";

import type { PlayerDetail, PlayerLedger } from "../../types/api";
import { formatCompactIn, formatDate } from "../../lib/utils";
import { monthYear } from "./ledger/FactsStrip";

const SYMBOL: Record<string, string> = { EUR: "€", USD: "$" };
const SOURCE: Record<string, string> = { TRANSFERMARKT: "Transfermarkt", ETV: "Estimated", MANUAL: "Club", CAPOLOGY: "Capology" };
const money = (v: number | string, currency?: string | null) => formatCompactIn(SYMBOL[currency ?? ""] ?? "£", Number(v));
const join = (...parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join(", ") || undefined;

interface Row {
  label: string;
  /** Null when it isn't known; `missing` then says so. */
  value: ReactNode | null;
  missing: string;
  sub?: string;
}

/**
 * What's on record about him (app-refresh 8.1): one line each, and words
 * where there's nothing, so a gap never reads as a figure of nought.
 * `sale` is what his listing says, when no panel is saying it already.
 */
export default function OnRecordCard({ player, ledger, isMyPlayer, signedIn, sale }: {
  player: PlayerDetail;
  ledger: PlayerLedger | undefined;
  isMyPlayer: boolean;
  signedIn: boolean;
  sale?: string | null;
}) {
  const fee = ledger?.last_transfer ?? null;
  const move = ledger?.last_move ?? null;
  const contract = player.active_contract;
  const ownWage = isMyPlayer && contract?.wage_weekly != null;
  const wage = ownWage ? contract!.wage_weekly : player.wage_weekly;
  const fromTo = (m: { from: string | null; to: string | null }) => (m.from && m.to ? `${m.from} to ${m.to}` : m.to ? `To ${m.to}` : null);
  const members = (words: string) => (signedIn ? words : "Sign in to see");

  const rows: Row[] = [
    ...(sale ? [{ label: "Listed", value: sale, missing: "" }] : []),
    {
      label: "Last transfer", missing: "No fee known",
      value: fee ? money(fee.fee_gbp) : null,
      sub: fee ? join(fromTo(fee), monthYear(fee.date), fee.source) : undefined,
    },
    {
      label: "Last TransferEx move", missing: members("None known"),
      value: move ? monthYear(move.date) : null,
      sub: move ? fromTo(move) ?? undefined : undefined,
    },
    {
      label: "Wage", missing: "Not public",
      value: wage != null ? `${money(wage, ownWage ? null : player.wage_currency)} a week` : null,
      sub: wage == null ? undefined : ownWage ? "From his contract" : `${SOURCE[player.wage_source ?? ""] ?? "Public"} estimate`,
    },
    {
      label: "Release clause", missing: members("None known"),
      value: contract?.release_clause != null ? money(contract.release_clause) : null,
    },
    {
      label: "Market value", missing: "Not known",
      value: player.market_value != null ? money(player.market_value, player.market_value_currency) : null,
      sub: player.market_value != null
        ? join(SOURCE[player.valuation_source ?? ""], player.valuation_as_of && monthYear(player.valuation_as_of)) : undefined,
    },
    {
      label: "Born", missing: "Not known",
      value: player.birth_date ? formatDate(player.birth_date) : null,
      sub: join(player.birth_place, player.birth_country),
    },
    ...(isMyPlayer && contract?.start_date
      ? [{ label: "Contract began", value: monthYear(contract.start_date), missing: "" }] : []),
  ];

  return (
    <section aria-labelledby="on-record" className="@container bg-surface p-4 ring-1 ring-border sm:p-5">
      <h2 id="on-record" className="text-section font-semibold text-text">On record</h2>
      <dl className="mt-1 divide-y divide-rule-faint @lg:mt-3 @lg:grid @lg:grid-cols-3 @lg:gap-x-5 @lg:gap-y-4 @lg:divide-y-0">
        {rows.map((r) => (
          <div key={r.label} className="flex flex-wrap justify-between gap-x-2 py-2.5 last:pb-0 @lg:block @lg:py-0">
            <dt className="text-body text-text @lg:text-small @lg:text-text-secondary">{r.label}</dt>
            <dd className={`text-body ${r.value != null ? "font-semibold tabular-nums text-text" : "font-medium text-text-secondary"}`}>{r.value ?? r.missing}</dd>
            {r.sub && <dd className="w-full text-right text-caption text-text-muted @lg:text-left">{r.sub}</dd>}
          </div>
        ))}
      </dl>
    </section>
  );
}
