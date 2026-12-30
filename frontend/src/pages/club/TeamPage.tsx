import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { StaffInviteResponse, TeamResponse } from "../../types/api";
import type { StaffRole } from "../../types/enums";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import Spinner from "../../components/ui/Spinner";
import { useConfirm } from "../../context/ConfirmContext";
import { useToast } from "../../context/ToastContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { getApiError, formatDateTime } from "../../lib/utils";

// Plain-language capability descriptions, straight from the D1 matrix — shown
// beside the role picker so an owner knows exactly what they're granting.
const ROLE_INFO: Record<StaffRole, { label: string; description: string; badge: "info" | "success" | "warning" | "neutral" }> = {
  SPORTING_DIRECTOR: {
    label: "Sporting Director",
    description: "Full deal authority: market, deals, club profile, and deciding spending approvals. Cannot manage the team itself.",
    badge: "success",
  },
  MANAGER: {
    label: "Transfer Manager",
    description: "Runs the market and deals day to day: listings, offers, deal-room actions. Large spends can require approval.",
    badge: "info",
  },
  FINANCE: {
    label: "Finance",
    description: "Manages club budgets, decides spending approvals, and settles post-completion instalments and add-ons. Cannot bid or make offers.",
    badge: "success",
  },
  SCOUT: {
    label: "Scout",
    description: "Scouting only: shortlists, player interest, and saved search views. Cannot bid, offer, or touch deals.",
    badge: "warning",
  },
  READONLY: {
    label: "Read-only",
    description: "Sees everything the club sees — squad, finance, listings, deals — and can change nothing.",
    badge: "neutral",
  },
};

const ROLE_ORDER: StaffRole[] = ["SPORTING_DIRECTOR", "MANAGER", "FINANCE", "SCOUT", "READONLY"];

export default function TeamPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { addToast } = useToast();
  const { can, isLoading: capsLoading } = useClubCapabilities();

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<StaffRole>("SCOUT");
  const [inviteError, setInviteError] = useState<string | null>(null);
  // The accept URL exists client-side only, right after creation — the raw
  // token is never stored server-side, so it can't be shown again later (D6).
  const [lastInvite, setLastInvite] = useState<{ email: string; url: string } | null>(null);

  const { data: team, isLoading } = useQuery<TeamResponse>({
    queryKey: ["clubs", "me", "staff"],
    queryFn: () => api.get<TeamResponse>("/clubs/me/staff").then((r) => r.data),
    enabled: can("TEAM_MANAGE"),
  });

  const inviteMutation = useMutation({
    mutationFn: (body: { email: string; role: StaffRole }) =>
      api.post<StaffInviteResponse>("/clubs/me/staff/invitations", body).then((r) => r.data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me", "staff"] });
      setLastInvite({ email: data.invitation.email, url: data.accept_url });
      setInviteEmail("");
      setInviteError(null);
    },
    onError: (err: unknown) => setInviteError(getApiError(err, "Failed to send invitation.")),
  });

  const revokeMutation = useMutation({
    mutationFn: (invitationId: string) => api.delete(`/clubs/me/staff/invitations/${invitationId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me", "staff"] });
      addToast("Invitation revoked", "info");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to revoke invitation."), "error"),
  });

  const roleMutation = useMutation({
    mutationFn: ({ staffId, role }: { staffId: string; role: StaffRole }) =>
      api.patch(`/clubs/me/staff/${staffId}`, { role }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me", "staff"] });
      addToast("Role updated", "success");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to change role."), "error"),
  });

  // Lite's "Ask {name}" goes to the team contact (one per club).
  const contactMutation = useMutation({
    mutationFn: ({ staffId, on }: { staffId: string; on: boolean }) =>
      api.put(`/clubs/me/staff/${staffId}/lite-contact`, { on }),
    onSuccess: (_r, v) => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me", "staff"] });
      queryClient.invalidateQueries({ queryKey: ["lite", "team-contact"] });
      addToast(v.on ? "Team contact set" : "Team contact cleared", "success");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Couldn't change the team contact."), "error"),
  });

  const removeMutation = useMutation({
    mutationFn: (staffId: string) => api.delete(`/clubs/me/staff/${staffId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me", "staff"] });
      addToast("Team member removed — their account is deactivated", "info");
    },
    onError: (err: unknown) => addToast(getApiError(err, "Failed to remove member."), "error"),
  });

  async function handleRemove(staffId: string, email: string) {
    const ok = await confirm({
      title: "Remove team member?",
      message: `${email} will lose access immediately and their account will be deactivated. This cannot be undone from here.`,
      confirmLabel: "Remove",
      variant: "danger",
    });
    if (ok) removeMutation.mutate(staffId);
  }

  function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    inviteMutation.mutate({ email: inviteEmail.trim(), role: inviteRole });
  }

  async function copyAcceptUrl(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      addToast("Invitation link copied", "success");
    } catch {
      addToast("Could not copy — select and copy the link manually", "warning");
    }
  }

  if (capsLoading || isLoading) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }

  if (!can("TEAM_MANAGE")) {
    return (
      <EmptyState
        title="Owner only"
        body="Only the club owner can manage the team."
        action={{ label: "Back to My Club", onClick: () => navigate("/club") }}
      />
    );
  }

  const staff = team?.staff ?? [];
  const invitations = team?.invitations ?? [];

  return (
    <div>
      <button
        onClick={() => navigate("/club")}
        className="mb-6 flex items-center gap-1.5 text-body text-text-muted hover:text-text transition-colors"
      >
        ← Back to My Club
      </button>

      <PageHeader
        title="Team"
        subtitle="Invite staff, set their roles, and manage who can act for your club"
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          {/* ── Active staff ── */}
          <Card noPadding>
            <div className="border-b border-rule px-5 py-3">
              <p className="text-caption font-semibold text-text-secondary">
                Staff ({staff.length})
              </p>
            </div>
            {staff.length === 0 ? (
              <p className="px-5 py-6 text-small text-text-muted">
                No staff yet — invite your sporting director, managers, scouts, or read-only
                board members using the invite form.
              </p>
            ) : (
              <div className="divide-y divide-rule-faint">
                {staff.map((member) => (
                  // The name has its own line until there's room for it beside the controls.
                  <div key={member.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                    <div className="min-w-0 basis-full break-words 2xl:flex-1 2xl:basis-0">
                      <p className="text-body font-medium text-text">{member.name ?? member.email}</p>
                      {member.name && <p className="text-small text-text-muted">{member.email}</p>}
                      <p className="mt-0.5 text-small text-text-muted">
                        Joined {formatDateTime(member.created_at)}
                      </p>
                    </div>
                    {member.is_lite_contact && <Badge variant="neutral">Team contact</Badge>}
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={contactMutation.isPending}
                      onClick={() => contactMutation.mutate({ staffId: member.id, on: !member.is_lite_contact })}
                      title="Questions from the Ask buttons in Lite go to the team contact"
                    >
                      {member.is_lite_contact ? "Not the contact" : "Make team contact"}
                    </Button>
                    <select
                      aria-label={`Role for ${member.name ?? member.email}`}
                      value={member.role}
                      onChange={(e) =>
                        roleMutation.mutate({ staffId: member.id, role: e.target.value as StaffRole })
                      }
                      disabled={roleMutation.isPending}
                      className="min-h-11 rounded-lg bg-surface-inset px-2 py-1.5 text-caption lg:min-h-0 text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                    >
                      {ROLE_ORDER.map((r) => (
                        <option key={r} value={r}>{ROLE_INFO[r].label}</option>
                      ))}
                    </select>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleRemove(member.id, member.email)}
                      loading={removeMutation.isPending}
                    >
                      <span className="text-danger-text">Remove</span>
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* ── Pending invitations ── */}
          <Card noPadding>
            <div className="border-b border-rule px-5 py-3">
              <p className="text-caption font-semibold text-text-secondary">
                Pending invitations ({invitations.length})
              </p>
            </div>
            {invitations.length === 0 ? (
              <p className="px-5 py-6 text-small text-text-muted">No pending invitations.</p>
            ) : (
              <div className="divide-y divide-rule-faint">
                {invitations.map((inv) => (
                  <div key={inv.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                    <div className="min-w-0 flex-1">
                      <p className="break-words text-body font-medium text-text">{inv.email}</p>
                      <p className="mt-0.5 text-small text-text-muted">
                        Expires {formatDateTime(inv.expires_at)}
                      </p>
                    </div>
                    <Badge variant={ROLE_INFO[inv.role].badge}>{ROLE_INFO[inv.role].label}</Badge>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => revokeMutation.mutate(inv.id)}
                      loading={revokeMutation.isPending}
                    >
                      <span className="text-danger-text">Revoke</span>
                    </Button>
                  </div>
                ))}
              </div>
            )}
            {invitations.length > 0 && (
              <p className="border-t border-rule px-5 py-2.5 text-small text-text-muted">
                For security, an invitation link is shown only once, when it's created. If a
                link is lost, revoke the invitation and send a new one.
              </p>
            )}
          </Card>
        </div>

        {/* ── Invite panel ── */}
        <div className="space-y-4 h-fit lg:sticky lg:top-6">
          <Card>
            <p className="mb-4 text-body font-semibold text-text">Invite a team member</p>
            <form onSubmit={handleInvite} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-caption font-medium text-text-muted">Email</label>
                <input
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="scout@yourclub.com"
                  className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-caption font-medium text-text-muted">Role</label>
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as StaffRole)}
                  className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
                >
                  {ROLE_ORDER.map((r) => (
                    <option key={r} value={r}>{ROLE_INFO[r].label}</option>
                  ))}
                </select>
                <p className="mt-2 text-small leading-relaxed text-text-muted">
                  {ROLE_INFO[inviteRole].description}
                </p>
              </div>
              {inviteError && <p className="text-body text-danger-text">{inviteError}</p>}
              <Button type="submit" variant="primary" size="sm" loading={inviteMutation.isPending}>
                Send invitation
              </Button>
            </form>
          </Card>

          {lastInvite && (
            <div className="rounded-xl bg-success-bg ring-1 ring-success-ring px-5 py-4">
              <p className="text-body font-semibold text-success-text">
                Invitation created for {lastInvite.email}
              </p>
              <p className="mt-1 text-small text-success-text/70">
                An email has been sent if email delivery is configured. This link is shown
                once — copy it now if you want to share it yourself.
              </p>
              <div className="mt-3 flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded bg-surface-inset px-2 py-1.5 text-caption text-text-secondary">
                  {lastInvite.url}
                </code>
                <Button variant="secondary" size="sm" onClick={() => copyAcceptUrl(lastInvite.url)}>
                  Copy
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
