/** A tick list (marketing-page §6.7): a green tick on each line. */
export default function Ticks({ items }: { items: string[] }) {
  return (
    <ul className="space-y-3">
      {items.map((t) => (
        <li key={t} className="flex items-start gap-3 text-body text-text">
          <span aria-hidden="true" className="mt-[3px] grid h-[19px] w-[19px] shrink-0 place-items-center bg-success-bg text-success-text">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
          </span>
          {t}
        </li>
      ))}
    </ul>
  );
}
