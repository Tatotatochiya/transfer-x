import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { ClientAlert } from "../../types/api";
import FallbackImage from "../ui/FallbackImage";
import Spinner from "../ui/Spinner";
import { formatCompactCurrency, formatDate } from "../../lib/utils";
import { groupAlerts, type AlertGroup } from "./alertGroups";

/** How many clients a group shows before "Show all". */
const FIRST = 5;

/** "Ends 30 Jun 2027", under a heading that says "Contract ends", or "Valuation up 12%" with a change. */
function what(alert: ClientAlert): string {
  if (alert.alert_type === "CONTRACT_EXPIRY") return `Ends ${formatDate(alert.contract_expiry)}`;
  const pct = Number(alert.context.pct_change);
  return Number.isFinite(pct) ? `Valuation ${pct > 0 ? "up" : "down"} ${Math.abs(Math.round(pct))}%, ${formatDate(alert.created_at)}` : alert.message;
}

function AlertRow({ alert }: { alert: ClientAlert }) {
  const queryClient = useQueryClient();
  const markRead = useMutation({
    mutationFn: () => api.post(`/agents/me/alerts/${alert.id}/read`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["agents", "me", "alerts"] }),
  });

  return (
    <li className="border-t border-rule-faint first:border-t-0">
      <Link
        to={`/agent/clients/${alert.mandate_id}`}
        onClick={() => { if (!alert.is_read) markRead.mutate(); }}
        className="flex min-h-14 items-center gap-3 px-4 py-2.5 hover:bg-surface-inset"
      >
        <FallbackImage src={alert.player_photo_url} name={alert.player_name ?? "Client"} sizeClass="h-9 w-9 text-caption" colorClass="bg-surface-inset text-text-muted" />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2">
            <span className="truncate text-body font-semibold text-text">{alert.player_name ?? "Client"}</span>
            {!alert.is_read && <span className="shrink-0 rounded-full bg-accent-bg px-1.5 text-caption font-semibold text-accent">New</span>}
          </span>
          <span className="block truncate text-small text-text-muted">
            {[alert.player_position, what(alert)].filter(Boolean).join(" · ")}
          </span>
        </span>
        {alert.value != null && (
          <span className="shrink-0 text-body font-semibold tabular-nums text-text">{formatCompactCurrency(Number(alert.value))}</span>
        )}
      </Link>
    </li>
  );
}

function Group({ group, startOpen }: { group: AlertGroup; startOpen: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const [all, setAll] = useState(false);
  const count = group.alerts.length;
  const shown = all ? group.alerts : group.alerts.slice(0, FIRST);

  return (
    <section className="overflow-hidden rounded-xl bg-surface ring-1 ring-border">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className="flex min-h-11 w-full items-center justify-between gap-3 px-4 py-2.5 text-left hover:bg-surface-inset"
        >
          <span className="text-body font-semibold text-text">{group.title}</span>{" "}
          <span className="flex shrink-0 items-center gap-2 text-small text-text-muted">
            {count} client{count === 1 ? "" : "s"} <span aria-hidden>{open ? "▾" : "▸"}</span>
          </span>
        </button>
      </h3>
      {open && (
        <>
          <ul className="border-t border-rule">
            {shown.map((a) => <AlertRow key={a.id} alert={a} />)}
          </ul>
          {count > FIRST && (
            <button type="button" onClick={() => setAll((v) => !v)}
              className="min-h-11 w-full border-t border-rule px-4 text-left text-body font-semibold text-accent hover:bg-surface-inset">
              {all ? "Show fewer" : `Show all ${count}`}
            </button>
          )}
        </>
      )}
    </section>
  );
}

/** What an agent's clients need, the most pressing group open. */
export default function IntelligenceFeed() {
  const { data: alerts = [], isLoading } = useQuery<ClientAlert[]>({
    queryKey: ["agents", "me", "alerts"],
    queryFn: () => api.get<ClientAlert[]>("/agents/me/alerts").then((r) => r.data),
    refetchInterval: 60_000,
  });

  if (isLoading) {
    return <div className="flex justify-center py-8"><Spinner size="md" /></div>;
  }

  const groups = groupAlerts(alerts);
  if (groups.length === 0) {
    return (
      <div className="rounded-xl bg-surface px-5 py-8 text-center ring-1 ring-border">
        <p className="text-body font-medium text-text">Nothing needs you yet</p>
        <p className="mt-1 text-small text-text-muted">
          Clients whose contracts are running down or whose valuation has changed show here.
        </p>
      </div>
    );
  }

  return (
    <div>
      <h2 className="text-body font-bold text-text">Clients to act on</h2>
      <p className="mb-3 mt-0.5 text-small text-text-muted">Soonest contract end first, then by value.</p>
      <div className="space-y-2.5">
        {groups.map((g, i) => <Group key={g.key} group={g} startOpen={i === 0} />)}
      </div>
    </div>
  );
}
