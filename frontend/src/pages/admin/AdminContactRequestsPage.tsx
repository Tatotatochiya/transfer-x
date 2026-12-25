import { useState } from "react";
import { SEGMENT_ON } from "../../components/ui/selected";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import { formatDateTime } from "../../lib/utils";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Spinner from "../../components/ui/Spinner";

/** Admin → Contact requests (marketing-page §9.3): demo requests and messages
 *  from the website. Kept a year, then deleted by the daily purge (D8). */

interface ContactRequest {
  id: string;
  kind: "DEMO" | "CONTACT";
  name: string;
  email: string;
  organisation: string;
  role: string | null;
  message: string | null;
  created_at: string;
  handled_at: string | null;
}

interface Page { items: ContactRequest[]; total: number; page: number; page_size: number }

const FILTERS = [
  { key: "open", label: "To handle", handled: false },
  { key: "handled", label: "Handled", handled: true },
  { key: "all", label: "All", handled: undefined },
] as const;

function Message({ text }: { text: string | null }) {
  if (!text) return <span className="text-text-muted">—</span>;
  if (text.length <= 80) return <span className="whitespace-pre-wrap break-words">{text}</span>;
  return (
    <details>
      <summary className="cursor-pointer">{text.slice(0, 80)}…</summary>
      <p className="mt-1 whitespace-pre-wrap break-words">{text}</p>
    </details>
  );
}

export default function AdminContactRequestsPage() {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["key"]>("open");
  const [page, setPage] = useState(1);
  const handled = FILTERS.find((f) => f.key === filter)!.handled;

  const { data, isLoading } = useQuery<Page>({
    queryKey: ["admin", "contact-requests", filter, page],
    queryFn: () => api.get("/admin/contact-requests", {
      params: { page, ...(handled !== undefined && { handled }) },
    }).then((r) => r.data),
  });
  const markHandled = useMutation({
    mutationFn: (id: string) => api.post(`/admin/contact-requests/${id}/handled`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin", "contact-requests"] }),
  });
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-title-sm sm:text-title font-bold text-text">Contact requests</h1>
        <p className="mt-1 text-small text-text-muted">
          Demo requests and messages from the website, newest first. Kept for a year, then deleted.
        </p>
      </div>

      <div role="tablist" aria-label="Show" className="mb-3 inline-flex bg-surface ring-1 ring-border">
        {FILTERS.map((f) => (
          <button key={f.key} role="tab" aria-selected={filter === f.key}
            onClick={() => { setFilter(f.key); setPage(1); }}
            className={`rounded-md px-3 py-1 text-body font-medium ${filter === f.key ? SEGMENT_ON : "text-text-secondary"}`}>
            {f.label}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl bg-surface ring-1 ring-border">
        {isLoading ? (
          <div className="flex justify-center py-10"><Spinner /></div>
        ) : !data?.items.length ? (
          <p className="px-5 py-8 text-center text-small text-text-muted">
            {filter === "open" ? "Nothing to handle." : "Nothing here."}
          </p>
        ) : (
          <table className="w-full min-w-[960px] text-small">
            <thead>
              <tr className="border-b border-rule text-left text-caption font-semibold text-text-secondary">
                <th className="px-4 py-2">Received</th><th className="px-4 py-2">Kind</th>
                <th className="px-4 py-2">Organisation</th><th className="px-4 py-2">From</th>
                <th className="px-4 py-2">Role</th><th className="px-4 py-2">Message</th><th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-rule-faint align-top">
              {data.items.map((r) => (
                <tr key={r.id}>
                  <td className="whitespace-nowrap px-4 py-2 text-text-secondary">{formatDateTime(r.created_at)}</td>
                  <td className="px-4 py-2"><Badge variant="neutral">{r.kind === "DEMO" ? "Demo" : "Message"}</Badge></td>
                  <td className="px-4 py-2 font-semibold text-text">{r.organisation}</td>
                  <td className="px-4 py-2">
                    <span className="block text-text">{r.name}</span>
                    <a href={`mailto:${r.email}`} className="text-accent hover:underline">{r.email}</a>
                  </td>
                  <td className="px-4 py-2 text-text-secondary">{r.role ?? "—"}</td>
                  <td className="max-w-[360px] px-4 py-2 text-text"><Message text={r.message} /></td>
                  <td className="whitespace-nowrap px-4 py-2 text-right">
                    {r.handled_at ? (
                      <span className="text-text-muted">Handled {formatDateTime(r.handled_at)}</span>
                    ) : (
                      <Button size="sm" variant="secondary" loading={markHandled.isPending && markHandled.variables === r.id}
                        onClick={() => markHandled.mutate(r.id)} aria-label={`Mark handled: ${r.organisation}, ${r.name}`}>
                        Mark handled
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {pages > 1 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-small text-text-secondary">
          <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <span>Page {page} of {pages}</span>
          <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </div>
  );
}
