import { useState } from "react";
import { SEGMENT_ON } from "../../components/ui/selected";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { VerificationRequest, VerificationStatus } from "../../types/api";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { formatDate, getApiError } from "../../lib/utils";
import { useToast } from "../../context/ToastContext";

const STATUS_TABS: { value: VerificationStatus | "ALL"; label: string }[] = [
  { value: "PENDING",  label: "Pending" },
  { value: "APPROVED", label: "Approved" },
  { value: "REJECTED", label: "Rejected" },
  { value: "ALL",      label: "All" },
];

const STATUS_VARIANT: Record<VerificationStatus, "warning" | "success" | "danger"> = {
  PENDING: "warning",
  APPROVED: "success",
  REJECTED: "danger",
};

function RequestRow({ req }: { req: VerificationRequest }) {
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [rejecting, setRejecting] = useState(false);
  const [reviewNotes, setReviewNotes] = useState("");

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["admin", "verification", "requests"] });

  const approveMutation = useMutation({
    mutationFn: () => api.post(`/verification/requests/${req.id}/approve`).then((r) => r.data),
    onSuccess: () => {
      invalidate();
      addToast("Verification approved.", "success");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to approve."), "error"),
  });

  const rejectMutation = useMutation({
    mutationFn: () =>
      api.post(`/verification/requests/${req.id}/reject`, { review_notes: reviewNotes.trim() || undefined }).then((r) => r.data),
    onSuccess: () => {
      invalidate();
      setRejecting(false);
      addToast("Verification rejected.", "success");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to reject."), "error"),
  });

  return (
    <tr className="border-t border-rule-faint align-top">
      <td className="px-4 py-3">
        <Badge variant="neutral">{req.entity_type}</Badge>
      </td>
      <td className="px-4 py-3 text-text font-medium">{req.entity_name ?? "—"}</td>
      <td className="px-4 py-3 text-text-muted">{req.requested_by_email ?? "—"}</td>
      <td className="px-4 py-3 text-text-muted">
        {req.evidence_ref ? (
          <span className="break-all">{req.evidence_ref}</span>
        ) : "—"}
        {req.notes && <p className="mt-1 text-small text-text-muted">{req.notes}</p>}
      </td>
      <td className="px-4 py-3">
        <Badge variant={STATUS_VARIANT[req.status]}>{req.status}</Badge>
        {req.status !== "PENDING" && req.review_notes && (
          <p className="mt-1 text-small text-text-muted">{req.review_notes}</p>
        )}
      </td>
      <td className="px-4 py-3 text-caption text-text-muted">{formatDate(req.created_at)}</td>
      <td className="px-4 py-3">
        {req.status === "PENDING" && (
          rejecting ? (
            <div className="flex flex-col gap-2 min-w-[180px]">
              <input
                type="text"
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
                placeholder="Reason (optional)"
                className="rounded-lg bg-surface px-2 py-1.5 text-caption text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-danger"
              />
              <div className="flex gap-2">
                <Button variant="danger" size="sm" loading={rejectMutation.isPending} onClick={() => rejectMutation.mutate()}>
                  Confirm
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setRejecting(false)} disabled={rejectMutation.isPending}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button variant="primary" size="sm" loading={approveMutation.isPending} onClick={() => approveMutation.mutate()}>
                Approve
              </Button>
              <Button variant="danger" size="sm" onClick={() => setRejecting(true)}>
                Reject
              </Button>
            </div>
          )
        )}
      </td>
    </tr>
  );
}

export default function AdminVerificationPage() {
  const [tab, setTab] = useState<VerificationStatus | "ALL">("PENDING");

  const { data: requests = [], isLoading } = useQuery<VerificationRequest[]>({
    queryKey: ["admin", "verification", "requests", tab],
    queryFn: () =>
      api
        .get<VerificationRequest[]>("/verification/requests", {
          params: tab === "ALL" ? {} : { request_status: tab },
        })
        .then((r) => r.data),
  });

  return (
    <div>
      <PageHeader title="Verification Requests" subtitle="Review and action verification requests from clubs, agents, and players" />

      <div className="mb-4 flex w-fit max-w-full overflow-x-auto bg-surface ring-1 ring-border">
        {STATUS_TABS.map((t) => (
          <button
            key={t.value}
            aria-pressed={tab === t.value}
            onClick={() => setTab(t.value)}
            className={`rounded-lg px-4 py-1.5 text-body font-medium transition-colors ${
              tab === t.value ? SEGMENT_ON : "text-text-muted hover:text-text"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="flex justify-center py-12"><Spinner size="lg" /></div>
      ) : requests.length === 0 ? (
        <div className="rounded-xl bg-surface px-5 py-12 text-center ring-1 ring-border">
          <p className="text-body font-medium text-text">No requests</p>
          <p className="mt-1 text-small text-text-muted">Nothing to review in this filter.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl ring-1 ring-border">
          <table className="min-w-full text-small">
            <thead>
              <tr className="border-b border-rule bg-surface-header text-left text-caption font-semibold text-text-secondary">
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Entity</th>
                <th className="px-4 py-3">Requested by</th>
                <th className="px-4 py-3">Evidence / notes</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Submitted</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => (
                <RequestRow key={r.id} req={r} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
