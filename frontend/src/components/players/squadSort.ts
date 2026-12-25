/** How a squad is ordered inside each position (app-refresh 8.3). */
export const SQUAD_SORTS = [
  { key: "contract", label: "Contract end" },
  { key: "form", label: "Form" },
  { key: "model", label: "Model value" },
  { key: "age", label: "Age" },
  { key: "name", label: "Name" },
] as const;

export type SquadSort = (typeof SQUAD_SORTS)[number]["key"];

const STORAGE = "squad.sort";

export function readSquadSort(): SquadSort {
  try {
    const saved = localStorage.getItem(STORAGE);
    return SQUAD_SORTS.find((s) => s.key === saved)?.key ?? "contract";
  } catch { return "contract"; }
}

export function saveSquadSort(sort: SquadSort) {
  try { localStorage.setItem(STORAGE, sort); } catch { /* private window: per-visit only */ }
}

export interface SquadSortFacts { name: string; age: number | null; contractEnd: string | null; form: number | null; model: number | null }

/** Soonest contract, best form, highest value, youngest, or A to Z. Unknown goes last, then by name. */
export function compareSquad(sort: SquadSort, a: SquadSortFacts, b: SquadSortFacts): number {
  const value = (f: SquadSortFacts): number => {
    const v = sort === "contract" ? (f.contractEnd ? Date.parse(f.contractEnd) : null)
      : sort === "form" ? (f.form == null ? null : -f.form)
      : sort === "model" ? (f.model == null ? null : -f.model)
      : sort === "age" ? f.age : 0;
    return v ?? Infinity;
  };
  const [x, y] = [value(a), value(b)];
  return (x === y ? 0 : x - y) || a.name.localeCompare(b.name);
}
