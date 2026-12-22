import { useCallback, useEffect, useRef } from "react"; // useRef kept — guards against double-invocation in React Strict Mode
import { useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "../store/auth";
import api, { refreshAccessToken } from "../lib/api";
import { unsubscribe as unsubscribePush } from "../lib/push";
import type { LoginResponse, User } from "../types/api";

/** Thrown by `login` when the account has two-factor on: answer the challenge with `verifyTwoFactor`. */
export class TwoFactorNeeded extends Error {
  constructor(public challenge: string) {
    super("Two-factor code needed");
  }
}

/**
 * Restore the session on page load: with a refresh token but no access token,
 * refresh silently. Called once, from the app's global setup. It used to run
 * inside `useAuth`, so every component using `useAuth` ran it too, and a public
 * page's first requests (sent before the session is back) refreshed on their
 * 401 at the same time: refreshes raced with the same rotated token, the loser
 * logged the user out, and a reload of the player market showed it signed
 * out. Now it runs once and shares the client's single refresh.
 */
export function useAuthBootstrap() {
  const { accessToken, refreshToken, setUser, setBootstrapping, logout, viewAs } = useAuthStore();
  const bootstrapped = useRef(false);

  useEffect(() => {
    if (bootstrapped.current) return;
    bootstrapped.current = true;

    // A view-as tab arrives with its access token and nothing else.
    if (viewAs && accessToken) {
      api.get<User>("/auth/me")
        .then((res) => setUser(res.data))
        .catch(() => logout())
        .finally(() => setBootstrapping(false));
      return;
    }

    if (!refreshToken || accessToken) {
      setBootstrapping(false);
      return;
    }

    refreshAccessToken()
      .then(() => api.get<User>("/auth/me"))
      .then((res) => {
        if (res) setUser(res.data);
      })
      .catch(() => {
        logout();
      })
      .finally(() => {
        setBootstrapping(false);
      });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
}

export function useAuth() {
  const { user, accessToken, refreshToken, setTokens, setUser, logout } =
    useAuthStore();
  const queryClient = useQueryClient();

  const finish = useCallback(
    async (data: LoginResponse): Promise<User> => {
      setTokens(data.access_token!, data.refresh_token!);
      const { data: me } = await api.get<User>("/auth/me");
      setUser(me);
      return me;
    },
    [setTokens, setUser]
  );

  const login = useCallback(
    async (email: string, password: string): Promise<User> => {
      const { data } = await api.post<LoginResponse>("/auth/login", { email, password });
      if (data.two_factor_challenge) throw new TwoFactorNeeded(data.two_factor_challenge);
      return finish(data);
    },
    [finish]
  );

  /** The second step of signing in: a code from the authenticator app, or a recovery code. */
  const verifyTwoFactor = useCallback(
    async (challenge: string, code: string): Promise<User> => {
      const { data } = await api.post<LoginResponse>("/auth/login/2fa", { challenge, code });
      return finish(data);
    },
    [finish]
  );

  const logoutAndRevoke = useCallback(async () => {
    try {
      // First, while still signed in: this device stops getting this
      // person's pushes, so the next person to sign in on it doesn't see them.
      // Not in a view-as tab: this browser's subscription is the staff member's.
      if (!useAuthStore.getState().viewAs) await unsubscribePush().catch(() => {});
      if (refreshToken) {
        await api.post("/auth/logout", { refresh_token: refreshToken });
      }
    } finally {
      logout();
      queryClient.clear();
    }
  }, [refreshToken, logout, queryClient]);

  return {
    user,
    accessToken,
    isAuthenticated: !!accessToken,
    isSuperuser: user?.is_superuser ?? false,
    userType: user?.user_type ?? null,
    isClub: user?.user_type === "CLUB",
    /** Owner or staff of a club: only then do club-only requests make sense. */
    hasClub: !!user?.has_club,
    /** A TransferEx staff account with no club: gets the admin sidebar. */
    isStaffAccount: !!user?.is_superuser && !user?.has_club,
    /** The staff member looking, in a read-only view-as tab. */
    viewedBy: user?.viewed_by ?? null,
    /** Demo mode: may start a demo. */
    canDemo: !!user?.can_demo,
    /** In a "play as this house club" demo tab: the tester playing it. */
    demoPlayedBy: user?.demo_played_by ?? null,
    isAgent: user?.user_type === "AGENT",
    isPlayer: user?.user_type === "PLAYER",
    login,
    verifyTwoFactor,
    logout: logoutAndRevoke,
  };
}
