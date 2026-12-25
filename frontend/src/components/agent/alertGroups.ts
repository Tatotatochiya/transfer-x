import type { ClientAlert } from "../../types/api";

export interface AlertGroup {
  key: string;
  title: string;
  alerts: ClientAlert[];
}

const DAY = 86_400_000;
const WINDOWS: [key: string, title: string, withinDays: number][] = [
  ["month", "Contract ends within a month", 31],
  ["quarter", "Contract ends within 3 months", 92],
  ["half", "Contract ends within 6 months", 183],
  ["later", "Contract ends later", Infinity],
];

/**
 * An agent's alerts by how soon he has to act, and the most valuable client
 * first in each group (review R-16: 100 equal alerts said nothing about which
 * mattered). Most contracts end on the same day, 30 June, so the date alone
 * doesn't sort them. Empty groups are left out.
 */
export function groupAlerts(alerts: ClientAlert[], now = new Date()): AlertGroup[] {
  const groups = WINDOWS.map(([key, title]) => ({ key, title, alerts: [] as ClientAlert[] }));
  const changes: AlertGroup = { key: "value", title: "Valuation changes", alerts: [] };
  for (const a of alerts) {
    if (a.alert_type !== "CONTRACT_EXPIRY" || !a.contract_expiry) {
      changes.alerts.push(a);
      continue;
    }
    const days = (new Date(a.contract_expiry).getTime() - now.getTime()) / DAY;
    groups[WINDOWS.findIndex(([, , within]) => days <= within)].alerts.push(a);
  }
  for (const g of groups) g.alerts.sort((a, b) => Number(b.value ?? 0) - Number(a.value ?? 0));
  return [...groups, changes].filter((g) => g.alerts.length > 0);
}
