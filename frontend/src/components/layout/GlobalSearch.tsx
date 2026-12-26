import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import api from "../../lib/api";
import Modal from "../ui/Modal";
import type { Club, ClubPublic, Player } from "../../types/api";
import { useAIStatus, useAsk } from "../../hooks/useAssistant";
import { useAuth } from "../../hooks/useAuth";
import { getApiError } from "../../lib/utils";
import FallbackImage from "../ui/FallbackImage";
import AIText from "../ai/AIText";
import Icon from "./Icon";

interface SearchResults {
  players: Player[];
  clubs: ClubPublic[];
}

function useDebounce<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

const positionColour: Record<string, string> = {
  GK:  "bg-pos-gk-bg text-pos-gk-text",
  DEF: "bg-pos-def-bg text-pos-def-text",
  MID: "bg-pos-mid-bg text-pos-mid-text",
  FWD: "bg-pos-fwd-bg text-pos-fwd-text",
};

export default function GlobalSearch() {
  const { hasClub } = useAuth();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const debouncedQ = useDebounce(query, 280);

  // Ctrl+K / ⌘K to open. Escape-to-close is now Modal's job.
  useEffect(() => {
    function handler(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setOpen((o) => !o);
      }
    }
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, []);

  // Focus input when opened
  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 50);
    } else {
      setQuery("");
    }
  }, [open]);

  const { data, isFetching } = useQuery<SearchResults>({
    queryKey: ["search", debouncedQ],
    queryFn: () => api.get<SearchResults>("/search", { params: { q: debouncedQ } }).then((r) => r.data),
    enabled: debouncedQ.length >= 2,
    staleTime: 10_000,
  });

  function go(path: string) {
    setOpen(false);
    navigate(path);
  }

  const hasResults = (data?.players.length ?? 0) + (data?.clubs.length ?? 0) > 0;

  // Ask TransferEx: a question about the club's own data, answered by the
  // assistant from what this user may already see. Club members only.
  const { data: aiStatus } = useAIStatus();
  const { data: myClub } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
    enabled: open && hasClub,
    retry: false,
  });
  const ask = useAsk();
  const canAsk = !!aiStatus?.available && !!myClub && query.trim().length >= 3;
  const { reset: resetAsk } = ask;
  useEffect(() => {
    if (!open) resetAsk();
  }, [open, resetAsk]);
  function runAsk() {
    if (canAsk) ask.mutate(query.trim());
  }

  return (
    <>
      {/* Trigger button in header */}
      <button
        onClick={() => setOpen(true)}
        aria-label="Search"
        className="flex min-h-11 lg:min-h-0 items-center justify-center gap-2 rounded-lg bg-surface px-3 py-1.5 text-body text-text-muted ring-1 ring-input-border hover:ring-accent hover:text-text transition-colors"
      >
        <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 105 11a6 6 0 0012 0z" />
        </svg>
        <span className="hidden sm:inline">Search…</span>
        <kbd className="hidden sm:inline rounded bg-surface-inset px-1.5 py-0.5 text-caption font-mono text-text-muted">⌘K</kbd>
      </button>

      <Modal open={open} onClose={() => setOpen(false)} size="xl" className="overflow-hidden">
        {/* Input */}
        <div className="flex items-center gap-3 border-b border-rule px-4 py-3">
          <svg className="h-4 w-4 shrink-0 text-text-muted" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 105 11a6 6 0 0012 0z" />
          </svg>
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                if (data?.players.length) {
                  go(`/players/market/${data.players[0].id}`);
                } else if (data?.clubs.length) {
                  go(`/clubs/${data.clubs[0].id}`);
                } else {
                  runAsk();
                }
              }
            }}
            placeholder={aiStatus?.available && myClub ? "Search players and clubs, or ask a question…" : "Search players and clubs…"}
            className="flex-1 bg-transparent text-input lg:text-body text-text placeholder:text-text-muted focus:outline-none"
          />
          {isFetching && (
            <svg className="h-4 w-4 animate-spin text-text-muted" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
            </svg>
          )}
          <kbd className="rounded bg-surface-inset px-1.5 py-0.5 text-caption font-mono text-text-muted">Esc</kbd>
        </div>

        {/* Results */}
        <div className="max-h-[400px] overflow-y-auto">
          {/* Ask TransferEx */}
          {canAsk && !ask.data && (
            <button
              onClick={runAsk}
              disabled={ask.isPending}
              className="flex w-full items-center gap-3 border-b border-rule px-4 py-3 text-left hover:bg-surface-inset transition-colors"
            >
              <Icon name="search" className="h-4 w-4 shrink-0 text-text-muted" />
              <span className="min-w-0 flex-1 truncate text-small text-text">
                {ask.isPending ? "Asking…" : <>Ask TransferEx: <span className="font-medium">“{query.trim()}”</span></>}
              </span>
              {!hasResults && (
                <kbd className="rounded bg-surface-inset px-1.5 py-0.5 text-caption font-mono text-text-muted">Enter</kbd>
              )}
            </button>
          )}
          {ask.isError && (
            <p className="border-b border-rule px-4 py-3 text-body text-danger-text">{getApiError(ask.error, "Could not answer just now.")}</p>
          )}
          {ask.data && (
            <div className="border-b border-rule px-4 py-3">
              <p className="text-caption font-semibold text-text-muted">{ask.data.proposal ? "Ready to check" : "Answer · written by AI"}</p>
              <p className="mt-1 text-body leading-snug text-text"><AIText>{ask.data.answer}</AIText></p>
              {ask.data.proposal && (
                // Checked on the server; opens the form filled in. Nothing is sent from here.
                <button
                  onClick={() => go(ask.data!.proposal!.card_path)}
                  className="mt-2 rounded-lg bg-accent px-3 py-1.5 text-caption font-semibold text-on-accent hover:bg-accent-hover"
                >
                  Check and send →
                </button>
              )}
              {ask.data.links.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {ask.data.links.map((l) => (
                    <button
                      key={l.path}
                      onClick={() => go(l.path)}
                      className="rounded-lg bg-accent-bg px-2.5 py-1 text-caption font-semibold text-accent ring-1 ring-accent-ring hover:ring-accent"
                    >
                      {l.label} →
                    </button>
                  ))}
                </div>
              )}
              <div className="mt-2 flex items-center gap-3">
                {/* Tables, follow-ups and export live on the Ask page. */}
                <button onClick={() => go(`/ask?q=${encodeURIComponent(debouncedQ)}`)} className="text-small font-semibold text-accent hover:underline">
                  Open in Ask TransferEx →
                </button>
                <button onClick={() => ask.reset()} className="text-small text-text-muted hover:text-text">Ask something else</button>
              </div>
            </div>
          )}

          {debouncedQ.length < 2 && (
            <p className="px-4 py-8 text-center text-small text-text-muted">Type at least 2 characters to search</p>
          )}

          {debouncedQ.length >= 2 && !isFetching && !hasResults && !canAsk && !ask.data && (
            <p className="px-4 py-8 text-center text-small text-text-muted">No results for "{debouncedQ}"</p>
          )}

          {/* Players */}
          {(data?.players.length ?? 0) > 0 && (
            <div>
              <p className="px-4 pt-3 pb-1 text-caption font-semibold text-text-secondary">Players</p>
              {data!.players.map((p) => (
                <button
                  key={p.id}
                  onClick={() => go(`/players/market/${p.id}`)}
                  className="flex w-full items-center gap-3 px-4 py-2.5 hover:bg-surface-inset transition-colors text-left"
                >
                  <FallbackImage src={p.photo_url} name={p.name} sizeClass="h-8 w-8 text-caption" colorClass="bg-surface-inset text-text-muted" className={p.photo_url ? "ring-1 ring-border" : ""} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body font-medium text-text">{p.name}</p>
                    <p className="text-small text-text-muted truncate">
                      {p.current_club?.name ?? p.world_team?.name ?? p.team_name ?? "Free Agent"}
                    </p>
                  </div>
                  {p.position && (
                    <span className={`shrink-0 rounded px-1.5 py-0.5 text-caption font-bold ${positionColour[p.position] ?? "bg-surface-inset text-text-muted"}`}>
                      {p.position}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}

          {/* Clubs */}
          {(data?.clubs.length ?? 0) > 0 && (
            <div>
              <p className="px-4 pt-3 pb-1 text-caption font-semibold text-text-secondary">Clubs</p>
              {data!.clubs.map((c) => (
                <button
                  key={c.id}
                  onClick={() => go(`/clubs/${c.id}`)}
                  className="flex w-full items-center gap-3 px-4 py-2.5 hover:bg-surface-inset transition-colors text-left"
                >
                  <FallbackImage src={c.crest_url} name={c.name} kind="club" sizeClass="h-8 w-8 text-small" colorClass="bg-surface-inset text-text-muted" />
                  <div className="min-w-0">
                    <p className="truncate text-body font-medium text-text">{c.name}</p>
                    <p className="text-small text-text-muted truncate">
                      {[c.league_name, c.country].filter(Boolean).join(" · ")}
                    </p>
                  </div>
                </button>
              ))}
            </div>
          )}

          <div className="h-2" />
        </div>
      </Modal>
    </>
  );
}
