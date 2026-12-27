import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type { ClubPublic, Paginated } from "../../types/api";

/** Type a club's name and pick it from what matches. */
export default function ClubSearch({ id, exclude, onPick }: {
  /** For the field's label. */
  id: string;
  /** Clubs not to offer: your own, those already chosen. */
  exclude: (string | undefined)[];
  onPick: (club: { id: string; name: string }) => void;
}) {
  const [search, setSearch] = useState("");
  const term = search.trim();
  const { data: found } = useQuery<Paginated<ClubPublic>>({
    queryKey: ["clubs", "search", term],
    queryFn: () => api.get<Paginated<ClubPublic>>("/clubs", { params: { search: term, page_size: 8 } }).then((r) => r.data),
    enabled: term.length >= 2,
    staleTime: 60_000,
  });
  const matches = (found?.items ?? []).filter((c) => !exclude.includes(c.id));
  return (
    <>
      <input
        id={id}
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search for a club"
        autoComplete="off"
        className="min-h-11 w-full rounded-lg bg-surface px-3 py-2.5 text-input text-text placeholder-text-muted ring-1 ring-input-border transition-colors focus:outline-none focus:ring-accent lg:min-h-0 lg:text-body"
      />
      {term.length >= 2 && found && (
        <ul aria-label="Matching clubs" className="mt-1 max-h-48 overflow-y-auto rounded-lg ring-1 ring-border">
          {matches.length === 0 && <li className="px-3 py-2 text-small text-text-muted">No other club matches.</li>}
          {matches.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => { onPick({ id: c.id, name: c.name }); setSearch(""); }}
                className="flex min-h-11 w-full items-center justify-between gap-3 px-3 py-2 text-left text-small text-text hover:bg-surface-inset lg:min-h-0"
              >
                <span>{c.name}</span>
                {c.league_name && <span className="text-caption text-text-muted">{c.league_name}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
