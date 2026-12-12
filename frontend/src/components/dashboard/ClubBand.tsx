import type { CSSProperties } from "react";

import FallbackImage from "../ui/FallbackImage";
import { INK, bandColours, stripeColour } from "../../lib/brandColour";
import { seasonLabel } from "../../lib/season";
import { useThemeName } from "../../context/ThemeContext";

export interface BandClub {
  name: string;
  crest_url: string | null;
  league_name: string | null;
  city: string | null;
  brand_primary?: string | null;
  brand_secondary?: string | null;
}

/**
 * The Dashboard's header (club-dashboard/simplified.md §4.1): the club's
 * crest, name, league and season, and the window line when windows are
 * enforced. With colours set it's the band in the club's colours (contrast
 * maths: club-dashboard/README.md §3.3); without, no box: the crest and text
 * sit on the page. Club colour lives here and on the sidebar's crest ring only.
 *
 * `preview` renders the phone layout at any width (My Club's colour preview).
 */
export default function ClubBand({ club, windowLine, preview = false }: {
  club: BandClub;
  /** "Winter window closes in 12 days" (windowLine.ts); null for none. */
  windowLine?: string | null;
  preview?: boolean;
}) {
  const theme = useThemeName();
  const primary = club.brand_primary ?? null;
  const band = primary ? bandColours(primary, theme) : null;
  const wide = (cls: string) => (preview ? "" : cls);

  const style = band
    ? ({ "--band-bg": band.bg, "--band-text": band.text, backgroundColor: band.bg, color: band.text } as CSSProperties)
    : undefined;
  // The text colour at a share, for the disc ring, the pill and the second line.
  const tint = (share: number) =>
    band ? `color-mix(in srgb, ${band.text} ${share}%, transparent)` : undefined;
  const Heading = preview ? "p" : "h1";
  const second = [club.league_name, seasonLabel()].filter(Boolean);
  const third = [...second, club.city].filter(Boolean);
  const line = preview ? null : windowLine;

  return (
    <header
      data-testid="club-band"
      style={style}
      className={band
        ? `relative overflow-hidden rounded-2xl ${preview ? "px-4 pt-3.5 pb-4" : "px-4 pt-3.5 pb-4 sm:px-5 sm:pt-4 sm:pb-5 xl:px-6 xl:pt-[18px] xl:pb-[22px]"}`
        : "relative text-text"}
    >
      <div className="relative flex items-center gap-3">
        <span
          className={`grid shrink-0 place-items-center rounded-full ${band ? "bg-white" : "bg-surface-inset"} ${
            preview ? "h-11 w-11" : "h-11 w-11 sm:h-12 sm:w-12 xl:h-[52px] xl:w-[52px]"}`}
          // The disc is always white, so its initials are always ink (the
          // --ink token turns light in dark mode).
          style={band ? { boxShadow: `0 0 0 3px ${tint(35)}`, color: INK } : undefined}
        >
          <FallbackImage src={club.crest_url} name={club.name} kind="club"
            sizeClass="h-8 w-8 text-small" colorClass={band ? "bg-transparent" : "text-text-muted"} loading="eager" />
        </span>
        <div className="min-w-0 flex-1">
          {/* The page's h1; the preview sits inside My Club, which has its own. */}
          <Heading className={`truncate font-bold tracking-[-0.01em] text-headline ${wide("sm:text-title-sm xl:text-title")}`}>{club.name}</Heading>
          <p className={`truncate text-small ${band ? "" : "text-text-secondary"}`}
            style={band ? { color: tint(92) } : undefined}>
            <span className={wide("xl:hidden")}>{second.join(" · ")}</span>
            {!preview && <span className="hidden xl:inline">{third.join(" · ")}</span>}
          </p>
          {/* Phones: under the second line, without colours only (the band
              has no room for it). */}
          {line && !band && <p className="truncate text-small text-text-secondary sm:hidden">{line}</p>}
        </div>
        {line && (
          <span
            className={`hidden h-[30px] shrink-0 items-center rounded-full px-3 text-small font-semibold sm:inline-flex ${band ? "" : "text-text-secondary"}`}
            style={band ? { boxShadow: `inset 0 0 0 1px ${tint(45)}` } : { boxShadow: "inset 0 0 0 1px var(--color-border)" }}>
            {line}
          </span>
        )}
      </div>
      {band && (
        <span aria-hidden="true" className="absolute inset-x-0 bottom-0 h-1.5"
          style={{ backgroundColor: stripeColour(club.brand_secondary, band) }} />
      )}
    </header>
  );
}
