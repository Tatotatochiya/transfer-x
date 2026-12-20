import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { Club, FairValueSignal, Loan, Paginated, PlayerDetail, PlayerForm } from "../../types/api";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";
import Spinner from "../../components/ui/Spinner";
import SaleCard from "../../components/sales/SaleCard";
import ListPlayerModal from "../../components/sales/ListPlayerModal";
import SquadTable, { SquadTableSkeleton, type InPlay, type SquadDensity } from "../../components/players/SquadTable";
import type { BoardCard } from "../board/BoardPage";
import LoansPanel from "../../components/players/LoansPanel";
import SquadRail from "../../components/clubs/SquadRail";
import ClubInfoPanel from "../../components/clubs/ClubInfoPanel";
import FinanceSummaryPanel from "../../components/clubs/FinanceSummaryPanel";
import TopPerformers from "../../components/clubs/TopPerformers";
import SquadStatsPanel from "../../components/clubs/SquadStatsPanel";
import FixturesPanel from "../../components/fixtures/FixturesPanel";
import VerifiedBadge from "../../components/verification/VerifiedBadge";
import RequestVerificationPanel from "../../components/verification/RequestVerificationPanel";
import { formatCompact, formatCompactCurrency, getApiError } from "../../lib/utils";
import { useToast } from "../../context/ToastContext";
import { useConfirm } from "../../context/ConfirmContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useOpenListings } from "../../hooks/useListing";
import FallbackImage from "../../components/ui/FallbackImage";
import ClubColoursField, { colourError } from "../../components/clubs/ClubColoursField";

type Tab = "squad" | "stats" | "listings" | "fixtures";

// ── Tier-2 squad figures ──────────────────────────────────────────────────────

type Figure = { label: string; value: string; unit?: string; warn?: boolean };

/** The squad's four headline figures as one thin strip: four cells in one
 *  card, two by two below `sm`. */
function FigureStrip({ figures }: { figures: Figure[] }) {
  return (
    <div className="grid grid-cols-2 overflow-hidden rounded-xl bg-surface ring-1 ring-border sm:grid-cols-4">
      {figures.map((f, i) => (
        <div
          key={f.label}
          className={`flex flex-col gap-0.5 px-4 py-3 ${[
            // Two columns: a left rule on the right-hand cells, a top rule on
            // the second row. Four columns: a left rule after the first.
            i % 2 === 1 ? "shadow-[inset_1px_0_0_var(--color-rule)]" : "",
            i === 2 ? "shadow-[inset_0_1px_0_var(--color-rule)] sm:shadow-[inset_1px_0_0_var(--color-rule)]" : "",
            i === 3 ? "shadow-[inset_1px_0_0_var(--color-rule),inset_0_1px_0_var(--color-rule)] sm:shadow-[inset_1px_0_0_var(--color-rule)]" : "",
          ].join(" ")}`}
        >
          <p className="whitespace-nowrap text-caption font-semibold text-text-secondary">{f.label}</p>
          <p className={`whitespace-nowrap text-headline font-bold tabular-nums ${f.warn ? "text-warning-text" : "text-text"}`}>
            {f.value}
            {f.unit && <span className="text-small font-normal text-text-muted"> {f.unit}</span>}
          </p>
        </div>
      ))}
    </div>
  );
}

/** The squad table's row height, remembered per browser. */
function readDensity(): SquadDensity {
  try { return localStorage.getItem("squad.density") === "comfortable" ? "comfortable" : "compact"; }
  catch { return "compact"; }
}

export default function MyClubPage() {
  const navigate = useNavigate();
  const { hash } = useLocation();
  const queryClient = useQueryClient();
  const { can } = useClubCapabilities();
  const [tab, setTab] = useState<Tab>("squad");
  const [density, setDensity] = useState<SquadDensity>(readDensity);
  const changeDensity = (d: SquadDensity) => {
    setDensity(d);
    try { localStorage.setItem("squad.density", d); } catch { /* private window: per-visit only */ }
  };
  const [editing, setEditing] = useState(false);

  // ── Club data ─────────────────────────────────────────────────────────────

  const { data: club, isLoading } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
  });

  // ── Squad ─────────────────────────────────────────────────────────────────

  // Check your squad (Phase 1): players without a contract, end date or wage.
  const { data: squadCheck } = useQuery<{ needs_attention: number; without_contract: number }>({
    queryKey: ["clubs", "me", "squad-check"],
    queryFn: () => api.get("/clubs/me/squad-check").then((r) => r.data),
    staleTime: 60_000,
  });

  const { data: squadData, isLoading: squadLoading } = useQuery<Paginated<PlayerDetail>>({
    queryKey: ["clubs", club?.id, "squad"],
    queryFn: () =>
      api.get<Paginated<PlayerDetail>>(`/clubs/${club!.id}/players`, { params: { page_size: 100 } })
        .then((r) => r.data),
    enabled: !!club?.id,
  });

  const { data: formScores = {} } = useQuery<Record<string, { score: number; trend: number | null }>>({
    queryKey: ["clubs", club?.id, "squad", "forms"],
    queryFn: async () => {
      const players = squadData?.items ?? [];
      if (players.length === 0) return {};
      const playerIds = players.map((p) => p.id).join(",");
      const resp = await api
        .get<Record<string, PlayerForm>>("/players/form/batch", { params: { player_ids: playerIds } })
        .catch(() => ({ data: {} as Record<string, PlayerForm> }));
      const map: Record<string, { score: number; trend: number | null }> = {};
      for (const [pid, form] of Object.entries(resp.data)) {
        map[pid] = { score: Number(form.form_score), trend: form.trend != null ? Number(form.trend) : null };
      }
      return map;
    },
    enabled: !!squadData && squadData.items.length > 0,
    staleTime: 60_000,
  });

  // TRA-92: one batch valuation call per squad load, never per row. This page
  // is club-only (ClubRoute) so no D6 player-account check is needed here.
  const { data: fairValues = {} } = useQuery<Record<string, FairValueSignal>>({
    queryKey: ["valuation", "batch", "squad", club?.id],
    enabled: !!squadData && squadData.items.length > 0,
    staleTime: 300_000,
    queryFn: async () => {
      const ids = (squadData?.items ?? []).map((p) => p.id).join(",");
      const resp = await api
        .get<{ valuations: Record<string, FairValueSignal> }>("/valuation/players", { params: { ids } })
        .catch(() => ({ data: { valuations: {} as Record<string, FairValueSignal> } }));
      return resp.data.valuations;
    },
  });

  // ── In play ───────────────────────────────────────────────────────────────
  // The board's selling side, one card per player at its furthest point: each
  // squad row says how far his sale has got. Same query as the board page, so
  // the two share a cache.

  const { data: selling } = useQuery<{ columns: { key: string; label: string; cards: BoardCard[] }[] }>({
    queryKey: ["board", "SELLING"],
    queryFn: () => api.get("/board", { params: { side: "SELLING" } }).then((r) => r.data),
    enabled: !!club,
  });
  const inPlay = useMemo(() => {
    const map = new Map<string, InPlay>();
    for (const col of selling?.columns ?? []) {
      for (const c of col.cards) {
        const amount = c.amount != null ? ` ${formatCompactCurrency(Number(c.amount))}` : "";
        const label = c.kind === "deal" ? `Deal: ${col.label}`
          : c.kind === "offer" ? `Offer${amount}`
          : c.kind === "enquiry" ? "Enquiry"
          : "Listed";
        map.set(c.player_id, {
          label, detail: c.detail, link: c.link, yourMove: c.whose_move === "your", listingOnly: c.kind === "listing",
        });
      }
    }
    return map;
  }, [selling]);

  // ── Listings ──────────────────────────────────────────────────────────────
  // Fetched unconditionally (not gated to the listings tab) — the squad tab's
  // "Listed" chip and per-row flag both need this to cross-reference players.

  const { data: salesData, isLoading: salesLoading, byPlayer: openListings } = useOpenListings(club?.id);

  // Listing opens a modal over the page: with a player from his squad row, or
  // with a picker from the Listings tab.
  const [listing, setListing] = useState<{ player?: { id: string; name: string } } | null>(null);
  const closeListing = useCallback(() => setListing(null), []);

  // ── Edit form ─────────────────────────────────────────────────────────────

  const [name, setName]       = useState("");
  const [country, setCountry] = useState("");
  const [city, setCity]       = useState("");
  const [league, setLeague]   = useState("");
  const [crestUrl, setCrestUrl] = useState("");
  const [brandPrimary, setBrandPrimary] = useState("");
  const [brandSecondary, setBrandSecondary] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  function openEdit() {
    if (!club) return;
    setName(club.name);
    setCountry(club.country ?? "");
    setCity(club.city ?? "");
    setLeague(club.league_name ?? "");
    setCrestUrl(club.crest_url ?? "");
    setBrandPrimary(club.brand_primary ?? "");
    setBrandSecondary(club.brand_secondary ?? "");
    setFormError(null);
    setEditing(true);
  }

  // The Dashboard's "Add club colours" link: open the form at the colours.
  useEffect(() => {
    if (hash !== "#club-colours" || !club || !can("CLUB_ADMIN")) return;
    openEdit();
    requestAnimationFrame(() => document.getElementById("club-colours")?.scrollIntoView({ block: "start" }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hash, club?.id]);

  const updateMutation = useMutation({
    mutationFn: (body: object) => api.patch<Club>("/clubs/me", body).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clubs", "me"] });
      setEditing(false);
    },
    onError: (err: unknown) => setFormError(getApiError(err, "Failed to update.")),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    const body: Record<string, string | null> = {};
    if (name)     body.name         = name;
    if (country)  body.country      = country;
    if (city)     body.city         = city;
    if (league)   body.league_name  = league;
    if (crestUrl) body.crest_url    = crestUrl;
    if (colourError(brandPrimary) || colourError(brandSecondary)) return; // shown under the field
    // "" removes a colour; only what changed is sent.
    if (brandPrimary !== (club?.brand_primary ?? ""))     body.brand_primary   = brandPrimary;
    if (brandSecondary !== (club?.brand_secondary ?? "")) body.brand_secondary = brandSecondary;
    updateMutation.mutate(body);
  }

  // ── Open to offers toggle (optimistic) ───────────────────────────────────

  // Players we have borrowed. They are in the squad (we hold their
  // registration) but we do not own them, so the row must not offer to list
  // or sell them — the server already refuses.
  const { data: loansIn = [] } = useQuery<Loan[]>({
    queryKey: ["clubs", "me", "loans", "in"],
    queryFn: () => api.get<Loan[]>("/clubs/me/loans?direction=in").then((r) => r.data),
    staleTime: 60_000,
  });
  const loanedIn = useMemo(
    () =>
      new Map(
        loansIn.map((l) => [
          l.player_id,
          { endDate: l.end_date, parentClubName: l.parent_club?.name ?? null },
        ]),
      ),
    [loansIn],
  );

  const squadQueryKey = ["clubs", club?.id, "squad"] as const;

  // Unlist: withdraw his listing. With the separate "open to offers" switch
  // gone, List / Unlist is how a club makes a player available or not.
  const confirm = useConfirm();
  const { addToast } = useToast();
  const [unlistingIds, setUnlistingIds] = useState<Set<string>>(new Set());
  const unlistMutation = useMutation({
    mutationFn: ({ saleId }: { saleId: string; playerId: string }) =>
      api.post(`/sales/${saleId}/withdraw`),
    onMutate: ({ playerId }) => setUnlistingIds((s) => new Set(s).add(playerId)),
    onSettled: (_d, _e, { playerId }) => {
      setUnlistingIds((s) => { const n = new Set(s); n.delete(playerId); return n; });
      queryClient.invalidateQueries({ queryKey: ["sales"] });
      queryClient.invalidateQueries({ queryKey: squadQueryKey });
    },
    onSuccess: () => addToast("Listing withdrawn.", "success"),
    onError: (err: unknown) => addToast(getApiError(err, "Could not withdraw the listing."), "error"),
  });

  async function unlist(saleId: string, player: { id: string; name: string }) {
    if (await confirm({
      title: `Unlist ${player.name}`,
      message: "Withdraw his listing? Clubs can no longer make offers against it; offers already made are unaffected.",
      confirmLabel: "Unlist",
      variant: "danger",
    })) unlistMutation.mutate({ saleId, playerId: player.id });
  }

  // ── Valuation ─────────────────────────────────────────────────────────────

  const valuationMutation = useMutation({
    mutationFn: ({ playerId, value }: { playerId: string; value: number | null }) =>
      api.patch(`/clubs/me/players/${playerId}`, { club_valuation: value }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: squadQueryKey });
    },
  });

  function setValuation(playerId: string, value: number | null) {
    valuationMutation.mutate({ playerId, value });
  }

  // ── Render ────────────────────────────────────────────────────────────────

  if (isLoading) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }
  if (!club) return null;

  const canClubAdmin   = can("CLUB_ADMIN");
  const canMarketWrite = can("MARKET_WRITE");
  const isStaff        = !!club.my_role && club.my_role !== "OWNER";
  const players        = squadData?.items ?? [];

  // Derive vendor team ID from the squad's world_team links
  const vendorTeamId: number | null = (() => {
    const ids = players.map((p) => p.world_team?.vendor_id).filter(Boolean) as string[];
    if (ids.length === 0) return null;
    const freq: Record<string, number> = {};
    for (const vid of ids) freq[vid] = (freq[vid] ?? 0) + 1;
    const top = Object.entries(freq).sort((a, b) => b[1] - a[1])[0];
    return top ? Number(top[0]) : null;
  })();

  const tabs: { id: Tab; label: string }[] = [
    { id: "squad",    label: "Squad" },
    { id: "stats",    label: "Stats" },
    { id: "listings", label: "Listings" },
    { id: "fixtures", label: "Fixtures" },
  ];

  const contractsUnder12mo = players.filter((p) => {
    const end = p.active_contract?.end_date;
    if (!end) return false;
    return (new Date(end).getTime() - Date.now()) / (30 * 86_400_000) < 12;
  }).length;
  const agesKnown = players.filter((p) => p.age != null);
  const averageAge = agesKnown.length > 0 ? agesKnown.reduce((s, p) => s + (p.age ?? 0), 0) / agesKnown.length : null;

  return (
    <div>
      {/* ── Header ── */}
      {/* Wraps on a phone, so the buttons drop below the name instead of
          squeezing it behind them. */}
      <div className="mb-6 flex flex-wrap items-start gap-5">
        <div className="flex h-20 w-20 shrink-0 items-center justify-center rounded-2xl bg-surface-inset overflow-hidden ring-1 ring-border">
          <FallbackImage src={club.crest_url} name={club.name} kind="club" sizeClass="h-full w-full text-display-sm sm:text-display" colorClass="text-text-muted" loading="eager" />
        </div>
        <div className="min-w-0 flex-[1_1_200px]">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-title-sm sm:text-title font-bold leading-[1.35] text-text">{club.name}</h1>
            {club.verified && <VerifiedBadge />}
            {isStaff && (
              <Badge variant={club.my_role === "READONLY" ? "neutral" : "info"}>
                {({
                  SPORTING_DIRECTOR: "Sporting Director",
                  MANAGER: "Transfer Manager",
                  FINANCE: "Finance",
                  SCOUT: "Scout",
                  READONLY: "Read-only",
                } as Record<string, string>)[club.my_role ?? ""] ?? club.my_role?.replace(/_/g, " ")}
              </Badge>
            )}
          </div>
          <p className="mt-1 text-small text-text-muted">
            {[club.league_name, club.city, club.country].filter(Boolean).join(" · ") || "—"}
          </p>
          {squadData && (
            <p className="mt-1 text-small text-text-muted">
              {squadData.total} player{squadData.total !== 1 ? "s" : ""} in squad
            </p>
          )}
        </div>
        <div className="flex min-w-0 flex-wrap gap-2 whitespace-nowrap sm:shrink-0">
          {/* Buying and selling first: they're what the club is here to do. */}
          {canMarketWrite && (
            <>
              <Button variant="primary" size="sm" onClick={() => navigate("/players/market")}>
                Buy a player
              </Button>
              <Button
                variant="primary"
                size="sm"
                title="List one of your players for sale"
                onClick={() => setListing({})}
              >
                Sell a player
              </Button>
            </>
          )}
          {can("TEAM_MANAGE") && (
            <Button variant="secondary" size="sm" onClick={() => navigate("/club/team")}>
              Team
            </Button>
          )}
          {canClubAdmin && !editing && (
            <Button variant="secondary" size="sm" onClick={openEdit}>
              Edit profile
            </Button>
          )}
        </div>
      </div>

      {/* ── Inline edit form ── */}
      {editing && (
        <div className="mb-6 rounded-xl bg-surface-inset ring-1 ring-border px-6 py-5">
          <p className="mb-4 text-body font-semibold text-text">Edit Club Profile</p>
          <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[
              { label: "Club name",  value: name,     set: setName,     placeholder: "e.g. Arsenal FC" },
              { label: "Country",    value: country,  set: setCountry,  placeholder: "e.g. England" },
              { label: "City",       value: city,     set: setCity,     placeholder: "e.g. London" },
              { label: "League",     value: league,   set: setLeague,   placeholder: "e.g. Premier League" },
              { label: "Crest URL",  value: crestUrl, set: setCrestUrl, placeholder: "https://..." },
            ].map(({ label, value, set, placeholder }) => (
              <div key={label}>
                <label className="mb-1.5 block text-caption font-medium text-text-muted">{label}</label>
                <input
                  type="text"
                  value={value}
                  onChange={(e) => set(e.target.value)}
                  placeholder={placeholder}
                  className="w-full rounded-lg bg-surface px-3 py-2 text-input lg:text-body text-text placeholder-text-muted ring-1 ring-input-border focus:outline-none focus:ring-accent transition-colors"
                />
              </div>
            ))}
            {club && (
              <ClubColoursField club={{ ...club, crest_url: crestUrl || club.crest_url }}
                primary={brandPrimary} secondary={brandSecondary}
                onChange={(p, s) => { setBrandPrimary(p); setBrandSecondary(s); }} />
            )}
            <div className="sm:col-span-2 lg:col-span-3">
              {formError && <p className="mb-3 text-body text-danger-text">{formError}</p>}
              <div className="flex gap-3">
                <Button type="submit" variant="primary" size="sm" loading={updateMutation.isPending}>
                  Save changes
                </Button>
                <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* ── Two-column layout ── */}
      {/* Wrapping flex: the rail drops below once the main column would be
          narrower than the squad table (860px), not beside a scrolling table. */}
      <div className="flex flex-wrap items-start gap-6">
        {/* Main content */}
        <div className="min-w-0 flex-[999_1_880px]">
          {/* Tabs */}
          <div className="mb-6 flex w-fit max-w-full gap-1 overflow-x-auto rounded-xl bg-surface-inset p-1">
            {tabs.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`rounded-lg px-4 py-1.5 text-body font-medium transition-colors ${
                  tab === t.id ? "bg-surface text-text shadow-sm" : "text-text-muted hover:text-text"
                }`}
              >
                {t.label}
                {t.id === "squad" && squadData && (
                  <span className="ml-1.5 rounded-full bg-surface-inset px-1.5 py-0.5 text-caption text-text-secondary">
                    {squadData.total}
                  </span>
                )}
                {t.id === "listings" && salesData && salesData.total > 0 && (
                  <span className="ml-1.5 rounded-full bg-accent-bg px-1.5 py-0.5 text-caption text-accent-active">
                    {salesData.total}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Squad tab */}
          {tab === "squad" && (
            <>
              {(squadCheck?.needs_attention ?? 0) > 0 && (
                <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl bg-warning-bg px-4 py-3 text-small text-warning-text ring-1 ring-warning-ring">
                  <p className="flex-1">
                    {squadCheck!.without_contract > 0
                      ? `${squadCheck!.without_contract} player${squadCheck!.without_contract === 1 ? " has" : "s have"} no contract on TransferEx.`
                      : `${squadCheck!.needs_attention} player${squadCheck!.needs_attention === 1 ? " is" : "s are"} missing a contract date or wage.`}
                  </p>
                  <button type="button" onClick={() => navigate("/club/squad-check")} className="font-semibold hover:underline">
                    Check your squad
                  </button>
                </div>
              )}
              {squadLoading ? (
                <SquadTableSkeleton />
              ) : players.length === 0 ? (
                <EmptyState
                  title="No players in squad"
                  body="Add players to your squad to see them here."
                  action={{ label: "Browse players", to: "/players/market" }}
                />
              ) : (
                <>
                  <div className="mb-3.5">
                    <FigureStrip
                      figures={[
                        { label: "Contracts < 12mo", value: String(contractsUnder12mo), warn: contractsUnder12mo > 0 },
                        { label: "Listed", value: String(openListings.size) },
                        { label: "Average age", value: averageAge != null ? averageAge.toFixed(1) : "—" },
                        { label: "Wage room", value: club.finance ? formatCompact(Number(club.finance.wage_remaining_weekly)) : "—", unit: club.finance ? "/wk" : undefined },
                      ]}
                    />
                  </div>

                  {Object.keys(formScores).length > 0 && (
                    <TopPerformers players={players} formScores={formScores} />
                  )}
                  <SquadTable
                    players={players}
                    showContractDetails
                    formScores={formScores}
                    fairValues={fairValues}
                    onUnlist={canMarketWrite ? unlist : undefined}
                    unlistingIds={unlistingIds}
                    onSetValuation={canMarketWrite ? setValuation : undefined}
                    openListings={openListings}
                    loanedIn={loanedIn}
                    inPlay={inPlay}
                    // Not until we know who is listed: the squad lands first,
                    // and a listed player's row would offer List meanwhile.
                    onList={canMarketWrite && salesData ? (player) => setListing({ player }) : undefined}
                    density={density}
                    onDensityChange={changeDensity}
                  />
                </>
              )}
              {/* Outside the empty-squad branch on purpose: a club can have
                  every player out on loan and an otherwise empty squad, and
                  that is exactly when it most needs to see them. */}
              {!squadLoading && <LoansPanel canAct={canMarketWrite} />}
            </>
          )}

          {/* Stats tab */}
          {tab === "stats" && (
            <>
              {squadLoading ? (
                <div className="flex justify-center py-12"><Spinner size="lg" /></div>
              ) : players.length === 0 ? (
                <EmptyState title="No squad data" body="Add players to your squad to see statistics." />
              ) : (
                <SquadStatsPanel players={players} />
              )}
            </>
          )}

          {/* Fixtures tab */}
          {tab === "fixtures" && (
            vendorTeamId ? (
              <FixturesPanel vendorTeamId={vendorTeamId} />
            ) : (
              <EmptyState
                title="No fixture data"
                body="Squad must be loaded and linked to a world team before fixtures can be shown."
              />
            )
          )}

          {/* Listings tab */}
          {tab === "listings" && (
            <>
              {salesLoading ? (
                <div className="flex justify-center py-12"><Spinner size="lg" /></div>
              ) : !salesData || salesData.items.length === 0 ? (
                <EmptyState
                  title="No active listings"
                  body="You have no players currently listed."
                  action={canMarketWrite ? { label: "Create listing", onClick: () => setListing({}) } : undefined}
                />
              ) : (
                <>
                  <div className="mb-4 flex items-center justify-between">
                    <p className="text-small text-text-muted">
                      {salesData.total} active listing{salesData.total !== 1 ? "s" : ""}
                    </p>
                    <div className="flex gap-2">
                      <Button variant="secondary" size="sm" onClick={() => navigate("/board?side=SELLING")}>
                        View all
                      </Button>
                      {canMarketWrite && (
                        <Button variant="primary" size="sm" onClick={() => setListing({})}>
                          + New listing
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {salesData.items.map((sale) => (
                      <SaleCard key={sale.id} sale={sale} />
                    ))}
                  </div>
                </>
              )}
            </>
          )}
        </div>

        {/* Sidebar */}
        <aside className="h-fit max-w-full flex-[1_1_260px] space-y-3 lg:sticky lg:top-6">
          {tab === "squad" && players.length > 0 && <SquadRail players={players} fairValues={fairValues} />}
          <ClubInfoPanel
            club={club}
            squadSize={squadData?.total ?? null}
            openListings={null}
          />
          {club.finance && <FinanceSummaryPanel finance={club.finance} />}
          {canClubAdmin && <RequestVerificationPanel verified={club.verified} />}
        </aside>
      </div>

      <ListPlayerModal open={listing !== null} onClose={closeListing} player={listing?.player} />
    </div>
  );
}
