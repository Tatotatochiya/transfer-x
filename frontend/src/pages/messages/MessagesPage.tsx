import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import ConversationPanel, { type ConversationContext } from "../../components/conversation/ConversationPanel";
import Direction from "../../components/transfer/Direction";
import ClubLink from "../../components/ui/ClubLink";
import EmptyState from "../../components/ui/EmptyState";
import FallbackImage from "../../components/ui/FallbackImage";
import PageHeader from "../../components/ui/PageHeader";
import PlayerLink from "../../components/ui/PlayerLink";
import SegmentedControl from "../../components/ui/SegmentedControl";
import Spinner from "../../components/ui/Spinner";
import { useConversations, type ConversationRow } from "../../hooks/useConversations";

/**
 * Every conversation the club is in, newest first (product ADR 0008): one row
 * a transfer, with its last message and what's new. From 1024px the open one
 * sits beside the list; below that it takes the page, with a way back.
 * Transfers stays the place for what to do next.
 */

type Show = "all" | "unread" | "buying" | "selling";
const KIND_CONTEXT: Record<string, (id: string) => ConversationContext> = {
  enquiry: (id) => ({ enquiryId: id }),
  offer: (id) => ({ offerId: id }),
  deal: (id) => ({ dealId: id }),
};

const fold = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").replace(/ø/gi, "o").toLowerCase();

/** "14:32" today, "12 Dec" this year, "12 Dec 2025" before it. */
function when(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString("en-GB", {
    day: "numeric", month: "short", ...(d.getFullYear() !== now.getFullYear() && { year: "numeric" }),
  });
}

function Row({ row, open, search }: { row: ConversationRow; open: boolean; search: string }) {
  const isNew = row.unread > 0;
  return (
    <Link
      to={{ pathname: `/messages/${row.kind}/${row.entity_id}`, search }}
      aria-current={open ? "true" : undefined}
      className={`relative flex gap-3 px-4 py-3 no-underline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent ${
        open ? "bg-accent-bg before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:bg-accent" : "hover:bg-surface-inset"
      }`}
    >
      <FallbackImage src={row.player_photo_url} name={row.player_name} sizeClass="h-10 w-10 text-caption" colorClass="bg-surface-inset text-text-muted" />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-2">
          <span className={`truncate text-body text-text ${isNew ? "font-bold" : "font-semibold"}`}>{row.player_name}</span>
          <span className="shrink-0 text-small text-text-muted">{when(row.last_at)}</span>
        </span>
        <span className="mt-0.5 block"><Direction side={row.side} club={row.club_name} loan={row.is_loan} /></span>
        <span className="mt-1 flex items-center justify-between gap-2">
          <span className={`min-w-0 truncate text-small ${isNew ? "font-semibold text-text" : "text-text-secondary"}`}>
            {/* The line above names the other club already. */}
            {row.last_author !== row.club_name && `${row.last_author}: `}{row.last_body}
          </span>
          {/* Grey: news, not something waiting on you. */}
          {isNew && (
            <span className="shrink-0 bg-text-secondary px-1.5 text-caption font-bold text-surface tabular-nums">{row.unread} new</span>
          )}
        </span>
        <span className="mt-1 block text-small text-text-muted">
          {row.status}
          {row.last_audience_label && <> · {row.last_audience_label}</>}
        </span>
      </span>
    </Link>
  );
}

function OpenConversation({ kind, id, row, search }: { kind: string; id: string; row?: ConversationRow; search: string }) {
  const target = row ?? { kind, link: `/${kind === "enquiry" ? "enquiries" : `${kind}s`}/${id}` };
  return (
    <section aria-label={row ? `Messages about ${row.player_name}` : "Messages"}>
      <Link to={{ pathname: "/messages", search }} className="mb-3 inline-flex min-h-11 items-center text-body font-semibold text-accent lg:hidden">
        ← All messages
      </Link>
      <div className="bg-surface ring-1 ring-border">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-rule px-4 py-3">
          {row && (
            <div className="min-w-0">
              <h2 className="text-section font-bold text-text">
                <PlayerLink id={row.player_id} name={row.player_name} photoUrl={row.player_photo_url} size="md" />
              </h2>
              <p className="mt-1 flex flex-wrap items-center gap-x-3 text-small text-text-muted">
                <Direction side={row.side} club={row.club_name} loan={row.is_loan}
                  clubNode={<ClubLink id={row.club_id} name={row.club_name} />} />
                <span>{row.status}</span>
              </p>
              {row.anonymous && row.side === "BUYING" && (
                <p className="mt-1 text-small text-text-muted">You're anonymous here: they see only your league.</p>
              )}
            </div>
          )}
          <Link to={target.link} className="inline-flex min-h-11 items-center text-body font-semibold text-accent lg:min-h-0">
            Open the {target.kind} →
          </Link>
        </div>
        <div className="p-4">
          <ConversationPanel key={`${kind}/${id}`} context={KIND_CONTEXT[kind](id)} />
        </div>
      </div>
    </section>
  );
}

export default function MessagesPage() {
  const { kind, id } = useParams();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const { data, isLoading, isError } = useConversations();
  const show = (params.get("show") as Show) || "all";
  const search = params.toString();

  const open = kind && id && KIND_CONTEXT[kind] ? { kind, id } : null;
  const ref = open && `${open.kind}/${open.id}`;
  const items = data?.items ?? [];
  const isOpen = (r: ConversationRow) => !!ref && r.refs.includes(ref);
  const openRow = items.find(isOpen);

  const wanted = fold(q.trim());
  const shown = items.filter((r) =>
    // The open one stays listed: showing it is what made it read.
    (show === "all" || (show === "unread" ? r.unread > 0 || isOpen(r) : r.side === show.toUpperCase()))
    && (!wanted || fold(`${r.player_name} ${r.club_name ?? ""}`).includes(wanted)));
  const unread = items.filter((r) => r.unread > 0).length;

  return (
    <div>
      <div className={open ? "hidden lg:block" : ""}>
        <PageHeader title="Messages" subtitle="What you and other clubs have said about each player." />
      </div>
      {isLoading ? (
        <div className="flex justify-center py-16"><Spinner size="lg" /></div>
      ) : isError ? (
        <EmptyState title="Couldn't load your messages" body="Try again in a moment." />
      ) : items.length === 0 && !open ? (
        <EmptyState
          title="No messages yet"
          body="Ask a club about a player, or write on an offer or deal, and the conversation is kept here."
          action={{ label: "Browse players", to: "/players/market" }}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[380px_minmax(0,1fr)] lg:items-start">
          <div className={`flex min-w-0 flex-col gap-3 ${open ? "hidden lg:flex" : ""}`}>
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search a player or club"
              aria-label="Search a player or club"
              className="min-h-11 w-full bg-surface px-3 py-1.5 text-input text-text ring-1 ring-input-border focus:outline-none focus:ring-accent lg:min-h-9 lg:text-body"
            />
            <SegmentedControl
              ariaLabel="Which messages"
              idPrefix="messages"
              size="md"
              active={show}
              onChange={(k) => setParams(k === "all" ? {} : { show: k }, { replace: true })}
              items={[
                { key: "all", label: "All" },
                { key: "unread", label: "Unread", badge: unread, badgeLabel: "with new messages" },
                { key: "buying", label: "Buying" },
                { key: "selling", label: "Selling" },
              ]}
            />
            <div role="tabpanel" id={`messages-panel-${show}`} aria-labelledby={`messages-tab-${show}`}>
              {shown.length === 0 ? (
                <p className="py-6 text-center text-body text-text-secondary">
                  {wanted ? "Nothing matches your search." : show === "unread" ? "You've read everything." : `No messages on players you're ${show}.`}
                </p>
              ) : (
                <ul className="divide-y divide-rule-faint bg-surface ring-1 ring-border lg:max-h-[calc(100vh-300px)] lg:min-h-64 lg:overflow-y-auto">
                  {shown.map((r) => <li key={r.refs[0]}><Row row={r} open={isOpen(r)} search={search} /></li>)}
                </ul>
              )}
              {data && data.total > items.length && (
                <p className="mt-2 text-small text-text-muted">The {items.length} most recent of {data.total}. Older ones are on each transfer.</p>
              )}
            </div>
          </div>
          {open ? (
            <OpenConversation kind={open.kind} id={open.id} row={openRow} search={search} />
          ) : (
            <p className="hidden py-16 text-center text-body text-text-secondary lg:block">Choose a conversation to read it.</p>
          )}
        </div>
      )}
    </div>
  );
}
