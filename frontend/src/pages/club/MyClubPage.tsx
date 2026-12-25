import { useCallback, useEffect, useMemo, useState } from "react";
import Tabs from "../../components/ui/Tabs";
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
import SquadTable, { SquadTableSkeleton } from "../../components/players/SquadTable";
import { inPlayFromBoard } from "../../components/players/inPlay";
import type { Board } from "../../components/board/types";
import LoansPanel from "../../components/players/LoansPanel";
import SquadCharts from "../../components/clubs/SquadCharts";
import { MissingContractsPanel, SquadFigures, type SquadCheckSummary } from "../../components/clubs/SquadOverview";
import SquadStatsPanel from "../../components/clubs/SquadStatsPanel";
import FixturesPanel from "../../components/fixtures/FixturesPanel";
import VerifiedBadge from "../../components/verification/VerifiedBadge";
import RequestVerificationPanel from "../../components/verification/RequestVerificationPanel";
import { getApiError } from "../../lib/utils";
import { useToast } from "../../context/ToastContext";
import { useConfirm } from "../../context/ConfirmContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useOpenListings } from "../../hooks/useListing";
import FallbackImage from "../../components/ui/FallbackImage";
import ClubColoursField, { colourError } from "../../components/clubs/ClubColoursField";

type Tab = "squad" | "stats" | "listings" | "fixtures";

export default function MyClubPage() {
  const navigate = useNavigate();
  const { hash } = useLocation();
  const queryClient = useQueryClient();
  const { can, isLoading: roleLoading } = useClubCapabilities();
  const [tab, setTab] = useState<Tab>("squad");
  const [editing, setEditing] = useState(false);

  // ── Club data ─────────────────────────────────────────────────────────────

  const { data: club, isLoading } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
  });

  // ── Squad ─────────────────────────────────────────────────────────────────

  // Check your squad (Phase 1): players without a contract, end date or wage.
  const { data: squadCheck } = useQuery<SquadCheckSummary>({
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
  // The board's selling side: each squad row says how far his sale has got.
  // Same query as the board page, so the two share a cache.

  const { data: selling } = useQuery<Board>({
    queryKey: ["board", "SELLING"],
    queryFn: () => api.get("/board", { params: { side: "SELLING" } }).then((r) => r.data),
    enabled: !!club,
  });
  const inPlay = useMemo(() => inPlayFromBoard(selling?.columns ?? []), [selling]);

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
  // Contract dates and wages are the club's books (squad-check's own rule).
  const addContractTo  = canClubAdmin ? "/club/squad-check" : undefined;
  // Not until the role is known: what the panel says depends on it.
  const contractsNeeded = !editing && !roleLoading && (squadCheck?.needs_attention ?? 0) > 0;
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

  return (
    <div>
      {/* ── Header ── */}
      <div className="mb-5 flex items-center gap-4">
        <div className="flex h-[60px] w-[60px] shrink-0 items-center justify-center overflow-hidden bg-surface-inset">
          <FallbackImage src={club.crest_url} name={club.name} kind="club" sizeClass="h-full w-full text-headline" colorClass="text-text-secondary" loading="eager" />
        </div>
        <div className="min-w-0 flex-1">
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
          <p className="text-body text-text-secondary">
            {/* A club's country can be "World", which isn't one. */}
            {[club.league_name, club.country === "World" ? null : club.country].filter(Boolean).join(", ")}
          </p>
        </div>
        {canClubAdmin && !editing && (
          <Button variant="secondary" className="shrink-0 whitespace-nowrap" onClick={openEdit}>
            Edit profile
          </Button>
        )}
      </div>

      {/* ── Inline edit form ── */}
      {editing && (
        <div className="mb-6 bg-surface ring-1 ring-border px-4 py-5 sm:px-6">
          <p className="mb-4 text-section font-semibold text-text">Edit profile</p>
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
          <p className="mt-5 border-t border-rule pt-4 text-small text-text-muted">
            Member since {new Date(club.created_at).getFullYear()}
          </p>
          <RequestVerificationPanel verified={club.verified} />
        </div>
      )}

      {contractsNeeded && <MissingContractsPanel check={squadCheck!} canAdd={canClubAdmin} />}

      {squadData && players.length > 0 && (
        <SquadFigures players={players} total={squadData.total} loanedIn={loanedIn} check={squadCheck} finance={club.finance} />
      )}

      {/* Tabs */}
      <Tabs
        className="mb-4"
        ariaLabel="My Club"
        active={tab}
        onChange={(k) => setTab(k as typeof tab)}
        tabs={tabs.map((t) => ({
          key: t.id, label: t.label,
          count: t.id === "listings" ? salesData?.total : undefined,
        }))}
      />

      {/* Squad tab */}
      {tab === "squad" && (
        <>
          {squadLoading ? (
            <SquadTableSkeleton />
          ) : players.length === 0 ? (
            <EmptyState
              title="No players in squad"
              body="Add players to your squad to see them here."
              action={{ label: "Browse players", to: "/players/market" }}
            />
          ) : (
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
              addContractTo={addContractTo}
            />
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
            <>
              <SquadCharts players={players} fairValues={fairValues} addContractTo={addContractTo} />
              <SquadStatsPanel players={players} />
            </>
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
              outlined={contractsNeeded || editing}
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
                    <Button variant={contractsNeeded || editing ? "secondary" : "primary"} size="sm" onClick={() => setListing({})}>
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

      <ListPlayerModal open={listing !== null} onClose={closeListing} player={listing?.player} />
    </div>
  );
}
