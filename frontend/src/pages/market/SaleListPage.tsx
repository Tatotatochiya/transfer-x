import { useMemo, useState } from "react";
import { CHIP_ON, SEGMENT_ON } from "../../components/ui/selected";
import { useQuery } from "@tanstack/react-query";
import api from "../../lib/api";
import type { Paginated, Sale } from "../../types/api";
import SaleCard from "../../components/sales/SaleCard";
import PageHeader from "../../components/ui/PageHeader";
import Pagination from "../../components/ui/Pagination";
import EmptyState from "../../components/ui/EmptyState";
import { ListSkeleton } from "../../components/ui/Skeleton";

const POSITIONS = ["ALL", "GK", "DEF", "MID", "FWD"] as const;
type PosFilter = (typeof POSITIONS)[number];
type SortMode = "closing" | "price_desc" | "price_asc";

// Every listing is open to offers: fixed price is folded in, and auctions
// are retired (product ADR 0011), so the type is not a filter.
export default function SaleListPage() {
  // "Available for loan" is what a loan-hunting club is looking for: loan-only
  // listings and those open to either. The server does the "or either".
  const [forLoan, setForLoan] = useState(false);
  const [position, setPosition] = useState<PosFilter>("ALL");
  const [sort, setSort] = useState<SortMode>("closing");
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery<Paginated<Sale>>({
    queryKey: ["sales", { status: "OPEN", forLoan, page }],
    queryFn: () =>
      api
        .get<Paginated<Sale>>("/sales", {
          params: {
            status: "OPEN",
            page,
            page_size: 20,
            ...(forLoan && { available_for: "LOAN" }),
          },
        })
        .then((r) => r.data),
  });

  const visibleItems = useMemo(() => {
    const items = data?.items ?? [];
    const filtered = position === "ALL"
      ? items
      : items.filter((s) => s.player?.position === position);
    return [...filtered].sort((a, b) => {
      if (sort === "price_desc") return Number(b.asking_price ?? 0) - Number(a.asking_price ?? 0);
      if (sort === "price_asc") return Number(a.asking_price ?? Number.POSITIVE_INFINITY) - Number(b.asking_price ?? Number.POSITIVE_INFINITY);
      const aEnd = a.deadline ? new Date(a.deadline).getTime() : Number.POSITIVE_INFINITY;
      const bEnd = b.deadline ? new Date(b.deadline).getTime() : Number.POSITIVE_INFINITY;
      return aEnd - bEnd;
    });
  }, [data?.items, position, sort]);

  return (
    <div>
      <PageHeader title="Listings" subtitle="Players their clubs will sell or loan" />

      {/* Filters */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center overflow-x-auto bg-surface ring-1 ring-border">
            {POSITIONS.map((pos) => (
              <button
                key={pos}
                type="button"
                aria-pressed={position === pos}
                onClick={() => setPosition(pos)}
                className={`rounded-md px-2.5 py-1 text-caption font-semibold whitespace-nowrap transition-colors ${
                  position === pos
                    ? SEGMENT_ON
                    : "text-text-muted hover:text-text"
                }`}
              >
                {pos === "ALL" ? "All positions" : pos}
              </button>
            ))}
          </div>
          <button
            type="button"
            aria-pressed={forLoan}
            onClick={() => { setForLoan((v) => !v); setPage(1); }}
            className={`rounded-lg px-3 py-1.5 text-body whitespace-nowrap transition-colors ${
              forLoan
                ? CHIP_ON
                : "bg-surface text-text-secondary ring-1 ring-inset ring-input-border hover:text-text"
            }`}
          >
            Available for loan
          </button>
        </div>

        <label className="flex items-center gap-2 text-small text-text-muted">
          <span>Sort</span>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as SortMode)}
            aria-label="Sort listings"
            className="rounded-lg bg-surface px-2.5 py-1.5 text-small text-text ring-1 ring-input-border focus:outline-none focus:ring-accent"
          >
            <option value="closing">Closing soon</option>
            <option value="price_desc">Asking price (high)</option>
            <option value="price_asc">Asking price (low)</option>
          </select>
        </label>
      </div>

      {isLoading && <ListSkeleton count={8} />}

      {isError && (
        <div className="rounded-xl bg-danger-bg px-5 py-4 text-small text-danger-text ring-1 ring-danger-border">
          Failed to load listings. Please try again.
        </div>
      )}

      {data && visibleItems.length === 0 && (
        <EmptyState title="No listings found" body="There are no open listings matching your filter." />
      )}

      {data && visibleItems.length > 0 && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {visibleItems.map((sale) => (
              <SaleCard key={sale.id} sale={sale} />
            ))}
          </div>
          <Pagination
            page={data.page}
            total={data.total}
            pageSize={data.page_size}
            onChange={setPage}
          />
        </>
      )}
    </div>
  );
}
