import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";
import Button from "../../components/ui/Button";
import TransferExLogo from "../../components/brand/TransferExLogo";
import { getApiError } from "../../lib/utils";

/**
 * Self-service password reset request (/forgot-password).
 * Posts to POST /auth/password-reset/request, which always returns a neutral
 * 202 response so callers cannot check which emails exist.
 */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.post("/auth/password-reset/request", { email: email.trim() });
      setDone(true);
    } catch (err) {
      setError(getApiError(err, "Couldn't send a reset link just now. Please try again."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-page px-4">
      <div className="w-full max-w-[400px]">
        <div className="mb-8 text-center">
          <Link to="/welcome" aria-label="TransferEx home" className="inline-flex justify-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent">
            <TransferExLogo size={28} />
          </Link>
          <h1 className="mt-5 text-title-sm sm:text-title font-semibold text-text">Reset your password</h1>
          <p className="mt-1 text-small text-text-muted">
            Enter your account email and we'll send a one-time link if an account exists.
          </p>
        </div>

        <div className="rounded-xl bg-surface p-8 ring-1 ring-border">
          {done ? (
            <div className="text-center">
              <p className="text-body font-medium text-success-text">Check your inbox.</p>
              <p className="mt-2 text-small text-text-muted">
                If <span className="font-semibold text-text">{email.trim()}</span> matches an active account, a reset
                link has been sent. Links stay valid for 24 hours.
              </p>
              <Link to="/login" className="mt-5 inline-block text-body font-semibold text-accent hover:underline">
                Back to sign in
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <div className="rounded-lg bg-danger-bg px-4 py-3 text-small text-danger-text ring-1 ring-danger-border">
                  {error}
                </div>
              )}

              <div>
                <label htmlFor="email" className="mb-1.5 block text-small font-medium text-text-secondary">
                  Email address
                </label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg bg-surface px-3 py-2.5 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
                  placeholder="you@club.com"
                />
              </div>

              <Button type="submit" variant="primary" size="lg" loading={submitting} className="w-full mt-2">
                Send reset link
              </Button>
            </form>
          )}
        </div>

        <p className="mt-6 text-center text-small text-text-muted">
          Remembered it?{" "}
          <Link to="/login" className="text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
