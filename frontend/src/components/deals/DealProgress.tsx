import { useState } from "react";
import type { AgentNegotiation, Deal } from "../../types/api";
import { STAGE_LONG, STAGE_SHORT, dealStages, stageNote, stageState } from "./dealStatus";

const STEP = {
  done: "bg-step-done-bg text-step-done-text",
  now: "bg-step-now-bg text-step-now-text",
  wait: "bg-step-wait-bg text-step-wait-text",
  next: "bg-step-next-bg text-step-next-text",
} as const;

/** The logo's arrow, one per step; the first has a flat left edge. */
function shape(i: number): string {
  return i === 0 ? "step-shape-first" : "step-shape -ml-[9px]";
}

/**
 * How far along the deal is (deal-room-focus §5.4, app-refresh 3.5): every
 * stage, always including personal terms (D7), as a row of arrows. The current
 * one is blue when it's the viewer's move and dark grey otherwise. Under 768px
 * the row without its labels, "Step 3 of 6: Personal terms" above it, and the
 * stages in full one tap away.
 */
export default function DealProgress({ deal, negotiation, yourMove, lineOnly = false }: {
  deal: Deal;
  negotiation: AgentNegotiation | null | undefined;
  /** The status card's tone is "you". */
  yourMove: boolean;
  /** Just "Step 3 of 6: Personal terms": a phone's Messages tab. */
  lineOnly?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const stages = dealStages(deal, negotiation);
  const collapsed = deal.status === "COLLAPSED";
  const completed = deal.status === "COMPLETED";
  const step = completed ? stages.length : Math.max(0, stages.indexOf(deal.stage)) + 1;
  const steps = stages.map((key) => {
    const state = collapsed ? "next" : stageState(deal, stages, key);
    return {
      key, state,
      colour: STEP[state === "now" && !yourMove ? "wait" : state],
      note: stageNote(deal, negotiation, key, state),
      spoken: state === "done" ? ", done" : state === "now" ? (yourMove ? ", now, your move" : ", now") : "",
    };
  });
  const name = STAGE_LONG[stages[step - 1] ?? deal.stage];

  const line = (
    <p className="text-body text-text-secondary">
      {collapsed ? `Collapsed at ${STAGE_LONG[deal.stage].toLowerCase()}` : completed ? "Done" : (
        <>Step {step} of {stages.length}: <strong className="font-semibold text-text">{name}</strong>{yourMove && ", your move"}</>
      )}
    </p>
  );
  if (lineOnly) return line;

  return (
    <section aria-label="Progress">
      {/* Under 768px, where six labels would be cut off */}
      <div className="md:hidden">
        {line}
        <div aria-hidden className="mt-1.5 flex">
          {steps.map((s, i) => (
            <span key={s.key} className={`flex h-[26px] flex-1 items-center justify-center text-caption font-bold ${shape(i)} ${s.colour}`}>
              {s.state === "done" && "✓"}
            </span>
          ))}
        </div>
        <button
          type="button"
          aria-expanded={open}
          aria-controls="deal-progress-stages"
          onClick={() => setOpen((o) => !o)}
          className="mt-1 min-h-11 text-body font-semibold text-accent"
        >
          {open ? "Hide stages" : "Show all stages"}
        </button>
        {open && (
          <ol id="deal-progress-stages" className="mt-1 space-y-3">
            {steps.map((s) => (
              <li key={s.key} className="flex items-start gap-3" aria-current={s.state === "now" ? "step" : undefined}>
                <span aria-hidden className={`mt-0.5 flex h-[22px] w-[22px] shrink-0 items-center justify-center text-caption font-bold ${s.colour}`}>
                  {s.state === "done" ? "✓" : ""}
                </span>
                <div className="min-w-0">
                  <p className={`text-body ${s.state === "now" ? "font-bold text-text" : "font-medium text-text-secondary"}`}>
                    {STAGE_LONG[s.key]}
                    <span className="sr-only">{s.spoken}</span>
                  </p>
                  {s.note && <p className="text-small text-text-muted">{s.note}</p>}
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      {/* From 768px */}
      <div className="hidden md:block">
        {collapsed && <p className="mb-1.5 text-body text-text-secondary">Collapsed at {STAGE_LONG[deal.stage].toLowerCase()}</p>}
        <ol className="flex">
          {steps.map((s, i) => (
            <li
              key={s.key}
              aria-current={s.state === "now" ? "step" : undefined}
              title={s.note ?? undefined}
              className={`flex h-[42px] min-w-0 flex-auto items-center justify-center gap-1.5 text-caption font-semibold lg:text-small ${i === 0 ? "pl-2 pr-[18px]" : "px-[18px]"} ${shape(i)} ${s.colour}`}
            >
              {s.state === "done" && <span aria-hidden>✓</span>}
              <span className="truncate">{STAGE_SHORT[s.key]}</span>
              <span className="sr-only">{s.spoken}</span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
