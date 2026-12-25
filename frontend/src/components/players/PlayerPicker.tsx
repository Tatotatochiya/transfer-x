import { useId, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type { Player } from "../../types/api";
import { useDebounced } from "../lite/ActionCard";
import FallbackImage from "../ui/FallbackImage";

/** Find one player by name and pick him, for the compare page. */
export default function PlayerPicker({ label, excludeId, onPick }: {
  label: string;
  excludeId?: string | null;
  onPick: (id: string) => void;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const term = useDebounced(text.trim());
  const { data, isFetching } = useQuery<{ players: Player[] }>({
    queryKey: ["search", term],
    queryFn: () => api.get<{ players: Player[] }>("/search", { params: { q: term } }).then((r) => r.data),
    enabled: term.length >= 2,
    staleTime: 10_000,
  });
  const matches = (data?.players ?? []).filter((p) => p.id !== excludeId);

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-body font-semibold text-text-secondary">{label}</label>
      <input
        id={id}
        type="search"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Search by name"
        autoComplete="off"
        className="min-h-11 w-full rounded-lg bg-surface px-3 py-2.5 text-input text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent lg:text-body"
      />
      {term.length >= 2 && (
        <ul aria-label="Matching players" className="mt-1.5 max-h-72 overflow-y-auto rounded-lg bg-surface ring-1 ring-border">
          {matches.length === 0 && (
            <li className="px-3 py-3 text-small text-text-muted">{isFetching ? "Searching…" : "No player matches."}</li>
          )}
          {matches.map((p) => (
            <li key={p.id} className="border-t border-rule-faint first:border-t-0">
              <button type="button" onClick={() => onPick(p.id)}
                className="flex min-h-12 w-full items-center gap-3 px-3 py-2 text-left hover:bg-surface-inset">
                <FallbackImage src={p.photo_url} name={p.name} sizeClass="h-8 w-8 text-caption" colorClass="bg-surface-inset text-text-muted" />
                <span className="min-w-0">
                  <span className="block truncate text-body font-semibold text-text">{p.name}</span>
                  <span className="block truncate text-small text-text-muted">
                    {[p.position, p.current_club?.name ?? p.world_team?.name ?? p.team_name].filter(Boolean).join(" · ")}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
