import { useId, useState } from "react";
import { Link } from "react-router-dom";

import { useClubFacts } from "../../hooks/useClubFacts";
import type { ClubFact } from "../../types/api";

/**
 * "At a glance": up to five facts about a club, each opening the players
 * behind it. Facts only, worked out by the server (backend/app/clubs/facts.py);
 * a fact with nothing to say isn't sent. The squad below doesn't depend on
 * them, so nothing shows if they can't be loaded.
 */
export default function ClubFactsPanel({ clubId }: { clubId: string }) {
  const [open, setOpen] = useState<string | null>(null);
  const id = useId();
  const { data } = useClubFacts(clubId);
  if (!data?.facts.length) return null;

  return (
    <section aria-labelledby={id} className="mb-6 bg-surface px-5 py-4 ring-1 ring-border">
      <h2 id={id} className="text-section font-semibold text-text">At a glance</h2>
      <ul className="mt-2 divide-y divide-rule-faint">
        {data.facts.map((f) => (
          <Fact key={f.key} fact={f} open={open === f.key} onToggle={() => setOpen(open === f.key ? null : f.key)} />
        ))}
      </ul>
    </section>
  );
}

function Fact({ fact, open, onToggle }: { fact: ClubFact; open: boolean; onToggle: () => void }) {
  const id = useId();
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={onToggle}
        className="flex min-h-11 w-full items-center justify-between gap-4 py-2 text-left"
      >
        <span className="text-body text-text">{fact.text}</span>
        <span className="shrink-0 text-small font-semibold text-accent">{open ? "Hide" : "Show"}</span>
      </button>
      <div id={id} hidden={!open} className="pb-3">
        {fact.note && <p className="text-small text-text-secondary">{fact.note}</p>}
        <ul className="mt-1 grid gap-x-6 sm:grid-cols-2">
          {fact.players.map((p) => (
            <li key={p.id} className="flex min-h-11 items-center justify-between gap-3 lg:min-h-8">
              <Link to={`/players/market/${p.id}`} className="flex min-h-11 min-w-0 items-center text-small font-medium text-text hover:text-accent lg:min-h-8">
                {p.name}
              </Link>
              <span className="text-right text-small tabular-nums text-text-secondary">{p.detail}</span>
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}
