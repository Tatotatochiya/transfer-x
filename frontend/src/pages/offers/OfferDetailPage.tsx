import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import api from "../../lib/api";
import type { Club, FairValueSignal, Offer, OrderBook, SuggestedTerms } from "../../types/api";
import Spinner from "../../components/ui/Spinner";
import Tabs from "../../components/ui/Tabs";
import SegmentedControl from "../../components/ui/SegmentedControl";
import OfferThread, { offerTimeline } from "../../components/offers/OfferThread";
import { goToMessageBox } from "../../lib/messageBox";
import ConversationPanel, { useConversationUnread } from "../../components/conversation/ConversationPanel";
import SellerOrderBook from "../../components/sales/SellerOrderBook";
import BuyerOrderBook from "../../components/sales/BuyerOrderBook";
import DemoOfferControls from "../../components/demo/DemoOfferControls";
import OfferHeader from "../../components/offers/OfferHeader";
import OfferMoreMenu from "../../components/offers/OfferMoreMenu";
import OfferStatusCard, { focusOfferHeadline } from "../../components/offers/OfferStatusCard";
import OfferStanding, { RoundsList } from "../../components/offers/OfferStanding";
import OfferTermsCard, { OfferAdvice } from "../../components/offers/OfferTermsCard";
import BudgetImpactCard from "../../components/offers/BudgetImpactCard";
import CounterForm from "../../components/offers/CounterForm";
import RaiseOfferForm from "../../components/offers/RaiseOfferForm";
import ExpiryLine from "../../components/transfer/ExpiryLine";
import { buyerRanking, deadlineText, getOfferStatus, otherName, sellerRanking } from "../../components/offers/offerStatus";
import { useConfirm } from "../../context/ConfirmContext";
import { useClubCapabilities } from "../../hooks/useClubCapabilities";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { useLiteOfferCard } from "../../hooks/useLite";
import { useOfferActions } from "../../hooks/useOfferActions";
import { useAIStatus, useOfferAdvice } from "../../hooks/useAssistant";
import { lastChange, offerRounds } from "../../lib/offerChanges";
import { addOnsTotal } from "../../lib/offerConfirm";
import { isLoan } from "../../lib/offerTerms";
import { formatDate } from "../../lib/utils";
import MoveReminder from "../../components/transfer/MoveReminder";

type Tab = "terms" | "messages" | "bids" | "history";

/**
 * One offer, answer first (offer-room-focus): who and how much, what they
 * just changed, what you can do about it, and how far apart you are — before
 * any scrolling. Where the offer stands among the others (the buyer's ranking,
 * the seller's other bids) heads the Terms tab, the one that's open. Below
 * 1024px the sections are tabs and a counter opens in a sheet; from 1024px
 * messages sit in a rail and a counter opens inside the status card.
 */
export default function OfferDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { can, role } = useClubCapabilities();
  const isDesktop = useMediaQuery("(min-width: 1024px)");
  const [params, setParams] = useSearchParams();
  const param = params.get("tab");
  const [editing, setEditing] = useState<"counter" | "raise" | null>(() => (params.get("action") === "counter" ? "counter" : null));
  const [prefill, setPrefill] = useState<SuggestedTerms | null>(null);
  const [roundsOpen, setRoundsOpen] = useState(param === "history");
  const [mainTab, setMainTab] = useState<"terms" | "history">(param === "history" ? "history" : "terms");
  const [askedSuggestion, setAskedSuggestion] = useState(false);
  const [draftCounter, setDraftCounter] = useState<{ fee: number; addOns: number } | null>(null);
  // "bids" was a tab of its own; the ranking now heads Terms, so old links land there.
  useEffect(() => {
    if (param === "bids") requestAnimationFrame(() => document.getElementById("offer-ranking")?.scrollIntoView({ block: "start" }));
  }, [param]);

  // A push tapped on a phone opens the one-screen decision (the Lite offer
  // card) rather than this full page (mobile notifications §7.3, 4c). Wider
  // screens, and "See full details" from the card, stay here.
  useEffect(() => {
    if (params.get("from") === "push" && id && window.matchMedia?.("(max-width: 639px)").matches) {
      // A push action button ("Ask for £21M", "Accept £18M") carries on to the card.
      const action = params.get("action");
      const amount = params.get("amount");
      const extra = action ? `&action=${encodeURIComponent(action)}${amount ? `&amount=${encodeURIComponent(amount)}` : ""}` : "";
      navigate(`/lite/offers/${id}?from=push${extra}`, { replace: true });
    }
  }, [id, navigate, params]);
  // On a wider screen the push's action is pre-selected here instead: the
  // counter opens with its amount, or Accept is highlighted.
  const pushAction = params.get("from") === "push" ? params.get("action") : null;
  const pushAmount = params.get("amount");

  const { data: offer, isLoading, isError } = useQuery<Offer>({
    queryKey: ["offers", id],
    queryFn: () => api.get<Offer>(`/offers/${id}`).then((r) => r.data),
    enabled: !!id,
  });
  const { data: myClub } = useQuery<Club>({
    queryKey: ["clubs", "me"],
    queryFn: () => api.get<Club>("/clubs/me").then((r) => r.data),
    staleTime: 60_000,
  });

  const myClubId = myClub?.id;
  const isBuyer = !!offer && myClubId === offer.from_club_id;
  const isSeller = !!offer && myClubId === offer.to_club_id;
  const isParty = isBuyer || isSeller;

  const { data: card } = useLiteOfferCard(id, isParty);
  const { data: fairValue = null } = useQuery<FairValueSignal | null>({
    queryKey: ["valuation", offer?.player_id],
    queryFn: () => api.get<FairValueSignal>(`/valuation/players/${offer!.player_id}`).then((r) => r.data).catch(() => null),
    enabled: isParty && !!offer?.player_id && !isLoan(offer),
    staleTime: 300_000,
  });
  const unread = useConversationUnread({ offerId: id }, isParty);
  const actions = useOfferActions(offer);
  const { data: aiStatus } = useAIStatus();
  const advice = useOfferAdvice(offer?.id ?? "", offer?.last_action_at ?? "", askedSuggestion && !!offer);
  // Where the offer stands ("Ranking · 2nd of 3", "Tottenham have offered
  // £5.5M more"): read from the order book's own cache entry.
  const bookKey = offer?.sale_id ? ["sales", offer.sale_id, "order-book"] : ["offers", "competition", offer?.player_id];
  const { data: book, isLoading: bookLoading, failureCount: bookFailures } = useQuery<OrderBook>({
    queryKey: bookKey,
    queryFn: () => api.get<OrderBook>(offer?.sale_id ? `/sales/${offer.sale_id}/order-book` : `/offers/competition/${offer?.player_id}`).then((r) => r.data),
    // Parties only: the seller's tab counts the bids, the buyer's says where
    // they stand. The order book components share this cache entry.
    enabled: isParty && !!offer?.player_id,
    refetchInterval: 300_000,
  });
  const ranking = isBuyer ? buyerRanking(book) : null;
  const standing = isSeller && offer ? sellerRanking(book, offer.id) : null;

  // "Suggest a counter" fills the form the way "Use these terms" does.
  useEffect(() => {
    if (askedSuggestion && advice.data?.suggested_terms) {
      setPrefill(advice.data.suggested_terms);
      setAskedSuggestion(false);
    }
  }, [askedSuggestion, advice.data]);

  // One page per transfer: once the offer became a deal, the deal page carries
  // the whole story — this negotiation included ("How this was agreed") — so
  // the two clubs go straight there. `replace`, so Back does not bounce here.
  useEffect(() => {
    if (!offer?.deal || !myClub) return;
    if (myClub.id === offer.from_club_id || myClub.id === offer.to_club_id) {
      navigate(`/deals/${offer.deal.id}`, { replace: true });
    }
  }, [offer, myClub, navigate]);

  // The seller's bids decide whether Accept or Counter comes first, so wait
  // for them: buttons that swap places as you reach for one are a trap.
  if (isLoading || (isSeller && bookLoading && bookFailures === 0)) {
    return <div className="flex items-center justify-center py-20"><Spinner size="lg" /></div>;
  }
  if (isError || !offer) {
    return (
      <div className="rounded-xl bg-danger-bg px-5 py-4 text-small text-danger-text ring-1 ring-danger-border">
        Offer not found.{" "}
        <button onClick={() => navigate(-1)} className="underline">Go back</button>
      </div>
    );
  }

  const isActive = offer.status === "SENT" || offer.status === "COUNTERED";
  // Whose turn: the party who did NOT last act can respond.
  // last_actor_club_id is null only for legacy offers — fall back to seller's turn for SENT.
  const isMyTurn: boolean = offer.last_actor_club_id != null
    ? offer.last_actor_club_id !== myClubId
    : offer.status === "SENT" ? isSeller : false;
  const canMarketWrite = can("MARKET_WRITE");
  const canAct = isParty && isActive && isMyTurn && canMarketWrite;
  const canRaise = isBuyer && isActive && canMarketWrite;
  // Buyer can always withdraw; a seller who made the most recent counter can retract it too.
  const canWithdraw = isParty && isActive && canMarketWrite && (isBuyer || offer.last_actor_club_id === myClubId);

  const side = isBuyer ? "buyer" : isSeller ? "seller" : null;
  const other = otherName(offer, side, card);
  const view = getOfferStatus(offer, {
    side, isMyTurn: isParty && isActive && isMyTurn, canWrite: canMarketWrite, card, pushAction, myClubId, ranking, standing,
  });
  const deadline = deadlineText(card?.expires_at ?? offer.expires_at, new Date());
  const rounds = offerRounds(offer, myClubId);
  const myLastFee = [...rounds].reverse().find((r) => r.side === "me" && r.fee != null)?.fee ?? null;
  const change = lastChange(offer);

  // ── Sections and the ?tab= param (written with replace) ───────────────────
  function writeTab(t: Tab) {
    setParams((p) => { const n = new URLSearchParams(p); n.set("tab", t); return n; }, { replace: true });
  }
  const section: "terms" | "messages" = param === "messages" ? param : "terms";
  function openMessages() {
    writeTab("messages");
    if (isDesktop) goToMessageBox();
    else requestAnimationFrame(() => document.getElementById("offer-sections")?.scrollIntoView({ block: "start" }));
  }
  function showTerms() {
    if (isDesktop) setMainTab("terms");
    writeTab("terms");
    requestAnimationFrame(() => document.getElementById("offer-terms-heading")?.scrollIntoView({ block: "start", behavior: "smooth" }));
  }
  function showHistory() {
    setMainTab("history");
    writeTab("history");
  }

  // The advisor's "Use these terms": open the counter with them, and take the
  // user to it. On desktop it opens in the status card at the top of the
  // page, out of view from the advisor below; on phones it's a sheet, which
  // takes focus itself.
  function applyAdvisorTerms(t: SuggestedTerms) {
    setPrefill(t);
    setEditing("counter");
    if (!isDesktop) return;
    setTimeout(() => {
      const form = document.getElementById("offer-counter");
      form?.scrollIntoView({ block: "center", behavior: "smooth" });
      form?.querySelector<HTMLElement>("[data-autofocus]")?.focus({ preventScroll: true });
    }, 0);
  }

  function finishEditing(sent: boolean) {
    setEditing(null);
    setPrefill(null);
    if (sent) focusOfferHeadline();
  }
  async function withdraw() {
    const label = isSeller
      ? "Take back your counter? Their previous offer stands again, and it's your decision."
      : "Withdraw this offer?";
    const btn = isSeller ? "Retract" : "Withdraw";
    if (await confirm({ message: label, confirmLabel: btn, variant: "danger" })) {
      actions.withdraw.mutate(undefined, { onSuccess: () => focusOfferHeadline() });
    }
  }

  const layout = isDesktop ? "inline" : "sheet";
  const replyBy = deadline ? (deadline.text === "deadline passed" ? deadline.text : `reply by ${deadline.text}`) : undefined;
  const editor = editing === "counter" && canAct && side ? (
    <CounterForm
      key={JSON.stringify(prefill)}
      offer={offer} side={side} other={other} replyBy={replyBy} prefill={prefill}
      startFee={pushAction === "counter" ? pushAmount : null}
      card={card} myLastFee={myLastFee} layout={layout} counter={actions.counter} onDone={finishEditing}
      onDraftFeeChange={setDraftCounter} finance={myClub?.finance} role={role}
      suggest={aiStatus?.available ? {
        onClick: () => setAskedSuggestion(true),
        loading: advice.isFetching,
        summary: advice.data && !advice.data.suggested_terms ? advice.data.summary : null,
      } : undefined}
      formId="offer-counter"
    />
  ) : editing === "raise" && canRaise ? (
    <RaiseOfferForm offer={offer} other={other} layout={layout} improve={actions.improve} onDone={finishEditing} formId="offer-raise" />
  ) : null;

  const moreMenu = <OfferMoreMenu offer={offer} isParty={isParty} canWithdraw={canWithdraw} isSeller={isSeller} onWithdraw={withdraw} />;
  // Whose terms are on the table. The buying club offers and the selling club
  // counters, so the seller's ask is never called an offer (review R-11).
  const mineOnTable = change ? change.actorClubId === myClubId : isBuyer;
  const termsHeading = !isParty ? "The offer"
    : isBuyer ? (mineOnTable ? "Your offer" : "Their counter")
    : mineOnTable ? "Your counter" : "Their offer";
  const amountLabel = !isParty || !isActive || isLoan(offer) ? undefined
    : isBuyer ? (mineOnTable ? "Your offer" : "They ask")
    : mineOnTable ? "You ask" : "Their offer";

  const bids = isSeller ? (
    <SellerOrderBook saleId={offer.sale_id ?? undefined} playerId={offer.player_id} selectedId={offer.id} />
  ) : (
    <BuyerOrderBook saleId={offer.sale_id ?? undefined} playerId={offer.sale_id ? undefined : offer.player_id} hideOwn />
  );
  const bidsHeading = isSeller ? "All offers for him"
    : ranking && book?.your_rank != null ? `Ranking · ${ranking.short}` : "Other offers";
  const terms = (
    <div className="space-y-4">
      {isParty && (
        <section id="offer-ranking" aria-labelledby="offer-ranking-heading"
          className="scroll-mt-20 overflow-hidden rounded-xl bg-surface ring-1 ring-border">
          <h2 id="offer-ranking-heading" className={`px-4 py-3 text-section font-bold text-text ${isSeller ? "" : "border-b border-rule"}`}>{bidsHeading}</h2>
          {bids}
        </section>
      )}
      <OfferTermsCard offer={offer} heading={termsHeading} />
      {isParty && isActive && (
        <OfferAdvice offer={offer} canCounter={canAct} onUseTerms={applyAdvisorTerms} />
      )}
      <DemoOfferControls offerId={offer.id} />
    </div>
  );
  const messages = (
    // The whole transfer's conversation (product ADR 0008): the enquiry
    // before this offer too, with the offer's own events in between.
    <ConversationPanel context={{ offerId: offer.id }} timeline={offerTimeline(offer)}
      placeholder="Write a message… (e.g. why your latest terms are fair)" />
  );
  const budgetImpact = isParty && side && isActive && !isLoan(offer) && offer.fee_amount != null && Number(offer.fee_amount) > 0 && myClub?.finance ? (
    <BudgetImpactCard
      finance={myClub.finance}
      side={side}
      feeAmount={Number(offer.fee_amount)}
      counterFee={editing === "counter" ? draftCounter?.fee ?? null : (card?.counter_suggestion ?? null)}
      addOns={addOnsTotal(offer)}
      counterAddOns={editing === "counter" ? draftCounter?.addOns : undefined}
      activeMode={editing === "counter" && draftCounter != null ? "counter" : "accept"}
      role={role}
      theirAnswer={!isMyTurn}
      alreadyReserved={Number(offer.held_from_your_budget ?? 0)}
    />
  ) : null;

  return (
    <div>
      <OfferHeader offer={offer} side={side} amountLabel={amountLabel} moreMenu={moreMenu} />
      {/* On your move, the status card says when to reply by. */}
      {isActive && view.tone !== "you" && offer.expires_at && (
        <div className="mt-2"><ExpiryLine at={offer.expires_at} label="Offer expires" quiet /></div>
      )}

      <div className="mt-4">
        <OfferStatusCard
          view={view} offer={offer} actions={actions} desktop={isDesktop}
          editing={isDesktop ? editor : null}
          fairValue={fairValue}
          side={side} other={other} finance={myClub?.finance} role={role}
          onCounter={() => { setPrefill(null); setEditing("counter"); }}
          onRaise={() => setEditing("raise")}
          onOpenMessages={openMessages}
          onShowAllChanges={showTerms}
          reminder={(view.tone === "wait" || view.tone === "you") && isParty ? <MoveReminder subjectType="offer" subjectId={offer.id} /> : undefined}
        />
      </div>
      <div className="mt-3">
        <OfferStanding
          offer={offer} myClubId={myClubId} side={side} other={other} card={card} desktop={isDesktop}
          fairValue={fairValue}
          modelValue={fairValue?.fair_value ?? null}
          roundsOpen={roundsOpen} onToggleRounds={() => setRoundsOpen((v) => !v)} onShowHistory={showHistory}
        />
      </div>

      {!isDesktop && budgetImpact && <div className="mt-3">{budgetImpact}</div>}

      {!isParty ? (
        <div className="mt-4 max-w-2xl space-y-4">
          <OfferTermsCard offer={offer} heading="The offer" />
          <div className="rounded-xl bg-surface p-4 ring-1 ring-border">
            <OfferThread offer={offer} myClubId={myClubId} canMessage={false} />
          </div>
        </div>
      ) : isDesktop ? (
        <div className="mt-4 grid grid-cols-[minmax(0,1fr)_340px] items-start gap-5">
          <div className="min-w-0">
            <Tabs
              className="mb-4"
              active={mainTab}
              onChange={(k) => { setMainTab(k as typeof mainTab); writeTab(k as Tab); }}
              tabs={[{ key: "terms", label: "Terms" }, { key: "history", label: "Offer history" }]}
            />
            {mainTab === "history" ? (
              <div className="rounded-xl bg-surface p-5 ring-1 ring-border">
                <RoundsList offer={offer} rounds={rounds} other={other} />
                <p className="mt-3 border-t border-rule pt-3 text-small text-text-muted">Offer made {formatDate(offer.created_at)}</p>
              </div>
            ) : terms}
          </div>
          <aside aria-labelledby="offer-rail-heading" className="sticky top-20 space-y-4">
            {budgetImpact}
            <div className="flex max-h-[calc(100vh-140px)] flex-col rounded-xl bg-surface ring-1 ring-border">
              <h2 id="offer-rail-heading" className="flex items-center gap-2 px-3.5 pt-3.5 pb-2 text-section font-bold text-text">
                Messages
                {unread > 0 && <span className="inline-flex h-5 min-w-5 items-center justify-center bg-accent px-1.5 text-caption font-bold leading-none text-on-accent tabular-nums">{unread}<span className="sr-only"> unread</span></span>}
              </h2>
              <div className="min-h-0 flex-1 overflow-y-auto px-3.5 pb-3.5">{messages}</div>
            </div>
          </aside>
        </div>
      ) : (
        <div id="offer-sections" className="mt-5 scroll-mt-16">
          <div className="mb-4">
            <SegmentedControl
              idPrefix="offer-section" ariaLabel="Offer sections"
              items={[{ key: "terms", label: "Terms" }, { key: "messages", label: "Messages", badge: unread, badgeLabel: "unread" }]}
              active={section}
              onChange={(k) => writeTab(k as Tab)}
            />
          </div>
          <div role="tabpanel" id={`offer-section-panel-${section}`} aria-labelledby={`offer-section-tab-${section}`}>
            {section === "messages" ? <div className="rounded-xl bg-surface p-4 ring-1 ring-border">{messages}</div> : terms}
          </div>
        </div>
      )}

      {!isDesktop && editor}
    </div>
  );
}
