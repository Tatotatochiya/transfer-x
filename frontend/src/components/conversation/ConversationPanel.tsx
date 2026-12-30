import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { formatDateTime, getApiError } from "../../lib/utils";
import { CONVERSATIONS_KEY } from "../../hooks/useConversations";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useAuthStore } from "../../store/auth";
import { DraftButton, useDraftTracking } from "../ai/DraftButton";
import type { DealParticipant, DraftKind } from "../../types/api";
import Button from "../ui/Button";
import Spinner from "../ui/Spinner";

/**
 * One conversation per transfer (product ADR 0008): the enquiry, offers,
 * deal and agent thread between the two clubs about one player, in order.
 * Backend: app/conversation. Each message says who can read it.
 */

type Audience = "both_clubs" | "deal_everyone" | "our_club" | "with_agent"
  // An agent's or a player's, and a question between colleagues.
  | "with_club" | "with_player" | "with_my_agent" | "colleagues";

// Named on the button, so a private note can't go out by mistake (review R-08).
const SEND_LABEL: Record<Audience, string> = {
  both_clubs: "Send to both clubs",
  deal_everyone: "Send to both clubs, the agent and the player",
  our_club: "Send to your club only",
  with_agent: "Send to your club and the agent",
  with_club: "Send to the buying club only",
  with_player: "Send to the player only",
  with_my_agent: "Send to your agent only",
  colleagues: "Send",
};

interface Message {
  id: string;
  source: "enquiry" | "offer" | "deal" | "agent" | "question";
  audience: Audience;
  audience_label: string;
  author: string;
  /** This person wrote it. */
  mine: boolean;
  /** Their club did. */
  ours?: boolean;
  body: string;
  created_at: string;
  context: string;
}

interface Conversation {
  /** Messages from others since this person last marked it read. */
  unread?: number;
  messages: Message[];
  can_post_to: { key: Audience; label: string }[];
  /** What a new message attaches to now: picks the AI draft. */
  live?: { offer_id: string | null; enquiry_id: string | null; deal_id: string | null };
}

/** A non-message row in the timeline, e.g. "Countered at £20M" on an offer. */
export interface TimelineRow {
  id: string;
  created_at: string;
  text: string;
}

export type ConversationContext = { offerId?: string; dealId?: string; enquiryId?: string; questionId?: string };

function params(ctx: ConversationContext) {
  return {
    ...(ctx.offerId && { offer_id: ctx.offerId }),
    ...(ctx.dealId && { deal_id: ctx.dealId }),
    ...(ctx.enquiryId && { enquiry_id: ctx.enquiryId }),
    ...(ctx.questionId && { question_id: ctx.questionId }),
  };
}

const fetchConversation = (ctx: ConversationContext) =>
  api.get<Conversation>("/conversation", { params: params(ctx) }).then((r) => r.data);

/**
 * How many messages on this transfer are new to the viewer, for a Messages
 * tab's badge. Shares the panel's query, so it costs nothing once the panel
 * has loaded, and drops to 0 when the panel is shown (it marks it read).
 */
export function useConversationUnread(context: ConversationContext, enabled = true): number {
  const { data } = useQuery<Conversation>({
    queryKey: ["conversation", params(context)],
    queryFn: () => fetchConversation(context),
    refetchInterval: 30_000,
    enabled,
  });
  return data?.unread ?? 0;
}

// An unsent message survives the panel remounting: the transfer pages draw
// different trees either side of 1024px (tabs below, a rail above), so
// rotating an iPad used to lose it. Per tab only (sessionStorage).
const draftKey = (ctx: ConversationContext) => `conversation-draft:${JSON.stringify(params(ctx))}`;

// Who they last chose to write to on this transfer: asked once, not every time.
const audienceKey = (ctx: ConversationContext) => `conversation-audience:${JSON.stringify(params(ctx))}`;

function readDraft(key: string): string {
  try { return sessionStorage.getItem(key) ?? ""; } catch { return ""; }
}

function writeDraft(key: string, value: string) {
  try {
    if (value) sessionStorage.setItem(key, value);
    else sessionStorage.removeItem(key);
  } catch { /* storage unavailable: the draft lives only in this panel */ }
}

export default function ConversationPanel({
  context, compact = false, timeline = [], placeholder = "Write a message…",
}: {
  context: ConversationContext;
  compact?: boolean;
  /** Events to show between the messages, in time order. */
  timeline?: TimelineRow[];
  placeholder?: string;
}) {
  const qc = useQueryClient();
  const { can } = useClubCapabilities();
  // An agent or a player: the API has already limited what they see and where they can write.
  const userType = useAuthStore((s) => s.user?.user_type);
  const inClub = userType !== "AGENT" && userType !== "PLAYER";
  const key = ["conversation", params(context)];
  const { data, isLoading, isError } = useQuery<Conversation>({
    queryKey: key,
    queryFn: () => fetchConversation(context),
    refetchInterval: 30_000,
  });
  // Shown means seen: mark it read, and clear the badge at once.
  const unread = data?.unread ?? 0;
  useEffect(() => {
    if (unread === 0) return;
    qc.setQueryData<Conversation>(key, (c) => (c ? { ...c, unread: 0 } : c));
    api.post("/conversation/read", null, { params: params(context) }).then(() => {
      // The Messages page and the menu, and the alerts that announced them.
      void qc.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    }).catch(() => { /* the badge comes back next refresh */ });
  }, [unread]); // eslint-disable-line react-hooks/exhaustive-deps
  // Opens at the newest message, and follows new ones as they come.
  const listRef = useRef<HTMLDivElement>(null);
  const count = (data?.messages.length ?? 0) + timeline.length;
  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [count]);
  const storageKey = draftKey(context);
  const [body, setBodyState] = useState(() => readDraft(storageKey));
  const setBody = (value: string) => { setBodyState(value); writeDraft(storageKey, value); };
  const [audience, setAudience] = useState<Audience | null>(() => (readDraft(audienceKey(context)) || null) as Audience | null);
  const [mentions, setMentions] = useState<string[]>([]);
  const live = data?.live;
  // The AI draft that fits where the message will go (ADR 0006: it drafts,
  // the user edits and sends).
  const draft: { kind: DraftKind; id: string; channel?: string } | null =
    !inClub ? null
      : audience === "deal_everyone" && live?.deal_id ? { kind: "deal_message", id: live.deal_id, channel: "SHARED" }
      : audience === "our_club" && live?.deal_id ? { kind: "deal_message", id: live.deal_id, channel: "CLUB_ONLY" }
      : audience === "both_clubs" && live?.offer_id ? { kind: "counter_note", id: live.offer_id }
      : audience === "both_clubs" && live?.enquiry_id ? { kind: "enquiry_reply", id: live.enquiry_id }
      : null;
  const tracking = {
    deal_message: useDraftTracking("deal_message", live?.deal_id ?? ""),
    counter_note: useDraftTracking("counter_note", live?.offer_id ?? ""),
    enquiry_reply: useDraftTracking("enquiry_reply", live?.enquiry_id ?? ""),
  };
  // @mentions: only on deal messages everyone can read.
  const mentionable = audience === "deal_everyone" && !!live?.deal_id;
  const { data: participants = [] } = useQuery<DealParticipant[]>({
    queryKey: ["deals", live?.deal_id, "participants"],
    queryFn: () => api.get<DealParticipant[]>(`/deals/${live!.deal_id}/participants`).then((r) => r.data),
    enabled: mentionable,
  });
  // With one audience there's nothing to choose. With several, nothing is
  // chosen for them, and a choice that's no longer offered is dropped.
  useEffect(() => {
    if (!data || data.can_post_to.some((o) => o.key === audience)) return;
    const next = data.can_post_to.length === 1 ? data.can_post_to[0].key : null;
    if (next !== audience) setAudience(next);
  }, [data, audience]);

  const send = useMutation({
    mutationFn: () => api.post<Conversation>("/conversation", {
      ...params(context), audience, body, ...(mentionable && mentions.length > 0 && { mentioned_user_ids: mentions }),
    }).then((r) => r.data),
    onSuccess: (fresh) => {
      if (draft) tracking[draft.kind].sent(body);
      setBody("");
      setMentions([]);
      qc.setQueryData(key, fresh);
      void qc.invalidateQueries({ queryKey: ["board"] });
      void qc.invalidateQueries({ queryKey: CONVERSATIONS_KEY });
    },
  });

  if (isLoading) return <div className="flex justify-center py-6"><Spinner /></div>;
  if (isError || !data) return <p className="text-small text-text-muted">Couldn't load the conversation.</p>;

  // Writing needs the market permission before a deal, and the deal permission after.
  const writeCap = audience === "both_clubs" ? "MARKET_WRITE" : "DEAL_WRITE";
  const canWrite = data.can_post_to.length > 0 && (!inClub || audience === "colleagues" || can(writeCap));
  const selected = data.can_post_to.find((o) => o.key === audience);

  return (
    <div data-conversation className="space-y-3">
      <div ref={listRef} className={`space-y-2.5 overflow-y-auto ${compact ? "max-h-[50vh]" : "max-h-[60vh]"}`}>
        {data.messages.length === 0 && timeline.length === 0 && <p className="text-small text-text-muted">Nothing said yet.</p>}
        {[...data.messages.map((m) => ({ at: m.created_at, m })), ...timeline.map((e) => ({ at: e.created_at, e }))]
          .sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime())
          .map((row) => "e" in row && row.e ? (
          <div key={`t:${row.e.id}`} className="flex items-center gap-3 py-0.5">
            <div className="h-px flex-1 bg-rule" />
            <span className="text-small text-text-muted">{row.e.text} · {formatDateTime(row.e.created_at)}</span>
            <div className="h-px flex-1 bg-rule" />
          </div>
        ) : "m" in row && row.m ? ((m) => {
          // Our club's side on the right; within the club, only your own.
          const right = m.mine || (!!m.ours && m.audience !== "our_club");
          return (
          <div key={`${m.source}:${m.id}`} className={`flex ${right ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[85%] rounded-xl px-3.5 py-2 text-small ${
                m.audience === "our_club" ? "bg-warning-bg ring-1 ring-warning-ring"
                  : right ? "bg-accent-bg" : "bg-surface-inset"
              } text-text`}
            >
              <p className="whitespace-pre-wrap">{m.body}</p>
              <p className={`mt-1 text-small ${right ? "text-text-secondary" : "text-text-muted"}`}>
                {m.author} · {formatDateTime(m.created_at)}{m.audience !== "colleagues" && <> · {m.context}</>}
                {m.audience !== "both_clubs" && m.audience !== "colleagues" && <> · <span className="font-semibold">{m.audience_label}</span></>}
              </p>
            </div>
          </div>
          );
        })(row.m) : null)}
      </div>

      {canWrite ? (
        <form
          className="space-y-2 border-t border-rule-faint pt-3"
          onSubmit={(e) => { e.preventDefault(); if (body.trim() && audience) send.mutate(); }}
        >
          <textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            rows={2}
            maxLength={4000}
            placeholder={placeholder}
            aria-label="Message"
            className="w-full resize-y rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-2 focus:ring-accent"
          />
          {mentionable && participants.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-small text-text-muted">Mention:</span>
              {participants.map((p) => {
                const on = mentions.includes(p.user_id);
                return (
                  <button key={p.user_id} type="button" aria-pressed={on}
                    onClick={() => setMentions((ms) => (on ? ms.filter((x) => x !== p.user_id) : [...ms, p.user_id]))}
                    className={`inline-flex min-h-11 lg:min-h-0 items-center px-2.5 py-0.5 text-caption ring-1 ${on ? "bg-accent-bg text-accent ring-accent-ring" : "text-text-secondary ring-border"}`}>
                    @{p.label}
                  </button>
                );
              })}
            </div>
          )}
          {send.isError && <p className="text-body text-danger-text">{getApiError(send.error)}</p>}
          {draft && (
            <DraftButton kind={draft.kind} id={draft.id} channel={draft.channel} current={body} onDraft={setBody}
              onDrafted={tracking[draft.kind].drafted} />
          )}
          <div className="flex flex-wrap items-center justify-between gap-2">
            {data.can_post_to.length > 1 ? (
              <label className="flex min-w-0 max-w-full flex-wrap items-center gap-x-2 gap-y-1 text-caption text-text-secondary">
                Who can read it
                <select
                  value={audience ?? ""}
                  onChange={(e) => {
                    setAudience(e.target.value as Audience);
                    writeDraft(audienceKey(context), e.target.value);
                  }}
                  className="min-h-11 min-w-0 max-w-full lg:min-h-0 rounded-lg bg-surface px-2 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border"
                >
                  <option value="" disabled>Choose who</option>
                  {data.can_post_to.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
                </select>
              </label>
            ) : (
              <span className="text-small text-text-muted">{selected?.label} can read this</span>
            )}
            {/* Outlined: the page's status card has the one solid button. */}
            <Button type="submit" variant="secondary" size="sm" className="min-h-11 lg:min-h-0" disabled={!body.trim() || !audience || send.isPending}>
              {send.isPending ? "Sending…" : audience ? SEND_LABEL[audience] : "Send"}
            </Button>
          </div>
        </form>
      ) : (
        data.can_post_to.length === 0 && (
          <p className="border-t border-rule-faint pt-3 text-small text-text-muted">Nothing is open on this transfer, so it can't take new messages.</p>
        )
      )}
    </div>
  );
}
