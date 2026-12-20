import { useState } from "react";

import Sheet from "../ui/Sheet";
import Button from "../ui/Button";
import { ClubChecklist, useOnboardingSteps, type Step } from "../OnboardingChecklist";

const DISMISS_KEY = "tx_setup_banner_dismissed";

/** "Crest and colours, your squad, your name": up to three steps still to do. */
export function remainingLine(steps: Step[]): string {
  return steps
    .filter((s) => !s.done)
    .slice(0, 3)
    .map((s, i) => {
      const name = s.short ?? s.label;
      return i === 0 ? name : name.charAt(0).toLowerCase() + name.slice(1);
    })
    .join(", ");
}

/**
 * Setup, as a compact dismissible banner near the top of the Dashboard until
 * it's done or dismissed. Opens the club checklist in a sheet.
 */
export default function SetupLine() {
  const onboarding = useOnboardingSteps();
  const [open, setOpen] = useState(false);
  const [dismissed, setDismissed] = useState(() => {
    try { return window.localStorage.getItem(DISMISS_KEY) === "1"; } catch { return false; }
  });
  if (!onboarding || dismissed) return null;
  const total = onboarding.steps.length;

  function dismiss() {
    setDismissed(true);
    try { window.localStorage.setItem(DISMISS_KEY, "1"); } catch { /* ignore */ }
  }

  return (
    <>
      <div className="flex items-center gap-3 rounded-xl bg-accent-bg px-4 py-3 ring-1 ring-accent-ring shadow-[0_1px_2px_rgba(16,24,40,0.05)]">
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="flex min-w-0 flex-1 items-center gap-3 text-left"
        >
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-surface text-caption font-bold tabular-nums text-accent ring-2 ring-accent">
            {onboarding.done}/{total}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-body font-semibold text-text">Finish setting up your club</span>
            <span className="block truncate text-small text-text-secondary">{remainingLine(onboarding.steps)}</span>
          </span>
          <span className="hidden sm:inline shrink-0 rounded-lg bg-accent px-3 py-1.5 text-caption font-semibold text-on-accent hover:bg-accent-hover transition-colors">
            Continue →
          </span>
        </button>
        <button
          type="button"
          onClick={dismiss}
          aria-label="Dismiss setup banner"
          className="shrink-0 rounded-lg px-2 py-1 text-small text-text-secondary hover:bg-surface hover:text-text transition-colors"
        >
          Dismiss
        </button>
      </div>
      <Sheet open={open} onClose={() => setOpen(false)} title="Finish setting up" closeLabel="Close"
        footer={<Button variant="secondary" onClick={() => setOpen(false)}>Close</Button>}>
        <ClubChecklist onDismiss={() => { dismiss(); setOpen(false); }} />
      </Sheet>
    </>
  );
}
