import { Link } from "react-router-dom";

import { askAboutPath } from "../../lib/ask";

/**
 * "Ask about this": opens Ask TransferEx about one player, offer or deal.
 * An outlined button, sized like the ones around it.
 */
export default function AskAboutButton({
  about, id, name, size = "md", className = "",
}: {
  about: "player" | "offer" | "deal";
  id: string;
  name: string;
  size?: "sm" | "md";
  className?: string;
}) {
  const sizing = size === "sm"
    ? "min-h-11 lg:min-h-0 px-3 py-1.5 text-caption"
    : "min-h-11 lg:min-h-0 px-[18px] py-2.5 text-small";
  return (
    <Link
      to={askAboutPath(about, id, name)}
      title={`Ask TransferEx about ${name || `this ${about}`}`}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg bg-surface font-semibold text-text-secondary no-underline ring-1 ring-input-border transition-colors hover:bg-surface-inset ${sizing} ${className}`}
    >
      Ask about this
    </Link>
  );
}
