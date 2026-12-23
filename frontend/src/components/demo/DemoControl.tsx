import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import { useAuthStore } from "../../store/auth";
import { useConfirm } from "../../context/ConfirmContext";
import { useToast } from "../../context/ToastContext";
import { formatDate, getApiError } from "../../lib/utils";
import type { DemoRun } from "../../types/api";

/** Something in the demo where the house owes a move (backend demo/house.py `waiting`). */
interface Waiting {
  type: "offer" | "deal" | "enquiry" | "listing";
  id: string;
  link: string;
  player: string;
  what: string;
}

const SPEED_LABEL = { instant: "Straight away", realistic: "After a few minutes", manual: "When I say" } as const;

interface HouseClub {
  id: string;
  name: string;
  crest_url: string | null;
  personality: string | null;
}

/**
 * Demo mode (backend app/demo), for testers: start a demo, play a house
 * club in its own tab, and put everything back with Reset. Bottom-right on
 * every page, full app and Lite (on phones, above the tabs and the player
 * page's action bar). Hidden from everyone else, and inside a
 * view-as or play-as tab.
 */
export default function DemoControl() {
  const { canDemo, demoPlayedBy, viewedBy } = useAuth();
  const inTab = useAuthStore((s) => s.viewAs);
  if (!canDemo || demoPlayedBy || viewedBy || inTab) return null;
  return <DemoPill />;
}

function DemoPill() {
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { addToast } = useToast();
  const [open, setOpen] = useState(false);

  // On phones the page leaves room for the button at its end (AppShell).
  useEffect(() => {
    const root = document.documentElement;
    root.style.setProperty("--demo-pill-h", "3.5rem");
    return () => { root.style.removeProperty("--demo-pill-h"); };
  }, []);

  const { data } = useQuery<{ can_demo: boolean; run: DemoRun | null }>({
    queryKey: ["demo", "run"],
    queryFn: () => api.get("/demo/run").then((r) => r.data),
    refetchInterval: 15_000,
  });
  const run = data?.run ?? null;
  const waiting = useQuery<Waiting[]>({
    queryKey: ["demo", "waiting"],
    queryFn: () => api.get("/demo/waiting").then((r) => r.data),
    enabled: open && !!run,
    refetchInterval: open ? 10_000 : false,
  });
  const letMove = useMutation({
    mutationFn: (w: Waiting) => api.post(`/demo/waiting/${w.type}/${w.id}/move`),
    onSuccess: () => {
      queryClient.invalidateQueries();
      addToast("Done. They've made their move.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't make that move."), "error"),
  });
  const houses = useQuery<HouseClub[]>({
    queryKey: ["demo", "house-clubs"],
    queryFn: () => api.get("/demo/house-clubs").then((r) => r.data),
    enabled: open && !!run,
  });

  const done = () => {
    setOpen(false);
    queryClient.invalidateQueries();  // a reset can change anything on screen
  };
  const start = useMutation({
    mutationFn: () => api.post("/demo/run").then((r) => r.data),
    onSuccess: () => { done(); addToast("Demo started. Everything you do from now on can be reset.", "success"); },
    onError: (err) => addToast(getApiError(err, "Couldn't start a demo."), "error"),
  });
  const reset = useMutation({
    mutationFn: () => api.post<{ undone: number; skipped: unknown[] }>("/demo/run/reset").then((r) => r.data),
    onSuccess: (r) => {
      done();
      addToast(r.skipped.length
        ? `Demo reset. ${r.skipped.length} change${r.skipped.length === 1 ? " was" : "s were"} left because something real changed since; staff can see which in Admin → Demo.`
        : "Demo reset. Everything is back as it was.", r.skipped.length ? "warning" : "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't reset the demo."), "error"),
  });
  const keep = useMutation({
    mutationFn: () => api.post("/demo/run/keep"),
    onSuccess: () => { done(); addToast("Demo ended. Its changes stay.", "success"); },
    onError: (err) => addToast(getApiError(err, "Couldn't end the demo."), "error"),
  });
  const speed = useMutation({
    mutationFn: (value: { speed?: "instant" | "realistic" | "manual"; rivals?: "never" | "sometimes" | "always" }) =>
      api.patch("/demo/run", value),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["demo", "run"] }),
    onError: (err) => addToast(getApiError(err, "Couldn't change the speed."), "error"),
  });
  const playAs = useMutation({
    mutationFn: (clubId: string) =>
      api.post<{ access_token: string }>(`/demo/house-clubs/${clubId}/play-as`).then((r) => r.data),
    onSuccess: ({ access_token }) => {
      setOpen(false);
      window.open(`/view-as#view_as=${access_token}`, "_blank", "noopener");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't open that club."), "error"),
  });

  async function askReset() {
    if (!run) return;
    const ok = await confirm({
      title: "Reset your demo?",
      message: `This puts back all ${run.changes} change${run.changes === 1 ? "" : "s"} your demo made: offers, deals, money and squads. Anything real that changed since is left as it is.`,
      confirmLabel: "Reset demo",
      variant: "danger",
    });
    if (ok) reset.mutate();
  }

  if (!run) {
    return (
      <button
        type="button"
        onClick={() => start.mutate()}
        disabled={start.isPending}
        className="fixed bottom-[calc(1rem+var(--action-bar-h,0px)+var(--bottom-nav-h,0px))] right-4 z-[60] rounded-full bg-surface px-4 py-2 text-body font-semibold text-text shadow-lg ring-1 ring-border hover:ring-accent disabled:opacity-60"
      >
        Start demo
      </button>
    );
  }

  return (
    <div className="fixed bottom-[calc(1rem+var(--action-bar-h,0px)+var(--bottom-nav-h,0px))] right-4 z-[60] flex max-w-[calc(100vw-2rem)] flex-col items-end gap-2">
      {open && (
        <div role="dialog" aria-label="Demo" className="w-80 max-w-full rounded-2xl bg-surface p-4 text-small shadow-xl ring-1 ring-border">
          <p className="font-semibold text-text">Your demo</p>
          <p className="mt-1 text-text-secondary">
            {run.changes} change{run.changes === 1 ? "" : "s"} so far. Resets by itself on {run.resets_on ? formatDate(run.resets_on) : "—"}.
          </p>
          <p className="mt-3 text-caption font-semibold text-text-secondary">House clubs answer</p>
          <div role="radiogroup" aria-label="How fast house clubs answer" className="mt-1 flex gap-1 rounded-lg bg-surface-inset p-1">
            {(["instant", "realistic", "manual"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={(run.speed ?? "instant") === v}
                disabled={speed.isPending}
                onClick={() => speed.mutate({ speed: v })}
                className={`flex-1 rounded-md px-2 py-1 text-caption font-semibold ${
                  (run.speed ?? "instant") === v ? "bg-surface text-text shadow-sm" : "text-text-muted hover:text-text"
                }`}
              >
                {SPEED_LABEL[v]}
              </button>
            ))}
          </div>
          <p className="mt-3 text-caption font-semibold text-text-secondary">Rival bidders</p>
          <div role="radiogroup" aria-label="Rival bidders" className="mt-1 flex gap-1 rounded-lg bg-surface-inset p-1">
            {(["never", "sometimes", "always"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={(run.rivals ?? "sometimes") === v}
                disabled={speed.isPending}
                onClick={() => speed.mutate({ rivals: v })}
                className={`flex-1 rounded-md px-2 py-1 text-caption font-semibold capitalize ${
                  (run.rivals ?? "sometimes") === v ? "bg-surface text-text shadow-sm" : "text-text-muted hover:text-text"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
          <p className="mt-1 text-small text-text-muted">
            {run.speed === "manual"
              ? "Nothing moves until you say. Each offer, deal and listing shows what the other side's rules would do, and lets you choose."
              : "They answer your offers by their valuation, bid for players you list, and do their side of each deal. Sometimes another club bids against you. Each move says \u201cAutomated (demo)\u201d."}
          </p>
          <p className="mt-3 text-caption font-semibold text-text-secondary">Waiting on the house</p>
          {waiting.isLoading ? (
            <p className="mt-1 text-text-muted">Loading…</p>
          ) : !waiting.data?.length ? (
            <p className="mt-1 text-text-muted">Nothing: it&rsquo;s your move everywhere.</p>
          ) : (
            <ul className="mt-1 max-h-48 space-y-1.5 overflow-y-auto">
              {waiting.data.map((w) => (
                <li key={`${w.type}:${w.id}`} className="rounded-lg bg-surface-inset px-2 py-1.5">
                  <Link to={w.link} onClick={() => setOpen(false)} className="font-semibold text-text hover:text-accent">{w.player}</Link>
                  <p className="text-text-secondary">{w.what}</p>
                  <button
                    type="button"
                    disabled={letMove.isPending}
                    onClick={() => letMove.mutate(w)}
                    className="mt-1 rounded-md px-2 py-0.5 text-caption font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
                  >
                    {w.type === "listing" ? "Get its offers" : "Let them move"}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-caption font-semibold text-text-secondary">Or play the other side yourself</p>
          {houses.isLoading ? (
            <p className="mt-1 text-text-muted">Loading…</p>
          ) : !houses.data?.length ? (
            <p className="mt-1 text-text-muted">No house clubs yet. Staff choose them in Admin → Demo.</p>
          ) : (
            <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto">
              {houses.data.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    onClick={() => playAs.mutate(c.id)}
                    disabled={playAs.isPending}
                    className="w-full rounded-lg px-2 py-1.5 text-left text-text hover:bg-surface-inset"
                  >
                    Play as {c.name} <span className="text-text-muted">· opens a tab</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={askReset}
              disabled={reset.isPending}
              className="rounded-lg bg-danger px-3 py-1.5 font-semibold text-white disabled:opacity-60"
            >
              Reset demo
            </button>
            <button
              type="button"
              onClick={() => keep.mutate()}
              disabled={keep.isPending}
              className="rounded-lg px-3 py-1.5 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
            >
              End, keep changes
            </button>
          </div>
        </div>
      )}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex items-center gap-2 rounded-full bg-warning-fill px-4 py-2 text-body font-bold text-ink shadow-lg"
      >
        <span aria-hidden>●</span> Demo · {run.changes} change{run.changes === 1 ? "" : "s"}
      </button>
    </div>
  );
}

/** Across a "play as this house club" tab: whose demo it is, and that it resets with it. */
export function DemoPlayAsBanner() {
  const { demoPlayedBy } = useAuth();
  if (!demoPlayedBy) return null;
  return (
    <div role="status" className="sticky top-0 z-[70] bg-warning-fill px-4 py-2 text-center text-body font-semibold text-ink">
      Demo: you&rsquo;re playing this house club in {demoPlayedBy}&rsquo;s demo. Everything here is undone when the demo is reset.
    </div>
  );
}
