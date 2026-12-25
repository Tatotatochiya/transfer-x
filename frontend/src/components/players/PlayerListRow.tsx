import { Link } from "react-router-dom";
import type { FairValueSignal } from "../../types/api";
import type { PlayerRowData } from "../../lib/playerRow";
import { formatCompact, formatCompactCurrency } from "../../lib/utils";
import { useCompare } from "../../context/CompareContext";
import AddToShortlistButton from "../scouting/AddToShortlistButton";
import { buttonClasses } from "../ui/Button";
import ClubLink from "../ui/ClubLink";
import PlayerLink from "../ui/PlayerLink";
import { Tag } from "../ui/TimeTag";
import CompareButton from "./CompareButton";
import FormBadge from "./FormBadge";
import { PlayerPhoto, PriceLines, usePrefetchPlayer } from "./PlayerCard";

/**
 * A row of the list view where there's room for columns: the card's content,
 * plus his nationality, last fee and wage. Opens the player like the card.
 */
export default function PlayerListRow({ row, wage, lastTransfer, canAct = true }: {
  row: PlayerRowData;
  wage?: number | null;
  lastTransfer?: FairValueSignal["last_transfer"];
  /** Hides Make offer from viewers who can't make one (agents, players, signed out). */
  canAct?: boolean;
}) {
  const { has } = useCompare();
  const prefetch = usePrefetchPlayer(row.id);

  return (
    <div
      onMouseEnter={prefetch}
      className={`relative flex items-center gap-4 px-3.5 py-3 hover:bg-surface-inset ${has(row.id) ? "bg-accent-bg" : ""}`}
    >
      <div className="flex min-w-0 flex-1 items-center gap-2.5">
        <PlayerPhoto row={row} />
        <div className="min-w-0 flex-1">
          <p className="flex min-w-0 items-baseline gap-1.5">
            <PlayerLink
              id={row.id}
              name={row.name}
              title={row.name}
              className="truncate text-body font-semibold text-text after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-offset-[-2px] focus-visible:after:outline-accent"
            />
            {row.position && <span className="shrink-0 text-small text-text-muted">{row.position}</span>}
          </p>
          <p className="truncate text-small text-text-secondary">
            {row.club ? <ClubLink id={row.clubId} worldTeamId={row.worldTeamId} name={row.club} className="relative" /> : "Free agent"}
            {[row.age, row.nationality].filter((x) => x != null).map((x) => `, ${x}`).join("")}
          </p>
        </div>
      </div>

      <div className="w-[156px] shrink-0">
        <PriceLines price={row.price} />
        {lastTransfer && (
          <p className="truncate text-small text-text-muted" title={`${lastTransfer.from ?? "?"} to ${lastTransfer.to ?? "?"}`}>
            Last fee {formatCompactCurrency(lastTransfer.fee_gbp)}, {new Date(lastTransfer.date).getFullYear()}
          </p>
        )}
        {wage != null && <p className="text-small tabular-nums text-text-muted">{formatCompact(wage)} a week</p>}
      </div>

      <div className="flex w-[88px] shrink-0 flex-col items-start gap-1">
        {row.tag && <Tag tone="act">{row.tag}</Tag>}
        {row.form != null && <FormBadge score={row.form} />}
      </div>

      <div className="relative -mr-2 flex shrink-0 items-center">
        {/* In a narrow list the button gives way: it only opens his page, as the row does. */}
        {canAct && (
          <Link to={`/players/market/${row.id}`} className={`${buttonClasses("secondary", "sm")} mr-1 hidden whitespace-nowrap @2xl:inline-flex`}>
            Make offer
          </Link>
        )}
        <CompareButton playerId={row.id} name={row.name} />
        <AddToShortlistButton playerId={row.id} size="plain" label={`Shortlist ${row.name}`} />
      </div>
    </div>
  );
}
