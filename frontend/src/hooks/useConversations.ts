import { useQuery } from "@tanstack/react-query";

import api from "../lib/api";

/** One conversation on the Messages page. Backend: GET /conversations. */
export interface ConversationRow {
  /** "question": between colleagues, from Lite's Ask buttons. */
  kind: "enquiry" | "offer" | "deal" | "question";
  entity_id: string;
  /** The enquiry, offer or deal's own page; for a question, what it's about, if anything. */
  link: string | null;
  /** Everything this conversation covers, as "offer/{id}". */
  refs: string[];
  /** Null for an agent, a player or a question: `parties` says who it's between. */
  side: "BUYING" | "SELLING" | null;
  parties?: string | null;
  is_loan: boolean;
  player_id: string | null;
  /** The player, or what a question that isn't about one is called. */
  player_name: string;
  player_photo_url: string | null;
  /** The other club, masked by the API while a buyer is hidden. */
  club_id: string | null;
  club_name: string | null;
  club_crest_url: string | null;
  anonymous: boolean;
  status: string;
  unread: number;
  last_author: string;
  last_mine: boolean;
  last_at: string;
  last_body: string;
  /** Who could read the last message, when that isn't both clubs. */
  last_audience_label: string | null;
}

/** Prefix of both queries: reading or sending a message refreshes them. */
export const CONVERSATIONS_KEY = ["conversations"] as const;

export function useConversations() {
  return useQuery<{ total: number; items: ConversationRow[] }>({
    queryKey: [...CONVERSATIONS_KEY, "list"],
    queryFn: () => api.get("/conversations").then((r) => r.data),
    refetchInterval: 60_000,
  });
}

/** Whether this person has a Messages page: a club's people, agents and players. */
export const hasMessages = (userType: string | null | undefined, hasClub: boolean) =>
  userType === "CLUB" ? hasClub : userType === "AGENT" || userType === "PLAYER";

/** How many conversations have something new: the menu's count. A new message
 *  refreshes it at once (useWebSocket), so it's only polled slowly. */
export function useUnreadConversations(enabled: boolean): number {
  const { data } = useQuery<{ count: number }>({
    queryKey: [...CONVERSATIONS_KEY, "unread-count"],
    queryFn: () => api.get("/conversations/unread-count").then((r) => r.data),
    enabled,
    staleTime: 60_000,
    refetchInterval: 300_000,
  });
  return data?.count ?? 0;
}
