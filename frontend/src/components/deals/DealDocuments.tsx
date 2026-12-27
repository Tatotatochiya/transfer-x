import { useState } from "react";
import { SEGMENT_ON } from "../ui/selected";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { CommentAudience, DealAttachment } from "../../types/api";
import Spinner from "../ui/Spinner";
import { formatDateTime, getApiError } from "../../lib/utils";
import { useToast } from "../../context/ToastContext";

type ViewerSide = "buyer" | "seller" | null;

/** Item 8: only club members have a private channel — the audience they'd
 * post into is whichever side of the deal their own club is on. */
function privateAudienceFor(viewerSide: ViewerSide): CommentAudience | null {
  if (viewerSide === "buyer") return "BUYER_ONLY";
  if (viewerSide === "seller") return "SELLER_ONLY";
  return null;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// ── Documents ──────────────────────────────────────────────────────────────────

function DocumentsTab({
  dealId, canWrite, viewerSide,
}: {
  dealId: string;
  canWrite: boolean;
  viewerSide: ViewerSide;
}) {
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [uploading, setUploading] = useState(false);
  const privateAudience = privateAudienceFor(viewerSide);
  // A club chooses who can see its files; nothing is chosen for it (review R-08).
  const [chosen, setAudience] = useState<CommentAudience | null>(null);
  const audience = privateAudience ? chosen : "SHARED";

  const { data: attachments = [], isLoading } = useQuery<DealAttachment[]>({
    queryKey: ["deals", dealId, "attachments"],
    queryFn: () => api.get<DealAttachment[]>(`/deals/${dealId}/attachments`).then((r) => r.data),
  });

  async function handleUpload(file: File) {
    if (!audience) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("audience", audience);
      await api.post(`/deals/${dealId}/attachments`, form);
      queryClient.invalidateQueries({ queryKey: ["deals", dealId, "attachments"] });
      addToast("File uploaded.", "success");
    } catch (err: unknown) {
      addToast(getApiError(err, "Failed to upload file."), "error");
    } finally {
      setUploading(false);
    }
  }

  async function handleDownload(attachment: DealAttachment) {
    const resp = await api.get(`/deals/${dealId}/attachments/${attachment.id}/download`, { responseType: "blob" });
    const url = URL.createObjectURL(resp.data as Blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = attachment.filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div>
      {isLoading ? (
        <div className="flex justify-center py-8"><Spinner size="md" /></div>
      ) : attachments.length === 0 ? (
        <p className="py-6 text-center text-small italic text-text-muted">No documents yet.</p>
      ) : (
        <div className="space-y-1.5">
          {attachments.map((a) => (
            <button
              key={a.id}
              onClick={() => handleDownload(a)}
              className="flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-surface-inset"
            >
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-1.5 truncate text-small font-medium text-text">
                  {a.filename}
                  {a.audience !== "SHARED" && (
                    <span className="shrink-0 bg-warning-bg px-1.5 py-0.5 text-caption font-semibold text-warning-text">
                      Private
                    </span>
                  )}
                </p>
                <p className="text-small text-text-muted">
                  {formatFileSize(a.size_bytes)} · {a.uploaded_by_label ?? "Unknown"} · {formatDateTime(a.created_at)}
                </p>
              </div>
              <span className="shrink-0 text-text-muted">↓</span>
            </button>
          ))}
        </div>
      )}

      {canWrite && (
        <div className="mt-4">
          {privateAudience && (
            <div role="group" aria-label="Who can see it" className="mb-2 flex flex-wrap items-center gap-2 text-caption text-text-secondary">
              Who can see it
              <div className="flex w-fit bg-surface ring-1 ring-border">
              <button
                type="button"
                aria-pressed={audience === "SHARED"}
                onClick={() => setAudience("SHARED")}
                className={`min-h-11 lg:min-h-0 rounded-md px-3 py-1 font-medium transition-colors ${
                  audience === "SHARED" ? SEGMENT_ON : "text-text-muted hover:text-text"
                }`}
              >
                Everyone in the deal
              </button>
              <button
                type="button"
                aria-pressed={audience === privateAudience}
                onClick={() => setAudience(privateAudience)}
                className={`min-h-11 lg:min-h-0 rounded-md px-3 py-1 font-medium transition-colors ${
                  audience === privateAudience ? "bg-warning-bg text-warning-text" : "text-text-muted hover:text-text"
                }`}
              >
                My club only
              </button>
              </div>
            </div>
          )}
          <label className={`flex items-center justify-center gap-2 rounded-lg border border-dashed border-input-border px-4 py-3 text-center text-caption text-text-muted transition-colors ${audience ? "cursor-pointer hover:border-accent hover:text-text" : "cursor-not-allowed opacity-60"}`}>
            {uploading ? "Uploading…"
              : !audience ? "Choose who can see it to upload a file"
              : `+ Upload for ${audience === "SHARED" ? "both clubs, the agent and the player" : "your club only"} (PDF, DOC, JPG, PNG, max 10MB)`}
            <input
              type="file"
              accept=".pdf,.doc,.docx,.jpg,.jpeg,.png"
              className="hidden"
              disabled={uploading || !audience}
              onChange={(e) => { const f = e.target.files?.[0]; if (f) handleUpload(f); }}
            />
          </label>
        </div>
      )}
    </div>
  );
}

/** The deal's documents, with the club-only option for club members. */
export function DealDocuments({ dealId, canWrite = true, viewerSide = null }: {
  dealId: string;
  canWrite?: boolean;
  viewerSide?: ViewerSide;
}) {
  return <DocumentsTab dealId={dealId} canWrite={canWrite} viewerSide={viewerSide} />;
}
