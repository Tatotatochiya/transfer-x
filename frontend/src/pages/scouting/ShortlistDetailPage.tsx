import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { FairValueSignal, Feasibility, Player, Shortlist } from "../../types/api";
import { ShortlistReviewPanel } from "../../components/ai/ShortlistReviewPanel";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import ResponsiveTable, { type ResponsiveColumn } from "../../components/ui/ResponsiveTable";
import Spinner from "../../components/ui/Spinner";
import { positionVariant } from "../../lib/badges";
import { formatCompactIn, getApiError } from "../../lib/utils";
import { useConfirm } from "../../context/ConfirmContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useFeasibilityBatch } from "../../hooks/useFeasibility";
import { FEASIBILITY_BAND, feasibilityText } from "../../lib/feasibility";
import type { PlayerPosition } from "../../types/enums";
import type { ShortlistItem } from "../../types/api";
import FallbackImage from "../../components/ui/FallbackImage";

/** A public market value in its own currency (Transfermarkt's are in EUR). */
function marketValue(v: number | string, currency: string | null | undefined): string {
  const sym = currency === "EUR" ? "€" : currency === "USD" ? "$" : "£";
  const n = Number(v);
  return formatCompactIn(sym, n);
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

// ── Add player form ───────────────────────────────────────────────────────────

function AddPlayerForm({
  shortlistId,
  onDone,
}: {
  shortlistId: string;
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [query, setQuery]           = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [priority, setPriority]     = useState("3");
  const [notes, setNotes]           = useState("");
  const [error, setError]           = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const debouncedQ = useDebounce(query, 280);

  const { data: searchData, isFetching } = useQuery<{ players: Player[] }>({
    queryKey: ["shortlist-player-search", debouncedQ],
    queryFn: () =>
      api.get<{ players: Player[] }>("/search", { params: { q: debouncedQ } }).then((r) => r.data),
    enabled: debouncedQ.length >= 2 && !selectedId,
    staleTime: 10_000,
  });

  const mutation = useMutation({
    mutationFn: (body: object) =>
      api.post(`/scouting/shortlists/${shortlistId}/items`, body).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scouting", "shortlists", shortlistId] });
      onDone();
    },
    onError: (err: unknown) => setError(getApiError(err, "Failed to add player.")),
  });

  function selectPlayer(p: Player) {
    setSelectedId(p.id);
    setQuery(p.name);
    setDropdownOpen(false);
  }

  function handleQueryChange(e: React.ChangeEvent<HTMLInputElement>) {
    setQuery(e.target.value);
    setSelectedId(null);
    setDropdownOpen(true);
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedId) { setError("Select a player from the search results."); return; }
    mutation.mutate({ player_id: selectedId, priority: parseInt(priority), notes: notes.trim() || undefined });
  }

  const players = searchData?.players ?? [];

  return (
    <div className="rounded-xl bg-surface-inset px-4 py-4 ring-1 ring-border mb-6">
      <p className="mb-3 text-caption font-semibold text-text-secondary">Add player</p>
      <form onSubmit={handleSubmit} className="space-y-3">
        {/* Player search */}
        <div className="relative">
          <label className="mb-1 block text-caption text-text-muted">Player</label>
          <div className="relative">
            <svg className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M17 11A6 6 0 105 11a6 6 0 0012 0z" />
            </svg>
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={handleQueryChange}
              onFocus={() => setDropdownOpen(true)}
              placeholder="Search by name…"
              autoComplete="off"
              className="w-full rounded-lg bg-surface pl-8 pr-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
            />
            {isFetching && (
              <svg className="absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 animate-spin text-text-muted" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
            )}
          </div>

          {/* Dropdown */}
          {dropdownOpen && !selectedId && players.length > 0 && (
            <div className="absolute z-20 mt-1 w-full rounded-lg bg-surface ring-1 ring-border shadow-xl overflow-hidden">
              {players.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onMouseDown={() => selectPlayer(p)}
                  className="flex w-full items-center gap-3 px-3 py-2.5 hover:bg-surface-inset transition-colors text-left"
                >
                  <FallbackImage src={p.photo_url} name={p.name} sizeClass="h-7 w-7 text-caption" colorClass="bg-surface-inset text-text-muted" className={p.photo_url ? "ring-1 ring-border" : ""} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body font-medium text-text">{p.name}</p>
                    <p className="text-small text-text-muted truncate">
                      {p.current_club?.name ?? p.team_name ?? "Free Agent"}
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
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="mb-1 block text-caption text-text-muted">Priority (1–5)</label>
            <input
              type="number"
              min="1"
              max="5"
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
            />
          </div>
          <div>
            <label className="mb-1 block text-caption text-text-muted">Notes (optional)</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Any notes…"
              className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
            />
          </div>
        </div>

        {error && <p className="text-small text-danger-text">{error}</p>}
        <div className="flex gap-2">
          <Button type="submit" variant="primary" size="sm" loading={mutation.isPending}
            disabled={!selectedId}>
            Add
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={onDone}>Cancel</Button>
        </div>
      </form>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function ShortlistDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { can } = useClubCapabilities();
  const canWrite = can("SCOUTING_WRITE");
  const [adding, setAdding] = useState(false);

  const { data: shortlist, isLoading, isError } = useQuery<Shortlist>({
    queryKey: ["scouting", "shortlists", id],
    queryFn: () =>
      api.get<Shortlist>(`/scouting/shortlists/${id}`).then((r) => r.data),
    enabled: !!id,
  });

  const playerIds = shortlist?.items.map((item) => item.player_id) ?? [];
  const { data: fairValues = {} } = useQuery<Record<string, FairValueSignal>>({
    queryKey: ["valuation", "batch", playerIds.slice().sort().join(",")],
    queryFn: () =>
      api
        .get<{ valuations: Record<string, FairValueSignal> }>("/valuation/players", {
          params: { ids: playerIds.join(",") },
        })
        .then((r) => r.data.valuations)
        .catch(() => ({})),
    enabled: playerIds.length > 0,
    staleTime: 300_000,
  });

  const { data: feasibility = {} } = useFeasibilityBatch(playerIds);

  const removeMutation = useMutation({
    mutationFn: (playerId: string) =>
      api
        .delete(`/scouting/shortlists/${id}/items/${playerId}`)
        .then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["scouting", "shortlists", id],
      });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ playerId, body }: { playerId: string; body: { priority?: number; notes?: string } }) =>
      api.patch(`/scouting/shortlists/${id}/items/${playerId}`, body).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["scouting", "shortlists", id],
      });
    },
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Spinner size="lg" />
      </div>
    );
  }

  if (isError || !shortlist) {
    return (
      <div className="rounded-xl bg-danger-bg px-5 py-4 text-small text-danger-text ring-1 ring-danger-border">
        Shortlist not found.{" "}
        <button onClick={() => navigate(-1)} className="underline">
          Go back
        </button>
      </div>
    );
  }

  return (
    <div>
      <button
        onClick={() => navigate("/scouting/shortlists")}
        className="mb-6 flex items-center gap-1.5 text-body text-text-muted hover:text-text transition-colors"
      >
        ← Back to shortlists
      </button>

      <PageHeader
        title={shortlist.name}
        subtitle={
          shortlist.description ??
          `${shortlist.items.length} ${shortlist.items.length === 1 ? "player" : "players"}`
        }
        actions={
          !adding && canWrite && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              + Add player
            </Button>
          )
        }
      />

      {adding && id && (
        <AddPlayerForm shortlistId={id} onDone={() => setAdding(false)} />
      )}

      {!adding && shortlist.items.length > 0 && id && (
        <ShortlistReviewPanel shortlistId={id} itemCount={shortlist.items.length} />
      )}

      {shortlist.items.length === 0 && !adding && (
        <EmptyState
          title="No players yet"
          body="Add players to start building your shortlist."
        />
      )}

      {shortlist.items.length > 0 && (
        <ShortlistItemsTable
          items={shortlist.items.slice().sort((a, b) => a.priority - b.priority)}
          fairValues={fairValues}
          feasibility={feasibility}
          onOpenPlayer={(playerId) => navigate(`/players/market/${playerId}`)}
          onUpdate={canWrite ? (playerId, body) => updateMutation.mutate({ playerId, body }) : undefined}
          onRemove={canWrite ? async (item) => {
            if (
              await confirm({
                message: `Remove ${item.player?.name ?? "player"} from this shortlist?`,
                confirmLabel: "Remove",
                variant: "danger",
              })
            ) {
              removeMutation.mutate(item.player_id);
            }
          } : undefined}
        />
      )}
    </div>
  );
}

// ── Items table ───────────────────────────────────────────────────────────────

const PRIORITY_DOT_CLS: Record<number, string> = {
  1: "bg-success-bg text-success-text",
  2: "bg-accent-bg text-accent",
};

function statusLabel(item: ShortlistItem): string {
  if (!item.player) return "—";
  if (item.player.status === "EXTERNAL") {
    return item.player.team_name ? `External · ${item.player.team_name}` : "External";
  }
  if (item.player.status === "FREE_AGENT") return "Free agent";
  if (item.player.status === "CONTRACTED") return "Contracted";
  if (item.player.team_name) return `External · ${item.player.team_name}`;
  return item.player.status ?? "—";
}

function InlineNotesCell({
  item,
  onSave,
}: {
  item: ShortlistItem;
  onSave?: (notes: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(item.notes ?? "");

  useEffect(() => {
    if (!editing) setDraft(item.notes ?? "");
  }, [item.notes, editing]);

  const playerName = item.player?.name ?? "player";

  if (!onSave) {
    return (
      <span className="block max-w-[220px] truncate text-small text-text-muted">
        {item.notes || "—"}
      </span>
    );
  }

  if (editing) {
    const commit = () => {
      setEditing(false);
      const trimmed = draft.trim();
      if (trimmed !== (item.notes ?? "")) {
        onSave(trimmed);
      }
    };
    return (
      <input
        type="text"
        value={draft}
        autoFocus
        aria-label={`Notes for ${playerName}`}
        placeholder="Add a note…"
        onClick={(e) => e.stopPropagation()}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit();
          } else if (e.key === "Escape") {
            setDraft(item.notes ?? "");
            setEditing(false);
          }
        }}
        className="w-full min-w-[160px] max-w-[240px] rounded-md bg-surface px-2 py-1 text-small text-text ring-1 ring-accent focus:outline-none"
      />
    );
  }

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        setDraft(item.notes ?? "");
        setEditing(true);
      }}
      title={item.notes ? `${item.notes} (click to edit)` : "Add note"}
      aria-label={`Edit notes for ${playerName}`}
      className={`block max-w-[220px] truncate rounded px-1.5 py-0.5 text-left text-small transition-colors hover:bg-surface-inset hover:text-text ${
        item.notes ? "text-text-secondary" : "text-text-muted"
      }`}
    >
      {item.notes || "+ Add note"}
    </button>
  );
}

function PriorityBadgeControl({
  item,
  onSave,
}: {
  item: ShortlistItem;
  onSave?: (priority: number) => void;
}) {
  const pillCls = `inline-flex h-6 w-6 items-center justify-center text-caption font-bold ${
    PRIORITY_DOT_CLS[item.priority] ?? "bg-surface-inset text-text-muted"
  }`;

  if (!onSave) {
    return <span className={pillCls}>{item.priority}</span>;
  }

  return (
    <select
      aria-label={`Priority for ${item.player?.name ?? "player"}`}
      value={item.priority}
      onClick={(e) => e.stopPropagation()}
      onChange={(e) => onSave(Number(e.target.value))}
      className={`h-7 cursor-pointer px-2 text-center text-caption font-bold ring-1 ring-input-border focus:outline-none focus:ring-accent ${
        PRIORITY_DOT_CLS[item.priority] ?? "bg-surface-inset text-text-muted"
      }`}
    >
      {[1, 2, 3, 4, 5].map((p) => (
        <option key={p} value={p}>
          {p}
        </option>
      ))}
    </select>
  );
}

function ShortlistItemsTable({
  items, fairValues, feasibility, onOpenPlayer, onUpdate, onRemove,
}: {
  items: ShortlistItem[];
  fairValues: Record<string, FairValueSignal>;
  feasibility: Record<string, Feasibility>;
  onOpenPlayer: (playerId: string) => void;
  onUpdate?: (playerId: string, body: { priority?: number; notes?: string }) => void;
  onRemove?: (item: ShortlistItem) => void;
}) {
  const columns: ResponsiveColumn<ShortlistItem>[] = [
    { key: "player", header: "Player", priority: 1, render: (item) => (
      <>
        <button
          onClick={() => onOpenPlayer(item.player_id)}
          className="text-left font-medium text-text hover:text-accent transition-colors"
        >
          {item.player?.name ?? "Unknown"}
        </button>
        {/* On a tablet the table has no room for the column. */}
        {feasibility[item.player_id] && (
          <p className="text-small text-text-muted lg:hidden">
            Can we sign him?{" "}
            <span className={`font-semibold ${feasibilityText(feasibility[item.player_id].band)}`}>
              {FEASIBILITY_BAND[feasibility[item.player_id].band]}
            </span>
          </p>
        )}
      </>
    ) },
    { key: "position", header: "Position", priority: 3, render: (item) =>
      item.player?.position ? (
        <Badge variant={positionVariant(item.player.position as PlayerPosition)}>
          {item.player.position}
        </Badge>
      ) : (
        <span className="text-text-muted">—</span>
      ) },
    { key: "status", header: "Status", priority: 4, render: (item) => (
      <span className="text-small text-text-muted">{statusLabel(item)}</span>
    ) },
    { key: "value", header: "Market Value", priority: 2, className: "text-right", render: (item) => {
      const fv = fairValues[item.player_id]?.fair_value;
      if (item.player?.market_value != null) {
        return (
          <span className="text-body font-semibold text-text-secondary tabular-nums">
            {marketValue(item.player.market_value, item.player.market_value_currency)}
          </span>
        );
      }
      if (fv != null) {
        return (
          <span className="text-body text-text-muted tabular-nums" title="Model valuation">
            {formatCompactIn("£", Number(fv))}
            <span className="ml-1 text-caption">model</span>
          </span>
        );
      }
      return <span className="text-text-muted font-normal">—</span>;
    } },
    { key: "feasibility", header: "Can we sign him?", priority: 3, className: "hidden lg:table-cell", render: (item) => {
      const f = feasibility[item.player_id];
      if (!f) return <span className="text-text-muted">—</span>;
      return (
        <div className="max-w-[240px]">
          <p className={`text-body font-semibold ${feasibilityText(f.band)}`}>{FEASIBILITY_BAND[f.band]}</p>
          <p className="text-small text-text-muted">{f.parts[0]?.reason}</p>
        </div>
      );
    } },
    { key: "priority", header: "Priority", priority: 5, className: "text-center", render: (item) => (
      <PriorityBadgeControl
        item={item}
        onSave={onUpdate ? (priority) => onUpdate(item.player_id, { priority }) : undefined}
      />
    ) },
    { key: "notes", header: "Notes", priority: 6, render: (item) => (
      <InlineNotesCell
        item={item}
        onSave={onUpdate ? (notes) => onUpdate(item.player_id, { notes }) : undefined}
      />
    ) },
    ...(onRemove ? [{ key: "actions", header: "", className: "text-right", render: (item: ShortlistItem) => (
      <button
        onClick={(e) => { e.stopPropagation(); onRemove(item); }}
        className="text-small text-text-muted hover:text-danger-text transition-colors"
      >
        Remove
      </button>
    ) }] : []),
  ];

  return (
    <ResponsiveTable
      columns={columns}
      rows={items}
      rowKey={(item) => item.id}
      renderCard={(item) => (
        <div className="px-4 py-3">
          <div className="flex items-center justify-between gap-3">
            <button
              onClick={() => onOpenPlayer(item.player_id)}
              className="text-body font-semibold text-text hover:text-accent transition-colors"
            >
              {item.player?.name ?? "Unknown"}
            </button>
            <PriorityBadgeControl
              item={item}
              onSave={onUpdate ? (priority) => onUpdate(item.player_id, { priority }) : undefined}
            />
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-small text-text-muted">
            {item.player?.position && (
              <Badge variant={positionVariant(item.player.position as PlayerPosition)}>
                {item.player.position}
              </Badge>
            )}
            <span>{statusLabel(item)}</span>
            {item.player?.market_value != null ? (
              <span>{marketValue(item.player.market_value, item.player.market_value_currency)}</span>
            ) : fairValues[item.player_id]?.fair_value != null ? (
              <span title="Model valuation">
                {formatCompactIn("£", Number(fairValues[item.player_id].fair_value))} model
              </span>
            ) : null}
          </div>
          {feasibility[item.player_id] && (
            <p className="mt-1.5 text-small text-text-muted">
              Can we sign him?{" "}
              <span className={`font-semibold ${feasibilityText(feasibility[item.player_id].band)}`}>
                {FEASIBILITY_BAND[feasibility[item.player_id].band]}
              </span>
              . {feasibility[item.player_id].parts[0]?.reason}.
            </p>
          )}
          <div className="mt-1.5">
            <InlineNotesCell
              item={item}
              onSave={onUpdate ? (notes) => onUpdate(item.player_id, { notes }) : undefined}
            />
          </div>
          {onRemove && (
            <button
              onClick={() => onRemove(item)}
              className="mt-2 text-small text-text-muted hover:text-danger-text transition-colors"
            >
              Remove
            </button>
          )}
        </div>
      )}
    />
  );
}
