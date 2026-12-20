import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import type { BringInDemand } from "../../types/api";
import Badge from "../../components/ui/Badge";
import FallbackImage from "../../components/ui/FallbackImage";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { formatDate } from "../../lib/utils";

/**
 * Outside clubs that clubs on TransferEx have asked us to bring in, from a
 * player's page (backend world/bring_in.py): the demand for each, most-wanted
 * first. Staff invite a club from Clubs. Confidential: the outside club is
 * never told who asked, and no other club sees a request.
 */
export default function AdminBringInPage() {
  const { data = [], isLoading, isError } = useQuery<BringInDemand[]>({
    queryKey: ["admin", "bring-in-requests"],
    queryFn: () => api.get<BringInDemand[]>("/admin/bring-in-requests").then((r) => r.data),
    staleTime: 60_000,
  });

  return (
    <div>
      <PageHeader
        title="Bring them in"
        subtitle="Outside clubs that clubs have asked TransferEx to bring in, most-wanted first. Invite one from Clubs."
        actions={<Link to="/admin/clubs" className="text-body font-semibold text-accent hover:text-accent-hover">Invite a club →</Link>}
      />

      {isLoading ? (
        <div className="flex justify-center py-12"><Spinner size="lg" /></div>
      ) : isError ? (
        <p className="text-body text-danger-text">Couldn&rsquo;t load the requests. Try again in a moment.</p>
      ) : data.length === 0 ? (
        <div className="rounded-xl bg-surface px-5 py-12 text-center ring-1 ring-border">
          <p className="text-body font-medium text-text">No requests yet</p>
          <p className="mt-1 text-small text-text-muted">A club asks from the page of a player at a club that isn&rsquo;t on TransferEx.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl ring-1 ring-border">
          <table className="min-w-full text-small">
            <thead>
              <tr className="border-b border-rule bg-surface-header text-left text-caption font-semibold text-text-secondary">
                <th className="px-4 py-3">Outside club</th>
                <th className="px-4 py-3">Clubs asking</th>
                <th className="px-4 py-3">For players</th>
                <th className="px-4 py-3">Latest</th>
              </tr>
            </thead>
            <tbody>
              {data.map((row) => (
                <tr key={row.world_team_id} className="border-t border-rule-faint align-top">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <FallbackImage src={row.crest_url} name={row.name} kind="club" fit="contain" sizeClass="h-6 w-6 text-caption" colorClass="bg-surface-inset text-text-muted" className="shrink-0" />
                      <div className="min-w-0">
                        <Link to={`/world/teams/${row.world_team_id}`} className="font-medium text-text hover:text-accent">{row.name}</Link>
                        <p className="text-small text-text-muted">{[row.league, row.country].filter(Boolean).join(" · ")}</p>
                      </div>
                      {row.on_transferx && <Badge variant="success">On TransferEx now</Badge>}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-text">{row.clubs.length} club{row.clubs.length === 1 ? "" : "s"}</p>
                    <p className="text-small text-text-muted">{row.clubs.join(", ")}</p>
                  </td>
                  <td className="px-4 py-3 text-text-secondary">
                    {row.players.join(", ")}
                    {row.requests > row.clubs.length && <span className="block text-small text-text-muted">{row.requests} requests</span>}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-text-secondary">
                    {formatDate(row.last_requested_at)}
                    {row.first_requested_at !== row.last_requested_at && (
                      <span className="block text-small text-text-muted">First {formatDate(row.first_requested_at)}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
