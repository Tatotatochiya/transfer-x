import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import axios from "axios";
import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import Button from "../../components/ui/Button";
import TransferExLogo from "../../components/brand/TransferExLogo";

export default function LoginPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { login } = useAuth();

  const [email, setEmail]       = useState("");
  const [password, setPassword] = useState("");
  const [error, setError]       = useState<string | null>(null);
  const [loading, setLoading]   = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const me = await login(email, password);
      // Agents start on their pipeline, as "/" does (product decision, 2026-10-03).
      let dest = me.user_type === "AGENT" ? "/agent/pipeline"
               : me.user_type === "PLAYER" ? "/player/profile"
               : "/dashboard";
      // TransferEx staff start on the admin panel, whatever their account type.
      if (me.is_superuser) dest = "/admin";
      // Club members with Lite mode on land on the Lite home. If the
      // preference can't be read, the full app is the safe default.
      else if (me.user_type === "CLUB") {
        const prefs = await api.get<{ lite_mode: boolean }>("/users/me/preferences").then((r) => r.data).catch(() => null);
        if (prefs?.lite_mode) dest = "/lite";
      }
      // Back to where sign-in was asked for (an email decision, say). Only a
      // path on this site: never "//elsewhere" or a full URL.
      const next = params.get("next");
      if (next && next.startsWith("/") && !next.startsWith("//")) dest = next;
      navigate(dest, { replace: true });
    } catch (err) {
      console.error("Login error:", err);
      if (axios.isAxiosError(err) && !err.response) {
        setError("Can't reach the server. Check your connection and try again.");
      } else {
        // The server says when a username is shared by two accounts.
        const detail = axios.isAxiosError(err) ? err.response?.data?.detail : undefined;
        setError(typeof detail === "string" && detail.includes("email address")
          ? detail
          : "Invalid email, username or password.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-page px-4">
      <div className="w-full max-w-[400px]">
        {/* Logo */}
        <div className="mb-8 text-center">
          <Link to="/welcome" aria-label="TransferEx home" className="inline-flex justify-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
            <TransferExLogo size={28} />
          </Link>
          <h1 className="mt-5 text-title-sm sm:text-title font-semibold text-text">Sign in</h1>
          <p className="mt-1 text-small text-text-muted">Welcome back. Please enter your credentials.</p>
        </div>

        {/* Card */}
        <div className="rounded-xl bg-surface p-8 ring-1 ring-border">
          {error && (
            <div className="mb-4 rounded-lg bg-danger-bg px-4 py-3 text-small text-danger-text ring-1 ring-danger-border">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              {/* A username is the part of the email before the "@". */}
              <label htmlFor="email" className="mb-1.5 block text-small font-medium text-text-secondary">
                Email or username
              </label>
              <input
                id="email"
                type="text"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg bg-surface px-3 py-2.5 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
                placeholder="you@club.com or you"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="password" className="block text-small font-medium text-text-secondary">
                  Password
                </label>
                <Link to="/forgot-password" className="text-small text-accent hover:underline">
                  Forgot password?
                </Link>
              </div>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg bg-surface px-3 py-2.5 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
                placeholder="••••••••"
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              size="lg"
              loading={loading}
              className="w-full mt-2"
            >
              Sign in
            </Button>
          </form>
        </div>

        <p className="mt-6 text-center text-small text-text-muted">
          New to TransferEx?{" "}
          <Link to="/register" className="text-accent hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
