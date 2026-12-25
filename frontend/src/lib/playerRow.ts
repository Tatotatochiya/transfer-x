import type { FairValueSignal, NLPlayerSearchResult, Player } from "../types/api";
import type { PlayerPosition } from "../types/enums";
import { askingPrice, listPrice, type ListPrice, type PriceViewer } from "./playerPrice";
import { formatCompactCurrency } from "./utils";

/** What Browse players shows about one player, however it lays him out. */
export interface PlayerRowData {
  id: string;
  name: string;
  position: PlayerPosition | null;
  photoUrl?: string | null;
  /** Null for a free agent. */
  club: string | null;
  clubId?: string | null;
  worldTeamId?: string | null;
  age: number | null;
  nationality: string | null;
  /** The tag, when he's listed: a loan-only listing isn't a sale. */
  tag: "For sale" | "For loan" | null;
  price: ListPrice;
  form: number | null;
  /** Why an AI search matched him, one phrase per filter. */
  why?: string[];
}

/** `signal`: null when he has no model value, undefined when that isn't known. */
export function rowFromPlayer(
  player: Player,
  signal: FairValueSignal | null | undefined,
  form: number | null | undefined,
  viewer: PriceViewer,
): PlayerRowData {
  const asking = askingPrice(player, signal);
  return {
    id: player.id,
    name: player.name,
    position: player.position ?? null,
    photoUrl: player.photo_url,
    club: player.current_club?.name ?? player.world_team?.name ?? player.team_name ?? null,
    clubId: player.current_club?.id,
    worldTeamId: player.world_team?.id,
    age: player.age ?? null,
    nationality: player.nationality ?? null,
    tag: !player.open_to_offers ? null : player.listed_for === "LOAN" ? "For loan" : "For sale",
    price: listPrice({
      freeAgent: player.status === "FREE_AGENT",
      asking,
      // `listed_for` is only sent to someone who may see the listing, so
      // without it a missing price means "not shown", not "none".
      listedWithoutPrice: player.open_to_offers && player.listed_for != null && asking == null,
      signal,
      viewer,
    }),
    form: form ?? null,
  };
}

/** An AI search result. It carries one price and what that price is, not the model's own value beside it. */
export function rowFromSearchResult(r: NLPlayerSearchResult, viewer: PriceViewer): PlayerRowData {
  const amount = r.price != null ? formatCompactCurrency(r.price) : null;
  const muted = "text-text-muted";
  const price: ListPrice =
    r.price_basis === "free agent" ? { main: "Free", unit: null, note: null }
    : r.price_basis === "listed" ? { main: amount, unit: "asking", note: null }
    : r.open_to_offers ? {
        main: viewer === "buyer" ? "Make an offer" : "Open to offers", unit: null,
        note: { text: amount ? `${amount} model` : "No model value", colour: muted },
      }
    : amount ? { main: amount, unit: "model", note: null }
    : { main: null, unit: null, note: { text: "No model value", colour: muted } };
  return {
    id: r.player_id,
    name: r.name,
    position: (r.position as PlayerPosition | null) ?? null,
    club: r.current_club,
    age: r.age,
    nationality: r.nationality,
    tag: r.open_to_offers ? "For sale" : null,
    price,
    form: r.form_score,
    why: r.why,
  };
}
