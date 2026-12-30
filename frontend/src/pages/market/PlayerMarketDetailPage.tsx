import { useState, useCallback } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../lib/api";
import type { ActiveDealStub, BringInStatus, Club, FairValueSignal, Offer, OrderBook, PlayerDetail, PlayerLedger, PlayerRepresentation } from "../../types/api";
import { useAuthStore } from "../../store/auth";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useOpenListings } from "../../hooks/useListing";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import Button from "../../components/ui/Button";
import Spinner from "../../components/ui/Spinner";
import Tabs from "../../components/ui/Tabs";
import { formatCompact, formatCurrency, getApiError } from "../../lib/utils";
import { askAboutPath } from "../../lib/ask";
import { summariseBids } from "../../lib/playerBids";
import { standingMoves } from "../../lib/offerChanges";
import { playerSituation } from "../../lib/playerSituation";
import MoreMenu, { type MoreMenuItem } from "../../components/transfer/MoreMenu";
import PlayerHeader from "../../components/players/PlayerHeader";
import PlayerStatusPanel from "../../components/players/PlayerStatusPanel";
import OnRecordCard from "../../components/players/OnRecordCard";
import PlayerActions, { ActionButton, type ActionHandlers } from "../../components/players/PlayerActions";
import PlayerActionBar, { ACTION_BAR_HEIGHT } from "../../components/players/PlayerActionBar";
import { isLoan, offerHeadline } from "../../lib/offerTerms";
import PlayerActionNote from "../../components/players/PlayerActionNote";
import AddToShortlistButton from "../../components/scouting/AddToShortlistButton";
import AskAboutPlayerModal from "../../components/enquiries/AskAboutPlayerModal";
import { PotentialBuyersPanel } from "../../components/ai/Assistant";
import PlayerAccountCard from "../../components/players/PlayerAccountCard";
import ListPlayerModal from "../../components/sales/ListPlayerModal";
import { useCompare } from "../../context/CompareContext";
import FactsStrip from "../../components/players/ledger/FactsStrip";
import RealWorldMoveBanner from "../../components/players/RealWorldMoveBanner";
import { CareerLedger, InjuriesLedger, OverviewLedger, type StatSet } from "../../components/players/ledger/LedgerTabs";
import { PlayerFitCard } from "../../components/ai/PlayerFitCard";
import FeasibilityCard from "../../components/players/FeasibilityCard";
import { useConfirm } from "../../context/ConfirmContext";
import { useToast } from "../../context/ToastContext";
import { isOpenDeal } from "../../lib/openDeal";

// ── Deal banner ───────────────────────────────────────────────────────────────

function DealBanner({ deal }: { deal: ActiveDealStub }) {
  if (isOpenDeal(deal)) {
    return (
      <div className="mb-4 flex items-start gap-3 rounded-xl bg-warning-bg px-5 py-4 ring-1 ring-warning-ring">
        <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center bg-warning-bg text-warning-text font-bold text-caption">!</div>
        <div>
          <p className="text-body font-semibold text-warning-text">Transfer in progress</p>
          <p className="mt-0.5 text-small text-text-muted">
            {deal.buyer_club && deal.seller_club
              ? `${deal.seller_club.name} → ${deal.buyer_club.name} · Stage: ${deal.stage ?? "—"}`
              : "A deal for this player is currently being processed."}
          </p>
          <p className="mt-1 text-small text-text-muted">
            New offers and sale listings are not permitted while a deal is active.
          </p>
        </div>
      </div>
    );
  }

  // COMPLETED
  return (
    <div className="mb-4 flex items-start gap-3 rounded-xl bg-success-bg px-5 py-4 ring-1 ring-success-ring">
      <div className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center bg-success-bg text-success-text font-bold text-caption">✓</div>
      <div>
        <p className="text-body font-semibold text-success-text">Recently transferred</p>
        <p className="mt-0.5 text-small text-text-muted">
          {deal.buyer_club && deal.seller_club
            ? `${deal.buyer_club.name} signed this player from ${deal.seller_club.name}`
            : "This player was recently transferred."}
          {deal.agreed_fee != null
            ? ` for ${new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 }).format(deal.agreed_fee)}`
            : deal.fee_undisclosed && " for an undisclosed fee"}
          {deal.completed_at && ` on ${new Date(deal.completed_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`}
          .
        </p>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────

type ProfileTab = "overview" | "career" | "injuries";
const PROFILE_TABS: ProfileTab[] = ["overview", "career", "injuries"];

/** The trigger for More below 1024px: a word on the back row, like Shortlist beside it. */
const MORE_LINK = "inline-flex min-h-11 items-center px-2.5 text-body font-medium text-accent hover:underline";
const MORE_BUTTON = "min-h-11 bg-surface px-[18px] text-body font-semibold text-text-secondary ring-1 ring-input-border hover:bg-surface-inset hover:text-text";

// ── Agent representation card ─────────────────────────────────────────────────

function AgentRepresentationCard({ playerId }: { playerId: string }) {
  const queryClient = useQueryClient();

  const { data: mandates = [], refetch } = useQuery<PlayerRepresentation[]>({
    queryKey: ["players", playerId, "representation"],
    queryFn: () =>
      api.get<PlayerRepresentation[]>(`/players/${playerId}/representation`).then((r) => r.data),
  });

  const [exclusive, setExclusive]   = useState(false);
  const [startDate, setStartDate]   = useState("");
  const [endDate, setEndDate]       = useState("");
  const [territory, setTerritory]   = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError]           = useState<string | null>(null);
  const [success, setSuccess]       = useState(false);

  async function handleCreate() {
    setError(null);
    setSubmitting(true);
    try {
      await api.post("/mandates/", {
        player_id: playerId,
        exclusive,
        start_date:  startDate  || null,
        end_date:    endDate    || null,
        territory:   territory.trim() || null,
      });
      setSuccess(true);
      queryClient.invalidateQueries({ queryKey: ["players", playerId, "representation"] });
      queryClient.invalidateQueries({ queryKey: ["agents", "me", "players"] });
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(typeof msg === "string" ? msg : "Failed to create mandate.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevoke(mandateId: string) {
    try {
      await api.post(`/mandates/${mandateId}/revoke`);
      queryClient.invalidateQueries({ queryKey: ["players", playerId, "representation"] });
      queryClient.invalidateQueries({ queryKey: ["agents", "me", "players"] });
      refetch();
      setSuccess(false);
    } catch {
      // silent — player still sees mandate until page refresh
    }
  }

  const INPUT = "w-full rounded bg-surface px-2 py-1.5 text-caption text-text ring-1 ring-input-border focus:outline-none focus:ring-success";

  return (
    <div className="bg-surface p-4 ring-1 ring-border sm:p-5">
      <h2 className="mb-2 text-section font-semibold text-text">Representation</h2>

      {/* Whose representation this is: yours (revocable), or another agent's. */}
      {mandates.length > 0 && (
        <div className="mb-3 divide-y divide-rule-faint">
          {mandates.map((m) => (
            <div key={m.id} className="flex items-start justify-between gap-2 py-2 text-body">
              <p className="min-w-0 text-text-secondary">
                {m.is_mine ? (
                  <span className="font-semibold text-success-text">You represent him</span>
                ) : (
                  <>Represented by <span className="font-semibold text-text">{m.agent_name}</span> ({m.agency_name})</>
                )}
                <span className="block text-small text-text-muted">
                  {m.exclusive ? "Exclusive mandate" : "Non-exclusive"}
                  {m.end_date && ` · until ${new Date(m.end_date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`}
                  {m.territory && ` · ${m.territory}`}
                </span>
              </p>
              {m.is_mine && (
                <button
                  onClick={() => handleRevoke(m.id)}
                  className="shrink-0 text-small text-danger-text hover:text-danger-text-alt transition-colors"
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {mandates.some((m) => m.is_mine) ? null : mandates.some((m) => m.exclusive && !m.is_mine) ? (
        <p className="text-small text-text-muted">
          Another agent holds an exclusive mandate, so you can&rsquo;t represent him while it runs.
        </p>
      ) : success ? (
        <p className="text-body text-success-text">
          Mandate created. Player added to your clients.
        </p>
      ) : (
        <div className="space-y-2.5">
          {error && (
            <p className="rounded bg-danger-bg px-3 py-2 text-caption text-danger-text ring-1 ring-danger-border">
              {error}
            </p>
          )}
          <label className="flex items-center gap-2 text-small text-text-secondary cursor-pointer select-none">
            <input
              type="checkbox"
              checked={exclusive}
              onChange={(e) => setExclusive(e.target.checked)}
              className="accent-success"
            />
            Exclusive mandate
          </label>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <p className="text-small text-text-muted mb-1">Start date</p>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={INPUT} />
            </div>
            <div>
              <p className="text-small text-text-muted mb-1">End date</p>
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className={INPUT} />
            </div>
          </div>
          <div>
            <p className="text-small text-text-muted mb-1">Territory (optional)</p>
            <input
              type="text"
              value={territory}
              onChange={(e) => setTerritory(e.target.value)}
              placeholder="e.g. Europe"
              className={INPUT + " placeholder-text-muted"}
            />
          </div>
          <Button
            variant="primary"
            size="sm"
            className="w-full"
            loading={submitting}
            onClick={handleCreate}
          >
            Represent this player
          </Button>
        </div>
      )}
    </div>
  );
}

// ── Offers on our player (own club) ──────────────────────────────────────────

function OffersPanel({ book, onOpen }: { book: OrderBook; onOpen: () => void }) {
  const active = book.entries.filter((e) => e.is_active).slice(0, 5);
  return (
    <div className="bg-surface p-4 ring-1 ring-border sm:px-5">
      <div className="mb-1 flex items-center justify-between">
        <h2 className="text-section font-semibold text-text">Offers</h2>
        <button onClick={onOpen} className="min-h-11 text-small font-semibold text-accent hover:underline lg:min-h-0">All your offers</button>
      </div>
      {active.length === 0 ? (
        <p className="text-small text-text-muted">No active offers.</p>
      ) : (
        <ul>
          {active.map((e) => {
            const loan = e.deal_type === "LOAN";
            const fee = loan ? e.loan_fee : e.fee_amount;
            return (
              <li key={e.id} className="flex items-center justify-between gap-2 border-t border-rule-faint py-1.5 text-small first:border-t-0">
                {/* An anonymous buyer arrives already masked from the server. */}
                <span className="min-w-0 truncate text-text-secondary">{e.club?.name ?? "An undisclosed club"}</span>
                <span className="shrink-0 font-bold tabular-nums text-text">
                  {fee != null ? formatCompact(fee) : "—"}{loan && <span className="ml-1 text-small font-normal text-text-muted">loan</span>}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** What your club last offered, in short, for "You offered £30M." Null for a loan. */
function yourLastFee(offer: Offer, clubId: string | undefined): string | null {
  const mine = standingMoves(offer.events).filter((e) => !!clubId && e.actor_club_id === clubId);
  const fee = mine[mine.length - 1]?.payload?.fee_amount;
  return isLoan(offer) || fee == null || fee === "" ? null : formatCompact(Number(fee));
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function PlayerMarketDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirm = useConfirm();
  const { addToast } = useToast();
  const { accessToken, user } = useAuthStore();
  const { can } = useClubCapabilities();
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const isAuthenticated = !!accessToken;
  const isAgent = user?.user_type === "AGENT";
  const isPlayerAccount = user?.user_type === "PLAYER";
  const { compareIds, toggle, has } = useCompare();
  // The tab lives in the URL (?tab=), so a link or Back returns to it.
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const activeTab: ProfileTab = PROFILE_TABS.includes(tabParam as ProfileTab) ? (tabParam as ProfileTab) : "overview";
  const setActiveTab = (t: ProfileTab) =>
    setSearchParams((prev) => { const next = new URLSearchParams(prev); if (t === "overview") next.delete("tab"); else next.set("tab", t); return next; }, { replace: true });
  // The Overview's column set is remembered on this device.
  const [statSet, setStatSetState] = useState<StatSet>(() => {
    try { const v = localStorage.getItem("profileStatSet"); return v === "passing" || v === "defending" ? v : "output"; } catch { return "output"; }
  });
  const setStatSet = (v: StatSet) => { setStatSetState(v); try { localStorage.setItem("profileStatSet", v); } catch { /* private mode */ } };

  // Keyed on sign-in: a public page can load before the session is back,
  // and the signed-out answer has no contract; this refetches once it is.
  const { data: player, isLoading, isError } = useQuery<PlayerDetail>({
    queryKey: ["players", "market", id, isAuthenticated],
    queryFn: () => api.get<PlayerDetail>(`/players/market/${id}`).then((r) => r.data),
    enabled: !!id,
  });

  // The season ledger: Overview, Career and Injuries all read it.
  const { data: ledger, isLoading: ledgerLoading } = useQuery<PlayerLedger>({
    queryKey: ["players", id, "ledger", isAuthenticated],
    queryFn: () => api.get<PlayerLedger>(`/players/market/${id}/ledger`).then((r) => r.data),
    enabled: !!id,
    staleTime: 300_000,
  });

  const { data: myClub } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    enabled: isAuthenticated,
    staleTime: 60_000,
  });

  // TRA-92: fair-value model signal — never requested for a player identity (D6)
  const { data: fairValue = null } = useQuery<FairValueSignal | null>({
    queryKey: ["valuation", id],
    queryFn: () =>
      api.get<FairValueSignal>(`/valuation/players/${id}`).then((r) => r.data).catch(() => null),
    enabled: !!id && isAuthenticated && !isPlayerAccount,
    staleTime: 300_000,
  });

  const isMyPlayer = !!(player && myClub && player.current_club?.id === myClub.id);

  const { data: competition } = useQuery<OrderBook>({
    queryKey: ["offers", "competition", id],
    queryFn: () =>
      api.get<OrderBook>(`/offers/competition/${id}`).then((r) => r.data),
    enabled: !!id && isMyPlayer,
    refetchInterval: 300_000,
  });

  // Listing from here. A player on loan *to* us is in our squad but not ours
  // to sell; one we loaned out is not `isMyPlayer` at all (current_club is
  // the loanee).
  const canList = isMyPlayer && can("MARKET_WRITE") && !player?.active_loan;
  const { byPlayer: openListings, isSuccess: listingsKnown } = useOpenListings(myClub?.id, canList);
  const listingId = id ? openListings.get(id) : undefined;
  const [listOpen, setListOpen] = useState(false);
  const closeListing = useCallback(() => setListOpen(false), []);
  const [askOpen, setAskOpen] = useState(false);
  const closeAsk = useCallback(() => setAskOpen(false), []);

  // Item 14: buyer meets the release clause, bypassing seller consent entirely.
  const releaseClauseMutation = useMutation({
    mutationFn: () =>
      api.post<{ id: string }>(`/players/${id}/trigger-release-clause`).then((r) => r.data),
    onSuccess: (deal) => {
      queryClient.invalidateQueries({ queryKey: ["players", "market", id] });
      navigate(`/deals/${deal.id}`);
    },
  });

  async function handleTriggerReleaseClause() {
    const clause = player?.active_contract?.release_clause;
    if (clause == null) return;
    const ok = await confirm({
      title: "Trigger release clause?",
      message: `This commits ${formatCurrency(clause)} from your transfer budget immediately and creates a binding deal for this player — the selling club cannot block it.`,
      confirmLabel: "Trigger clause",
      variant: "danger",
    });
    if (ok) releaseClauseMutation.mutate();
  }

  // Item 13: direct free-agent signing and Bosman pre-contract deals.
  const isFreeAgentPlayer =
    !!player && player.status === "FREE_AGENT" && !player.current_club && !player.team_name;
  // Contracted to a real-world club that is not on TransferEx (ADR 0003).
  const isOffPlatform = !!player && player.status === "EXTERNAL";
  const contractEndDate = player?.active_contract?.end_date ?? player?.contract_expiry ?? null;
  const daysUntilContractEnd = contractEndDate
    ? Math.ceil((new Date(contractEndDate).getTime() - Date.now()) / (1000 * 60 * 60 * 24))
    : null;
  const inPreContractWindow =
    !isFreeAgentPlayer && daysUntilContractEnd != null && daysUntilContractEnd >= 0 && daysUntilContractEnd <= 180;

  // Our club's open offer for him, so the page opens it rather than
  // offering a second (which the server refuses). The same query, and key,
  // as the new-offer page's duplicate check. Only where we'd make one.
  const { data: myOffer = null } = useQuery<Offer | null>({
    queryKey: ["offers", "active-for-player", id],
    queryFn: () => api.get<Offer | null>(`/offers/active-for-player/${id}`).then((r) => r.data),
    enabled: !!id && !!myClub && !isMyPlayer && !isAgent && !isPlayerAccount && !isOffPlatform && !isFreeAgentPlayer,
    staleTime: 0,
    retry: false,
  });

  // Asking TransferEx to bring his outside club in (world/bring_in.py): whether
  // our club already has, and the request. Only for an outside club we know.
  const outsideTeam = isOffPlatform ? player?.world_team ?? null : null;
  const { data: bringIn = null } = useQuery<BringInStatus | null>({
    queryKey: ["players", id, "bring-in"],
    queryFn: () => api.get<BringInStatus | null>(`/players/${id}/bring-in`).then((r) => r.data),
    enabled: !!id && !!myClub && !!outsideTeam && !player?.on_platform_club_id,
  });
  const bringInMutation = useMutation({
    mutationFn: () => api.post<BringInStatus>(`/players/${id}/bring-in`).then((r) => r.data),
    onSuccess: (status) => {
      queryClient.setQueryData(["players", id, "bring-in"], status);
      addToast(`Request sent. TransferEx staff will see that you want ${status.team_name} on TransferEx.`, "success");
    },
    onError: (err) => addToast(getApiError(err), "error"),
  });

  async function handleBringIn() {
    const team = outsideTeam?.name ?? "his club";
    const ok = await confirm({
      title: `Ask TransferEx to bring in ${team}?`,
      message: `We'll record that ${myClub?.name ?? "your club"} wants to deal with ${team}, so we can invite them. ${team} won't be told which club asked.`,
      confirmLabel: "Send request",
    });
    if (ok) bringInMutation.mutate();
  }

  const signFreeAgentMutation = useMutation({
    mutationFn: () => api.post<{ id: string }>(`/players/${id}/sign-free-agent`).then((r) => r.data),
    onSuccess: (deal) => {
      queryClient.invalidateQueries({ queryKey: ["players", "market", id] });
      navigate(`/deals/${deal.id}`);
    },
  });

  const preContractMutation = useMutation({
    mutationFn: () => api.post<{ id: string }>(`/players/${id}/pre-contract`).then((r) => r.data),
    onSuccess: (deal) => {
      queryClient.invalidateQueries({ queryKey: ["players", "market", id] });
      navigate(`/deals/${deal.id}`);
    },
  });

  async function handleSignFreeAgent() {
    const ok = await confirm({
      title: "Sign free agent?",
      message: `This creates a binding transfer deal for ${player?.name ?? "this player"} with no transfer fee.`,
      confirmLabel: "Sign player",
    });
    if (ok) signFreeAgentMutation.mutate();
  }

  async function handlePreContract() {
    const ok = await confirm({
      title: "Offer a pre-contract?",
      message: `${player?.name ?? "This player"} would join for free once their current contract expires. This creates a binding deal now.`,
      confirmLabel: "Offer pre-contract",
    });
    if (ok) preContractMutation.mutate();
  }

  // The club's own valuation of its player, edited in the facts strip.
  const valuationMutation = useMutation({
    mutationFn: (value: number | null) =>
      api.patch(`/clubs/me/players/${id}`, { club_valuation: value }).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["players", "market", id] });
      addToast("Club valuation saved.", "success");
    },
    // Say why, rather than leaving the old value as if nothing happened.
    onError: (err: unknown) => addToast(getApiError(err, "Couldn't save the club valuation."), "error"),
  });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Spinner size="lg" />
      </div>
    );
  }

  if (isError || !player) {
    return (
      <div className="rounded-xl bg-danger-bg px-5 py-4 text-small text-danger-text ring-1 ring-danger-border">
        Player not found.{" "}
        <button onClick={() => navigate(-1)} className="underline">Go back</button>
      </div>
    );
  }

  const clubName = player.current_club?.name ?? player.world_team?.name ?? player.team_name ?? null;

  // ── Actions: which show and where (player-actions §4); whether each is
  // allowed is the flags above, unchanged. ──────────────────────────────────
  const canMarketWrite = can("MARKET_WRITE");
  const canAsk = isAuthenticated && !isAgent && canMarketWrite && !isFreeAgentPlayer && !isOffPlatform;
  const situation = playerSituation({
    playerId: player.id,
    isAuthenticated, isAgent, isPlayerAccount, isMyPlayer, canList, listingsKnown, listingId,
    isOffPlatform, isFreeAgentPlayer, inPreContractWindow, canMarketWrite,
    activeDeal: player.active_deal, myClubId: myClub?.id, contractEndDate,
    clubName: isOffPlatform ? (player.world_team?.name ?? player.team_name ?? null) : clubName,
    parentClubName: player.active_loan?.parent_club?.name ?? null,
    onLoanToUs: isMyPlayer && !!player.active_loan,
    hasReleaseClause: player.active_contract?.release_clause != null,
    canBringIn: !!myClub && !!outsideTeam && !player.on_platform_club_id,
    onPlatformClubId: player.on_platform_club_id ?? null,
    bringInRequestedAt: bringIn?.requested_at ?? null,
    bids: isMyPlayer ? summariseBids(competition) : null,
    listing: player.listed_for ? { asking: player.asking_price ?? null, loanOnly: player.listed_for === "LOAN" } : null,
    myOffer: myOffer && (myOffer.status === "SENT" || myOffer.status === "COUNTERED") ? {
      id: myOffer.id,
      amount: offerHeadline(myOffer, formatCompact),
      otherName: myOffer.to_club?.name ?? clubName ?? "his club",
      isMyTurn: myOffer.last_actor_club_id != null && myOffer.last_actor_club_id !== myClub?.id,
      yours: yourLastFee(myOffer, myClub?.id),
      isLoan: isLoan(myOffer),
      expiresAt: myOffer.expires_at,
    } : null,
  });
  const { panel } = situation;
  const handlers: ActionHandlers = {
    pending: signFreeAgentMutation.isPending ? "sign-free-agent" : preContractMutation.isPending ? "pre-contract"
      : bringInMutation.isPending ? "bring-in" : null,
    onAction: (key) => {
      if (key === "list") setListOpen(true);
      else if (key === "ask-club") setAskOpen(true);
      else if (key === "bring-in") void handleBringIn();
      else if (key === "sign-free-agent") void handleSignFreeAgent();
      else if (key === "pre-contract") void handlePreContract();
    },
  };
  const resolvedClubId = player.current_club?.id ?? player.on_platform_club_id;
  const clubPath = resolvedClubId ? `/clubs/${resolvedClubId}`
    : player.world_team?.id ? `/world/teams/${player.world_team.id}`
    : clubName ? `/clubs?search=${encodeURIComponent(clubName)}` : null;
  const hasBar = !!(situation.primary || situation.secondary);
  const tray = compareIds.length > 0 ? 96 : 0;
  const bottomRoom = hasBar ? `calc(${ACTION_BAR_HEIGHT + tray}px + env(safe-area-inset-bottom))` : tray ? `${tray}px` : undefined;
  const clause = player.active_contract?.release_clause;
  const moreItems: MoreMenuItem[] = situation.more.flatMap((k): MoreMenuItem[] => {
    switch (k) {
      case "ask-club": return [{ label: situation.askLabel, onSelect: () => setAskOpen(true) }];
      case "compare": return [{ label: has(player.id) ? "Remove from compare" : "Compare with others", onSelect: () => toggle(player.id) }];
      case "ask-transferx": return [{ label: "Ask TransferEx about him", to: askAboutPath("player", player.id, player.name) }];
      case "view-club": return clubPath && clubName ? [{ label: `View ${clubName}`, to: clubPath }] : [];
      case "pre-contract": return [{ label: "Offer a pre-contract", onSelect: () => void handlePreContract() }];
      case "release-clause":
        return clause != null
          ? [{ label: `Pay the release clause (${formatCurrency(clause)})…`, onSelect: () => void handleTriggerReleaseClause(), danger: true, dividerBefore: true }]
          : [];
    }
  });

  // What his listing says, for On record, unless the panel is saying it.
  const sale = !player.open_to_offers || panel?.kind === "listed" ? null
    : player.listed_for === "LOAN" ? "For loan"
    : player.asking_price != null ? `Asking ${formatCompact(player.asking_price)}`
    : player.listed_for ? "Open to offers" : "For sale";
  const moves = ledger?.transfers.length ?? 0;
  const injuryCount = ledger?.injuries
    ? ledger.injuries.periods.filter((p) => ledger.seasons.some((s) => s.season === p.season)).length
    : null;

  return (
    // Room below 1024px for the bottom action bar and the compare tray above
    // it (96px, as Browse Players leaves), so neither hides the end of the page.
    <div
      className="mx-auto flex max-w-[1280px] flex-col gap-4 lg:!pb-0"
      style={bottomRoom ? { paddingBottom: bottomRoom } : undefined}
    >
      <PlayerHeader
        player={player}
        isMyPlayer={isMyPlayer}
        controls={
          <>
            {!isMyPlayer && <AddToShortlistButton playerId={player.id} size="link" label={`Shortlist ${player.name}`} />}
            <MoreMenu items={moreItems} label="More" triggerClassName={MORE_LINK} />
          </>
        }
        actions={
          <PlayerActions
            // One solid button a page: with a panel, it's in the panel.
            primary={panel ? undefined : situation.primary}
            secondary={panel ? undefined : situation.secondary}
            handlers={handlers}
            shortlist={!isMyPlayer ? <AddToShortlistButton playerId={player.id} /> : undefined}
            more={<MoreMenu items={moreItems} label="More" triggerClassName={MORE_BUTTON} />}
          />
        }
      />

      {panel && (
        <PlayerStatusPanel
          panel={panel}
          model={isPlayerAccount ? null : fairValue}
          actions={isDesktop && (situation.primary || situation.secondary) ? (
            <>
              {situation.primary && <ActionButton action={situation.primary} variant="primary" handlers={handlers} />}
              {situation.secondary && <ActionButton action={situation.secondary} variant="secondary" handlers={handlers} />}
            </>
          ) : undefined}
        />
      )}

      <PlayerActionNote note={situation.note} />

      {/* Ask first: the informal step before an offer, committing nobody to anything. */}
      {canAsk && (
        <AskAboutPlayerModal
          open={askOpen}
          onClose={closeAsk}
          player={{ id: player.id, name: player.name }}
          ownerName={player.active_loan?.parent_club?.name ?? player.current_club?.name ?? "His club"}
        />
      )}

      {/* A finished transfer, or one in progress the viewer isn't on (the
          two clubs on it get the sentence above and a link instead). */}
      {player.active_deal && (!isOpenDeal(player.active_deal) || situation.dealBanner) && (
        <DealBanner deal={player.active_deal} />
      )}

      {/* API-Football has him at another club than his TransferEx registration */}
      {ledger?.real_world && <RealWorldMoveBanner move={ledger.real_world} isMyPlayer={isMyPlayer} />}

      <FactsStrip
        player={player}
        fairValue={fairValue}
        form={{ score: ledger?.form.score ?? null, trend: ledger?.form.trend ?? null }}
        isMyPlayer={isMyPlayer}
        signedIn={isAuthenticated}
        showModel={!isPlayerAccount}
        finance={user?.user_type === "CLUB" ? myClub?.finance ?? null : null}
        valuationPending={valuationMutation.isPending}
        onSaveValuation={(v) => valuationMutation.mutate(v)}
      />

      <Tabs
        className="mt-1"
        active={activeTab}
        onChange={(t) => setActiveTab(t as ProfileTab)}
        tabs={[
          { key: "overview", label: "Overview" },
          { key: "career", label: "Career", count: moves },
          { key: "injuries", label: "Injuries", count: injuryCount ?? undefined },
        ]}
      />

      {/* The table needs the whole width until 1280px, beside the menu. */}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <section className="min-w-0 bg-surface p-4 ring-1 ring-border sm:p-5">
          {ledgerLoading || !ledger ? (
            <div className="flex justify-center py-10"><Spinner size="md" /></div>
          ) : activeTab === "career" ? (
            <CareerLedger ledger={ledger} />
          ) : activeTab === "injuries" ? (
            <InjuriesLedger ledger={ledger} />
          ) : (
            <OverviewLedger ledger={ledger} statSet={statSet} onStatSet={setStatSet} />
          )}
        </section>

        <div className="flex min-w-0 flex-col gap-5">
          {isAuthenticated && user?.user_type === "CLUB" && !isMyPlayer && (
            <>
              {player.status !== "EXTERNAL" && <FeasibilityCard playerId={player.id} />}
              <PlayerFitCard playerId={player.id} />
            </>
          )}
          {isMyPlayer && competition && <OffersPanel book={competition} onOpen={() => navigate("/board?side=SELLING")} />}
          {isAgent && !isMyPlayer && id && (
            <AgentRepresentationCard playerId={id} />
          )}
          <OnRecordCard player={player} ledger={ledger} isMyPlayer={isMyPlayer} signedIn={isAuthenticated} sale={sale} />
          {isPlayerAccount && (
            <div className="bg-surface p-4 text-body text-text-secondary ring-1 ring-border sm:p-5">
              <p className="mb-1 text-section font-semibold text-text">Your profile</p>
              Clubs see your season record, transfers and public injury history. Your contract terms stay private to you,
              your club and your agent.
            </div>
          )}
          {/* Selling: clubs whose squads look short in his position */}
          {isMyPlayer && can("MARKET_WRITE") && <PotentialBuyersPanel player={{ id: player.id, name: player.name }} ownClubId={myClub?.id} />}
          {/* His own account: invite him so he answers personal terms himself */}
          {isMyPlayer && <PlayerAccountCard playerId={player.id} playerName={player.name} canInvite={can("TEAM_MANAGE")} />}
        </div>
      </div>

      {canList && (
        <ListPlayerModal open={listOpen} onClose={closeListing} player={{ id: player.id, name: player.name }} />
      )}

      <PlayerActionBar name={player.name} primary={situation.primary} secondary={situation.secondary} handlers={handlers} />
    </div>
  );
}
