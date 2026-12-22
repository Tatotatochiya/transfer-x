import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuthStore } from "../../store/auth";
import { formatDate } from "../../lib/utils";

/**
 * TX-05: owners, approvers and TransferEx staff are asked to turn on
 * two-factor sign-in. Until the grace period ends it's a banner; after
 * that the server refuses everything else, so the app goes straight to
 * set-up on the account page.
 */
export default function TwoFactorPrompt() {
  const user = useAuthStore((s) => s.user);
  const { pathname } = useLocation();
  if (!user || user.viewed_by || !user.two_factor_needed || user.two_factor_enabled) return null;
  if (user.two_factor_required && pathname !== "/account") return <Navigate to="/account#two-factor" replace />;
  return (
    <div role="status" className="border-b border-warning-ring bg-warning-bg px-4 py-2.5 text-small text-warning-text lg:px-8">
      <span className="font-semibold">
        {user.two_factor_required
          ? "Set up two-factor sign-in to keep using TransferEx."
          : user.two_factor_required_from
            ? `Set up two-factor sign-in by ${formatDate(user.two_factor_required_from)}.`
            : "Set up two-factor sign-in."}
      </span>{" "}
      Your role can approve spending, so your account needs a code from your phone as well as your password.{" "}
      {pathname !== "/account" && <Link to="/account#two-factor" className="font-semibold underline">Set it up</Link>}
    </div>
  );
}
