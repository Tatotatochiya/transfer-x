import PreviewCard from "./PreviewCard";

/** What's waiting on you (marketing-page §7.2): one counter to answer. */
export default function YourMovePreview({ className = "" }: { className?: string }) {
  return (
    <PreviewCard className={className} caption="Waiting on you: Ashfield United countered £4.2M for Marcus Webb; reply in 2 days.">
      <div className="rounded-2xl px-4 py-3.5 ring-1 ring-inset ring-danger-ring">
        <p className="flex items-center gap-1.5 text-caption font-bold text-text-secondary">
          <span className="h-1.5 w-1.5 rounded-full bg-danger" /> Waiting on you
        </p>
        <div className="mt-2 flex items-center gap-3">
          <span className="min-w-0 flex-1">
            <span className="block text-body font-bold text-text">Ashfield United countered</span>
            <span className="block text-small text-text-secondary">£4.2M for Marcus Webb · reply in 2 days</span>
          </span>
          <span className="shrink-0 rounded-lg bg-accent px-3.5 py-2 text-small font-semibold text-on-accent">Respond</span>
        </div>
      </div>
    </PreviewCard>
  );
}
