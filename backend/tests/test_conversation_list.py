"""The Messages page: every conversation a club is in, with what's new, under
the same rules as an open conversation (app/conversation/service.py)."""
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.notifications.models import Notification
from tests.conftest import _auth_headers, _register
from tests.test_conversation import _conv, _transfer
from tests.test_negotiation_messages import _headers, _setup_negotiation
from tests.test_p1_3_agent_negotiation import _create_staff

pytestmark = pytest.mark.asyncio


async def _list(client, headers):
    resp = await client.get("/conversations", headers=headers)
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    count = (await client.get("/conversations/unread-count", headers=headers)).json()["count"]
    assert count == sum(1 for i in items if i["unread"])  # the menu and the page agree
    for i in items:  # and each row says what opening it shows
        conv = await _conv(client, headers, **{f"{i['kind']}_id": i["entity_id"]})
        assert conv["unread"] == i["unread"]
        assert " ".join(conv["messages"][-1]["body"].split()) == i["last_body"] and conv["messages"][-1]["author"] == i["last_author"]
        assert f"{i['kind']}/{i['entity_id']}" in i["refs"]
    return items


async def test_a_question_and_its_answer_show_for_both_clubs(client: AsyncClient, db):
    seller, buyer, enquire, _bid, say = await _transfer(client, db, "Inbox")
    assert await _list(client, buyer) == []
    enquiry = await enquire("Is he for sale?\n\nWhat would it take?", False)

    [theirs] = await _list(client, buyer)
    assert (theirs["side"], theirs["club_name"], theirs["unread"], theirs["last_author"]) == ("BUYING", "Inbox Sellers", 0, "You")
    assert theirs["status"] == "Enquiry open" and theirs["link"] == f"/enquiries/{enquiry}"
    [ours] = await _list(client, seller)
    assert (ours["side"], ours["club_name"], ours["unread"]) == ("SELLING", "Inbox Buyers", 1)
    assert ours["last_body"] == "Is he for sale? What would it take?"  # one line

    await say(seller, "Make us an offer", enquiry_id=enquiry)
    [theirs] = await _list(client, buyer)
    assert (theirs["unread"], theirs["last_author"], theirs["last_mine"]) == (1, "Inbox Sellers", False)

    # Someone else's club has none of it; an account with no club has no page.
    stranger = _auth_headers(await _register(client, "inbox_stranger@test.com", club_name="Inbox Strangers"))
    assert await _list(client, stranger) == []


async def test_a_hidden_buyer_is_a_separate_row_that_never_names_it(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Masked")
    await enquire("It's us asking", False)
    hidden = await bid(6_000_000, True)
    await say(buyer, "A quiet word", offer_id=hidden)
    buyer_id = (await client.get("/clubs/me", headers=buyer)).json()["id"]

    rows = {r["anonymous"]: r for r in await _list(client, seller)}
    assert rows[False]["club_name"] == "Masked Buyers" and rows[False]["last_body"] == "It's us asking"
    masked = rows[True]
    assert masked["last_body"] == "A quiet word" and masked["club_id"] is None and masked["club_crest_url"] is None
    assert "Masked Buyers" not in str(masked) and buyer_id not in str(masked)
    # Nothing links the two rows.
    assert not set(masked["refs"]) & set(rows[False]["refs"])
    assert {r["anonymous"]: r["club_name"] for r in await _list(client, buyer)} == {False: "Masked Sellers", True: "Masked Sellers"}


async def test_an_offer_nobody_wrote_on_isnt_a_conversation(client: AsyncClient, db):
    seller, buyer, _enquire, bid, _say = await _transfer(client, db, "Silent")
    await bid(5_000_000, False)
    assert await _list(client, seller) == [] and await _list(client, buyer) == []


async def test_private_and_agent_messages_never_show_in_the_other_clubs_list(client: AsyncClient, db):
    ctx = await _setup_negotiation(client, db)
    from app.agents.models import AgentNegotiation

    deal_id = str((await db.get(AgentNegotiation, uuid.UUID(ctx["negotiation_id"]))).deal_id)
    buyer, seller, agent = (_headers(ctx[k]) for k in ("buyer", "seller", "agent"))
    director = _auth_headers(await _create_staff(client, db, buyer, "list_sd@test.com", "SPORTING_DIRECTOR"))

    async def write(who, audience, text):
        r = await client.post("/conversation", json={"deal_id": deal_id, "audience": audience, "body": text}, headers=who)
        assert r.status_code == 200, r.text

    await write(buyer, "our_club", "Our limit is 9%")
    [row] = await _list(client, director)
    assert (row["last_body"], row["last_audience_label"], row["unread"]) == ("Our limit is 9%", "Only your club", 1)
    assert await _list(client, seller) == []

    await client.post(f"/negotiations/{ctx['negotiation_id']}/messages", json={"thread": "CLUB_SIDE", "body": "We want 10%"}, headers=agent)
    [row] = await _list(client, buyer)
    assert row["unread"] == 1 and "agent" in row["last_audience_label"]
    assert await _list(client, seller) == []
    # The agent has their own side of it, without the club's note.
    [row] = await _list(client, agent)
    assert (row["last_body"], row["side"]) == ("We want 10%", None) and "9%" not in str(row)


async def test_reading_a_conversation_clears_its_message_alerts_only(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Clear")
    seller_id = uuid.UUID((await client.get("/auth/me", headers=seller)).json()["id"])
    enquiry = await enquire("Is he for sale?", False)
    offer = await bid(5_000_000, False)
    await say(buyer, "Here's our bid", offer_id=offer)

    async def unread():
        db.expire_all()
        return sorted(n.type.value for n in (await db.execute(select(Notification).where(
            Notification.recipient_user_id == seller_id, Notification.is_read.is_(False)))).scalars())

    before = await unread()
    assert "ENQUIRY_RECEIVED" in before and "OFFER_MESSAGE" in before and "OFFER_RECEIVED" in before
    assert (await client.post("/conversation/read", params={"enquiry_id": enquiry}, headers=seller)).status_code == 204
    # The messages are read; the offer still needs an answer.
    after = await unread()
    assert "OFFER_RECEIVED" in after and not {"ENQUIRY_RECEIVED", "OFFER_MESSAGE"} & set(after)
    assert (await _list(client, seller))[0]["unread"] == 0


async def test_a_counter_taken_back_stays_unread_news(client: AsyncClient, db):
    seller, buyer, _enquire, bid, say = await _transfer(client, db, "Retract")
    buyer_id = uuid.UUID((await client.get("/auth/me", headers=buyer)).json()["id"])
    offer = await bid(5_000_000, False)
    assert (await client.post(f"/offers/{offer}/counter", json={"fee_amount": 9_000_000}, headers=seller)).status_code == 200
    assert (await client.post(f"/offers/{offer}/withdraw", headers=seller)).status_code == 200
    await say(seller, "Sorry, wrong figure", offer_id=offer)
    await client.post("/conversation/read", params={"offer_id": offer}, headers=buyer)
    db.expire_all()
    left = [n.message for n in (await db.execute(select(Notification).where(
        Notification.recipient_user_id == buyer_id, Notification.is_read.is_(False)))).scalars()]
    assert any("took back its counter" in m for m in left) and "New message in your negotiation" not in left
