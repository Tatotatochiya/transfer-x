import { useQuery } from "@tanstack/react-query";

import api from "../../lib/api";
import { formatDate } from "../../lib/utils";

/** The end dates personal terms can offer: 30 Junes, soonest first. Empty for
 *  a loan, whose contract ends with it. */
export function useContractEndDates(dealId: string | null | undefined) {
  return useQuery<string[]>({
    queryKey: ["deals", dealId, "contract-end-dates"],
    queryFn: () => api.get<string[]>(`/deals/${dealId}/contract-end-dates`).then((r) => r.data),
    enabled: !!dealId,
    staleTime: 300_000,
  });
}

/** "Contract until": picking the season he'd stay to (review R-07). */
export default function ContractEndField({ dealId, id, value, onChange, className }: {
  dealId: string;
  id: string;
  value: string;
  onChange: (v: string) => void;
  className: string;
}) {
  const { data, isError } = useContractEndDates(dealId);
  if (data && data.length === 0) {
    return <p className="self-end pb-2 text-small text-text-muted">The contract ends with the loan.</p>;
  }
  // The date on the table stays on offer if it's no longer one of the choices.
  const dates = data ? [...new Set([...data, ...(value ? [value] : [])])].sort() : value ? [value] : [];
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-small font-medium text-text-secondary">Contract until</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)} className={className}>
        <option value="">{isError ? "Couldn't load the dates" : "Choose a date"}</option>
        {dates.map((d) => <option key={d} value={d}>{formatDate(d)}</option>)}
      </select>
    </div>
  );
}
