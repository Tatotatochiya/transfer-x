import type { ReactNode } from "react";

/**
 * A product preview (marketing-page §7, D4): static markup styled like the
 * app, with made-up clubs and players. A figure with a text alternative; the
 * card itself is hidden from assistive tech, and nothing in it is focusable.
 */
export default function PreviewCard({ caption, className = "", children }: {
  caption: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <figure className={`m-0 w-full max-w-[440px] ${className}`}>
      <figcaption className="sr-only">{caption}</figcaption>
      <div aria-hidden="true" className="overflow-hidden rounded-2xl bg-surface shadow-[0_18px_40px_-18px_rgba(16,24,40,0.28)] ring-1 ring-border">
        {children}
      </div>
    </figure>
  );
}

/** Initials in a grey disc, as the app shows a player or club without a photo. */
export function Initials({ text, size = "h-[34px] w-[34px]" }: { text: string; size?: string }) {
  return (
    <span className={`grid shrink-0 place-items-center rounded-full bg-surface-inset text-caption font-bold text-text-secondary ${size}`}>
      {text}
    </span>
  );
}
