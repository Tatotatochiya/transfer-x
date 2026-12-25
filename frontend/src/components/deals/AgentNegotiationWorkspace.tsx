import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { AgentNegotiation } from "../../types/api";
import Button from "../ui/Button";
import CurrencyInput from "../ui/CurrencyInput";
import NegotiationMessageThread from "./NegotiationMessageThread";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, getApiError } from "../../lib/utils";

// ── Agreement status chip ─────────────────────────────────────────────────────

function AgreementChip({ label, status }: { label: string; status: string }) {
  const color =
    status === "AGREED" ? "bg-success-bg text-success-text ring-success-ring" : "bg-danger-bg text-danger-text ring-danger-ring";
  return (
    <span className={`flex items-center gap-1.5 px-2.5 py-1 text-caption font-semibold ring-1 ${color}`}>
      {label}: {status === "AGREED" ? "agreed" : "declined"}
    </span>
  );
}

// ── Agent negotiation workspace (TRA-128) ─────────────────────────────────────

/**
 * The agent's commission workspace at AGENT_NEGOTIATION (TRA-128): the terms
 * he proposes and the club-side thread. Moving the deal on lives in the
 * status card now (deal-room-focus row 19).
 */
export default function AgentNegotiationWorkspace({
  dealId,
  negotiation,
}: {
  dealId: string;
  negotiation: AgentNegotiation | null;
}) {
  const queryClient = useQueryClient();
  const { addToast } = useToast();

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<{
    commission_pct: string; commission_amount: string; commission_payer: string;
    additional_conditions: string;
  }>({
    commission_pct:        negotiation?.commission_pct        != null ? String(+(negotiation.commission_pct * 100).toFixed(2)) : "",
    commission_amount:     negotiation?.commission_amount     != null ? String(negotiation.commission_amount)     : "",
    commission_payer:      negotiation?.commission_payer === "PLAYER" ? "PLAYER" : "BUYER",
    additional_conditions: negotiation?.additional_conditions ?? "",
  });

  const saveMutation = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      api.patch(`/deals/${dealId}/agent-negotiation/terms`, data).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["deals", dealId, "agent-negotiation"] });
      setEditing(false);
      addToast("Terms saved.", "success");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to save terms."), "error"),
  });

  function handleSave() {
    const payload: Record<string, unknown> = {};
    if (draft.commission_pct !== "")        payload.commission_pct        = Number(draft.commission_pct) / 100;
    if (draft.commission_amount !== "")     payload.commission_amount     = Number(draft.commission_amount);
    if (draft.commission_payer)             payload.commission_payer      = draft.commission_payer;
    if (draft.additional_conditions !== "") payload.additional_conditions = draft.additional_conditions;
    saveMutation.mutate(payload);
  }

  // Whose move it is, as the status card and the Board say it (review R-16).
  const club = negotiation?.club_agreement ?? "PENDING";
  const proposed = negotiation?.commission_pct != null || negotiation?.commission_amount != null;
  const turn = club === "AGREED" ? null
    : club === "DECLINED" ? "The club declined these terms"
    : !proposed ? "Your move: propose your commission"
    : negotiation?.proposed_by === "BUYER" ? "Your move: answer the club's counter"
    : "Waiting for the club's answer";

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <p className="text-caption font-semibold text-role-agent-text">
          Negotiation workspace
        </p>
        {club !== "PENDING" && <AgreementChip label="Club" status={club} />}
      </div>

      <div className="rounded-xl bg-surface-inset px-5 py-4 ring-1 ring-border">
        <p className="mb-3 text-caption font-semibold text-role-agent-text">
          Club side — commission
        </p>
        {editing ? (
          <div className="space-y-2">
            <label htmlFor="agent-pct" className="block text-caption text-text-muted">Commission % <span className="text-text-muted/70">(e.g. 5 for 5%)</span></label>
            <input
              id="agent-pct"
              type="number" min={0} max={99} step="0.5"
              value={draft.commission_pct}
              onChange={(e) => setDraft((d) => ({ ...d, commission_pct: e.target.value }))}
              className="w-full rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
            />
            <label htmlFor="agent-amount" className="block text-caption text-text-muted pt-1">Commission amount (£)</label>
            <CurrencyInput
              id="agent-amount"
              value={draft.commission_amount}
              onChange={(v) => setDraft((d) => ({ ...d, commission_amount: v }))}
              className="w-full rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
            />
            <label htmlFor="agent-payer" className="block text-caption text-text-muted pt-1">Paid by</label>
            <select
              id="agent-payer"
              value={draft.commission_payer}
              onChange={(e) => setDraft((d) => ({ ...d, commission_payer: e.target.value }))}
              className="w-full rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
            >
              <option value="BUYER">Buying club</option>
              <option value="PLAYER">Player</option>
            </select>
            <label htmlFor="agent-conditions" className="block text-caption text-text-muted pt-1">Additional conditions</label>
            <textarea
              id="agent-conditions"
              rows={2}
              value={draft.additional_conditions}
              onChange={(e) => setDraft((d) => ({ ...d, additional_conditions: e.target.value }))}
              className="w-full resize-none rounded-lg bg-surface px-3 py-1.5 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
            />
          </div>
        ) : (
          <dl className="space-y-1.5 text-small">
            {negotiation?.commission_pct != null && (
              <><dt className="text-text-muted">Commission</dt><dd className="text-text">{(negotiation.commission_pct * 100).toFixed(2)}%</dd></>
            )}
            {negotiation?.commission_amount != null && (
              <><dt className="text-text-muted">Amount</dt><dd className="text-text">{formatCurrency(negotiation.commission_amount)}</dd></>
            )}
            {negotiation?.commission_payer && (
              <><dt className="text-text-muted">Paid by</dt><dd className="text-text capitalize">{negotiation.commission_payer.toLowerCase()}</dd></>
            )}
            {negotiation?.additional_conditions && (
              <><dt className="text-text-muted">Conditions</dt><dd className="text-text text-small">{negotiation.additional_conditions}</dd></>
            )}
            {!negotiation?.commission_pct && !negotiation?.commission_amount && (
              <p className="text-small text-text-muted italic">No commission terms set yet.</p>
            )}
          </dl>
        )}
        <div className="mt-3">
          {turn === null ? (
            <span className="text-caption font-semibold text-success-text">✓ Club has agreed</span>
          ) : (
            <span className={`text-small ${turn.startsWith("Your move") ? "font-semibold text-accent" : "text-text-muted"}`}>{turn}</span>
          )}
        </div>
        {negotiation && (
          <NegotiationMessageThread negotiationId={negotiation.id} thread="CLUB_SIDE" />
        )}
      </div>

      {/* Workspace footer: edit controls */}
      <div className="mt-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          {editing ? (
            <>
              <Button
                // "Accept counter" is the page's solid button while a counter waits.
                variant={negotiation?.proposed_by === "BUYER" && club === "PENDING" ? "secondary" : "primary"}
                size="sm"
                loading={saveMutation.isPending}
                onClick={handleSave}
              >
                Save terms
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
                Cancel
              </Button>
            </>
          ) : (
            <Button variant="secondary" size="sm" onClick={() => {
              setDraft({
                commission_pct:        negotiation?.commission_pct        != null ? String(+(negotiation.commission_pct * 100).toFixed(2)) : "",
                commission_amount:     negotiation?.commission_amount     != null ? String(negotiation.commission_amount)     : "",
                commission_payer:      negotiation?.commission_payer === "PLAYER" ? "PLAYER" : "BUYER",
                additional_conditions: negotiation?.additional_conditions ?? "",
              });
              setEditing(true);
            }}>
              Edit terms
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

