import { useAuth } from "../../hooks/useAuth";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import { getApiError } from "../../lib/utils";
import type { NotificationPreferencesResponse } from "../../types/api";
import Card from "../ui/Card";
import Spinner from "../ui/Spinner";

/**
 * Every notification type, with a switch per channel: In-app, Email and
 * Push. FYI types are never pushed, so their Push switch is disabled
 * (docs/feature_spec/mobile-notifications §7.3, 5c).
 */

export function MiniToggle({
  value, disabled, onChange, label, title,
}: { value: boolean; disabled: boolean; onChange: () => void; label: string; title?: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={value}
      disabled={disabled}
      onClick={onChange}
      aria-label={label}
      title={title ?? label}
      className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-50 ${
        value ? "bg-accent" : "bg-border"
      }`}
    >
      <span
        className={`pointer-events-none inline-block h-4 w-4 rounded-full bg-white shadow ring-0 transition-transform ${
          value ? "translate-x-4" : "translate-x-0"
        }`}
      />
    </button>
  );
}

export const TYPE_LABELS: Record<string, string> = {
  OFFER_RECEIVED:       "Offer received",
  OFFER_ACCEPTED:       "Offer accepted",
  OFFER_REJECTED:       "Offer rejected",
  OFFER_COUNTERED:      "Counter-offer received",
  OFFER_WITHDRAWN:      "Offer withdrawn by other party",
  OFFER_EXPIRING:       "Offer expiring soon",
  OFFER_COMPETITION:    "Your place among the offers changed",
  OFFER_MESSAGE:        "New message in a negotiation",
  DEAL_COMPLETED:       "Deal completed",
  DEAL_COLLAPSED:       "Deal collapsed",
  SALE_REOPENED:        "A listing you made an offer on is open again after its deal collapsed",
  DEAL_SLA_BREACHED:    "A deal's paperwork is past its expected deadline",
  DEAL_EXPIRING:        "A deal collapses when the window closes unless it completes",
  DEAL_PERSONAL_TERMS_SENT: "Personal terms sent for the player's answer",
  DEAL_SELL_ON:         "A sell-on clause pays out to you",
  DEAL_AGENT_INVITED:   "You are invited to negotiate a transfer",
  RELEASE_CLAUSE_TRIGGERED: "A club meets one of your players' release clauses",
  PLAYER_AVAILABLE:     "Shortlisted player becomes available",
  VERIFICATION_APPROVED: "Verification request approved",
  VERIFICATION_REJECTED: "Verification request rejected",
  REPRESENTATION_STARTED: "An agent starts representing you",
  REPRESENTATION_REVOKED: "A player ends your representation mandate",
  REPRESENTATION_EXPIRED: "A representation mandate expires",
  PERSONAL_TERMS_DECISION: "Player accepts/declines personal terms",
  INSTALMENT_DUE: "Deal instalment due or overdue",
  DEAL_CLAUSE_TRIGGERED: "Add-on/bonus clause triggered",
  NEGOTIATION_MESSAGE: "New negotiation message or deal comment",
  CLIENT_ALERT: "Client alert (contract expiry, valuation change, club interest)",
  STAFF_INVITATION: "A team member accepts your invitation",
  APPROVAL_REQUESTED: "A spending approval needs your decision",
  LOAN_STARTED: "A loan you agreed has started",
  LOAN_ENDING_SOON: "A loan is ending within two weeks",
  LOAN_ENDED: "A loan has ended and the player has returned",
  LOAN_RECALLED: "A parent club has recalled their player early",
  LOAN_CONVERTED: "A loan is turning into a permanent transfer",
  ENQUIRY_RECEIVED: "A club asks about one of your players, or if you want one of theirs",
  ENQUIRY_REPLIED: "A reply in one of your enquiries",
  LITE_QUESTION: "A question from a colleague, or an answer to yours",
  REGISTRATION_UPDATED: "A player joins or leaves your squad without a transfer: his contract ends, or TransferEx staff match a real-world move",
  DEADLINE_DAY: "The window closes in 24, 6 or 2 hours and you have transfers open",
  REAL_WORLD_MOVES: "External match data has players from your squad at other clubs",
  MOVE_REMINDER: "Someone is waiting on your move in a transfer",
  MOVE_ESCALATED: "A transfer has waited on your move for a week, or after two reminders",
  MOVE_STALLED: "A transfer you're part of is stuck with someone else, and has been escalated",
  DEAL_PAPERWORK: "The other club completes a paperwork step, or the paperwork is done",
  DAILY_DIGEST: "A morning email of what is waiting on you — sent only when something is",
  APPROVAL_DECIDED: "Your spending request is decided",
  HELD_ACTION_FAILED: "A bid, counter or answer you confirmed in Lite couldn't be sent",
  DEAL_CANCELLATION_REQUESTED: "The other club asks to cancel a confirmed transfer",
  PRE_CONTRACT_NOTICE: "A club tells you it has opened pre-contract talks with one of your players (FIFA Art. 18.3)",
};

const TYPE_GROUPS: { label: string; types: string[]; userTypes?: string[] }[] = [
  // First: for a club that visits a few times a week, this one email is the
  // thing most likely to stop an offer expiring unseen.
  { label: "Daily summary", types: ["DAILY_DIGEST"] },
  {
    label: "Offers",
    types: ["SALE_REOPENED", "ENQUIRY_RECEIVED", "ENQUIRY_REPLIED", "OFFER_RECEIVED", "OFFER_ACCEPTED", "OFFER_REJECTED", "OFFER_COUNTERED", "OFFER_WITHDRAWN", "OFFER_EXPIRING", "OFFER_COMPETITION", "OFFER_MESSAGE", "RELEASE_CLAUSE_TRIGGERED", "HELD_ACTION_FAILED"],
    userTypes: ["CLUB"],
  },
  {
    label: "Deals",
    types: ["DEAL_COMPLETED", "DEAL_COLLAPSED", "DEAL_PERSONAL_TERMS_SENT", "PERSONAL_TERMS_DECISION", "DEAL_PAPERWORK", "DEAL_SLA_BREACHED", "DEAL_EXPIRING", "INSTALMENT_DUE", "DEAL_CLAUSE_TRIGGERED", "DEAL_SELL_ON", "NEGOTIATION_MESSAGE", "DEAL_AGENT_INVITED", "PRE_CONTRACT_NOTICE", "DEAL_CANCELLATION_REQUESTED"],
  },
  { label: "Scouting", types: ["PLAYER_AVAILABLE"], userTypes: ["CLUB"] },
  { label: "Representation", types: ["REPRESENTATION_STARTED", "REPRESENTATION_REVOKED", "REPRESENTATION_EXPIRED"], userTypes: ["AGENT", "PLAYER"] },
  { label: "Client intelligence", types: ["CLIENT_ALERT"], userTypes: ["AGENT"] },
  { label: "Verification", types: ["VERIFICATION_APPROVED", "VERIFICATION_REJECTED"] },
  { label: "Team & approvals", types: ["STAFF_INVITATION", "APPROVAL_REQUESTED", "APPROVAL_DECIDED", "LITE_QUESTION"], userTypes: ["CLUB"] },
  { label: "Reminders", types: ["MOVE_REMINDER", "MOVE_ESCALATED", "MOVE_STALLED"] },
  { label: "Squad", types: ["REAL_WORLD_MOVES", "REGISTRATION_UPDATED"], userTypes: ["CLUB"] },
  { label: "Transfer window", types: ["DEADLINE_DAY"], userTypes: ["CLUB"] },
  { label: "Loans", types: ["LOAN_STARTED", "LOAN_ENDING_SOON", "LOAN_ENDED", "LOAN_RECALLED", "LOAN_CONVERTED"], userTypes: ["CLUB"] },
];

type Channel = "enabled" | "email_enabled" | "push_enabled";

const FYI_PUSH_TITLE = "Not pushed: these stay in the app";

type Tier = "YOUR_MOVE" | "HEADS_UP" | "FYI";
/** The three rows Settings starts with; every type is behind "Show every type". */
const TIERS: { tier: Tier; label: string; hint: string }[] = [
  { tier: "YOUR_MOVE", label: "Your move", hint: "Offers, counters, approvals and terms waiting on you" },
  { tier: "HEADS_UP", label: "Heads-up", hint: "Replies, messages, bids, accepted or rejected offers, deal alerts. A message is emailed only if you haven't read it after 30 minutes" },
  { tier: "FYI", label: "For your information", hint: "Everything else: completed deals, loans, verification, team" },
];

export default function NotificationTypesTable() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data, isLoading, isError } = useQuery<NotificationPreferencesResponse>({
    queryKey: ["notifications", "preferences"],
    queryFn: () => api.get<NotificationPreferencesResponse>("/notifications/preferences").then((r) => r.data),
  });

  const [showAll, setShowAll] = useState(false);
  const tierMutation = useMutation({
    mutationFn: ({ tier, channel, value }: { tier: Tier; channel: Channel; value: boolean }) =>
      api
        .patch<NotificationPreferencesResponse>(`/notifications/preferences/tier/${tier}`, { [channel]: value })
        .then((r) => r.data),
    onSuccess: (newData) => queryClient.setQueryData(["notifications", "preferences"], newData),
  });

  const mutation = useMutation({
    mutationFn: ({ type, channel, value }: { type: string; channel: Channel; value: boolean }) =>
      api
        .patch<NotificationPreferencesResponse>(`/notifications/preferences/${type}`, { [channel]: value })
        .then((r) => r.data),
    onSuccess: (newData) => queryClient.setQueryData(["notifications", "preferences"], newData),
  });

  if (isLoading) {
    return <div className="flex items-center justify-center py-8"><Spinner size="sm" /></div>;
  }
  if (isError || !data) {
    return (
      <div className="rounded-xl bg-danger-bg px-5 py-4 text-small text-danger-text ring-1 ring-danger-border">
        Failed to load preferences.
      </div>
    );
  }

  const prefMap = Object.fromEntries(data.preferences.map((p) => [p.type, p]));
  const inTier = (tier: Tier) => data.preferences.filter((p) => p.tier === tier && p.type !== "DAILY_DIGEST");
  const vars = mutation.variables;
  const pending = (type: string, channel: Channel) => mutation.isPending && vars?.type === type && vars?.channel === channel;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-end gap-4 px-5 eyebrow text-text-secondary sm:gap-6">
        <span className="flex w-9 justify-center whitespace-nowrap">In-app</span>
        <span className="flex w-9 justify-center whitespace-nowrap">Email</span>
        <span className="flex w-9 justify-center whitespace-nowrap">Push</span>
      </div>

      {!showAll && (
        <Card noPadding>
          <div className="divide-y divide-rule-faint">
            {(() => {
              const digest = prefMap["DAILY_DIGEST"];
              const on = (digest?.enabled ?? true) && (digest?.email_enabled ?? true);
              return (
                <div className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="text-body font-medium text-text">Daily summary</p>
                    <p className="text-small text-text-muted">One email a morning with what&rsquo;s waiting on you</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-4 sm:gap-6">
                    <span className="w-9" />
                    <div className="flex w-9 justify-center">
                      <MiniToggle value={on} disabled={pending("DAILY_DIGEST", "email_enabled")}
                        onChange={() => mutation.mutate({ type: "DAILY_DIGEST", channel: "email_enabled", value: !on })}
                        label="Email: Daily summary" />
                    </div>
                    <span className="w-9" />
                  </div>
                </div>
              );
            })()}
            {TIERS.map(({ tier, label, hint }) => {
              const types = inTier(tier);
              const all = (key: Channel) => types.every((p) => p[key]);
              const some = (key: Channel) => types.some((p) => p[key]);
              const busy = (key: Channel) => tierMutation.isPending && tierMutation.variables?.tier === tier && tierMutation.variables?.channel === key;
              const cell = (key: Channel, name: string, disabled = false, title?: string) => (
                <div className="flex w-9 flex-col items-center">
                  <MiniToggle
                    value={!disabled && all(key)}
                    disabled={disabled || busy(key)}
                    onChange={() => tierMutation.mutate({ tier, channel: key, value: !all(key) })}
                    label={`${name}: ${label}`}
                    title={title}
                  />
                  {!disabled && !all(key) && some(key) && <span className="mt-0.5 text-small text-text-muted">some</span>}
                </div>
              );
              return (
                <div key={tier} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="text-body font-medium text-text">{label}</p>
                    <p className="text-small text-text-muted">{hint}</p>
                  </div>
                  <div className="flex shrink-0 items-start gap-4 sm:gap-6">
                    {cell("enabled", "In-app")}
                    {cell("email_enabled", "Email")}
                    {cell("push_enabled", "Push", tier === "FYI", tier === "FYI" ? FYI_PUSH_TITLE : undefined)}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <button
        type="button"
        onClick={() => setShowAll((v) => !v)}
        aria-expanded={showAll}
        className="px-1 text-body font-semibold text-accent hover:underline"
      >
        {showAll ? "Show three rows instead" : "Show every type"}
      </button>

      {showAll && TYPE_GROUPS.filter((g) => !g.userTypes || !user?.user_type || g.userTypes.includes(user.user_type)).map((group) => (
        <Card key={group.label} noPadding>
          <div className="border-b border-rule px-5 py-2.5">
            <p className="text-caption font-semibold text-text-secondary">{group.label}</p>
          </div>
          <div className="divide-y divide-rule-faint">
            {group.types.map((type) => {
              const pref = prefMap[type];
              const enabled = pref?.enabled ?? true;
              const emailEnabled = pref?.email_enabled ?? true;
              const pushEnabled = pref?.push_enabled ?? true;
              const fyi = pref?.tier === "FYI";
              const label = TYPE_LABELS[type] ?? type;
              return (
                <div key={type} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0 text-small text-text">{label}</span>
                  <div className="flex shrink-0 items-center gap-4 sm:gap-6">
                    <div className="flex w-9 justify-center">
                      <MiniToggle
                        value={enabled}
                        disabled={pending(type, "enabled")}
                        onChange={() => mutation.mutate({ type, channel: "enabled", value: !enabled })}
                        label={`In-app: ${label}`}
                      />
                    </div>
                    <div className="flex w-9 justify-center">
                      <MiniToggle
                        value={emailEnabled}
                        disabled={pending(type, "email_enabled")}
                        onChange={() => mutation.mutate({ type, channel: "email_enabled", value: !emailEnabled })}
                        label={`Email: ${label}`}
                      />
                    </div>
                    <div className="flex w-9 justify-center">
                      <MiniToggle
                        value={fyi ? false : pushEnabled && enabled}
                        disabled={fyi || !enabled || pending(type, "push_enabled")}
                        onChange={() => mutation.mutate({ type, channel: "push_enabled", value: !pushEnabled })}
                        label={`Push: ${label}`}
                        title={fyi ? FYI_PUSH_TITLE : !enabled ? "Turn on in-app first: a push needs the notification" : undefined}
                      />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      ))}

      {tierMutation.isError && (
        <p className="text-body text-danger-text">{getApiError(tierMutation.error, "Failed to save preference.")}</p>
      )}
      {mutation.isError && (
        <p className="text-body text-danger-text">{getApiError(mutation.error, "Failed to save preference.")}</p>
      )}
    </div>
  );
}
