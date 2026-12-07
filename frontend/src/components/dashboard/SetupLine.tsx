import { useState } from "react";

import Sheet from "../ui/Sheet";
import Button from "../ui/Button";
import { ClubChecklist, useOnboardingSteps, type Step } from "../OnboardingChecklist";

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
 * Setup, as one line at the bottom of the Dashboard until it's done or
 * dismissed (club-dashboard/simplified.md §4.5). The line opens the club
 * checklist in a sheet.
 */
export default function SetupLine() {
  const onboarding = useOnboardingSteps();
  const [open, setOpen] = useState(false);
  if (!onboarding) return null;
  const total = onboarding.steps.length;

  return (
    <>
      <button type="button" onClick={() => setOpen(true)}
        className="flex w-full items-center gap-3 rounded-2xl bg-surface px-4 py-3 text-left ring-1 ring-border hover:ring-accent">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-caption font-bold tabular-nums text-text ring-[3px] ring-inset ring-input-border">
          {onboarding.done}/{total}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-body font-semibold text-text">Finish setting up your club</span>
          <span className="block text-small text-text-secondary">{remainingLine(onboarding.steps)}</span>
        </span>
        <span className="shrink-0 text-small font-semibold text-accent">Continue →</span>
      </button>
      <Sheet open={open} onClose={() => setOpen(false)} title="Finish setting up" closeLabel="Close"
        footer={<Button variant="secondary" onClick={() => setOpen(false)}>Close</Button>}>
        <ClubChecklist onDismiss={() => setOpen(false)} />
      </Sheet>
    </>
  );
}
