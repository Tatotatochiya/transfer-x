/**
 * The TransferEx logo (feature_spec/marketing-page §8): the ⇄ mark, a divider
 * and the wordmark, "Transfer" in the text colour and "Ex" in the brand teal.
 * Redrawn from the banner; when the team supplies the final SVG, replace the
 * two paths only.
 *
 * It's an image to assistive tech: one name, "TransferEx". The wordmark's
 * size and weight scale with the mark (the brand's, not a text role), so
 * they're set inline rather than as type-scale classes.
 */
export default function TransferExLogo({ size = 28, football = false, markOnly = false, className = "" }: {
  /** The mark's height in px: 20/22 (compact app bars), 24 (phone/Lite), 26 (tablet), 28, 30 (laptop). */
  size?: 20 | 22 | 24 | 26 | 28 | 30;
  /** "FOOTBALL" under the wordmark. */
  football?: boolean;
  markOnly?: boolean;
  className?: string;
}) {
  return (
    <span role="img" aria-label="TransferEx" className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg width={size * 1.25} height={size} viewBox="0 0 50 40" aria-hidden="true" className="shrink-0">
        <path d="M3 8.5h25.5V2.5L46 13 28.5 23.5v-6H3z" fill="currentColor" className="text-text" />
        <path d="M47 31.5H21.5v6L4 27l17.5-10.5v6H47z" className="fill-brand-mark" />
      </svg>
      {!markOnly && (
        <>
          <span aria-hidden="true" className="w-0.5 self-stretch rounded-full bg-input-border" />
          <span aria-hidden="true" className="flex flex-col leading-none">
            <span className="text-text" style={{ fontSize: Math.round(size * 0.77), fontWeight: 800, letterSpacing: "-0.02em" }}>
              Transfer<span className="text-brand-mark">Ex</span>
            </span>
            {football && <span className="mt-1.5 text-caption font-bold tracking-[0.5em] text-brand-mark">FOOTBALL</span>}
          </span>
        </>
      )}
    </span>
  );
}
