import { useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { PlayerRowData } from "../../lib/playerRow";
import type { PlayerDetail } from "../../types/api";
import { useCompare } from "../../context/CompareContext";
import AddToShortlistButton from "../scouting/AddToShortlistButton";
import ClubLink from "../ui/ClubLink";
import FallbackImage from "../ui/FallbackImage";
import PlayerLink from "../ui/PlayerLink";
import { Tag } from "../ui/TimeTag";
import CompareButton from "./CompareButton";
import FormBadge from "./FormBadge";

/** Fetches the player's page ahead of a click. */
export function usePrefetchPlayer(id: string): () => void {
  const queryClient = useQueryClient();
  return () => {
    queryClient.prefetchQuery({
      queryKey: ["players", "market", id],
      queryFn: () => api.get<PlayerDetail>(`/players/market/${id}`).then((r) => r.data),
      staleTime: 60_000,
    });
  };
}

/** "£31M asking" over "161% over model". */
export function PriceLines({ price }: { price: PlayerRowData["price"] }) {
  if (!price.main && !price.note) return null;
  return (
    <div className="flex min-w-0 flex-wrap items-baseline gap-x-2" title={price.title}>
      {price.main && (
        <span className="whitespace-nowrap">
          <span className="text-section font-semibold tabular-nums text-text">{price.main}</span>
          {price.unit && <span className="text-small text-text-muted"> {price.unit}</span>}
        </span>
      )}
      {price.note && <span className={`text-small tabular-nums ${price.note.colour}`}>{price.note.text}</span>}
    </div>
  );
}

/** The photo, or his initials on plain grey: position is written, not coloured. */
export function PlayerPhoto({ row }: { row: PlayerRowData }) {
  return <FallbackImage src={row.photoUrl} name={row.name} sizeClass="h-9 w-9 text-caption" colorClass="bg-surface-inset text-text-secondary" />;
}

/**
 * One player (app-refresh 7): who he is on top, what he'd cost bottom left,
 * his form bottom right under a tag when he's listed.
 *
 * "card" is a tile in the grid; "row" is the same content in a ruled list.
 * All of it opens the player, through his name's link stretched over the
 * card. Compare and Shortlist sit above that link: always there on a phone or
 * a tablet, on hover and keyboard focus with a mouse from 1024px.
 */
export default function PlayerCard({ row, layout = "card" }: { row: PlayerRowData; layout?: "card" | "row" }) {
  const { has } = useCompare();
  const comparing = has(row.id);
  const prefetch = usePrefetchPlayer(row.id);
  const card = layout === "card";

  return (
    <div
      onMouseEnter={prefetch}
      className={`group relative flex h-full flex-col justify-between ${
        card ? "gap-3.5 p-3.5 ring-1 hover:ring-accent" : "gap-1 px-3.5 py-3 hover:bg-surface-inset"
      } ${comparing ? `bg-accent-bg ${card ? "ring-accent" : ""}` : `bg-surface ${card ? "ring-border" : ""}`}`}
    >
      <div className="flex min-w-0 gap-2.5">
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
          {/* A long club name gives way; his age never does. */}
          <p className="flex min-w-0 text-small text-text-secondary">
            {/* Only a card has the room for a second link; `relative` lifts it over the first. */}
            {card && row.club
              ? <ClubLink id={row.clubId} worldTeamId={row.worldTeamId} name={row.club} className="relative truncate" />
              : <span className="truncate">{row.club ?? "Free agent"}</span>}
            {row.age != null && <span className="shrink-0 whitespace-pre">, {row.age}</span>}
          </p>
          {row.why && row.why.length > 0 && <p className="text-small text-text-muted">{row.why.join(" · ")}</p>}
        </div>
        <div
          className={`relative -mr-2.5 -mt-2 flex h-11 shrink-0 bg-inherit lg:h-8 lg:[@media(hover:hover)]:absolute lg:[@media(hover:hover)]:right-1 lg:[@media(hover:hover)]:top-1 lg:[@media(hover:hover)]:m-0 ${
            comparing
              ? ""
              : "lg:[@media(hover:hover)]:opacity-0 lg:[@media(hover:hover)]:group-hover:opacity-100 lg:[@media(hover:hover)]:group-focus-within:opacity-100 lg:[@media(hover:hover)]:has-[[aria-expanded=true]]:opacity-100"
          }`}
        >
          <CompareButton playerId={row.id} name={row.name} />
          <AddToShortlistButton playerId={row.id} size="plain" label={`Shortlist ${row.name}`} />
        </div>
      </div>

      <div className={`flex items-end justify-between gap-2 ${card ? "" : "pl-[46px]"}`}>
        <PriceLines price={row.price} />
        <div className="ml-auto flex shrink-0 flex-col items-end gap-1">
          {row.tag && <Tag tone="act">{row.tag}</Tag>}
          {row.form != null && <FormBadge score={row.form} />}
        </div>
      </div>
    </div>
  );
}
