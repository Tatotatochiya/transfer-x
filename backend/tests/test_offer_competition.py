"""A buyer is told when another club's offer changes their place among the
offers for a player: the first rival appears, or they lose the lead. Never
who, never how much."""
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.conftest import _auth_headers, _register
from tests.test_offers import _create_player, _give_budget, _get_seller_club_id

pytestmark = pytest.mark.asyncio


async def _notes(db, email: str) -> list:
    from app.auth.models import User
    from app.notifications.models import Notification, NotificationType

    db.expire_all()  # see what the requests committed
    user_id = (await db.execute(select(User.id).where(User.email == email))).scalar_one()
    return list((await db.execute(select(Notification).where(
        Notification.recipient_user_id == user_id, Notification.type == NotificationType.OFFER_COMPETITION,
    ).order_by(Notification.created_at))).scalars())


async def _offer(client, headers, player_id, seller_id, fee) -> dict:
    r = await client.post("/offers", json={"player_id": player_id, "to_club_id": seller_id, "fee_amount": fee}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
async def market(client: AsyncClient, db):
    seller = await _register(client, "comp_seller@test.com", club_name="Seller FC")
    a = await _register(client, "comp_a@test.com", club_name="Alpha FC")
    b = await _register(client, "comp_b@test.com", club_name="Bravo FC")
    c = await _register(client, "comp_c@test.com", club_name="Charlie FC")
    await _give_budget(db)
    player = await _create_player(client, _auth_headers(seller), name="Mo Rival")
    return {"seller": seller, "a": a, "b": b, "c": c, "player": player["id"],
            "seller_id": await _get_seller_club_id(client, _auth_headers(seller))}


async def _list(client, m, visibility: str | None = "RANKING", **body) -> str:
    r = await client.post("/sales", json={"player_id": m["player"], "sale_type": "OPEN_TO_OFFERS", "asking_price": 16_000_000,
                                          **({"bidder_visibility": visibility} if visibility else {}), **body},
                          headers=_auth_headers(m["seller"]))
    assert r.status_code == 201, r.text
    m["sale"] = r.json()["id"]
    return m["sale"]


async def test_the_first_rival_tells_the_buyer_without_naming_them(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    mine = await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 10_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)

    [note] = await _notes(db, "comp_a@test.com")
    assert note.title == "Another club has made an offer for Mo Rival"
    assert note.body == "Yours is now 2nd of 2."
    assert note.link == f"/offers/{mine['id']}?tab=bids"
    assert str(note.related_club_id) == m["seller_id"], "the club they're dealing with, not the rival"
    text = f"{note.title} {note.body} {note.message}"
    assert "Bravo" not in text and "12" not in text
    # The newcomer and the seller get nothing of this kind.
    assert await _notes(db, "comp_b@test.com") == []
    assert await _notes(db, "comp_seller@test.com") == []


async def test_a_still_leading_buyer_hears_of_the_first_rival(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 20_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)
    [note] = await _notes(db, "comp_a@test.com")
    assert note.body == "Yours is now the leading offer."


async def test_losing_the_lead_is_told_and_slipping_further_back_is_not(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 10_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)
    await _offer(client, _auth_headers(m["c"]), m["player"], m["seller_id"], 15_000_000)

    b_notes = await _notes(db, "comp_b@test.com")
    assert [n.title for n in b_notes] == ["Your offer for Mo Rival is no longer the leading one"]
    assert b_notes[0].body == "Yours is now 2nd of 3."
    # A went from 2nd of 2 to 3rd of 3: no news worth a notification.
    assert len(await _notes(db, "comp_a@test.com")) == 1


async def test_a_buyer_raising_past_the_leader_tells_the_leader(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    mine = await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 10_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)
    r = await client.post(f"/offers/{mine['id']}/improve", json={"fee_amount": 14_000_000}, headers=_auth_headers(m["a"]))
    assert r.status_code == 200, r.text
    assert [n.body for n in await _notes(db, "comp_b@test.com")] == ["Yours is now 2nd of 2."]


async def test_a_sellers_counter_is_not_a_bid(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    mine = await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 10_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)
    # The seller asks A for more than B offered: B hasn't been outbid.
    r = await client.post(f"/offers/{mine['id']}/counter", json={"fee_amount": 18_000_000}, headers=_auth_headers(m["seller"]))
    assert r.status_code == 200, r.text
    assert await _notes(db, "comp_b@test.com") == []


async def _books(client, m, who: str) -> list[dict]:
    """The order book as a club sees it, from both places that build one."""
    h = _auth_headers(m[who])
    out = []
    for url in (f"/offers/competition/{m['player']}", f"/sales/{m['sale']}/order-book"):
        r = await client.get(url, headers=h)
        assert r.status_code == 200, r.text
        out.append(r.json())
    return out


async def _listed_with_two_bids(client, m) -> dict:
    """A bids £10m and B £12m on a £16m listing. Returns A's offer."""
    await _list(client, m)
    offers = []
    for who, fee in (("a", 10_000_000), ("b", 12_000_000)):
        r = await client.post("/offers", json={"player_id": m["player"], "sale_id": m["sale"], "to_club_id": m["seller_id"],
                                               "fee_amount": fee}, headers=_auth_headers(m[who]))
        assert r.status_code == 201, r.text
        offers.append(r.json())
    return offers[0]


async def _act(client, m, who: str, offer: dict, action: str, body: dict) -> None:
    r = await client.post(f"/offers/{offer['id']}/{action}", json=body, headers=_auth_headers(m[who]))
    assert r.status_code == 200, r.text


async def test_a_sellers_counter_never_looks_like_a_rival_bid(client: AsyncClient, db, market):
    """Review R-02: countering A at £15m told B, the real leader, that it was
    second to a £14m to £16m bid nobody had made."""
    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 15_000_000})

    for book in await _books(client, m, "b"):
        assert (book["your_rank"], book["is_leading"]) == (1, True)
        assert [t["label"] for t in book["tiers"]] == ["£10M–£12M"]
        assert "asked_amount" not in str(book["tiers"]) and book["entries"] == []
    for book in await _books(client, m, "a"):
        assert (book["your_rank"], book["is_leading"]) == (2, False)
        assert float(book["your_entry"]["fee_amount"]) == 10_000_000
        assert float(book["your_entry"]["asked_amount"]) == 15_000_000
    for book in await _books(client, m, "seller"):
        assert "Best £12M" in book["summary"]
        assert [(float(e["fee_amount"]), e["asked_amount"] and float(e["asked_amount"])) for e in book["entries"]] == [
            (12_000_000, None), (10_000_000, 15_000_000)]


async def test_the_buyers_reply_and_raise_count_as_bids(client: AsyncClient, db, market):
    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 15_000_000})
    await _act(client, m, "a", mine, "counter", {"fee_amount": 13_000_000})
    for book in await _books(client, m, "b"):
        assert book["your_rank"] == 2
    # Countered again, A's £13m still stands, and its raise replaces it.
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 14_500_000})
    for book in await _books(client, m, "a"):
        assert book["is_leading"] and float(book["your_entry"]["fee_amount"]) == 13_000_000
    await _act(client, m, "a", mine, "improve", {"fee_amount": 14_600_000})
    for book in await _books(client, m, "a"):
        assert float(book["your_entry"]["fee_amount"]) == 14_600_000 and book["your_entry"]["asked_amount"] is None


async def test_a_counter_that_leaves_the_fee_alone_keeps_the_bid(client: AsyncClient, db, market):
    """The seller changes the sell-on only; then the buyer agrees to the
    seller's fee but changes the sell-on, which makes that fee its own bid."""
    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"sell_on_pct": 0.1})
    for book in await _books(client, m, "a"):
        assert float(book["your_entry"]["fee_amount"]) == 10_000_000 and book["your_entry"]["asked_amount"] is None
    await _act(client, m, "a", mine, "counter", {"sell_on_pct": 0.05})
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 15_000_000})
    await _act(client, m, "a", mine, "counter", {"sell_on_pct": 0.02})
    for book in await _books(client, m, "a"):
        assert book["is_leading"] and float(book["your_entry"]["fee_amount"]) == 15_000_000


async def test_a_retracted_or_unanswered_counter_leaves_the_bid(client: AsyncClient, db, market):
    from app.offers.models import Offer
    from app.offers.service import retract_counter
    import uuid

    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 15_000_000})
    offer = await db.get(Offer, uuid.UUID(mine["id"]), populate_existing=True)
    await retract_counter(db, offer, actor_club_id=uuid.UUID(m["seller_id"]))
    await db.commit()
    for book in await _books(client, m, "a"):
        assert book["your_rank"] == 2 and float(book["your_entry"]["fee_amount"]) == 10_000_000
    # Withdrawn with a counter unanswered: the history shows what A bid.
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 15_000_000})
    await _act(client, m, "a", mine, "withdraw", {})
    for book in await _books(client, m, "seller"):
        gone = next(e for e in book["entries"] if not e["is_active"])
        assert float(gone["fee_amount"]) == 10_000_000 and gone["asked_amount"] is None


async def test_only_the_selling_club_is_sent_deadlines_and_whose_move_it_is(client: AsyncClient, db, market):
    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 30_000_000})
    for book in await _books(client, m, "seller"):
        assert {e["id"] == mine["id"]: e["your_move"] for e in book["entries"]} == {True: False, False: True}
        assert all(e["expires_at"] for e in book["entries"])
    for book in await _books(client, m, "a"):
        assert book["entries"] == []
        assert (book["your_entry"]["expires_at"], book["your_entry"]["your_move"]) == (None, False)


async def test_the_suggested_counter_ignores_what_the_seller_asked_others(client: AsyncClient, db, market):
    """Lite's one suggested figure: £16m, the asking price, not the £30m this
    club asked another buyer for."""
    m = market
    mine = await _listed_with_two_bids(client, m)
    await _act(client, m, "seller", mine, "counter", {"fee_amount": 30_000_000})
    offers = (await client.get(f"/offers/competition/{m['player']}", headers=_auth_headers(m["seller"]))).json()["entries"]
    theirs = next(e["id"] for e in offers if e["id"] != mine["id"])
    r = await client.get(f"/lite/offers/{theirs}", headers=_auth_headers(m["seller"]))
    assert r.status_code == 200, r.text
    assert float(r.json()["counter_suggestion"]) == 16_000_000


async def test_a_loan_counter_is_the_sellers_ask_too(client: AsyncClient, db, market):
    from datetime import date, timedelta

    from app.clubs.models import ClubFinance

    for f in (await db.execute(select(ClubFinance))).scalars():
        f.wage_budget_total_weekly = 500_000
    await db.commit()
    m = market
    r = await client.post(f"/players/{m['player']}/contracts", json={
        "club_id": m["seller_id"], "start_date": "2024-07-01", "end_date": "2029-06-30", "wage_weekly": 30_000,
    }, headers=_auth_headers(m["seller"]))
    assert r.status_code == 201, r.text
    r = await client.post("/offers", json={
        "player_id": m["player"], "to_club_id": m["seller_id"], "deal_type": "LOAN", "loan_fee": 1_000_000,
        "loan_start": (date.today() + timedelta(days=1)).isoformat(),
        "loan_end": (date.today() + timedelta(days=180)).isoformat(), "wage_split_pct": 1.0,
    }, headers=_auth_headers(m["a"]))
    assert r.status_code == 201, r.text
    await _act(client, m, "seller", r.json(), "counter", {"loan_fee": 3_000_000})
    book = (await client.get(f"/offers/competition/{m['player']}", headers=_auth_headers(m["seller"]))).json()
    [entry] = book["entries"]
    assert (float(entry["loan_fee"]), float(entry["asked_amount"])) == (1_000_000, 3_000_000)


# ── Review R-05: the seller chooses what bidders see ─────────────────────────


async def _bid(client, m, who: str, fee: int) -> dict:
    r = await client.post("/offers", json={"player_id": m["player"], "sale_id": m["sale"], "to_club_id": m["seller_id"],
                                           "fee_amount": fee}, headers=_auth_headers(m[who]))
    assert r.status_code == 201, r.text
    return r.json()


def _shared(book: dict) -> dict:
    """What a buyer's book says about the other offers."""
    out = {k: book[k] for k in ("active_count", "other_interest", "your_rank", "is_leading", "tiers", "entries", "summary")}
    return out | {"entry_rank": (book["your_entry"] or {}).get("rank")}


async def test_by_default_bidders_learn_nothing(client: AsyncClient, db, market):
    m = market
    await _list(client, m, None)
    await _bid(client, m, "a", 10_000_000)
    alone = [_shared(b) for b in await _books(client, m, "a")]
    await _bid(client, m, "b", 12_000_000)
    assert [_shared(b) for b in await _books(client, m, "a")] == alone, "a rival changes nothing"
    assert alone[0] == {"active_count": None, "other_interest": False, "your_rank": None, "is_leading": False,
                        "tiers": [], "entries": [], "summary": "", "entry_rank": 0}
    assert await _notes(db, "comp_a@test.com") == []


async def test_a_lone_bidder_looks_the_same_whatever_the_seller_shares(client: AsyncClient, db, market):
    m = market
    await _list(client, m, "NOTHING")
    offer = await _bid(client, m, "a", 10_000_000)
    seen = []
    for level in ("NOTHING", "INTEREST", "RANKING"):
        r = await client.put(f"/sales/{m['sale']}/bidder-visibility", json={"bidder_visibility": level}, headers=_auth_headers(m["seller"]))
        assert r.status_code == 200 and r.json()["bidder_visibility"] == level, r.text
        seen += await _books(client, m, "a")
        # Nor does looking before bidding say that nobody has bid.
        [viewer, _] = await _books(client, m, "c")
        assert viewer["active_count"] is None
    sale_less = [{k: v for k, v in b.items() if k != "sale_id"} for b in seen]
    assert all(b == sale_less[0] for b in sale_less) and sale_less[0]["your_entry"]["id"] == offer["id"]
    # And the buyer can't read the setting.
    r = await client.get(f"/sales/{m['sale']}", headers=_auth_headers(m["a"]))
    assert r.json()["bidder_visibility"] is None


async def test_other_interest_says_only_that(client: AsyncClient, db, market):
    m = market
    await _list(client, m, "INTEREST")
    await _bid(client, m, "a", 10_000_000)
    await _bid(client, m, "b", 12_000_000)
    await _bid(client, m, "c", 13_000_000)
    for who in ("a", "b"):
        for book in await _books(client, m, who):
            assert book["other_interest"] and (book["active_count"], book["your_rank"], book["tiers"]) == (None, None, [])
    [note] = await _notes(db, "comp_a@test.com")
    assert (note.title, note.body) == ("There is other interest in Mo Rival", None)
    # B led and was passed by C: that's ranking, which this seller doesn't share.
    assert await _notes(db, "comp_b@test.com") == []


async def test_a_low_bid_learns_of_interest_but_not_its_rank(client: AsyncClient, db, market):
    m = market
    await _list(client, m, "RANKING")
    await _bid(client, m, "b", 12_000_000)
    await _bid(client, m, "a", 1_000_000)
    for book in await _books(client, m, "a"):
        assert book["other_interest"] and (book["active_count"], book["your_rank"], book["your_entry"]["rank"]) == (None, None, 0)


async def test_an_unlisted_player_shares_nothing(client: AsyncClient, db, market):
    m = market
    await _offer(client, _auth_headers(m["a"]), m["player"], m["seller_id"], 10_000_000)
    await _offer(client, _auth_headers(m["b"]), m["player"], m["seller_id"], 12_000_000)
    book = (await client.get(f"/offers/competition/{m['player']}", headers=_auth_headers(m["a"]))).json()
    assert not book["other_interest"] and book["your_rank"] is None
    assert await _notes(db, "comp_a@test.com") == []


async def test_only_the_seller_changes_it_and_only_while_open(client: AsyncClient, db, market):
    m = market
    await _list(client, m)
    url = f"/sales/{m['sale']}/bidder-visibility"
    body = {"bidder_visibility": "NOTHING"}
    assert (await client.put(url, json=body, headers=_auth_headers(m["a"]))).status_code == 403
    assert (await client.put(url, json={"bidder_visibility": "ALL"}, headers=_auth_headers(m["seller"]))).status_code == 422
    assert (await client.post(f"/sales/{m['sale']}/withdraw", headers=_auth_headers(m["seller"]))).status_code == 200
    assert (await client.put(url, json=body, headers=_auth_headers(m["seller"]))).status_code == 400


async def test_a_former_owner_bidding_for_him_sees_no_rivals(client: AsyncClient, db, market):
    """It once received an offer for him, which used to make it "the seller":
    every live offer, named, with its fee."""
    import uuid
    from datetime import datetime, timezone

    from app.offers.models import Offer, OfferStatus

    m = market
    a_id = await _get_seller_club_id(client, _auth_headers(m["a"]))
    b_id = await _get_seller_club_id(client, _auth_headers(m["b"]))
    await _list(client, m, None)
    db.add(Offer(player_id=uuid.UUID(m["player"]), from_club_id=uuid.UUID(b_id), to_club_id=uuid.UUID(a_id), fee_amount=5_000_000,
                 status=OfferStatus.REJECTED, last_actor_club_id=uuid.UUID(a_id), last_action_at=datetime.now(timezone.utc)))
    await db.commit()
    await _bid(client, m, "a", 10_000_000)
    await _bid(client, m, "b", 12_000_000)
    book = (await client.get(f"/offers/competition/{m['player']}", headers=_auth_headers(m["a"]))).json()
    assert (book["role"], book["entries"]) == ("buyer", [])
    # And the seller sees the offers it received, not the last owner's.
    seller = (await client.get(f"/offers/competition/{m['player']}", headers=_auth_headers(m["seller"]))).json()
    assert len(seller["entries"]) == 2
