/** A tick list (marketing-page §6.7): green for the product, violet for the AI. */
export default function Ticks({ items, tone = "success" }: { items: string[]; tone?: "success" | "ai" }) {
  const disc = tone === "ai" ? "bg-ai-bg text-ai-text" : "bg-success-bg text-success-text";
  return (
    <ul className="space-y-3">
      {items.map((t) => (
        <li key={t} className="flex items-start gap-3 text-body text-text">
          <span aria-hidden="true" className={`mt-[3px] grid h-[19px] w-[19px] shrink-0 place-items-center rounded-full ${disc}`}>
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
          </span>
          {t}
        </li>
      ))}
    </ul>
  );
}
