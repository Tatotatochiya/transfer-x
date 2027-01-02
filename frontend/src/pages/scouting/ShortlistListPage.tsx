import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { ShortlistSummary } from "../../types/api";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { formatDate, getApiError } from "../../lib/utils";
import { useConfirm } from "../../context/ConfirmContext";
import MoreMenu from "../../components/transfer/MoreMenu";
import { ListSkeleton } from "../../components/ui/Skeleton";

function CreateForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName]         = useState("");
  const [desc, setDesc]         = useState("");
  const [error, setError]       = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: (body: object) =>
      api.post("/scouting/shortlists", body).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scouting", "shortlists"] });
      onDone();
    },
    onError: (err: unknown) => {
      setError(getApiError(err, "Failed to create."));
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) { setError("Name is required."); return; }
    mutation.mutate({ name: name.trim(), description: desc.trim() || undefined });
  }

  return (
    <Card>
      <p className="mb-4 text-caption font-semibold text-text-secondary">
        New shortlist
      </p>
      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <label className="mb-1.5 block text-small font-semibold text-text-secondary">
            Name
          </label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Summer targets"
            autoFocus
            className="w-full rounded-lg bg-surface px-3 py-2.5 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
          />
        </div>
        <div>
          <label className="mb-1.5 block text-small font-semibold text-text-secondary">
            Description <span className="text-text-muted font-normal">(optional)</span>
          </label>
          <input
            type="text"
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="What's this list for?"
            className="w-full rounded-lg bg-surface px-3 py-2.5 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
          />
        </div>
        {error && <p className="text-body text-danger-text">{error}</p>}
        <div className="flex gap-2 pt-1">
          <Button type="submit" variant="primary" size="sm" loading={mutation.isPending}>
            Create
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={onDone}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}

export default function ShortlistListPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const [creating, setCreating] = useState(false);

  const { data: shortlists, isLoading } = useQuery<ShortlistSummary[]>({
    queryKey: ["scouting", "shortlists"],
    queryFn: () =>
      api.get<ShortlistSummary[]>("/scouting/shortlists").then((r) => r.data),
  });

  const { can } = useClubCapabilities();

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      api.delete(`/scouting/shortlists/${id}`).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scouting", "shortlists"] });
    },
  });

  return (
    <div>
      <PageHeader
        title="Shortlists"
        subtitle="Curated lists of scouting targets"
        actions={
          !creating && can("SCOUTING_WRITE") && (
            <Button variant="primary" onClick={() => setCreating(true)}>
              + New shortlist
            </Button>
          )
        }
      />

      {creating && (
        <div className="mb-6 max-w-md">
          <CreateForm onDone={() => setCreating(false)} />
        </div>
      )}

      {isLoading && <ListSkeleton count={4} />}

      {shortlists && shortlists.length === 0 && !creating && (
        <EmptyState
          title="No shortlists"
          body="Create a shortlist to start tracking targets."
          action={can("SCOUTING_WRITE") ? { label: "New shortlist", onClick: () => setCreating(true) } : undefined}
        />
      )}

      {shortlists && shortlists.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {shortlists.map((sl) => (
            <div
              key={sl.id}
              role="button"
              tabIndex={0}
              onClick={() => navigate(`/scouting/shortlists/${sl.id}`)}
              onKeyDown={(e) => {
                if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                  e.preventDefault();
                  navigate(`/scouting/shortlists/${sl.id}`);
                }
              }}
              className="group cursor-pointer rounded-2xl bg-surface px-5 py-4 ring-1 ring-border hover:ring-accent transition-all text-left"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="font-semibold text-text group-hover:text-accent transition-colors">
                  {sl.name}
                </p>
                {can("SCOUTING_WRITE") && (
                  <div className="shrink-0" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
                    <MoreMenu
                      label="More"
                      triggerAriaLabel={`Actions for ${sl.name}`}
                      items={[
                        {
                          label: "Open shortlist",
                          onSelect: () => navigate(`/scouting/shortlists/${sl.id}`),
                        },
                        {
                          label: "Delete shortlist…",
                          danger: true,
                          dividerBefore: true,
                          onSelect: async () => {
                            if (await confirm({ message: `Delete "${sl.name}"?`, confirmLabel: "Delete", variant: "danger" })) {
                              deleteMutation.mutate(sl.id);
                            }
                          },
                        },
                      ]}
                    />
                  </div>
                )}
              </div>
              {sl.description && (
                <p className="mt-1 text-small text-text-muted line-clamp-2">
                  {sl.description}
                </p>
              )}
              <div className="mt-3 flex items-center gap-3 text-small text-text-muted">
                <span>{sl.item_count} player{sl.item_count !== 1 ? "s" : ""}</span>
                <span>·</span>
                <span>{formatDate(sl.updated_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
