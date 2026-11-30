import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import api from "../../lib/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../context/ToastContext";
import { getApiError } from "../../lib/utils";

interface ListingDemo {
  in_demo: boolean;
  fixed_price?: boolean;
  /** House clubs that could make an offer now, each with what its rules would bid. */
  clubs?: { id: string; name: string; fee_amount: string }[];
}

/**
 * Demo mode, on a listing in your own demo: have a house club make an offer
 * for the player now, at the fee you choose or its own opening bid (backend
 * demo/house.py `offer_from_house`). Hidden on every other listing, and
 * once every house club has bid.
 */
export default function DemoListingControls({ saleId }: { saleId: string }) {
  const { canDemo } = useAuth();
  const queryClient = useQueryClient();
  const { addToast } = useToast();
  const [clubId, setClubId] = useState("");
  const [fee, setFee] = useState("");
  const { data } = useQuery<ListingDemo>({
    queryKey: ["demo", "listing", saleId],
    queryFn: () => api.get<ListingDemo>(`/demo/sales/${saleId}`).then((r) => r.data),
    enabled: canDemo,
  });
  const offer = useMutation({
    mutationFn: (body: { club_id: string; fee_amount?: number }) => api.post(`/demo/sales/${saleId}/house-offer`, body),
    onSuccess: () => {
      setFee("");
      setClubId("");
      queryClient.invalidateQueries();
      addToast("They've made an offer for him.", "success");
    },
    onError: (err) => addToast(getApiError(err, "Couldn't make that offer."), "error"),
  });
  const clubs = data?.in_demo ? data.clubs ?? [] : [];
  if (!clubs.length) return null;
  const chosen = clubs.find((c) => c.id === clubId) ?? clubs[0];
  const its = Number(chosen.fee_amount) > 0 ? `£${+(Number(chosen.fee_amount) / 1e6).toFixed(1)}m` : null;
  const amount = Number(fee) > 0 ? Math.round(Number(fee) * 1_000_000) : undefined;
  return (
    <div role="region" aria-label="Demo controls" className="rounded-xl bg-warning-bg px-4 py-3 text-small ring-1 ring-warning-ring">
      <p className="font-semibold text-text">Demo: get an offer for him</p>
      <p className="mt-0.5 text-text-secondary">
        A house club makes an offer now{its ? `. ${chosen.name}'s rules would open at ${its}` : ""}. Reset undoes it like everything else.
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <select value={chosen.id} onChange={(e) => setClubId(e.target.value)} aria-label="House club" className="rounded-lg bg-surface px-2 py-1 text-input lg:text-body text-text ring-1 ring-input-border">
          {clubs.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        {!data?.fixed_price && (
          <input
            type="number"
            min="0"
            step="0.5"
            value={fee}
            onChange={(e) => setFee(e.target.value)}
            placeholder="£m"
            aria-label="Offer fee in millions of pounds"
            className="w-20 rounded-lg bg-surface px-2 py-1 text-input lg:text-body text-text ring-1 ring-input-border"
          />
        )}
        <button
          type="button"
          disabled={offer.isPending}
          onClick={() => offer.mutate({ club_id: chosen.id, fee_amount: amount })}
          className="rounded-lg bg-surface px-3 py-1 font-semibold text-text ring-1 ring-border hover:ring-accent disabled:opacity-60"
        >
          Make the offer{amount ? "" : its ? ` (${its})` : ""}
        </button>
      </div>
    </div>
  );
}
