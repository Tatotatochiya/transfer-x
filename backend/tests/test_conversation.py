"""One conversation per transfer (Phase 3, product ADR 0008): the enquiry,
offer, deal and agent messages between two clubs about one player, read as
one, with each system's visibility and anonymity rules intact."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.deals.models import Deal
from tests.conftest import _auth_headers, _register
from tests.test_deals import _create_player_for_seller, _get_club_id, _give_budget
from tests.test_negotiation_messages import _headers, _setup_negotiation
from tests.test_p1_3_agent_negotiation import _create_staff

pytestmark = pytest.mark.asyncio


async def _conv(client, headers, **ctx):
    resp = await client.get("/conversation", params=ctx, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_enquiry_then_offer_then_deal_is_one_conversation(client: AsyncClient, db):
    seller = _auth_headers(await _register(client, "conv_seller@test.com", club_name="Conv Sellers"))
    buyer = _auth_headers(await _register(client, "conv_buyer@test.com", club_name="Conv Buyers"))
    await _give_budget(db)
    player = await _create_player_for_seller(client, seller)
    enquiry = (await client.post("/enquiries", json={"player_id": player["id"], "body": "Would you sell?",
                                                     "is_anonymous": True}, headers=buyer)).json()

    # The enquiry is open: both clubs can write, and the asking club stays masked.
    conv = await _conv(client, seller, enquiry_id=enquiry["id"])
    assert [o["key"] for o in conv["can_post_to"]] == ["both_clubs"]
    assert conv["messages"][0]["author"] != "Conv Buyers" and conv["messages"][0]["body"] == "Would you sell?"
    resp = await client.post("/conversation", json={"enquiry_id": enquiry["id"], "audience": "both_clubs",
                                                    "body": "Make us an offer"}, headers=seller)
    assert resp.status_code == 200, resp.text

    offer = (await client.post("/offers", json={"player_id": player["id"], "fee_amount": 5_000_000,
                                                "to_club_id": await _get_club_id(client, seller),
                                                "is_anonymous": True}, headers=buyer)).json()
    # Posting on the transfer now goes to the open offer (and notifies as an offer message).
    resp = await client.post("/conversation", json={"offer_id": offer["id"], "audience": "both_clubs",
                                                    "body": "Here it is"}, headers=buyer)
    assert resp.status_code == 200, resp.text
    conv = await _conv(client, seller, offer_id=offer["id"])
    assert [m["body"] for m in conv["messages"]] == ["Would you sell?", "Make us an offer", "Here it is"]
    assert [m["context"] for m in conv["messages"]] == ["Enquiry", "Enquiry", "Offer"]
    assert "Conv Buyers" not in str(conv)  # still anonymous
    assert conv["messages"][1]["mine"] and conv["messages"][1]["author"] == "You"

    # Accepted: a deal. Shared and private messages; the other club never sees our private one.
    assert (await client.post(f"/offers/{offer['id']}/accept", headers=seller)).status_code == 200
    deal = (await db.execute(select(Deal).where(Deal.offer_id == uuid.UUID(offer["id"])))).scalar_one()
    conv = await _conv(client, buyer, deal_id=str(deal.id))
    assert [o["key"] for o in conv["can_post_to"]] == ["deal_everyone", "our_club"]
    assert conv["live"]["deal_id"] == str(deal.id) and conv["live"]["offer_id"] is None
    await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "deal_everyone", "body": "Welcome"}, headers=buyer)
    await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "our_club", "body": "Keep the bonus low"}, headers=buyer)
    # Shared messages alert the other club, a mention says so, and a private note never does.
    seller_owner = (await client.get("/auth/me", headers=seller)).json()["id"]
    await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "deal_everyone", "body": "Over to you",
                                             "mentioned_user_ids": [seller_owner]}, headers=buyer)
    await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "our_club", "body": "Psst",
                                             "mentioned_user_ids": [seller_owner]}, headers=buyer)
    from app.notifications.models import Notification, NotificationType

    pinged = (await db.execute(select(Notification).where(
        Notification.recipient_user_id == uuid.UUID(seller_owner), Notification.type == NotificationType.NEGOTIATION_MESSAGE,
    ))).scalars().all()
    assert sorted(n.message for n in pinged) == [
        "Conv Buyers wrote in the deal for Deal Player", "Conv Buyers wrote to you in the deal for Deal Player"]
    mine = [m["body"] for m in (await _conv(client, buyer, deal_id=str(deal.id)))["messages"]]
    theirs = [m["body"] for m in (await _conv(client, seller, deal_id=str(deal.id)))["messages"]]
    assert mine[-4:] == ["Welcome", "Keep the bonus low", "Over to you", "Psst"]
    assert "Welcome" in theirs and "Keep the bonus low" not in theirs and "Psst" not in theirs
    # The whole history still reads from the deal.
    assert theirs[:3] == ["Would you sell?", "Make us an offer", "Here it is"]

    # Writing to an audience that isn't open now is refused.
    resp = await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "both_clubs", "body": "x"}, headers=buyer)
    assert resp.status_code == 409


async def test_the_agent_thread_joins_and_strangers_are_refused(client: AsyncClient, db):
    ctx = await _setup_negotiation(client, db)
    neg_id = ctx["negotiation_id"]
    await client.post(f"/negotiations/{neg_id}/messages", json={"thread": "CLUB_SIDE", "body": "My client wants more"},
                      headers=_headers(ctx["agent"]))
    await client.post(f"/negotiations/{neg_id}/messages", json={"thread": "PLAYER_SIDE", "body": "Between us"},
                      headers=_headers(ctx["agent"]))
    from app.agents.models import AgentNegotiation

    deal_id = str((await db.get(AgentNegotiation, uuid.UUID(neg_id))).deal_id)
    conv = await _conv(client, _headers(ctx["buyer"]), deal_id=deal_id)
    bodies = [m["body"] for m in conv["messages"]]
    assert "My client wants more" in bodies and "Between us" not in bodies  # the player side stays private
    assert "with_agent" in [o["key"] for o in conv["can_post_to"]]
    resp = await client.post("/conversation", json={"deal_id": deal_id, "audience": "with_agent", "body": "We can do 10%"},
                             headers=_headers(ctx["buyer"]))
    assert resp.status_code == 200, resp.text
    agent_view = (await client.get(f"/negotiations/{neg_id}/messages", headers=_headers(ctx["agent"]))).json()
    assert "We can do 10%" in str(agent_view)

    # The commission is between the buying club and the agent: the selling
    # club can't read the thread, isn't offered it, and can't write in it.
    seller = _headers(ctx["seller"])
    conv = await _conv(client, seller, deal_id=deal_id)
    assert "My client wants more" not in str(conv) and "We can do 10%" not in str(conv)
    assert [o["key"] for o in conv["can_post_to"]] == ["deal_everyone", "our_club"]
    resp = await client.post("/conversation", json={"deal_id": deal_id, "audience": "with_agent", "body": "Hello"}, headers=seller)
    assert resp.status_code == 409

    stranger = _auth_headers(await _register(client, "conv_stranger@test.com", club_name="Strangers"))
    assert (await client.get("/conversation", params={"deal_id": deal_id}, headers=stranger)).status_code == 403


async def test_unread_counts_the_other_clubs_messages_until_read(client: AsyncClient, db):
    seller = _auth_headers(await _register(client, "unread_seller@test.com", club_name="Unread Sellers"))
    buyer = _auth_headers(await _register(client, "unread_buyer@test.com", club_name="Unread Buyers"))
    await _give_budget(db)
    player = await _create_player_for_seller(client, seller)
    offer = (await client.post("/offers", json={"player_id": player["id"], "fee_amount": 5_000_000,
                                                "to_club_id": await _get_club_id(client, seller)}, headers=buyer)).json()
    for text in ("First", "Second"):
        await client.post("/conversation", json={"offer_id": offer["id"], "audience": "both_clubs", "body": text}, headers=buyer)

    assert (await _conv(client, seller, offer_id=offer["id"]))["unread"] == 2
    assert (await _conv(client, buyer, offer_id=offer["id"]))["unread"] == 0  # their own
    # Reading the conversation doesn't mark it; the read endpoint does.
    assert (await _conv(client, seller, offer_id=offer["id"]))["unread"] == 2
    resp = await client.post("/conversation/read", params={"offer_id": offer["id"]}, headers=seller)
    assert resp.status_code == 204, resp.text
    assert (await _conv(client, seller, offer_id=offer["id"]))["unread"] == 0

    # The test database keeps whole seconds: move what's been read into the past.
    from datetime import timedelta

    from app.conversation.models import ConversationRead
    from app.offers.models import OfferMessage

    for m in (await db.execute(select(OfferMessage))).scalars():
        m.created_at = m.created_at - timedelta(minutes=2)
    for r in (await db.execute(select(ConversationRead))).scalars():
        r.read_at = r.read_at - timedelta(minutes=2)
    await db.commit()
    await client.post("/conversation", json={"offer_id": offer["id"], "audience": "both_clubs", "body": "Third"}, headers=buyer)
    assert (await _conv(client, seller, offer_id=offer["id"]))["unread"] == 1
    # Marking twice is fine (an upsert).
    await client.post("/conversation/read", params={"offer_id": offer["id"]}, headers=seller)
    assert (await client.post("/conversation/read", params={"offer_id": offer["id"]}, headers=seller)).status_code == 204

    stranger = _auth_headers(await _register(client, "unread_stranger@test.com", club_name="Unread Strangers"))
    assert (await client.post("/conversation/read", params={"offer_id": offer["id"]}, headers=stranger)).status_code in (403, 404)


async def _transfer(client, db, name):
    seller = _auth_headers(await _register(client, f"{name}_seller@test.com", club_name=f"{name} Sellers"))
    buyer = _auth_headers(await _register(client, f"{name}_buyer@test.com", club_name=f"{name} Buyers"))
    await _give_budget(db)
    player = await _create_player_for_seller(client, seller)
    to = await _get_club_id(client, seller)

    async def enquire(body, anonymous):
        r = await client.post("/enquiries", json={"player_id": player["id"], "body": body, "is_anonymous": anonymous}, headers=buyer)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def bid(fee, anonymous):
        r = await client.post("/offers", json={"player_id": player["id"], "fee_amount": fee, "to_club_id": to,
                                               "is_anonymous": anonymous}, headers=buyer)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def say(headers, text, **ctx):
        r = await client.post("/conversation", json={**ctx, "audience": "both_clubs", "body": text}, headers=headers)
        assert r.status_code == 200, r.text

    return seller, buyer, enquire, bid, say


async def test_an_anonymous_offer_never_shows_what_the_buyer_said_by_name(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Hidden")
    enquiry = await enquire("It's us asking", False)
    named = await bid(5_000_000, False)
    await say(buyer, "Our named bid", offer_id=named)
    assert (await client.post(f"/offers/{named}/reject", headers=seller)).status_code == 200
    hidden = await bid(6_000_000, True)
    await say(buyer, "A quiet word", offer_id=hidden)

    # From the offer, neither club sees the named messages beside it...
    for who in (seller, buyer):
        conv = await _conv(client, who, offer_id=hidden)
        assert [m["body"] for m in conv["messages"]] == ["A quiet word"]
        assert conv["live"]["enquiry_id"] is None
    assert "Hidden Buyers" not in str(await _conv(client, seller, offer_id=hidden))
    # ...nor the anonymous one from the named side, where a reply stays put.
    # The first bid closed the enquiry, so they ask again: the same conversation.
    await enquire("Still us", False)
    conv = await _conv(client, seller, enquiry_id=enquiry)
    assert {m["body"] for m in conv["messages"]} == {"It's us asking", "Our named bid", "Still us"}
    assert conv["live"]["offer_id"] is None
    # Reading one leaves the other unread.
    await client.post("/conversation/read", params={"enquiry_id": enquiry}, headers=seller)
    assert (await _conv(client, seller, enquiry_id=enquiry))["unread"] == 0
    assert (await _conv(client, seller, offer_id=hidden))["unread"] == 1

    # Accepting names the buyer, so the deal has the whole history.
    await client.post(f"/offers/{hidden}/accept", headers=seller)
    deal = (await db.execute(select(Deal).where(Deal.offer_id == uuid.UUID(hidden)))).scalar_one()
    conv = await _conv(client, seller, deal_id=str(deal.id))
    assert {m["body"] for m in conv["messages"]} == {"It's us asking", "Our named bid", "Still us", "A quiet word"}
    assert conv["unread"] == 1


async def test_a_named_offer_keeps_an_anonymous_enquiry_apart(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Quiet")
    enquiry = await enquire("Is he for sale?", True)
    offer = await bid(5_000_000, False)
    await say(buyer, "Here's our bid", offer_id=offer)
    assert [m["body"] for m in (await _conv(client, seller, offer_id=offer))["messages"]] == ["Here's our bid"]
    conv = await _conv(client, seller, enquiry_id=enquiry)
    assert [m["body"] for m in conv["messages"]] == ["Is he for sale?"] and "Quiet Buyers" not in str(conv)


async def test_a_new_anonymous_offer_after_a_collapsed_deal_stays_hidden(client: AsyncClient, db):
    from datetime import timedelta

    from app.deals.models import DealStatus

    seller, buyer, _enquire, bid, say = await _transfer(client, db, "Again")
    first = await bid(5_000_000, False)
    await client.post(f"/offers/{first}/accept", headers=seller)
    deal = (await db.execute(select(Deal).where(Deal.offer_id == uuid.UUID(first)))).scalar_one()
    await client.post("/conversation", json={"deal_id": str(deal.id), "audience": "deal_everyone", "body": "Named talk"}, headers=buyer)
    # The deal fell through a while ago.
    deal.status, deal.created_at = DealStatus.COLLAPSED, deal.created_at - timedelta(days=2)
    await db.commit()
    hidden = await bid(6_000_000, True)
    conv = await _conv(client, seller, offer_id=hidden)
    assert conv["messages"] == [] and conv["live"]["deal_id"] is None and conv["live"]["offer_id"] == hidden
    # Nor does the old deal's page point to the new offer.
    old = await _conv(client, seller, deal_id=str(deal.id))
    assert "Named talk" in str(old["messages"]) and old["live"]["offer_id"] is None


async def test_a_deal_message_alerts_everyone_it_is_for_and_nobody_else(client: AsyncClient, db):
    from app.notifications.models import Notification, NotificationType

    ctx = await _setup_negotiation(client, db)
    from app.agents.models import AgentNegotiation

    deal_id = str((await db.get(AgentNegotiation, uuid.UUID(ctx["negotiation_id"]))).deal_id)
    buyer, seller, agent, player = (_headers(ctx[k]) for k in ("buyer", "seller", "agent", "player"))
    director = _auth_headers(await _create_staff(client, db, buyer, "alert_sd@test.com", "SPORTING_DIRECTOR"))
    scout = _auth_headers(await _create_staff(client, db, buyer, "alert_scout@test.com", "SCOUT"))
    people = {"buyer": buyer, "director": director, "scout": scout, "seller": seller, "agent": agent, "player": player}
    names = {(await client.get("/auth/me", headers=h)).json()["id"]: k for k, h in people.items()}

    async def told(send):
        for n in (await db.execute(select(Notification))).scalars().all():
            await db.delete(n)
        await db.commit()
        resp = await send
        assert resp.status_code in (200, 201), resp.text
        rows = (await db.execute(select(Notification).where(
            Notification.type == NotificationType.NEGOTIATION_MESSAGE))).scalars().all()
        assert len(rows) == len({n.recipient_user_id for n in rows})  # once each
        return {names[str(n.recipient_user_id)] for n in rows}, rows

    def write(who, audience):
        return client.post("/conversation", json={"deal_id": deal_id, "audience": audience, "body": "Medical on Friday?"}, headers=who)

    # Everyone on the deal, except the author. Scouts don't get transfer alerts.
    got, rows = await told(write(buyer, "deal_everyone"))
    assert got == {"director", "seller", "agent", "player"}
    assert rows[0].body == "Medical on Friday?" and " wrote in the deal for " in rows[0].message
    # Only the club: its own people, told it's private, and by the colleague's name.
    got, rows = await told(write(director, "our_club"))
    assert got == {"buyer"} and "wrote to your club only, in the deal for" in rows[0].message
    assert (await told(write(seller, "our_club")))[0] == set()
    # The agent writes from the deal room.
    got, _ = await told(client.post(f"/deals/{deal_id}/comments", json={"body": "Hello all", "audience": "SHARED"}, headers=agent))
    assert got == {"buyer", "director", "seller", "player"}
