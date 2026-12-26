import { useState } from "react";
import { useMutation } from "@tanstack/react-query";

import api from "../../lib/api";
import { formatDate, getApiError } from "../../lib/utils";
import { useAuthStore } from "../../store/auth";
import { useToast } from "../../context/ToastContext";
import type { User } from "../../types/api";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import Card from "../ui/Card";

const inputClass =
  "w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text ring-1 ring-input-border focus:outline-none focus:ring-accent";

/** The secret in groups of four, easier to type into an app by hand. */
function grouped(secret: string): string {
  return secret.match(/.{1,4}/g)?.join(" ") ?? secret;
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { addToast } = useToast();
  return (
    <div className="space-y-3">
      <p className="text-body text-text">
        Save these recovery codes somewhere safe. Each one signs you in once if you lose your phone. They won't be shown again.
      </p>
      <ul className="grid grid-cols-2 gap-2 rounded-lg bg-surface-inset p-3 font-mono text-body text-text" aria-label="Recovery codes">
        {codes.map((c) => <li key={c}>{c}</li>)}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="secondary"
          onClick={() => navigator.clipboard?.writeText(codes.join("\n")).then(() => addToast("Copied", "success"))}
        >
          Copy codes
        </Button>
        <Button size="sm" variant="primary" onClick={onDone}>I've saved them</Button>
      </div>
    </div>
  );
}

/**
 * Two-factor sign-in with an authenticator app (TX-05, backend
 * auth/two_factor.py). Owners, approvers and TransferEx staff are asked to
 * turn it on and, after a grace period, must; they can't turn it off.
 */
export default function TwoFactorCard() {
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [mode, setMode] = useState<"idle" | "new-codes" | "off">("idle");

  const reloadMe = () => api.get<User>("/auth/me").then((r) => setUser(r.data));
  const start = useMutation({
    mutationFn: () => api.post<{ secret: string; otpauth_uri: string }>("/auth/2fa/setup").then((r) => r.data),
    onSuccess: (d) => { setSetup(d); setCode(""); },
  });
  const enable = useMutation({
    mutationFn: () => api.post<{ recovery_codes: string[] }>("/auth/2fa/enable", { code }).then((r) => r.data),
    onSuccess: (d) => { setSetup(null); setCode(""); setCodes(d.recovery_codes); },
  });
  const newCodes = useMutation({
    mutationFn: () => api.post<{ recovery_codes: string[] }>("/auth/2fa/recovery-codes", { code }).then((r) => r.data),
    onSuccess: (d) => { setMode("idle"); setCode(""); setCodes(d.recovery_codes); },
  });
  const disable = useMutation({
    mutationFn: () => api.post("/auth/2fa/disable", { password, code }),
    onSuccess: () => { setMode("idle"); setCode(""); setPassword(""); void reloadMe(); },
  });

  if (!user) return null;
  const enabled = !!user.two_factor_enabled;
  const error = start.error ?? enable.error ?? newCodes.error ?? disable.error;

  return (
    <Card className="space-y-4">
      {codes ? (
        <RecoveryCodes codes={codes} onDone={() => { setCodes(null); void reloadMe(); }} />
      ) : setup ? (
        <form
          className="space-y-3"
          onSubmit={(e) => { e.preventDefault(); enable.mutate(); }}
        >
          <p className="text-body text-text">
            Add TransferEx to an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password or similar).
          </p>
          <p className="text-small text-text-secondary">
            On this phone, <a href={setup.otpauth_uri} className="text-accent hover:underline">open it in your authenticator app</a>.
            Otherwise, add an account by hand with this key:
          </p>
          <p className="rounded-lg bg-surface-inset px-3 py-2 font-mono text-body text-text break-all">{grouped(setup.secret)}</p>
          <div>
            <label htmlFor="tf-code" className="mb-1 block text-caption text-text-muted">The six-digit code the app shows</label>
            <input id="tf-code" inputMode="numeric" autoComplete="one-time-code" required value={code}
                   onChange={(e) => setCode(e.target.value)} className={inputClass} />
          </div>
          <div className="flex gap-2">
            <Button type="submit" size="sm" variant="primary" loading={enable.isPending} disabled={!code}>Turn on</Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setSetup(null)}>Cancel</Button>
          </div>
        </form>
      ) : enabled ? (
        <div className="space-y-3">
          <p className="text-body text-text">
            <Badge variant="success" className="mr-2">On</Badge>
            Signing in asks for a code from your authenticator app.
          </p>
          {mode === "idle" ? (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={() => { setMode("new-codes"); setCode(""); }}>New recovery codes</Button>
              {!user.two_factor_needed && (
                <Button size="sm" variant="ghost" onClick={() => { setMode("off"); setCode(""); }}>Turn off</Button>
              )}
            </div>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(e) => { e.preventDefault(); if (mode === "off") disable.mutate(); else newCodes.mutate(); }}
            >
              {mode === "off" && (
                <div>
                  <label htmlFor="tf-password" className="mb-1 block text-caption text-text-muted">Password</label>
                  <input id="tf-password" type="password" required value={password}
                         onChange={(e) => setPassword(e.target.value)} className={inputClass} />
                </div>
              )}
              <div>
                <label htmlFor="tf-code2" className="mb-1 block text-caption text-text-muted">A code from your authenticator app</label>
                <input id="tf-code2" inputMode="numeric" autoComplete="one-time-code" required value={code}
                       onChange={(e) => setCode(e.target.value)} className={inputClass} />
              </div>
              <div className="flex gap-2">
                <Button type="submit" size="sm" variant={mode === "off" ? "danger" : "primary"}
                        loading={disable.isPending || newCodes.isPending} disabled={!code}>
                  {mode === "off" ? "Turn off two-factor" : "Make new codes"}
                </Button>
                <Button type="button" size="sm" variant="ghost" onClick={() => setMode("idle")}>Cancel</Button>
              </div>
            </form>
          )}
          {user.two_factor_needed && (
            <p className="text-small text-text-muted">Your role needs two-factor sign-in, so it stays on.</p>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-body text-text">
            Protect your account with a code from your phone as well as your password.
          </p>
          {user.two_factor_needed && (
            <p className={`text-small ${user.two_factor_required ? "text-danger-text" : "text-warning-text"}`}>
              {user.two_factor_required
                ? "Your role needs two-factor sign-in. Set it up to keep using TransferEx."
                : user.two_factor_required_from
                  ? `Your role needs two-factor sign-in. Set it up by ${formatDate(user.two_factor_required_from)}.`
                  : "Your role needs two-factor sign-in."}
            </p>
          )}
          <Button size="sm" variant="secondary" loading={start.isPending} onClick={() => start.mutate()}>Set up two-factor</Button>
        </div>
      )}
      {error && <p className="text-small text-danger-text">{getApiError(error, "That didn't work. Try again.")}</p>}
    </Card>
  );
}
