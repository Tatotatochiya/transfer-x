/**
 * What a chosen chip or segment looks like, everywhere (app-refresh 3.8):
 * light blue, a blue edge and dark blue text. `selected-text` because
 * `accent-active` on `accent-bg` is too faint in the dark theme.
 */
export const CHIP_ON = "bg-accent-bg font-semibold text-selected-text ring-1 ring-inset ring-accent";
export const SEGMENT_ON = CHIP_ON;
