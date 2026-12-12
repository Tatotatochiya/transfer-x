import PreviewCard from "./PreviewCard";

type State = "done" | "current" | "open";
const STEPS: { title: string; sub: string; state: State }[] = [
  { title: "Fee agreed", sub: "£4.2M + £0.6M add-ons", state: "done" },
  { title: "Agent commission", sub: "Agreed with K. Adeyemi", state: "done" },
  { title: "Personal terms", sub: "Player's side received · your move", state: "current" },
  { title: "Transfer agreement", sub: "Both clubs sign", state: "open" },
  { title: "Medical", sub: "Record the result", state: "open" },
  { title: "Registration", sub: "Submit to the league", state: "open" },
];

function Mark({ state }: { state: State }) {
  if (state === "done") {
    return (
      <span className="grid h-[22px] w-[22px] shrink-0 place-items-center rounded-full bg-success text-on-accent">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
      </span>
    );
  }
  if (state === "current") {
    return (
      <span className="grid h-[22px] w-[22px] shrink-0 place-items-center rounded-full ring-2 ring-inset ring-danger">
        <span className="h-2 w-2 rounded-full bg-danger" />
      </span>
    );
  }
  return <span className="h-[22px] w-[22px] shrink-0 rounded-full ring-2 ring-inset ring-border" />;
}

/** A deal's steps after the fee (marketing-page §7.3). */
export default function DealRoomPreview({ className = "" }: { className?: string }) {
  return (
    <PreviewCard className={className}
      caption="Deal room for Yannick Sorel, Castlebrook to Meridian FC: fee and agent commission agreed, personal terms waiting on you, then the transfer agreement, medical and registration.">
      <div className="flex items-start justify-between gap-3 border-b border-rule-faint px-5 py-4">
        <div className="min-w-0">
          <p className="text-body font-bold text-text">Deal · Yannick Sorel</p>
          <p className="text-small text-text-muted">Castlebrook → Meridian FC</p>
        </div>
        <span className="shrink-0 rounded-full bg-success-bg px-2.5 py-1 text-caption font-semibold text-success-text">Fee agreed</span>
      </div>
      <ul className="divide-y divide-rule-faint">
        {STEPS.map((s) => (
          <li key={s.title} className={`flex items-center gap-3 px-5 py-3 ${s.state === "current" ? "bg-diff-changed-bg" : ""}`}>
            <Mark state={s.state} />
            <span className="min-w-0">
              <span className="block text-body font-semibold text-text">{s.title}</span>
              <span className={`block text-small ${s.state === "current" ? "font-semibold text-danger-text" : "text-text-secondary"}`}>{s.sub}</span>
            </span>
          </li>
        ))}
      </ul>
    </PreviewCard>
  );
}
