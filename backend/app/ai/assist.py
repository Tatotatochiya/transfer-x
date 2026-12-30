"""The workflow assistant: AI help at each step a club takes on TransferEx.

Ground rules, in the order they are enforced here:

1. **The club sees what it may see, and so does the model.** Every fact passed
   to the model is built in this module from data the viewing club is already
   allowed to see on the page it is looking at: its own budget, never the
   other club's; the order book only for the selling club; an anonymous buyer
   stays "an undisclosed club".
2. **TransferEx supplies the numbers.** Gaps against the fee model, budget
   headroom, deadlines, rule-based checks and guide prices are computed here.
   The model phrases and recommends, and any figure it suggests is checked
   against the facts before it reaches the page.
3. **It advises; the club acts.** Nothing here changes state. A suggestion is
   applied by the club through the normal, confirmed form, and that use is
   audited (`AI_SUGGESTION_USED`).
4. **Deterministic first.** The terms checker and the deal's next steps work
   with no model configured; the model only adds the narrative.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.client import chat, parse_object
from app.ai.prompts import get_prompt
from app.common.folding import fold, folded
from app.ai.text import clean, clean_list, figure, keep_known_figures, respects_range
from app.config import settings

logger = logging.getLogger(__name__)

CURRENCY = "GBP"


def ai_available() -> bool:
    return any([settings.anthropic_api_key, settings.openai_api_key, settings.deepseek_api_key])


# ── Small helpers ──────────────────────────────────────────────────────────────


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pct(a: float | None, b: float | None) -> float | None:
    """How far `a` is above (+) or below (−) `b`, in percent."""
    if a is None or not b:
        return None
    return round((a - b) / b * 100, 1)


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# Results are cached under a key that includes the state they describe (an
# offer's last action, a deal's last update), so reopening a page costs no
# model call — and no rate-limit slot — until something actually changes.
_CACHE_TTL = 6 * 3600
_cache: dict[str, tuple[float, Any]] = {}


async def _cached(key: str, produce: Callable[[], Awaitable[Any]], ttl: int = _CACHE_TTL) -> tuple[Any, bool]:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1], True
    value = await produce()
    _cache[key] = (time.monotonic(), value)
    if len(_cache) > 2000:  # bounded: drop the oldest half
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:1000]:
            _cache.pop(k, None)
    return value, False


async def _llm_json(prompt_key: str, *, user_id: uuid.UUID, endpoint: str, max_tokens: int = 900,
                    bucket: str = "default", **fmt) -> dict:
    """One model call returning a JSON object. Counts against the user's AI
    rate limit (`bucket`: Ask has its own) — call it only on a cache miss."""
    from app.ai.rate_limit import check_rate_limit

    check_rate_limit(user_id, bucket)
    messages = [
        {"role": "system", "content": get_prompt("SYSTEM_ADVISOR")},
        {"role": "user", "content": get_prompt(prompt_key).format(**fmt)},
    ]
    raw = await chat(messages, user_id=user_id, endpoint=endpoint, max_tokens=max_tokens)
    return parse_object(raw)


def _dumps(facts: dict) -> str:
    return json.dumps(facts, indent=1, default=str)


# ── Shared fact builders ───────────────────────────────────────────────────────


async def _player_facts(db: AsyncSession, player_id: uuid.UUID, viewer_club_id: uuid.UUID | None = None) -> dict:
    """Public facts about a player, for any club's assistant. His wage is the
    contract wage only for the club holding the contract; any other club gets
    the public estimate, flagged as one (a rival's contract is confidential)."""
    from app.players.models import Contract, Player
    from app.valuation.service import get_latest_valuation

    player = (await db.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if player is None:
        raise LookupError("Player not found")
    contract = (await db.execute(
        select(Contract).where(Contract.player_id == player_id, Contract.is_active.is_(True))
    )).scalars().first()
    valuation = await get_latest_valuation(db, player_id)
    contract_end = (contract.end_date if contract else None) or player.contract_expiry
    return {
        "name": player.name,
        "age": player.age,
        "position": player.position.value if player.position else None,
        "nationality": player.nationality,
        "contract_ends": contract_end.isoformat() if contract_end else None,
        "months_left_on_contract": (
            max(0, (contract_end.year - date.today().year) * 12 + contract_end.month - date.today().month)
            if contract_end else None
        ),
        **({"current_wage_weekly": _num(contract.wage_weekly), "current_wage_is_estimate": False}
           if contract is not None and contract.club_id == viewer_club_id else
           {"current_wage_weekly": _num(player.wage_weekly), "current_wage_is_estimate": True}),
        "fee_model": {
            "fair_value": _num(valuation.fair_value),
            "range_low": _num(valuation.fair_value_low),
            "range_high": _num(valuation.fair_value_high),
            "confidence": valuation.confidence.value if hasattr(valuation.confidence, "value") else str(valuation.confidence),
        } if valuation else None,
    }


async def _contract_ends(db: AsyncSession, players) -> dict:
    """Contract end per player: the active contract's end date, else the
    player record's (imported players carry one or the other)."""
    from app.players.models import Contract

    ids = [p.id for p in players]
    ends = {p.id: p.contract_expiry for p in players}
    if ids:
        rows = (await db.execute(
            select(Contract.player_id, Contract.end_date).where(Contract.player_id.in_(ids), Contract.is_active.is_(True))
        )).all()
        for pid, end in rows:
            if end is not None:
                ends[pid] = end
    return ends


async def _budget_facts(db: AsyncSession, club_id: uuid.UUID) -> dict | None:
    """The viewing club's own budget — never another club's."""
    from app.clubs.models import ClubFinance

    fin = (await db.execute(select(ClubFinance).where(ClubFinance.club_id == club_id))).scalar_one_or_none()
    if fin is None:
        return None
    return {
        "transfer_budget_remaining": _num(fin.transfer_remaining),
        "wage_budget_remaining_weekly": _num(fin.wage_remaining_weekly),
        "transfer_budget_total": _num(fin.transfer_budget_total),
    }


# ── Money effect (shared by check_terms and Lite's money panel) ──────────────


def money_effect(terms: dict, *, role: str, budget: dict | None, reserved: dict | None = None) -> dict:
    """What an offer's terms do to the viewing club's money.

    A buyer's figures use `offers.service._reservation`, the arithmetic the
    offer paths reserve with (fee or loan fee, add-ons, the loan wage split),
    less what the offer already holds (`reserved`, when countering or
    accepting), and "over" is exactly the test `reserve_budget` refuses on.
    So the budget warnings and Lite's money panel agree with the refusal.
    A seller's fee arrives when the deal completes; there is no wage line.
    """
    from app.deals.models import DealType
    from app.offers.service import _reservation

    def dec(v):
        return Decimal(str(v)) if v is not None else None

    loan = terms.get("deal_type") == "LOAN"
    transfer, wage = _reservation(
        deal_type=DealType.LOAN if loan else DealType.PERMANENT,
        fee_amount=dec(terms.get("fee_amount")),
        loan_fee=dec(terms.get("loan_fee")),
        add_ons=terms.get("add_ons") or None,
        wage_weekly=dec(terms.get("wage_weekly")),
        wage_split_pct=dec(terms.get("wage_split_pct")),
        clauses=terms.get("clauses") or None,
    )
    budget = budget or {}
    before = budget.get("transfer_budget_remaining")
    wage_before = budget.get("wage_budget_remaining_weekly")
    out = {
        "transfer_budget": budget.get("transfer_budget_total"),
        "transfer_before": before,
        "on_completion": role == "seller",
    }
    if role == "seller":
        incoming = float(dec(terms.get("loan_fee") if loan else terms.get("fee_amount")) or 0)
        out.update({
            "this_action": incoming,
            "transfer_after": before + incoming if before is not None else None,
            "wage_before_weekly": None, "wage_after_weekly": None, "wage_this_action": None,
            "over_transfer": False, "over_wage": False, "over_budget": False,
        })
        return out
    reserved = reserved or {}
    this = float(transfer) - float(reserved.get("transfer") or 0)
    this_wage = float(wage) - float(reserved.get("wage") or 0)
    over_transfer = before is not None and this > before
    over_wage = wage_before is not None and this_wage > wage_before
    out.update({
        "this_action": this,
        "transfer_after": before - this if before is not None else None,
        "wage_this_action": this_wage,
        "wage_before_weekly": wage_before,
        "wage_after_weekly": wage_before - this_wage if wage_before is not None else None,
        "over_transfer": over_transfer, "over_wage": over_wage,
        "over_budget": over_transfer or over_wage,
    })
    return out


# ── Phase 1a: offer terms checker (deterministic) ─────────────────────────────

# Senior professional contracts in the major leagues run at most five years.
_MAX_CONTRACT_YEARS = 5


def check_terms(terms: dict, *, role: str, player: dict, budget: dict | None,
                guide_price: float | None, current: dict | None = None) -> list[dict]:
    """Rule-based warnings on a set of offer terms, from the viewer's side.

    `terms` uses the offer's field names. `current` is what the offer already
    holds when checking a counter or an acceptance ({"transfer", "wage"}), so
    money already reserved is not counted twice.
    Each warning: {"severity": "high"|"medium"|"low", "code", "message"}.
    """
    out: list[dict] = []

    def warn(severity: str, code: str, message: str) -> None:
        out.append({"severity": severity, "code": code, "message": message})

    loan = terms.get("deal_type") == "LOAN"
    fee = _num(terms.get("loan_fee") if loan else terms.get("fee_amount"))
    wage = _num(terms.get("wage_weekly"))
    years = terms.get("contract_years")
    model = player.get("fee_model") or {}
    low, high = _num(model.get("range_low")), _num(model.get("range_high"))
    fmt = lambda v: f"£{v / 1e6:.1f}m" if v >= 1e6 else f"£{v / 1e3:.0f}k"  # noqa: E731

    # ── Price against the model and the guide ───────────────────────────────
    if not loan and fee is not None and fee > 0:
        if high and fee > high * 1.25:
            warn("medium" if role == "buyer" else "low", "above_model",
                 f"The fee is {_pct(fee, high):.0f}% above the top of the model's range ({fmt(high)}).")
        if low and fee < low * 0.75:
            warn("medium" if role == "seller" else "low", "below_model",
                 f"The fee is {abs(_pct(fee, low)):.0f}% below the bottom of the model's range ({fmt(low)}).")
        if guide_price and role == "seller" and fee < guide_price * 0.8:
            warn("low", "below_guide", f"The fee is {abs(_pct(fee, guide_price)):.0f}% below your guide price of {fmt(guide_price)}.")
    if not loan and fee == 0:
        warn("medium", "no_fee", "No transfer fee — only right for a player whose contract is about to end.")

    # ── Buyer's budget ──────────────────────────────────────────────────────
    if role == "buyer" and budget:
        money = money_effect(terms, role=role, budget=budget, reserved=current)
        room = budget.get("transfer_budget_remaining")
        if money["over_transfer"]:
            warn("high", "over_transfer_budget",
                 f"The fee is more than your remaining transfer budget of {fmt(room)}."
                 if not (current or {}).get("transfer") else
                 f"Raising the fee needs {fmt(money['this_action'])} more, but only {fmt(room)} of your transfer budget is left.")
        if money["over_wage"]:
            warn("high", "over_wage_budget",
                 f"The weekly wage exceeds your remaining wage budget ({fmt(budget.get('wage_budget_remaining_weekly'))}/wk).")

    # ── Wage and contract ───────────────────────────────────────────────────
    current_wage = player.get("current_wage_weekly")
    if not loan and wage is not None and current_wage and wage < current_wage * 0.9:
        current = "estimated current" if player.get("current_wage_is_estimate") else "current"
        warn("medium", "wage_below_current",
             f"The wage is below his {current} {fmt(current_wage)}/wk — personal terms may be hard to agree.")
    if years:
        if years > _MAX_CONTRACT_YEARS:
            warn("high", "contract_too_long", f"Contracts run at most {_MAX_CONTRACT_YEARS} years.")
        age = player.get("age")
        if age and age >= 31 and years >= 4:
            warn("medium", "long_contract_older_player", f"A {years}-year contract takes him past {age + years}.")

    # ── Payment structure ───────────────────────────────────────────────────
    instalments = terms.get("instalments") or []
    today = date.today()
    for row in instalments:
        try:
            due = date.fromisoformat(str(row.get("due_date")))
        except ValueError:
            continue
        if due < today:
            warn("high", "instalment_in_past", f"An instalment is due on {due.isoformat()}, which has passed.")
            break
    if instalments:
        try:
            last = max(date.fromisoformat(str(r.get("due_date"))) for r in instalments)
            if (last - today).days > 4 * 365:
                warn("medium", "long_instalments", "Instalments run beyond four years.")
        except ValueError:
            pass
    clause_total = sum(_num(c.get("amount")) or 0 for c in terms.get("clauses") or [])
    if fee and clause_total > fee * 0.5:
        warn("low", "heavy_add_ons", f"Add-ons total {fmt(clause_total)}, over half the fee.")
    sell_on = _num(terms.get("sell_on_pct"))
    if sell_on is not None and sell_on > 0.3:
        warn("medium", "high_sell_on", f"A {sell_on * 100:.0f}% sell-on is well above the usual 10–20%.")

    # ── Loans ───────────────────────────────────────────────────────────────
    if loan:
        contract_end = player.get("contract_ends")
        loan_end = terms.get("loan_end")
        if contract_end and loan_end and str(loan_end) > str(contract_end):
            warn("high", "loan_past_contract", "The loan runs past the end of his contract.")
        if terms.get("obligation_to_buy") and not (terms.get("obligation_conditions") or "").strip():
            warn("medium", "unconditional_obligation",
                 "The obligation to buy has no conditions, so it binds whatever happens during the loan.")
        option = _num(terms.get("option_to_buy"))
        if option and low and option < low * 0.75 and role == "seller":
            warn("medium", "option_below_model", f"The purchase option is well below the model's range ({fmt(low)}).")
        split = _num(terms.get("wage_split_pct"))
        if split is not None and split < 0.5 and role == "seller":
            warn("low", "low_wage_share", f"The borrowing club pays only {split * 100:.0f}% of his wage.")

    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda w: order[w["severity"]])


async def _guide_price(db: AsyncSession, player_id: uuid.UUID) -> float | None:
    """The open listing's asking price — public."""
    from app.sales.models import Sale, SaleStatus

    sale = (await db.execute(
        select(Sale).where(Sale.player_id == player_id, Sale.status == SaleStatus.OPEN)
    )).scalars().first()
    return _num(sale.asking_price) if sale else None


async def check_offer_terms(db: AsyncSession, *, viewer_club_id: uuid.UUID, terms: dict,
                            offer=None, user=None, club=None) -> dict:
    """Checks for a draft offer (no `offer`: the viewer is the buyer) or for a
    counter/incoming offer (`offer` given: the viewer's side comes from it).

    `money` is the effect on the viewer's budget (see `money_effect`); with
    `user` and `club`, it also says whether the spending-approval rule would
    capture the action, from the same rule the offer endpoints apply."""
    player_id = offer.player_id if offer is not None else uuid.UUID(str(terms["player_id"]))
    role = "buyer" if offer is None or offer.from_club_id == viewer_club_id else "seller"
    player = await _player_facts(db, player_id, viewer_club_id)
    own_budget = await _budget_facts(db, viewer_club_id)
    budget = own_budget if role == "buyer" else None
    current = None
    if offer is not None:
        current = {"transfer": offer.reserved_transfer_amount, "wage": offer.reserved_wage_weekly}
        merged = _offer_terms(offer)
        merged["add_ons"] = offer.add_ons
        merged.update({k: v for k, v in terms.items() if v is not None})
        terms = merged
    if terms.get("deal_type") == "LOAN" and terms.get("wage_weekly") is None:
        # Use the viewer-scoped wage from `_player_facts`: exact contract wage
        # for the holding club, public estimate only for a rival buyer, never
        # leaking a rival's confidential Contract.wage_weekly.
        terms = {**terms, "wage_weekly": player.get("current_wage_weekly")}
    money = money_effect(terms, role=role, budget=own_budget, reserved=current)
    money["requires_approval"] = False
    if user is not None and club is not None:
        from app.approvals.service import approval_required
        from app.deals.models import DealType
        from app.offers.service import approval_amount

        def dec(v):
            return Decimal(str(v)) if v is not None else None
        amount = approval_amount(
            deal_type=DealType.LOAN if terms.get("deal_type") == "LOAN" else DealType.PERMANENT,
            fee_amount=dec(terms.get("fee_amount")), loan_fee=dec(terms.get("loan_fee")),
            option_to_buy=dec(terms.get("option_to_buy")), obligation_to_buy=bool(terms.get("obligation_to_buy")),
            clauses=terms.get("clauses") or None,
        )
        money["requires_approval"] = await approval_required(db, current_user=user, club=club, amount=amount)
    return {
        "role": role,
        "warnings": check_terms(
            terms, role=role, player=player, budget=budget,
            guide_price=await _guide_price(db, player_id), current=current,
        ),
        "money": money,
    }


# ── Phase 1b/1c: offer facts, advisor and negotiation summary ────────────────


def _offer_terms(offer) -> dict:
    return {
        "deal_type": offer.deal_type.value if hasattr(offer.deal_type, "value") else offer.deal_type,
        "fee_amount": _num(offer.fee_amount),
        "wage_weekly": _num(offer.wage_weekly),
        "contract_years": offer.contract_years,
        "instalments": offer.instalments or [],
        "clauses": offer.clauses or [],
        "sell_on_pct": _num(offer.sell_on_pct),
        "loan_start": offer.loan_start.isoformat() if offer.loan_start else None,
        "loan_end": offer.loan_end.isoformat() if offer.loan_end else None,
        "loan_fee": _num(offer.loan_fee),
        "wage_split_pct": _num(offer.wage_split_pct),
        "option_to_buy": _num(offer.option_to_buy),
        "obligation_to_buy": offer.obligation_to_buy,
        "obligation_conditions": offer.obligation_conditions,
        "recall_allowed": offer.recall_allowed,
    }


def _masked(offer, viewer_club_id: uuid.UUID) -> bool:
    """An anonymous buyer stays hidden from the seller until acceptance."""
    from app.common.masking import buyer_is_masked

    return buyer_is_masked(offer, viewer_club_id)


async def _load_offer(db: AsyncSession, offer_id: uuid.UUID, viewer_club_id: uuid.UUID):
    from app.offers.models import Offer

    offer = (await db.execute(
        select(Offer).where(Offer.id == offer_id).options(
            selectinload(Offer.events), selectinload(Offer.messages),
            selectinload(Offer.from_club), selectinload(Offer.to_club), selectinload(Offer.player),
        )
    )).scalar_one_or_none()
    if offer is None or viewer_club_id not in (offer.from_club_id, offer.to_club_id):
        raise LookupError("Offer not found")
    return offer


async def offer_facts(db: AsyncSession, offer, viewer_club_id: uuid.UUID) -> dict:
    from app.offers.models import OfferEventType, OfferStatus

    role = "buyer" if viewer_club_id == offer.from_club_id else "seller"
    player = await _player_facts(db, offer.player_id, viewer_club_id)
    guide = await _guide_price(db, offer.player_id)
    terms = _offer_terms(offer)
    loan = terms["deal_type"] == "LOAN"
    fee = terms["loan_fee"] if loan else terms["fee_amount"]
    model = player.get("fee_model") or {}

    your_turn = offer.status in (OfferStatus.SENT, OfferStatus.COUNTERED) and (
        offer.last_actor_club_id != viewer_club_id if offer.last_actor_club_id else role == "seller"
    )
    rounds = sum(1 for e in offer.events if e.event_type in (OfferEventType.COUNTERED, OfferEventType.IMPROVED))
    expires = _utc(offer.expires_at)
    other_name = (("an undisclosed club" if _masked(offer, viewer_club_id) else offer.from_club.name)
                  if role == "seller" else (offer.to_club.name if offer.to_club else "the selling club"))
    # Who made the terms on the table: the last club to act, else the buyer
    # who sent the offer. Spelled out, because a model left to infer it from
    # role and turn got it backwards.
    last_actor = offer.last_actor_club_id or offer.from_club_id
    terms_from = "you" if last_actor == viewer_club_id else "them"

    facts: dict = {
        "currency": CURRENCY,
        "viewer_role": role,
        "you_are": f"the {'buying' if role == 'buyer' else 'selling'} club",
        "current_terms_were_sent_by": terms_from,
        "waiting_for": ("you to accept, counter or reject" if your_turn
                        else f"{other_name} to reply" if offer.status in (OfferStatus.SENT, OfferStatus.COUNTERED)
                        else "nobody: the offer is closed"),
        "status": offer.status.value,
        "your_turn": your_turn,
        "counter_rounds_so_far": rounds,
        "expires_in_days": round((expires - datetime.now(timezone.utc)).total_seconds() / 86400, 1) if expires else None,
        "other_club": other_name,
        "player": player,
        "current_terms": terms,
        "listing_guide_price": guide,
        "fee_vs_model_pct": _pct(fee, _num(model.get("fair_value"))) if not loan else None,
    }
    if role == "buyer":
        facts["your_budget"] = await _budget_facts(db, viewer_club_id)
    else:
        # The seller already sees every competing offer in its order book.
        from app.offers.models import Offer
        from app.offers.service import buyer_bids

        rivals = (await db.execute(
            select(Offer).where(
                Offer.player_id == offer.player_id, Offer.id != offer.id,
                Offer.status.in_([OfferStatus.SENT, OfferStatus.COUNTERED]),
            )
        )).scalars().all()
        same_type = [o for o in rivals if o.deal_type == offer.deal_type]
        fees = [_num(b) for b in (await buyer_bids(db, same_type)).values() if b is not None]
        facts["competing_offers"] = {"count": len(rivals), "best_fee": max(fees) if fees else None}
    # The one counter fee TransferEx suggests (the counter box shows the same
    # figure): the model must use it rather than pick its own.
    if your_turn and not loan:
        from app.lite.service import suggested_counter_fee
        from app.players.models import Contract

        valuation = None
        if role == "seller":
            v = (await db.execute(select(Contract.club_valuation).where(
                Contract.player_id == offer.player_id, Contract.club_id == viewer_club_id,
                Contract.is_active.is_(True)))).scalars().first()
            valuation = float(v) if v is not None else None
        facts["suggested_counter_fee"] = await suggested_counter_fee(
            db, offer, side=role, your_move=True, valuation=valuation)
    if not loan:
        facts["the_figures_compared"] = [line for line in (
            _against_model("The fee on the table", fee, model),
            _against_model("The suggested counter", facts.get("suggested_counter_fee"), model)) if line]
    return facts


def _against_model(what: str, fee: float | None, model: dict) -> str | None:
    """"The suggested counter, £18.5m, is above the model's range (£9.4m to
    £16.4m)": worked out here, because the model called it inside the range."""
    low, high, fair = (_num(model.get(k)) for k in ("range_low", "range_high", "fair_value"))
    if not fee or not low or not high or not fair:
        return None
    where = "below" if fee < low else "above" if fee > high else "inside"
    pct = round(abs(fee - fair) / fair * 100)
    gap = f"{pct}% {'above' if fee > fair else 'below'}" if pct else "level with"
    return (f"{what}, {_short_money(fee)}, is {where} the model's range ({_short_money(low)} to {_short_money(high)}) "
            f"and {gap} its fair value of {_short_money(fair)}")


def _validate_suggestion(raw: dict | None, facts: dict) -> dict | None:
    """Keep only known keys with sane numbers, near the facts' own figures —
    the model may suggest, but not conjure a price from nowhere."""
    if not isinstance(raw, dict):
        return None
    terms = facts["current_terms"]
    model = (facts["player"].get("fee_model") or {})
    anchors = [v for v in (terms.get("fee_amount"), terms.get("loan_fee"), model.get("range_low"),
                           model.get("range_high"), facts.get("listing_guide_price")) if v]
    out: dict = {}
    # No "wage_weekly": an offer never names a wage (it's agreed in personal
    # terms), so a counter carrying one would be refused.
    for key in ("fee_amount", "contract_years", "sell_on_pct", "loan_fee", "wage_split_pct", "option_to_buy"):
        v = _num(raw.get(key))
        if v is None or v < 0:
            continue
        if key in ("sell_on_pct", "wage_split_pct") and v > 1:
            v = v / 100 if v <= 100 else None
            if v is None:
                continue
        if key == "contract_years":
            v = int(round(v))
            if not 1 <= v <= _MAX_CONTRACT_YEARS:
                continue
        if key in ("fee_amount", "loan_fee", "option_to_buy") and anchors:
            if not (min(anchors) * 0.5 <= v <= max(anchors) * 2):
                continue
        out[key] = v
    return out or None


def _with_suggested_fee(terms: dict | None, facts: dict) -> dict | None:
    """A counter's fee is TransferEx's suggested figure, whatever the model
    wrote: the advice and the counter box never disagree, and the same facts
    give the same fee."""
    fee = facts.get("suggested_counter_fee")
    if fee is None:
        return terms
    return {**(terms or {}), "fee_amount": fee}


async def offer_advice(db: AsyncSession, offer_id: uuid.UUID, *, viewer_club_id: uuid.UUID,
                       user_id: uuid.UUID, refresh: bool = False) -> dict:
    offer = await _load_offer(db, offer_id, viewer_club_id)
    facts = await offer_facts(db, offer, viewer_club_id)
    checks = check_terms(
        facts["current_terms"], role=facts["viewer_role"], player=facts["player"],
        budget=facts.get("your_budget"), guide_price=facts["listing_guide_price"],
        current={"transfer": offer.reserved_transfer_amount, "wage": offer.reserved_wage_weekly},
    )
    if not facts["your_turn"]:
        # Nothing to decide: say where it stands from the facts, without a
        # model call (and without using the user's AI allowance).
        return {**_waiting_advice(facts), "checks": checks, "facts": _public_offer_facts(facts),
                "figures": _offer_figures(facts), "cached": False}

    # The state the advice describes: this offer, and for a seller the
    # competing offers it weighs, so a rival's new bid gets fresh advice.
    comp = facts.get("competing_offers") or {}
    key = (f"advice:{offer.id}:{viewer_club_id}:{offer.last_action_at.isoformat()}"
           f":{comp.get('count')}:{comp.get('best_fee')}")
    if refresh:
        _cache.pop(key, None)

    async def produce():
        data = await _llm_json(
            "OFFER_ADVICE_USER", user_id=user_id, endpoint="offer-advice",
            role=facts["viewer_role"], facts_json=_dumps(facts), checks_json=_dumps(checks),
        )
        rec = str(data.get("recommendation", "")).lower()
        if rec not in ("accept", "counter", "reject", "wait"):
            rec = "wait"
        known = {**facts, "checks": checks}
        model = facts["player"].get("fee_model") or {}

        def true_to_range(items: list[str]) -> list[str]:
            return [t for t in items if respects_range(t, model.get("range_low"), model.get("range_high"))]

        summary = true_to_range([clean(data.get("summary"), known, 35)])
        return {
            "summary": summary[0] if summary else "",
            "recommendation": rec,
            "suggested_terms": _with_suggested_fee(
                _validate_suggestion(data.get("suggested_terms"), facts), facts) if rec == "counter" else None,
            "reasons": true_to_range(clean_list(data.get("reasons"), known, words=25)),
            "watch_outs": useful_tips(true_to_range(clean_list(data.get("watch_outs"), known, words=25)), limit=2),
        }

    result, cached = await _cached(key, produce)
    return {**result, "checks": checks, "facts": _public_offer_facts(facts), "figures": _offer_figures(facts),
            "cached": cached}


def _waiting_advice(facts: dict) -> dict:
    """The advisor's answer when it is the other club's move, in code."""
    terms = facts["current_terms"]
    loan = terms.get("deal_type") == "LOAN"
    fee = terms.get("loan_fee") if loan else terms.get("fee_amount")
    player = facts["player"].get("name") or "the player"
    other = facts["other_club"] or "the other club"
    what = (f"a {_short_money(fee)} {'loan' if loan else 'offer'}" if fee
            else ("a loan" if loan else "an offer"))
    if facts["status"] not in ("SENT", "COUNTERED"):
        summary = f"This offer for {player} is {facts['status'].lower()}, so there is nothing to answer."
    elif facts["current_terms_were_sent_by"] == "you":
        summary = f"You sent {what} for {player}. It's {other}'s move: they can accept, counter or reject it."
    else:
        summary = f"These terms for {player} are with {other}, so it's their move."
    reasons = []
    expires = facts.get("expires_in_days")
    if expires is not None and facts["status"] in ("SENT", "COUNTERED"):
        whole = int(expires)  # as the figure beside it
        reasons.append(f"It expires in {whole} day{'' if whole == 1 else 's'} if they don't answer."
                       if whole > 0 else "It expires within a day if they don't answer.")
    if facts["status"] in ("SENT", "COUNTERED"):
        reasons.append("If they counter, you'll be able to answer here, and the advisor will weigh their terms.")
    return {"summary": summary, "recommendation": "wait", "suggested_terms": None,
            "reasons": reasons, "watch_outs": [], "written_by_ai": False}


def _offer_figures(facts: dict) -> list[dict]:
    """The key figures beside the advice, from the facts."""
    terms, model = facts["current_terms"], facts["player"].get("fee_model") or {}
    loan = terms.get("deal_type") == "LOAN"
    fee = terms.get("loan_fee") if loan else terms.get("fee_amount")
    theirs = facts["current_terms_were_sent_by"] == "them"
    out = []
    if fee is not None:
        # What the buying club puts up is an offer; what the selling club asks is a price.
        buyers = theirs == (facts["viewer_role"] == "seller")
        what = "loan fee" if loan else "offer" if buyers else "price"
        out.append(figure(f"{'Their' if theirs else 'Your'} {what}", fee, "money"))
    if not loan and model.get("fair_value"):
        pct = facts.get("fee_vs_model_pct")
        note = None
        if fee and pct is not None:
            note = f"the fee is {abs(pct):g}% {'above' if pct > 0 else 'below'}" if round(abs(pct)) else "the fee matches it"
        out.append(figure("Fair value", model["fair_value"], "money", note))
    if not loan and model.get("range_low") and model.get("range_high"):
        out.append(figure("Model range", [model["range_low"], model["range_high"]], "money"))
    if (guide := facts.get("listing_guide_price")):
        out.append(figure("Asking price", guide, "money"))
    if (comp := facts.get("competing_offers")) is not None:
        best = f"best {_short_money(comp['best_fee'])}" if comp.get("best_fee") else None
        out.append(figure("Other offers", comp["count"], "number", best))
    days = facts.get("expires_in_days")
    if days is not None and facts["status"] in ("SENT", "COUNTERED"):
        left = "today" if days < 1 else f"{int(days)} day{'' if int(days) == 1 else 's'}"
        out.append(figure("Expires", left if days < 1 else f"in {left}", "text"))
    return out


def _public_offer_facts(facts: dict) -> dict:
    """The handful of computed figures shown beside the advice."""
    model = facts["player"].get("fee_model") or {}
    return {
        "model_fair_value": model.get("fair_value"),
        "model_range": [model.get("range_low"), model.get("range_high")] if model else None,
        "fee_vs_model_pct": facts.get("fee_vs_model_pct"),
        "listing_guide_price": facts.get("listing_guide_price"),
        "competing_offers": facts.get("competing_offers"),
        "your_budget": facts.get("your_budget"),
    }


async def negotiation_summary(db: AsyncSession, offer_id: uuid.UUID, *, viewer_club_id: uuid.UUID,
                              user_id: uuid.UUID) -> dict:
    offer = await _load_offer(db, offer_id, viewer_club_id)
    role = "buyer" if viewer_club_id == offer.from_club_id else "seller"
    masked = _masked(offer, viewer_club_id)

    def who(club_id) -> str:
        if club_id is None:
            return "TransferEx"
        return "you" if club_id == viewer_club_id else "them"

    from app.offers.service import standing_moves

    events = sorted(offer.events, key=lambda e: e.created_at)
    moves, first, last, rounds = _moves(standing_moves(events), viewer_club_id, _offer_terms(offer)["deal_type"] == "LOAN")
    moved = {k: abs(last[k] - first[k]) if last[k] and first[k] else 0 for k in last}
    messages = [
        {"when": m.created_at.date().isoformat(), "by": who(m.sender_club_id), "text": m.body[:400]}
        for m in sorted(offer.messages, key=lambda m: m.created_at)
    ][-12:]
    open_offer = offer.status.value in ("SENT", "COUNTERED")
    apart = abs(last["you"] - last["them"]) if open_offer and last["you"] and last["them"] else None
    gap = f"{_short_money(apart)} on the fee" if apart else None
    facts = {
        "currency": CURRENCY,
        "viewer_role": role,
        "moves_by_you": moves["you"],
        "moves_by_them": moves["them"],
        "gap": gap,
        "moved_in_total": {k: _short_money(v) if v else "nothing" for k, v in moved.items()},
        "other_club": "an undisclosed club" if masked else (offer.from_club.name if role == "seller" else offer.to_club.name if offer.to_club else None),
        "player": offer.player.name if offer.player else None,
        "status": offer.status.value,
        "current_terms": _offer_terms(offer),
        "messages": messages,
    }
    key = f"summary:{offer.id}:{viewer_club_id}:{offer.last_action_at.isoformat()}:{len(messages)}"

    async def produce():
        data = await _llm_json(
            "NEGOTIATION_SUMMARY_USER", user_id=user_id, endpoint="negotiation-summary",
            role=role, facts_json=_dumps(facts),
        )
        return {"summary": clean(data.get("summary"), facts, 45)}

    result, cached = await _cached(key, produce)
    figures = [figure("Your last figure", last["you"], "money")] if last["you"] else []
    if last["them"]:
        figures.append(figure("Their last figure", last["them"], "money"))
    if apart:
        figures.append(figure("Between you", apart, "money"))
    figures.append(figure("Counters and raises", rounds, "number"))
    return {**result, "gap": gap, "their_moves": moves["them"], "your_moves": moves["you"], "rounds": rounds,
            "figures": figures, "cached": cached}


_TERM = {
    "fee_amount": "the fee", "loan_fee": "the loan fee", "sell_on_pct": "the sell-on", "wage_split_pct": "the borrower's share of the wage",
    "option_to_buy": "the option to buy", "obligation_to_buy": "the obligation to buy", "contract_years": "the contract length",
    "loan_start": "the loan's start", "loan_end": "the loan's end", "instalments": "the instalments", "clauses": "the add-ons",
    "add_ons": "the add-ons", "recall_allowed": "the recall", "obligation_conditions": "the obligation's conditions",
}


def _moves(events, viewer_club_id: uuid.UUID, loan: bool) -> tuple[dict, dict, dict, int]:
    """Each side's moves in words, its first and last figure, and how many counters and
    raises. Each move is measured against that side's own last figure: against
    the other's, a buyer going from £10m to £14m was told they had cut it."""
    moves: dict[str, list[str]] = {"you": [], "them": []}
    first: dict[str, float | None] = {"you": None, "them": None}
    last = dict(first)
    key, rounds = ("loan_fee" if loan else "fee_amount"), 0
    for e in events:
        if e.actor_club_id is None:
            continue
        by, payload = "you" if e.actor_club_id == viewer_club_id else "them", e.payload or {}
        changes = payload.get("changes") or {}
        fee, before = _num(changes.get(key) or payload.get(key)), last[by]
        said = []
        if fee is not None and before is None:
            said.append(f"{'Offered' if e.event_type.value == 'SENT' else 'Asked for'} {_short_money(fee)}")
        elif fee is not None and fee != before:
            said.append(f"{'Went up' if fee > before else 'Came down'} from {_short_money(before)} to {_short_money(fee)}")
        other = sorted({_TERM[k] for k in changes if k in _TERM and k != key})
        if other:
            words = " and ".join(filter(None, [", ".join(other[:-1]), other[-1]]))
            said.append(f"changed {words}" if said else f"Changed {words}")
        if said:
            moves[by].append("; ".join(said))
        if fee is not None:
            last[by] = fee
            first[by] = first[by] or fee
        rounds += e.event_type.value in ("COUNTERED", "IMPROVED")
    return moves, first, last, rounds


# ── Phase 2a: deal next steps ─────────────────────────────────────────────────


def deal_steps(deal, viewer_club_id: uuid.UUID, player_has_account: bool | None = None) -> list[dict]:
    """What the deal is waiting on, and who must act — worked out from the
    stage machine, not by the model. Owners: "you", "them", "either",
    "player", "agent", "staff".

    `player_has_account`: whether the player can answer personal terms
    himself. With no account and no agent, the buying club records his
    answer (product ADR 0006), so that step is the buyer's. Unknown (None)
    is shown as the player's.

    The commission and personal terms follow whose terms are on the table
    (`proposed_by`, ADR 0012), as deals.service.compute_deal_whose_move does.
    Needs `agent_negotiation` and `personal_terms` loaded. With no
    negotiation yet, the agent opens it with a proposal. The selling club is
    told only that the commission is being agreed."""
    from app.deals.models import DealStage, DealStatus
    from app.deals.service import paperwork_steps

    if deal.status not in (DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION):
        return []
    side = "buyer" if viewer_club_id == deal.buyer_club_id else "seller"

    def owner_of(s: str) -> str:
        return "you" if s == side else "them"

    steps: list[dict] = []
    stage = deal.stage
    if stage == DealStage.AGREEMENT:
        steps.append({"label": "Move the deal on to personal terms", "owner": "either"})
    elif stage == DealStage.AGENT_NEGOTIATION:
        neg = deal.agent_negotiation
        agreement = getattr(neg.club_agreement, "value", neg.club_agreement) if neg is not None else None
        if side == "seller":
            # The rounds are the buying club's and the agent's business (ADR 0012).
            steps.append({"label": "Agree the commission with the agent", "owner": "them"})
        elif neg is None or (neg.commission_pct is None and neg.commission_amount is None):
            steps.append({"label": "Propose the commission terms", "owner": "agent"})
        elif agreement == "AGREED":
            steps.append({"label": "Move the deal on to personal terms", "owner": "either"})
        elif neg.proposed_by == "BUYER":
            steps.append({"label": "Answer the buying club's commission counter", "owner": "agent"})
        else:
            steps.append({"label": "Answer the agent's commission proposal", "owner": owner_of("buyer")})
    elif stage == DealStage.PERSONAL_TERMS:
        pt = deal.personal_terms
        consent = (pt.player_consent.value if pt is not None and hasattr(pt.player_consent, "value")
                   else (pt.player_consent if pt is not None else None))
        if pt is None:
            steps.append({
                "label": "Propose personal terms to the player",
                "owner": "agent" if deal.commission_agent_id else owner_of("buyer"),
            })
        elif consent == "AGREED":
            steps.append({"label": "Advance to paperwork", "owner": "either"})
        elif getattr(pt, "proposed_by", None) == "PLAYER":
            steps.append({"label": "Answer the player's terms", "owner": owner_of("buyer")})
        elif getattr(pt, "agent_id", None) is not None:
            steps.append({"label": "Get the player's answer on the proposed terms", "owner": "agent"})
        elif player_has_account is False:
            steps.append({
                "label": "Record the player's answer, with the signed terms",
                "owner": owner_of("buyer"),
            })
        else:
            steps.append({"label": "Get the player's answer on the proposed terms", "owner": "player"})
    elif stage == DealStage.PAPERWORK:
        for s in paperwork_steps(deal):
            if not s["done"]:
                steps.append({"label": s["label"], "owner": owner_of(s["owner"])})
    elif stage == DealStage.CONFIRMED:
        sla = _utc(deal.sla_deadline)
        steps.append({
            "label": "Complete the transfer",
            "owner": "either",
            "due": sla.date().isoformat() if sla else None,
        })
    return steps


async def deal_next_steps(db: AsyncSession, deal_id: uuid.UUID, *, viewer_club_id: uuid.UUID) -> dict:
    from app.deals.service import get_deal_by_id
    from app.players.service import player_has_account

    deal = await get_deal_by_id(db, deal_id)
    if deal is None or viewer_club_id not in (deal.buyer_club_id, deal.seller_club_id):
        raise LookupError("Deal not found")
    return {
        "steps": deal_steps(deal, viewer_club_id, await player_has_account(db, deal.player_id)),
        "idle_days": (datetime.now(timezone.utc) - _utc(deal.updated_at)).days if deal.updated_at else None,
    }


_FILLER = re.compile(
    r"\b(act (today|now|promptly|quickly)|promptly|without delay|as soon as possible|asap|"
    r"avoid (any |unnecessary )?(delay|delays)|delays? (risks?|could|may)|risks? (stalling|the move stalling)|"
    r"keep (the )?(lines of )?communication|communicate clearly|stay in (close )?contact|keep .{0,20} informed|"
    r"no deadline is set|only outstanding step|(it is|it's) yours)\b",
    re.IGNORECASE,
)


def _words(text: str) -> set[str]:
    """Content words, crudely stemmed ("records" and "record" match)."""
    return {re.sub(r"(ing|ed|s)$", "", w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3}


def useful_tips(tips: list[str], *, steps: list[dict] | None = None, limit: int = 2) -> list[str]:
    """The model's tips, less filler: drop a tip that is generic (`_FILLER`)
    or that mostly restates an outstanding step's label. Applied in code
    because a prompt rule alone is not reliably followed."""
    labels = [_words(s.get("label", "")) for s in steps or []]
    out = []
    for tip in tips:
        words = _words(tip)
        if _FILLER.search(tip) or len(words) < 3:
            continue
        if any(lw and len(words & lw) >= max(2, round(0.6 * len(lw))) and len(words - lw) <= 6 for lw in labels):
            continue
        out.append(tip)
    return out[:limit]


# ── Drafts: the assistant writes, the user edits and sends ───────────────────

DRAFT_KINDS = ("deal_message", "counter_note", "enquiry_reply")
async def draft_facts(db: AsyncSession, *, kind: str, ref_id: uuid.UUID, club, channel: str | None = None) -> tuple[dict, str, dict]:
    """(facts, purpose, masks) for a draft. Only what the recipients may be
    told: never the club's budget or a rival's bid, and an undisclosed club
    stays undisclosed. `masks` maps a hidden club name to its label, so the
    draft can be cleaned if the model slips. LookupError if the club may not
    see the subject."""
    masks: dict = {}
    if kind == "deal_message":
        from app.deals.room_models import CommentAudience, DealComment
        from app.deals.service import get_deal_by_id

        deal = await get_deal_by_id(db, ref_id)
        if deal is None or club.id not in (deal.buyer_club_id, deal.seller_club_id):
            raise LookupError("Deal not found")
        side = "buyer" if club.id == deal.buyer_club_id else "seller"
        own_channel = "BUYER_ONLY" if side == "buyer" else "SELLER_ONLY"
        audience = {"SHARED": "SHARED", "CLUB_ONLY": own_channel, own_channel: own_channel}.get(channel or "SHARED", "SHARED")
        other = deal.seller_club if side == "buyer" else deal.buyer_club
        comments = (await db.execute(
            select(DealComment).where(DealComment.deal_id == deal.id, DealComment.audience == CommentAudience(audience))
            .order_by(DealComment.created_at.desc()).limit(6)
        )).scalars().all()
        from app.deals.service import deal_agent

        agent = await deal_agent(db, deal)
        facts = {
            "currency": CURRENCY, "your_club": club.name,
            "your_side": "buying club" if side == "buyer" else "selling club",
            "other_club": other.name if other else None,
            "the_player_is_moving": (f"from {other.name if other else 'the other club'} to you" if side == "buyer"
                                     else f"from you to {other.name if other else 'the other club'}"),
            "player": deal.player.name if deal.player else None,
            "player_agent": f"{agent['display_name']} ({agent['agency_name']})" if agent else None,
            "stage": deal.stage.value, "agreed_fee": _num(deal.agreed_fee),
            "outstanding_steps": deal_steps(deal, club.id),
            "recent_messages": [c.body[:300] for c in reversed(comments)],
        }
        purpose = ("a message in the deal room, seen by both clubs and the player's agent"
                   if audience == "SHARED" else "an internal note in the deal room, seen only by your own club")
        return facts, purpose, masks

    if kind == "counter_note":
        offer = await _load_offer(db, ref_id, club.id)
        full = await offer_facts(db, offer, club.id)
        if _masked(offer, club.id) and offer.from_club is not None:
            masks[offer.from_club.name] = "an undisclosed club"
        model = full["player"].get("fee_model") or {}
        selling = full["viewer_role"] == "seller"
        # Spelled out, not left to the model: a draft for a selling club
        # once read "we would like to sign him" (2026-10-04). Who holds the
        # player, who is buying, who wrote the terms, and who this goes to.
        facts = {
            "currency": CURRENCY, "your_club": club.name,
            "you_are": ("the SELLING club: the player is yours and the other club wants to buy him" if selling
                        else "the BUYING club: you want to sign the player from the other club"),
            "you_are_writing_to": f"{full['other_club']}, the {'buying' if selling else 'selling'} club",
            "the_player_is_under_contract_with": "you" if selling else full["other_club"],
            "current_terms_were_sent_by": full["current_terms_were_sent_by"],
            "other_club": full["other_club"],
            "player": {k: full["player"].get(k) for k in ("name", "age", "position", "contract_ends")},
            "current_terms": full["current_terms"], "status": full["status"],
            "counter_rounds_so_far": full["counter_rounds_so_far"],
            "model_range": [model.get("range_low"), model.get("range_high")] if model else None,
            "listing_guide_price": full["listing_guide_price"],
            "recent_messages": [m.body[:300] for m in sorted(offer.messages, key=lambda m: m.created_at)[-6:]],
        }
        if full["current_terms_were_sent_by"] == "them":
            purpose = (f"your reply, as the {'selling' if selling else 'buying'} club, to the terms the "
                       f"{'buying' if selling else 'selling'} club put on the table")
        else:
            purpose = (f"a note from you, the {'selling' if selling else 'buying'} club, to the "
                       f"{'buying' if selling else 'selling'} club explaining the terms you sent")
        return facts, purpose, masks

    if kind == "enquiry_reply":
        from app.enquiries.models import Enquiry

        enquiry = (await db.execute(
            select(Enquiry).where(Enquiry.id == ref_id).options(
                selectinload(Enquiry.messages), selectinload(Enquiry.player),
                selectinload(Enquiry.from_club), selectinload(Enquiry.to_club))
        )).scalar_one_or_none()
        if enquiry is None or club.id not in (enquiry.from_club_id, enquiry.to_club_id):
            raise LookupError("Enquiry not found")
        asking = club.id == enquiry.from_club_id
        other = enquiry.to_club if asking else enquiry.from_club
        other_label = other.name if other else None
        if not asking and enquiry.is_anonymous and other is not None:
            league = getattr(other, "masking_league", None)
            other_label = f"an undisclosed {league} club" if league else "an undisclosed club"
            masks[other.name] = other_label
        facts = {
            "your_club": club.name, "your_side": "asking club" if asking else "the player's club",
            "who_wrote_first": "the player's club, to ask if the other club wants him" if enquiry.started_by_owner else "the asking club",
            "the_player_is_under_contract_with": other_label if asking else "you",
            "other_club": other_label, "player": enquiry.player.name if enquiry.player else None,
            "status": enquiry.status.value,
            "messages": [{"from": "you" if m.sender_club_id == club.id else "them", "text": m.body[:300]}
                         for m in sorted(enquiry.messages, key=lambda m: m.created_at)[-8:]],
        }
        return facts, "a reply in an enquiry about a player", masks

    raise ValueError("Unknown draft kind")


async def draft_message(db: AsyncSession, *, kind: str, ref_id: uuid.UUID, club, user,
                        channel: str | None = None, intent: str | None = None) -> dict:
    """A message for the user to edit and send themselves (ADR 0006): never
    sent from here. Hidden club names are masked and unknown figures dropped
    in code, whatever the model wrote."""
    import hashlib

    if kind not in DRAFT_KINDS:
        raise ValueError("Unknown draft kind")
    facts, purpose, masks = await draft_facts(db, kind=kind, ref_id=ref_id, club=club, channel=channel)
    intent = (intent or "").strip().replace('"', "'")[:300]
    fingerprint = hashlib.sha1((kind + intent + _dumps(facts)).encode()).hexdigest()[:16]

    async def produce():
        data = await _llm_json("DRAFT_MESSAGE_USER", user_id=user.id, endpoint=f"draft-{kind}", max_tokens=500,
                               club_name=club.name, purpose=purpose, intent=intent, facts_json=_dumps(facts))
        return str(data.get("text", "")).strip()

    text, _ = await _cached(f"draft:{user.id}:{ref_id}:{fingerprint}", produce, ttl=300)
    for real, label in masks.items():
        text = re.sub(re.escape(real), label, text, flags=re.IGNORECASE)
    # The user's own figures ("nearer 25m") are theirs to give.
    text = keep_known_figures(text, [facts, intent])[:1500]
    if not text:
        raise RuntimeError("The assistant couldn't write a usable draft. Try again, or say what you want to say.")
    return {"kind": kind, "text": text}


# ── Phase 2b: morning briefing ───────────────────────────────────────────────


async def briefing_facts(db: AsyncSession, club, user) -> dict:
    from app.dashboard import service as dashboard_service
    from app.notifications.models import Notification, NotificationType as T
    from app.players.models import Player

    # Alerts that asked for an answer. One still open is in waiting_on_you;
    # any other has been dealt with, and nobody is alerted to their own
    # answer, so the model would report an accepted counter as still open.
    asked = (T.OFFER_RECEIVED, T.OFFER_COUNTERED, T.APPROVAL_REQUESTED, T.DEAL_PERSONAL_TERMS_SENT,
             T.MOVE_REMINDER, T.MOVE_ESCALATED)

    waiting = (await dashboard_service.get_dashboard(db, club=club, current_user=user)).waiting_on_you
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    recent = (await db.execute(
        select(Notification.message, Player.name).outerjoin(Player, Player.id == Notification.related_player_id)
        .where(Notification.recipient_user_id == user.id, Notification.created_at >= since,
               Notification.type.not_in(asked))
        .order_by(Notification.created_at.desc()).limit(15)
    )).all()
    # "An offer has been withdrawn" says nothing without the player.
    happened = [m if not name or name in m else f"{name}: {m}" for m, name in recent]
    soon = date.today() + timedelta(days=183)
    squad = (await db.execute(select(Player).where(Player.current_club_id == club.id))).scalars().all()
    ends = await _contract_ends(db, squad)
    expiring = sorted((p for p in squad if ends.get(p.id) and ends[p.id] <= soon), key=lambda p: ends[p.id])
    return {
        "currency": CURRENCY,
        "today": date.today().isoformat(),
        "waiting_on_you": [
            {"what": i.reason, "player": i.player_name, "club": i.club_name,
             "deadline": i.deadline.isoformat() if getattr(i, "deadline", None) else None}
            for i in waiting[:10]
        ],
        "last_24_hours": list(dict.fromkeys(happened)),
        "contracts_ending_within_6_months": [
            {"player": p.name, "ends": ends[p.id].isoformat()} for p in expiring
        ],
        "budget": await _budget_facts(db, club.id),
    }


async def club_briefing(db: AsyncSession, club, user) -> dict | None:
    """Today's AI briefing for one person at a club, or None without a model.
    Cached per user and day, refreshed when what is waiting on them changes."""
    import hashlib

    if not ai_available():
        return None
    facts = await briefing_facts(db, club, user)
    fingerprint = hashlib.sha1(_dumps(facts["waiting_on_you"]).encode()).hexdigest()[:12]

    async def produce():
        data = await _llm_json("CLUB_BRIEFING_USER", user_id=user.id, endpoint="club-briefing", max_tokens=500,
                               club_name=club.name, facts_json=_dumps(facts))
        return {
            "headline": clean(data.get("headline"), facts, 25),
            "focus": clean(data.get("focus"), facts, 28) if facts["waiting_on_you"] else "",
            "points": useful_tips(clean_list(data.get("points"), facts, words=22), limit=3),
        }

    result, cached = await _cached(f"briefing:{user.id}:{date.today()}:{fingerprint}", produce, ttl=12 * 3600)
    waiting, budget = facts["waiting_on_you"], facts["budget"] or {}
    figures = [figure("Waiting on you", len(waiting), "number")]
    if (dates := sorted(w["deadline"] for w in waiting if w["deadline"])):
        figures.append(figure("Next deadline", dates[0], "date"))
    if budget.get("transfer_budget_remaining") is not None:
        figures.append(figure("Transfer budget left", budget["transfer_budget_remaining"], "money"))
    if facts["contracts_ending_within_6_months"]:
        figures.append(figure("Contracts ending", len(facts["contracts_ending_within_6_months"]), "number", "within 6 months"))
    return {**result, "figures": figures, "waiting_count": len(waiting), "cached": cached}


# ── Phase 3a: listing assistant ──────────────────────────────────────────────


def _round_price(v: float) -> float:
    step = 250_000 if v >= 2_000_000 else 50_000
    return max(step, round(v / step) * step)


async def _comparables(db: AsyncSession, player: dict, exclude_player_id: uuid.UUID) -> list[dict]:
    """Completed permanent transfers of similar players in the last 18
    months — public on Recent Transfers. Not demo or test transfers, nor
    ones whose fee the clubs kept undisclosed (D1)."""
    from app.deals.models import Deal, DealStatus, DealType
    from app.demo.service import shared_deals as _shared_deals
    from app.players.models import Player, PlayerPosition

    if not player.get("position"):
        return []
    since = datetime.now(timezone.utc) - timedelta(days=548)
    q = (
        select(Deal, Player).join(Player, Player.id == Deal.player_id)
        .where(await _shared_deals(db), Deal.status == DealStatus.COMPLETED, Deal.deal_type == DealType.PERMANENT,
               Deal.completed_at >= since, Deal.agreed_fee > 0, Deal.fee_undisclosed.is_(False),
               Player.position == PlayerPosition(player["position"]), Player.id != exclude_player_id)
    )
    age = player.get("age")
    if age:
        q = q.where(Player.age.between(age - 3, age + 3))
    rows = (await db.execute(q.order_by(Deal.completed_at.desc()).limit(8))).all()
    return [
        {"player": p.name, "age": p.age, "fee": _num(d.agreed_fee),
         "completed": d.completed_at.date().isoformat() if d.completed_at else None}
        for d, p in rows
    ]


async def listing_advice(db: AsyncSession, player_id: uuid.UUID, *, viewer_club_id: uuid.UUID,
                         user_id: uuid.UUID) -> dict:
    from app.offers.models import Offer
    from app.players.models import Player
    from app.sales.models import Sale, SaleStatus

    from app.players.service import get_owning_club_id

    # The owner, as listing resolves it: a club lending a player out still
    # owns him, and a club that created a player with no contract owns him.
    target = (await db.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if target is None or await get_owning_club_id(db, target) != viewer_club_id:
        raise LookupError("Player not found")
    player = await _player_facts(db, player_id, viewer_club_id)
    comps = await _comparables(db, player, player_id)
    model = player.get("fee_model") or {}
    fair = model.get("fair_value")
    comp_fees = sorted(c["fee"] for c in comps if c["fee"])
    comp_median = comp_fees[len(comp_fees) // 2] if comp_fees else None
    # A player who can leave for nothing within a year sells for less. The
    # fee model already prices in the years left (engine_v2, as the Lite and
    # AI-search prices use it, P3.2), so only comparable transfers are cut:
    # cutting the model's figure again quoted 30% under every other screen (TX-38).
    months = player.get("months_left_on_contract")
    short = months is not None and months <= 12
    comp_part = comp_median * 0.7 if comp_median and short else comp_median
    if fair and comp_median:
        guide = 0.6 * fair + 0.4 * comp_part
        basis = "model and comparable transfers"
    elif fair:
        guide, basis = fair, "model"
    elif comp_median:
        guide, basis = comp_part, "comparable transfers"
    else:
        guide, basis = None, None
    if comp_median and short:
        basis += ", comparables reduced for his contract ending within 12 months"
    guide = _round_price(guide) if guide else None

    listing = None
    sale = (await db.execute(
        select(Sale).where(Sale.player_id == player_id, Sale.status == SaleStatus.OPEN)
    )).scalars().first()
    if sale is not None:
        offers = (await db.execute(select(Offer.id).where(Offer.sale_id == sale.id))).all()
        listing = {
            "days_listed": (datetime.now(timezone.utc) - _utc(sale.created_at)).days,
            "guide_price": _num(sale.asking_price),
            "availability": sale.availability.value,
            "offers_received": len(offers),
        }
    age = player.get("age") or 99
    default_availability = "EITHER" if age <= 21 else "TRANSFER"
    figures = []
    if fair:
        figures.append(figure("Fair value", fair, "money"))
    if model.get("range_low") and model.get("range_high"):
        figures.append(figure("Model range", [model["range_low"], model["range_high"]], "money"))
    if comp_median:
        figures.append(figure("Similar transfers", comp_median, "money", f"middle of {len(comp_fees)}"))
    if player.get("contract_ends"):
        figures.append(figure("Contract ends", player["contract_ends"], "date"))
    result = {
        "guide_price": guide,
        "guide_basis": basis,
        "figures": figures,
        "comparables": comps,
        "listing": listing,
        "availability": default_availability,
        "summary": None,
        "reasons": [],
        "tips": [],
    }
    if not ai_available():
        return result
    # No confidence level or "estimate" flag: the model gave them as reasons.
    told = {k: v for k, v in player.items() if k != "current_wage_is_estimate"}
    if model:
        told["fee_model"] = {k: v for k, v in model.items() if k != "confidence"}
    facts = {"currency": CURRENCY, "player": told, "computed_guide_price": guide, "guide_basis": basis,
             "comparable_transfers": comps, "current_listing": listing}
    key = f"listing:{player_id}:{guide}:{_dumps(listing)}"

    async def produce():
        data = await _llm_json("LISTING_ADVICE_USER", user_id=user_id, endpoint="listing-advice",
                               max_tokens=500, facts_json=_dumps(facts))
        availability = str(data.get("availability", "")).upper()
        return {
            "summary": clean(data.get("summary"), facts, 32) or None,
            "availability": availability if availability in ("TRANSFER", "LOAN", "EITHER") else default_availability,
            "reasons": clean_list(data.get("reasons"), facts, words=25, limit=2),
            "tips": useful_tips(clean_list(data.get("tips"), facts, words=25), limit=2),
        }

    try:
        ai, _ = await _cached(key, produce)
        result.update(ai)
    except Exception as exc:
        logger.warning("Listing advice narrative unavailable: %s", exc)
    return result


# ── Phase 3b: who might want him ─────────────────────────────────────────────

_POSITION_WORDS = {"GK": ("goalkeeper", "goalkeepers"), "DEF": ("defender", "defenders"),
                   "MID": ("midfielder", "midfielders"), "FWD": ("forward", "forwards")}
# A squad's usual depth per position; fewer than this is a gap.
_TYPICAL_DEPTH = {"GK": 3, "DEF": 8, "MID": 8, "FWD": 6}


async def potential_buyers(db: AsyncSession, player_id: uuid.UUID, *, viewer_club_id: uuid.UUID) -> dict:
    """Clubs on TransferEx whose squads suggest a need for this player. Uses
    public squad information only, never another club's budget. Counted and
    ranked here: the model only reworded the counts, at length."""
    from app.clubs.models import Club
    from app.players.models import Player

    from app.players.service import get_owning_club_id

    target = (await db.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if target is None or await get_owning_club_id(db, target) != viewer_club_id:
        raise LookupError("Player not found")
    if target.position is None:
        return {"summary": "He has no position recorded, so there is nothing to match on.", "clubs": []}
    pos = target.position.value
    clubs = (await db.execute(select(Club).where(Club.id != viewer_club_id, Club.playable.is_(True)))).scalars().all()
    from sqlalchemy import func

    sizes = dict((await db.execute(
        select(Player.current_club_id, func.count()).where(Player.current_club_id.in_([c.id for c in clubs]))
        .group_by(Player.current_club_id)
    )).all())
    # A club with no real squad on TransferEx (a test or just-joined account)
    # tells us nothing about need.
    clubs = [c for c in clubs if sizes.get(c.id, 0) >= 11]
    players = (await db.execute(
        select(Player).where(Player.current_club_id.in_([c.id for c in clubs]), Player.position == target.position)
    )).scalars().all()
    ends = await _contract_ends(db, players)
    by_club: dict[uuid.UUID, list] = {}
    for p in players:
        by_club.setdefault(p.current_club_id, []).append(p)
    horizon = date.today() + timedelta(days=365)
    candidates = []
    for club in clubs:
        squad = by_club.get(club.id, [])
        ages = [p.age for p in squad if p.age]
        expiring = sum(1 for p in squad if ends.get(p.id) and ends[p.id] <= horizon)
        over_31 = sum(1 for a in ages if a >= 31)
        depth = len(squad)
        avg_age = sum(ages) / len(ages) if ages else None
        need = (max(0, _TYPICAL_DEPTH.get(pos, 6) - depth) * 2 + expiring + over_31
                + (1 if avg_age and avg_age >= 29 else 0))
        if need <= 0:
            continue
        candidates.append({
            "club_id": str(club.id), "club": club.name, "league": club.league_name,
            "players_in_position": depth, "average_age_in_position": round(avg_age, 1) if avg_age else None,
            "contracts_ending_within_12_months": expiring, "aged_31_or_over": over_31, "need_score": need,
        })
    candidates.sort(key=lambda c: -c["need_score"])
    one, many = _POSITION_WORDS[pos]

    def figures(c: dict) -> list[dict]:
        n = c["players_in_position"]
        out = [figure(one if n == 1 else many, n, "number")]
        if c["contracts_ending_within_12_months"]:
            out.append(figure("out of contract within a year", c["contracts_ending_within_12_months"], "number"))
        if c["aged_31_or_over"]:
            out.append(figure("aged 31 or over", c["aged_31_or_over"], "number"))
        return out

    return {
        "summary": None if candidates else f"No club on TransferEx looks short of {many} right now. Listing him lets any club find him.",
        "clubs": [{"club_id": c["club_id"], "club": c["club"], "figures": figures(c)} for c in candidates[:5]],
    }


# ── Phase 3c: Ask TransferEx ──────────────────────────────────────────────────


async def ask_facts(db: AsyncSession, club, user) -> dict:
    """The viewer's own club data, each item with the page it lives on."""
    from app.deals.models import Deal, DealStatus
    from app.enquiries.models import Enquiry, EnquiryStatus
    from app.offers.models import Offer, OfferStatus
    from app.players.models import Player
    from app.sales.models import Sale, SaleStatus

    active = [OfferStatus.SENT, OfferStatus.COUNTERED]
    received = (await db.execute(
        select(Offer).where(Offer.to_club_id == club.id, Offer.status.in_(active))
        .options(selectinload(Offer.player), selectinload(Offer.from_club)).limit(30)
    )).scalars().all()
    sent = (await db.execute(
        select(Offer).where(Offer.from_club_id == club.id, Offer.status.in_(active))
        .options(selectinload(Offer.player), selectinload(Offer.to_club)).limit(30)
    )).scalars().all()
    from app.dashboard import service as dashboard_service

    waiting = (await dashboard_service.get_dashboard(db, club=club, current_user=user)).waiting_on_you
    deals = (await db.execute(
        select(Deal).where(
            (Deal.buyer_club_id == club.id) | (Deal.seller_club_id == club.id),
            Deal.status.in_([DealStatus.IN_PROGRESS, DealStatus.PENDING_COMPLETION]),
        ).options(selectinload(Deal.player), selectinload(Deal.buyer_club), selectinload(Deal.seller_club),
                  selectinload(Deal.personal_terms), selectinload(Deal.medical_check),
                  selectinload(Deal.agent_negotiation)).limit(30)
    )).scalars().all()
    listings = (await db.execute(
        select(Sale).where(Sale.seller_club_id == club.id, Sale.status == SaleStatus.OPEN)
        .options(selectinload(Sale.player)).limit(30)
    )).scalars().all()
    enquiries = (await db.execute(
        select(Enquiry).where((Enquiry.from_club_id == club.id) | (Enquiry.to_club_id == club.id),
                              Enquiry.status == EnquiryStatus.OPEN)
        .options(selectinload(Enquiry.player)).limit(30)
    )).scalars().all()
    squad = (await db.execute(select(Player).where(Player.current_club_id == club.id))).scalars().all()
    ends = await _contract_ends(db, squad)

    def exp(o) -> str | None:
        return _utc(o.expires_at).date().isoformat() if o.expires_at else None

    def whose(o) -> str:
        return "theirs" if o.last_actor_club_id == club.id else "yours"

    return {
        "currency": CURRENCY,
        "today": date.today().isoformat(),
        "club": club.name,
        "budget": await _budget_facts(db, club.id),
        "budget_note": ("transfer_budget_remaining is what is free now: money held for open offers and committed "
                        "to transfers in progress is already taken off it"),
        "offers_received": [
            {"player": o.player.name if o.player else None,
             "from": "an undisclosed club" if o.is_anonymous else (o.from_club.name if o.from_club else None),
             "type": o.deal_type.value, "fee": _num(o.fee_amount), "loan_fee": _num(o.loan_fee),
             "status": o.status.value, "move": whose(o), "expires": exp(o), "path": f"/offers/{o.id}"}
            for o in received
        ],
        "offers_sent": [
            {"player": o.player.name if o.player else None, "to": o.to_club.name if o.to_club else None,
             "type": o.deal_type.value, "fee": _num(o.fee_amount), "loan_fee": _num(o.loan_fee),
             "status": o.status.value, "move": whose(o), "expires": exp(o), "path": f"/offers/{o.id}"}
            for o in sent
        ],
        "transfers_in_progress": [
            {"player": d.player.name if d.player else None,
             "side": "buying" if d.buyer_club_id == club.id else "selling",
             "other_club": (d.seller_club.name if d.buyer_club_id == club.id and d.seller_club
                            else d.buyer_club.name if d.buyer_club else None),
             "stage": d.stage.value, "fee": _num(d.agreed_fee),
             "next_steps": [f"{s['label']} ({s['owner']})" for s in deal_steps(d, club.id)],
             "path": f"/deals/{d.id}"}
            for d in deals
        ],
        # The Dashboard's own list: exactly what is waiting on this person now.
        "waiting_on_you": [
            {"what": i.reason, "player": i.player_name, "club": i.club_name, "path": i.link} for i in waiting
        ],
        "your_listings": [
            {"player": s.player.name if s.player else None, "type": s.sale_type.value,
             "availability": s.availability.value, "guide_price": _num(s.asking_price),
             "deadline": _utc(s.deadline).date().isoformat() if s.deadline else None, "path": f"/sales/{s.id}"}
            for s in listings
        ],
        "open_enquiries": [
            {"player": e.player.name if e.player else None,
             "side": ("you asked them if they want him" if e.to_club_id == club.id else "they asked if you want him") if e.started_by_owner
                     else "you asked" if e.from_club_id == club.id else "about your player",
             "path": f"/enquiries/{e.id}"}
            for e in enquiries
        ],
        "squad": [
            {"player": p.name, "position": p.position.value if p.position else None, "age": p.age,
             "contract_ends": ends[p.id].isoformat() if ends.get(p.id) else None,
             "listed": p.open_to_offers, "path": f"/players/market/{p.id}"}
            for p in squad
        ][:60],
        "pages": [
            {"label": "Dashboard", "path": "/dashboard"}, {"label": "Browse players", "path": "/players/market"},
            {"label": "Listings", "path": "/sales"},
            # The Transfers board replaced the separate offer, listing, deal
            # and enquiry lists (product ADR 0008).
            {"label": "Transfers board", "path": "/board"},
            {"label": "Players you're buying", "path": "/board?side=BUYING"},
            {"label": "Players you're selling", "path": "/board?side=SELLING"},
            {"label": "Transfer history", "path": "/board/history"},
            {"label": "My club", "path": "/club"}, {"label": "Finance", "path": "/club/finance"},
        ],
    }


_NAME_STOP = {
    "the", "and", "for", "bid", "bids", "offer", "offers", "place", "make", "put", "sign", "about", "his", "him",
    "her", "player", "players", "show", "list", "who", "what", "when", "where", "which", "how", "much", "many",
    "our", "your", "you", "can", "should", "would", "could", "will", "please", "with", "from", "into", "this",
    "that", "they", "them", "have", "has", "had", "are", "was", "were", "been", "any", "all", "some", "get", "give",
    "tell", "need", "want", "like", "buy", "sell", "loan", "fee", "fees", "million", "transfer", "transfers",
    "club", "clubs", "squad", "team", "contract", "contracts", "listed", "listing", "deal", "deals", "price",
    "worth", "value", "now", "today", "week", "month", "year", "season", "last", "next", "new", "old", "good",
    "best", "left", "right", "back", "midfielder", "midfielders", "forward", "forwards", "defender", "defenders",
    "goalkeeper", "keeper", "striker", "winger", "budget", "money", "send", "accept", "reject", "counter",
}


async def mentioned_players(db: AsyncSession, question: str, club) -> list[dict]:
    """Players the question names, looked up on TransferEx (§7a of the
    ai-analyst spec). Without this the model answered from its own, out of
    date football knowledge: as Chelsea, "Havertz is already in your
    squad", when he is Arsenal's. A player counts as named when a word of
    the question is his surname, or his full name appears in it."""
    from sqlalchemy import or_

    from app.clubs.models import Club
    from app.players.models import Player
    from app.players.service import get_owning_club_id
    from app.sales.models import Sale, SaleStatus

    words = {fold(w).strip("'’.-") for w in re.findall(r"[^\W\d_][\w'’.-]{2,}", question)}
    words = sorted((w for w in words if len(w) >= 3 and w not in _NAME_STOP), key=len, reverse=True)[:6]
    if not words:
        return []
    rows = (await db.execute(
        select(Player).where(or_(*[folded(Player.name).like(f"%{w}%") for w in words])).limit(60)
    )).scalars().all()
    q_norm = fold(question)
    found = []
    for p in rows:
        parts = [t.strip(".") for t in fold(p.name).split() if len(t.strip(".")) >= 2]
        if not parts:
            continue
        if parts[-1] in words or fold(p.name) in q_norm:
            found.append(p)
    out = []
    for p in found[:5]:
        owner = await get_owning_club_id(db, p)
        owner_name = (await db.execute(select(Club.name).where(Club.id == owner))).scalar_one_or_none() if owner else None
        sale = (await db.execute(select(Sale).where(Sale.player_id == p.id, Sale.status == SaleStatus.OPEN).limit(1))).scalars().first()
        end = (await _contract_ends(db, [p])).get(p.id)
        out.append({
            "player": p.name,
            "player_id": str(p.id),
            "club": owner_name or (p.team_name if p.team_name else None),
            "is_your_player": owner is not None and owner == club.id,
            "status": getattr(p.status, "value", p.status),
            "position": p.position.value if p.position else None,
            "age": p.age,
            "contract_ends": end.isoformat() if end else None,
            "listed_for_sale": sale is not None,
            "path": f"/sales/{sale.id}" if sale is not None else f"/players/market/{p.id}",
        })
    return out


def player_fact_line(m: dict) -> str:
    """A plain answer about a named player, built from TransferEx's data."""
    where = "your player" if m["is_your_player"] else (f"plays for {m['club']}" if m["club"] else "has no club on TransferEx")
    line = f"{m['player']} {'is ' + where if m['is_your_player'] else where}"
    if m.get("contract_ends"):
        line += f", under contract to {date.fromisoformat(m['contract_ends']).strftime('%B %Y')}"
    line += ", and is listed for sale." if m["listed_for_sale"] else ", and isn't listed for sale."
    return line


_YOURS_CLAIM = re.compile(r"\b(your squad|your player|already yours|in your team|one of yours)\b", re.I)


def contradicts_lookup(answer: str, mentioned: list[dict]) -> dict | None:
    """The first named player the answer wrongly calls the club's own."""
    for m in mentioned:
        surname = m["player"].split()[-1]
        if not m["is_your_player"] and surname.lower() in answer.lower() and _YOURS_CLAIM.search(answer):
            return m
    return None


def _paths(facts: dict) -> set[str]:
    found: set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            if isinstance(v.get("path"), str):
                found.add(v["path"])
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(facts)
    return found


LITE_PAGES = [
    {"label": "Lite home", "path": "/lite"},
    {"label": "Buy a player", "path": "/lite/buy"},
    {"label": "Answer offers", "path": "/lite/offers"},
    {"label": "Ask anything", "path": "/lite/ask"},
]
_LITE_POSITIONS = {"GK": "goalkeepers", "DEF": "defenders", "MID": "midfielders", "FWD": "forwards"}
_LITE_BANDS = {"0-5": "up to £5m", "5-10": "£5m to £10m", "10-20": "£10m to £20m", "free": "free or on loan"}
PROPOSAL_KINDS = ("bid", "counter", "accept", "reject")
_CANT = re.compile(r"\b(don't|do not|doesn't|does not|can't|cannot|no) (have|show|include|contain|information|data|answer)", re.I)


def lite_ask_facts(facts: dict) -> dict:
    """Lite pages and the Buy flow's results pages, so the model can link to
    them (it may only use paths that appear in the facts)."""
    searches = [{"label": f"{word.capitalize()}, {band}", "path": f"/lite/buy/results?position={pos}&budget={key}"}
                for pos, word in _LITE_POSITIONS.items() for key, band in _LITE_BANDS.items()]
    return {**facts, "pages": LITE_PAGES + facts["pages"], "lite_player_searches": searches}


def _short_money(v: float) -> str:
    return f"£{v / 1e6:.1f}m".replace(".0m", "m") if v >= 1e6 else f"£{v / 1e3:.0f}k"


_PROPOSAL_ANSWER = {
    "bid": lambda p: f"I've prepared a {_short_money(p['amount'])} bid for {p['player']} ({p['club']}) for you to check.",
    "counter": lambda p: f"I've prepared a counter at {_short_money(p['amount'])} for {p['player']} for you to check.",
    "accept": lambda p: f"I've opened the offer for {p['player']} ready to accept, for you to check.",
    "reject": lambda p: f"I've opened the offer for {p['player']} ready to turn down, for you to check.",
}


async def resolve_proposal(db: AsyncSession, raw, *, facts: dict, club, user,
                           lite: bool = True) -> tuple[dict | None, list[dict], str | None]:
    """The model's proposal, checked in code (BACKEND.md §3): a known kind,
    a player or offer this club may act on, an amount within half and double
    the known figures, and a role allowed to do it. Returns (proposal or
    None, links, reason): an ambiguous player gives no proposal and one link
    per candidate, and `reason` says in plain words why it couldn't be
    prepared. Nothing is sent; the card it opens is confirmed by the user."""
    if not isinstance(raw, dict) or raw.get("kind") not in PROPOSAL_KINDS:
        return None, [], None
    from app.clubs.capabilities import Capability, capabilities_for_role
    from app.clubs.service import get_club_and_role_for_user

    _, role = await get_club_and_role_for_user(db, user.id)
    if not user.is_superuser and role is None:
        # TX-32: no club used to read as "OWNER" here.
        return None, [], "Offers are sent by clubs, and you're not part of one."
    if not user.is_superuser and Capability.MARKET_WRITE not in capabilities_for_role(role):
        return None, [], "Your role can't send or answer offers. Ask your club's owner."
    kind = raw["kind"]
    try:
        amount = float(raw["amount"]) if raw.get("amount") is not None else None
    except (TypeError, ValueError):
        amount = None

    if kind == "bid":
        from app.clubs.models import Club
        from app.lite.service import _round_half_m, player_prices
        from app.players.models import Player, PlayerStatus
        from app.players.service import get_owning_club_id, player_name_search_clause

        name = str(raw.get("player") or "").strip()
        if len(name) < 2:
            return None, [], "I couldn't tell which player you meant."
        found = (await db.execute(
            select(Player).where(player_name_search_clause(name),
                                 Player.status.in_([PlayerStatus.CONTRACTED, PlayerStatus.FREE_AGENT]))
            .order_by(Player.name).limit(6)
        )).scalars().all()
        exact = [p for p in found if fold(p.name) == fold(name)]
        candidates = exact or found
        if len(candidates) != 1:
            return (None, [{"label": p.name, "path": f"/players/market/{p.id}"} for p in candidates[:3]],
                    f"More than one player matches “{name}”. Which one did you mean?" if candidates
                    else f"I couldn't find a player called “{name}” that you can make an offer for.")
        player = candidates[0]
        owner = await get_owning_club_id(db, player)
        if owner is None or owner == club.id:
            return None, [{"label": player.name, "path": f"/players/market/{player.id}"}], (
                f"{player.name} is already your player." if owner == club.id
                else f"{player.name} has no club on TransferEx to make an offer to.")
        price, _, sale = (await player_prices(db, [player], owned={player.id})).get(player.id, (None, None, None))
        if not price:
            return None, [{"label": player.name, "path": f"/players/market/{player.id}"}], (
                f"TransferEx has no price for {player.name} to check a bid against, so make it from his page.")
        if amount is None:
            amount = _round_half_m(price)
        if not (0.5 * price <= amount <= 2 * price):
            return None, [{"label": player.name, "path": f"/players/market/{player.id}"}], (
                f"{_short_money(amount)} is too far from his price of about {_short_money(price)} to prepare. "
                "Open his page to make a different offer.")
        seller = (await db.execute(select(Club.name).where(Club.id == owner))).scalar_one_or_none()
        return {
            "kind": "bid", "player_id": str(player.id), "player": player.name, "club": seller, "amount": amount,
            "prefill": {"player_id": str(player.id), "to_club_id": str(owner),
                        "sale_id": str(sale.id) if sale is not None else None, "fee_amount": amount},
            # Lite's action card, or the full app's offer form filled in.
            "card_path": (f"/lite/bid?player_id={player.id}&fee={int(amount)}&from=ask" if lite else
                          f"/offers/new?player_id={player.id}&fee={int(amount)}&from=ask"
                          + (f"&sale_id={sale.id}" if sale is not None else "")),
        }, [], None

    # counter / accept / reject: an open offer in the facts, and the club's move.
    path = str(raw.get("offer_path") or "")
    offer = next((o for o in facts.get("offers_received", []) + facts.get("offers_sent", [])
                  if o.get("path") == path), None)
    if offer is None or offer.get("move") != "yours":
        return None, [], "That offer isn't waiting on you, so there's nothing to answer yet."
    offer_id = path.rsplit("/", 1)[-1]
    if kind == "counter":
        fee = offer.get("fee")
        if offer.get("type") != "PERMANENT" or not fee or amount is None or not (0.5 * fee <= amount <= 2 * fee):
            return None, [{"label": f"Offer for {offer.get('player')}", "path": f"/lite/offers/{offer_id}"}], (
                "I can only prepare a counter on a permanent offer, at a fee between half and double theirs.")
    query = f"action={kind}&from=ask" + (f"&amount={int(amount)}" if kind == "counter" else "")
    return {
        "kind": kind, "offer_id": offer_id, "player": offer.get("player"),
        "club": offer.get("from") or offer.get("to"), "amount": amount if kind == "counter" else offer.get("fee"),
        "prefill": {"fee_amount": amount} if kind == "counter" else {},
        "card_path": f"/lite/offers/{offer_id}?{query}" if lite else f"/offers/{offer_id}?{query}",
    }, [], None


_BID_ASK = [
    # "bid £8m for Ellis Varga", "offer 8m for Varga", "put in a £7.5m bid for Varga"
    re.compile(r"\b(?:bid|offer)\s+£?\s?(?P<amount>\d+(?:\.\d+)?)\s?(?P<unit>m|k|million)?\s+(?:for|on)\s+(?P<player>.+)$", re.I),
    re.compile(r"£?\s?(?P<amount>\d+(?:\.\d+)?)\s?(?P<unit>m|k|million)?\s+(?:bid|offer)\s+(?:for|on)\s+(?P<player>.+)$", re.I),
    # "bid for Ellis Varga" (no amount: his price is used)
    re.compile(r"^(?:please\s+)?(?:make\s+an?\s+|put\s+in\s+an?\s+)?(?:bid|offer)\s+(?:for|on)\s+(?P<player>.+)$", re.I),
]


def bid_from_question(question: str) -> dict | None:
    """A plain bid request, read in code when the model gives no proposal;
    it is then checked by `resolve_proposal` like any other."""
    q = question.strip().rstrip(".?!")
    for pattern in _BID_ASK:
        m = pattern.search(q)
        if m:
            amount = None
            if m.groupdict().get("amount"):
                unit = (m.group("unit") or "m").lower()
                amount = float(m.group("amount")) * (1e3 if unit == "k" else 1e6)
            return {"kind": "bid", "player": m.group("player").strip(), "amount": amount}
    return None


async def _log_question(db: AsyncSession, user, question: str, *, input: str, lite: bool,
                        had_proposal: bool, links_count: int, fallback: bool) -> None:
    from app.ai.models import AssistantQuery

    db.add(AssistantQuery(user_id=user.id, question=question[:500], input=input, lite=lite,
                          had_proposal=had_proposal, links_count=links_count, fallback=fallback))
    await db.flush()


async def ask(db: AsyncSession, club, user, question: str, *, lite: bool = False, input: str = "text") -> dict:
    """Ask TransferEx. In Lite, the answer is shorter, can link to Lite pages,
    and can carry a `proposal` that opens an action card. Every question is
    logged (`assistant_queries`); the caller commits."""
    import hashlib

    from app.ai import tracking

    question = question.strip()[:500]
    input = input if input in ("text", "voice") else "text"
    facts = await ask_facts(db, club, user)
    if lite:
        facts = lite_ask_facts(facts)
    # The players the question names, as TransferEx has them: the model must
    # not fill gaps from its own (out of date) football knowledge.
    mentioned = await mentioned_players(db, question, club)
    facts = {**facts, "players_named_in_the_question": mentioned}
    allowed = _paths(facts)
    fingerprint = hashlib.sha1((str(lite) + question.lower() + _dumps(facts)).encode()).hexdigest()[:16]

    async def produce():
        data = await _llm_json("ASK_LITE_USER" if lite else "ASK_USER", user_id=user.id, endpoint="ask",
                               max_tokens=600, bucket="ask", club_name=club.name,
                               question=question.replace('"', "'"), facts_json=_dumps(facts))
        links = []
        for row in data.get("links") or []:
            if isinstance(row, dict) and row.get("path") in allowed:
                links.append({"label": str(row.get("label") or row["path"]).strip(), "path": row["path"]})
        return {"answer": clean(data.get("answer"), [facts, question], 70), "links": links[:4],
                "raw_proposal": data.get("proposal")}

    try:
        result, cached = await _cached(f"ask:{user.id}:{fingerprint}", produce, ttl=600)
    except Exception:
        await _log_question(db, user, question, input=input, lite=lite, had_proposal=False, links_count=0, fallback=True)
        raise
    # Action requests work the same in ⌘K and Lite: checked in code, and
    # opened on a card or form for the user to confirm (ADR 0006).
    raw = result.get("raw_proposal") or bid_from_question(question)
    proposal, extra, reason = await resolve_proposal(db, raw, facts=facts, club=club, user=user, lite=lite)
    # The model can't know how the check went, so when it proposed an action
    # the answer comes from code: ready to check, or why it couldn't be.
    if proposal is not None:
        result = {**result, "answer": _PROPOSAL_ANSWER[proposal["kind"]](proposal)}
    elif reason:
        result = {**result, "answer": reason}
    elif (wrong := contradicts_lookup(result["answer"], mentioned)) is not None:
        # The model put another club's player in this club's squad: say what
        # TransferEx actually has instead.
        result = {**result, "answer": player_fact_line(wrong)}
        if {"label": wrong["player"], "path": wrong["path"]} not in extra:
            extra = [{"label": wrong["player"], "path": wrong["path"]}, *extra]
    links = (extra + [lnk for lnk in result["links"] if lnk not in extra])[:4] if extra else result["links"][:4]
    fallback = not result["answer"] or (not links and proposal is None and bool(_CANT.search(result["answer"])))
    await _log_question(db, user, question, input=input, lite=lite, had_proposal=proposal is not None,
                        links_count=len(links), fallback=fallback)
    if proposal is not None:
        await tracking.record_shown(db, "ask_proposal", user.id, ref=proposal.get("player_id") or proposal.get("offer_id"))
    return {"answer": result["answer"], "links": links, "proposal": proposal, "fallback": fallback, "cached": cached}
