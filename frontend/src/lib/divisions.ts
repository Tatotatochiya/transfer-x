/**
 * The divisions the market filters by, top first (backend app/world/divisions.py).
 * A filter value is their keys joined by commas; "" is every division.
 */
export const DIVISIONS = [
  { key: "premier_league", label: "Premier League" },
  { key: "championship", label: "Championship" },
  { key: "league_one", label: "League One" },
  { key: "league_two", label: "League Two" },
  { key: "other", label: "Other" },
] as const;

const PYRAMID = DIVISIONS.slice(0, 4).map((d) => d.key as string);

export function parseDivisions(value: string): string[] {
  return value.split(",").filter(Boolean);
}

/** Toggles one division in a filter value, keeping the pyramid order. */
export function toggleDivision(value: string, key: string): string {
  const on = new Set(parseDivisions(value));
  if (on.has(key)) on.delete(key);
  else on.add(key);
  return DIVISIONS.map((d) => d.key as string).filter((k) => on.has(k)).join(",");
}

/** A club's own division and the ones either side: the market's default.
 *  "" (every division) for a club outside them. */
export function nearbyDivisions(division: string | undefined): string {
  const i = division ? PYRAMID.indexOf(division) : -1;
  return i < 0 ? "" : PYRAMID.slice(Math.max(0, i - 1), i + 2).join(",");
}

export function divisionsLabel(value: string): string {
  const on = new Set(parseDivisions(value));
  return DIVISIONS.filter((d) => on.has(d.key)).map((d) => d.label).join(", ");
}
