import { useState, type ReactNode } from "react";
import api from "../../lib/api";
import type { Deal, FairValueSignal } from "../../types/api";
import { useConfirm } from "../../context/ConfirmContext";
import ValuationBreakdownPopover from "../players/ValuationBreakdownPopover";
import Money from "../ui/Money";
import { contractSpan } from "../../lib/contractTerms";
import { modelGap } from "../../lib/modelGap";
import { loanStartPassed, modelReference, wageSharePct } from "../../lib/offerTerms";
import { formatCompact, formatCurrency, formatDate, formatWage } from "../../lib/utils";

/** "£1.5M" when that's the exact figure, else every digit: these are agreed. */
function Exact({ value }: { value: number }) {
  return <Money value={value} compact={value >= 1_000_000 && value % 100_000 === 0} />;
}

function Card({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="bg-surface p-4 ring-1 ring-inset ring-border sm:p-5">
      <h3 id={id} className="scroll-mt-20 text-section font-semibold text-text">{title}</h3>
      <div className="divide-y divide-rule">{children}</div>
    </section>
  );
}

function Row({ label, value, note, below, big, total }: {
  label: ReactNode;
  value: ReactNode;
  /** Under the label. */
  note?: ReactNode;
  /** Under the value. */
  below?: ReactNode;
  /** An amount in the fee card. */
  big?: boolean;
  /** A sum: a rule in the text's colour above it. */
  total?: boolean;
}) {
  return (
    <div className={`flex items-center justify-between gap-3 py-3 last:pb-0 ${total ? "border-t-2 border-t-text" : ""}`}>
      <div className="min-w-0">
        <p className="text-body text-text">{label}</p>
        {note && <div className="text-small text-text-muted">{note}</div>}
      </div>
      <div className="min-w-0 text-right">
        <div className={big ? "text-section font-bold tabular-nums text-text" : "text-body font-semibold text-text"}>{value}</div>
        {below && <div className="text-small text-text-muted">{below}</div>}
      </div>
    </div>
  );
}

function Disclosure({ id, open, onToggle, children }: { id: string; open: boolean; onToggle: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={id}
      onClick={onToggle}
      className="-my-2.5 inline-flex min-h-11 items-center gap-1 font-semibold text-accent lg:my-0 lg:min-h-0"
    >
      {children} <span aria-hidden>{open ? "⌃" : "⌄"}</span>
    </button>
  );
}

const PAYER: Record<string, string> = { BUYER: "the buying club", SELLER: "the selling club", PLAYER: "the player" };
const STALE = 60 * 86_400_000;

/**
 * Everything agreed on the deal (app-refresh 8.2): the money in one card, set
 * against the model's value, and the loan's or the transfer's terms in
 * another. The player's own terms, the agent's commission and the medical
 * get a third once any of them exists. The schedule and add-ons open in place.
 */
export default function DealTermsCard({
  deal, side, isPlayer, isBuyer, fairValue, canRecordMedical, onRecordMedical, scheduleOpen, onToggleSchedule,
  canManagePostCompletion = false, onMarkInstalmentPaid, onUpdateClauseStatus,
  instalmentPending = false, clausePending = false,
}: {
  deal: Deal;
  /** Whose deal it is to the viewer: null for agents, the player and staff. */
  side: "buyer" | "seller" | null;
  isPlayer: boolean;
  isBuyer: boolean;
  fairValue: FairValueSignal | null;
  canRecordMedical: boolean;
  onRecordMedical: () => void;
  scheduleOpen: boolean;
  onToggleSchedule: () => void;
  canManagePostCompletion?: boolean;
  onMarkInstalmentPaid?: (instalmentId: string) => void;
  onUpdateClauseStatus?: (clauseId: string, status: "TRIGGERED" | "PAID") => void;
  instalmentPending?: boolean;
  clausePending?: boolean;
}) {
  const confirm = useConfirm();
  const [addonsOpen, setAddonsOpen] = useState(false);
  const loan = deal.deal_type === "LOAN";
  const open = deal.status === "IN_PROGRESS" || deal.status === "PENDING_COMPLETION";
  const terms = deal.personal_terms;
  const P = deal.player?.name ?? "the player";
  const B = deal.buyer_club?.name ?? "The buying club";
  const S = deal.seller_club?.name ?? "his club";
  const buyer = side === "buyer" ? "You" : B;
  const wage = deal.agreed_wage_weekly ?? terms?.wage_weekly ?? null;
  const wageFromProposal = deal.agreed_wage_weekly == null && terms?.wage_weekly != null;
  const contract = contractSpan(deal.contract_end_date ?? terms?.contract_end_date, deal.contract_length_years ?? terms?.length_years);
  const bonus = deal.signing_bonus ?? terms?.signing_bonus ?? null;
  const medical = deal.medical_check;

  // The money
  const fee = Number(deal.agreed_fee ?? 0);
  const purchase = loan && deal.option_to_buy != null ? Number(deal.option_to_buy) : null;
  const total = loan ? modelReference(deal) : null;
  const model = isPlayer ? null : fairValue;
  const gap = model?.divergence ? modelGap(model.divergence.pct, isBuyer ? "buyer" : "seller", model.confidence) : null;

  // A loan's wages: who pays, out of what
  const pct = wageSharePct(deal);
  const loanWage = deal.agreed_wage_weekly != null ? Number(deal.agreed_wage_weekly) : null;
  const wages = loanWage == null
    ? pct === 100 ? "All" : pct === 0 ? "None" : `${pct}%`
    : pct === 100 ? `All ${formatCurrency(loanWage)} a week`
    : `${pct === 0 ? "None" : formatCurrency(Math.round((loanWage * pct) / 100))} of ${formatCurrency(loanWage)} a week`;

  // On a loan his wage is above; it's the player's own terms only once they're proposed.
  const showWage = wage != null && (!loan || terms != null);
  const hasCommission = deal.agent_commission_pct != null || deal.agent_commission_amount != null;
  const showPlayer = showWage || bonus != null || hasCommission || terms != null || medical != null || canRecordMedical;

  async function openEvidence(e: React.MouseEvent) {
    e.preventDefault();
    const res = await api.get(
      `/deals/${deal.id}/attachments/${terms!.consent_evidence_attachment_id}/download`,
      { responseType: "blob" },
    );
    window.open(URL.createObjectURL(res.data), "_blank");
  }

  return (
    <div className="@container">
      <div className="grid items-start gap-4 @xl:grid-cols-2 @xl:gap-5">
        <div className="min-w-0 space-y-4">
          <Card id="deal-fee-heading" title={side === "seller" ? `What ${S} get` : `What ${side === "buyer" ? "you" : B} pay`}>
            <Row
              big
              label={loan ? "Loan fee" : "Fee"}
              value={fee > 0 ? <Exact value={fee} /> : "None"}
              note={deal.fee_undisclosed && "Undisclosed on transfer feed"}
            />
            {purchase != null && (
              <Row
                big
                label={`${buyer} ${deal.obligation_to_buy ? "must" : "can"} then buy him for`}
                value={<Exact value={purchase} />}
                note={deal.obligation_to_buy && deal.obligation_conditions && `Only if: ${deal.obligation_conditions}`}
              />
            )}
            {total && (
              <Row big total label={deal.obligation_conditions ? "Total if he’s bought" : "Total"} value={<Exact value={total.amount} />} />
            )}
            {model && (
              <Row
                big
                label="Model value"
                note={<>
                  range {formatCompact(Number(model.fair_value_low))} to {formatCompact(Number(model.fair_value_high))}
                  {!gap && model.confidence === "LOW" && ", low confidence"}
                  {Date.now() - new Date(model.as_of).getTime() > STALE && <span className="block text-warning-text">as of {formatDate(model.as_of)}</span>}
                </>}
                value={<span className="inline-flex items-center gap-1">{formatCompact(Number(model.fair_value))}<ValuationBreakdownPopover signal={model} /></span>}
                below={gap && <span className={`font-semibold ${gap.colour}`}>{loan ? "Total" : "Fee"} is {gap.short}</span>}
              />
            )}
          </Card>

          {showPlayer && (
            <Card id="deal-player-heading" title="Player and agent">
              {showWage && (
                <Row
                  label="Wage"
                  value={formatWage(Number(wage))}
                  below={contract && `Contract ${contract}`}
                  note={wageFromProposal && terms?.player_consent !== "AGREED" && (
                    <span className="text-warning-text">Proposed, waiting for {terms?.proposed_by === "PLAYER" ? deal.buyer_club?.name ?? "the buying club" : P}</span>
                  )}
                />
              )}
              {bonus != null && <Row label="Signing bonus" value={formatCurrency(bonus)} />}
              {terms && (
                <Row
                  label="Terms agreed"
                  value={terms.player_consent === "AGREED" ? <span className="text-success-text">Agreed</span>
                    : terms.player_consent === "DECLINED" ? "Declined"
                    : <span className="text-warning-text">Waiting</span>}
                  below={terms.player_consent === "AGREED" && terms.agreed_at && formatDate(terms.agreed_at)}
                  note={isBuyer && terms.consent_evidence_attachment_id && (
                    <a
                      href={`${api.defaults.baseURL ?? ""}/deals/${deal.id}/attachments/${terms.consent_evidence_attachment_id}/download`}
                      onClick={openEvidence}
                      className="inline-flex min-h-11 items-center font-semibold text-accent hover:underline lg:min-h-0"
                    >
                      View signed copy
                    </a>
                  )}
                />
              )}
              {hasCommission && (
                <Row
                  label="Agent commission"
                  note={deal.commission_payer && `Paid by ${PAYER[deal.commission_payer] ?? deal.commission_payer.toLowerCase()}`}
                  value={[
                    deal.agent_commission_pct != null ? `${(Number(deal.agent_commission_pct) * 100).toFixed(1)}%` : null,
                    deal.agent_commission_amount != null ? formatCurrency(Number(deal.agent_commission_amount)) : null,
                  ].filter(Boolean).join(", ")}
                />
              )}
              {(medical || canRecordMedical) && (
                <Row
                  label="Medical"
                  note={medical?.notes}
                  value={!medical ? <span className="font-medium text-text-secondary">Not recorded yet</span>
                    : medical.status === "PASSED" ? <span className="text-success-text">Passed</span>
                    : medical.status === "FAILED" ? <span className="text-danger-text">Failed</span>
                    : <span className="text-warning-text">In progress</span>}
                  below={<>
                    {medical && formatDate(medical.updated_at)}
                    {canRecordMedical && (
                      <button type="button" onClick={onRecordMedical} className="block min-h-11 w-full text-right font-semibold text-accent hover:underline lg:min-h-0">
                        {!medical || medical.status === "PENDING" ? "Record result" : "Change"}
                      </button>
                    )}
                  </>}
                />
              )}
            </Card>
          )}
        </div>

        <Card id="deal-terms-heading" title={loan ? "Loan terms" : "Deal terms"}>
          {loan && (
            <>
              <Row label="Starts" value={formatDate(deal.loan_start)}
                note={loanStartPassed(deal) && <span className="font-semibold text-warning-text">This date has passed</span>} />
              <Row label="Ends" value={formatDate(deal.loan_end)} note={purchase == null && `He then goes back to ${side === "seller" ? "you" : S}`} />
              <Row label={`${buyer} pay his wages`} value={wages} />
              <Row label="Early recall" value={deal.recall_allowed ? `${side === "seller" ? "You" : S} can recall him` : "Not allowed"} />
            </>
          )}
          {(!loan || deal.instalments.length > 0) && (
            <Row
              label="Payment"
              value={deal.instalments.length === 0 ? "On completion" : (
                <Disclosure id="deal-schedule" open={scheduleOpen} onToggle={onToggleSchedule}>
                  {deal.instalments.length} instalments
                </Disclosure>
              )}
            />
          )}
          {scheduleOpen && deal.instalments.length > 0 && (
            <ul id="deal-schedule" className="space-y-3 py-3 last:pb-0">
            {deal.instalments.map((inst) => (
              <li key={inst.id} className="flex flex-wrap items-center justify-between gap-3 text-body">
                <span className="text-text-secondary">{formatDate(inst.due_date)}</span>
                <span className="font-semibold text-text">{formatCurrency(inst.amount)}</span>
                <div className="flex items-center gap-3">
                  <span className={inst.paid ? "text-success-text" : "text-text-muted"}>
                    {inst.paid ? `Paid ${inst.paid_at ? formatDate(inst.paid_at) : ""}` : "Pending"}
                  </span>
                  {canManagePostCompletion && !inst.paid && onMarkInstalmentPaid && (
                    <button
                      type="button"
                      disabled={instalmentPending}
                      onClick={async () => {
                        const ok = await confirm({
                          title: "Mark instalment paid?",
                          message: `Record the ${formatCurrency(inst.amount)} instalment due ${formatDate(inst.due_date)} as paid. This updates both clubs' transfer budgets.`,
                          confirmLabel: "Mark paid",
                        });
                        if (ok) onMarkInstalmentPaid(inst.id);
                      }}
                      className="inline-flex min-h-11 items-center px-2.5 py-1 text-caption font-semibold text-accent ring-1 ring-border hover:bg-surface-hover disabled:opacity-50 lg:min-h-0"
                    >
                      Mark paid
                    </button>
                  )}
                </div>
              </li>
            ))}
            </ul>
          )}
          {deal.sell_on_pct != null && <Row label="Sell-on" value={`${(Number(deal.sell_on_pct) * 100).toFixed(1)}% of the next sale`} />}
          {deal.clauses.length > 0 && (
            <Row
              label="Add-ons"
              value={<Disclosure id="deal-addons" open={addonsOpen} onToggle={() => setAddonsOpen((v) => !v)}>
                {deal.clauses.length} add-on{deal.clauses.length === 1 ? "" : "s"}
              </Disclosure>}
            />
          )}
          {addonsOpen && deal.clauses.length > 0 && (
            <ul id="deal-addons" className="space-y-2 py-3 last:pb-0">
            {deal.clauses.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 bg-surface-inset px-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="text-body font-semibold capitalize text-text-secondary">{c.clause_type.toLowerCase()}</p>
                  <p className="truncate text-small text-text-muted">{c.trigger_description}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-body font-semibold text-text">{formatCurrency(c.amount)}</p>
                  {c.cap != null && <p className="text-small text-text-muted">cap {formatCurrency(c.cap)}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`px-1.5 py-0.5 text-caption font-semibold ${
                    c.status === "PAID" ? "bg-success-bg text-success-text"
                      : c.status === "TRIGGERED" ? "bg-warning-bg text-warning-text"
                      : "bg-surface text-text-secondary"
                  }`}>{c.status === "PAID" ? "Paid" : c.status === "TRIGGERED" ? "Triggered" : "Pending"}</span>
                  {canManagePostCompletion && onUpdateClauseStatus && c.status === "PENDING" && (
                    <button
                      type="button"
                      disabled={clausePending}
                      onClick={async () => {
                        const ok = await confirm({
                          title: "Mark add-on triggered?",
                          message: `Record that "${c.trigger_description}" (${formatCurrency(c.amount)}) has been triggered.`,
                          confirmLabel: "Mark triggered",
                        });
                        if (ok) onUpdateClauseStatus(c.id, "TRIGGERED");
                      }}
                      className="inline-flex min-h-11 items-center bg-surface px-2.5 py-1 text-caption font-semibold text-accent ring-1 ring-border hover:bg-surface-hover disabled:opacity-50 lg:min-h-0"
                    >
                      Mark triggered
                    </button>
                  )}
                  {canManagePostCompletion && onUpdateClauseStatus && c.status !== "PAID" && (
                    <button
                      type="button"
                      disabled={clausePending}
                      onClick={async () => {
                        const ok = await confirm({
                          title: "Mark add-on paid?",
                          message: `Record that "${c.trigger_description}" (${formatCurrency(c.amount)}) has been settled.`,
                          confirmLabel: "Mark paid",
                        });
                        if (ok) onUpdateClauseStatus(c.id, "PAID");
                      }}
                      className="inline-flex min-h-11 items-center bg-surface px-2.5 py-1 text-caption font-semibold text-accent ring-1 ring-border hover:bg-surface-hover disabled:opacity-50 lg:min-h-0"
                    >
                      Mark paid
                    </button>
                  )}
                </div>
              </li>
            ))}
            </ul>
          )}
          {open && (
            <p className="pt-3 text-small text-text-muted">
              These terms are fixed. To change them, collapse the deal and start again.
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}
