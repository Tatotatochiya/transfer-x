"""Messaging, step 3 (2026-12-26 review): emails for unread messages, enquiries
that close once an offer follows, who wrote each message, and deal notes as messages."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.auth.models import User
from app.conversation.models import ConversationRead
from app.deals.models import Deal
from app.enquiries.models import Enquiry, EnquiryMessage
from app.notifications import push
from app.notifications.models import NotificationPreference, NotificationType
from tests.test_conversation import _conv, _transfer
from tests.test_negotiation_messages import _headers, _setup_negotiation
from tests.test_p1_3_agent_negotiation import _create_staff
from tests.conftest import _auth_headers

pytestmark = pytest.mark.asyncio


@pytest.fixture
def emails(monkeypatch):
    sent: list = []
    import app.notifications.email as email_module

    monkeypatch.setattr(email_module, "_send_sync", lambda to, subject, html: sent.append((to, subject, html)))
    return sent


async def _later(db, minutes=31) -> int:
    db.expire_all()
    n = await push.send_email_fallbacks(db, datetime.now(timezone.utc) + timedelta(minutes=minutes))
    await db.commit()
    return n


async def _earlier(db):
    """Move what's been said and read so far into the past: SQLite keeps whole
    seconds, so a test's messages otherwise all share one."""
    for m in (await db.execute(select(EnquiryMessage))).scalars():
        m.created_at -= timedelta(minutes=2)
    for mark in (await db.execute(select(ConversationRead))).scalars():
        mark.read_at -= timedelta(minutes=2)
    await db.commit()


async def _id(client, headers) -> uuid.UUID:
    return uuid.UUID((await client.get("/auth/me", headers=headers)).json()["id"])


# ── Emails ────────────────────────────────────────────────────────────────────


async def test_an_unread_message_is_emailed_after_half_an_hour_without_its_text(client: AsyncClient, db, emails):
    seller, buyer, enquire, _bid, say = await _transfer(client, db, "Mail")
    enquiry = await enquire("Our secret figure is £12m", True)
    assert await _later(db, 29) == 0
    assert await _later(db) == 1
    [(to, subject, html)] = [e for e in emails if "unread message" in e[1]]
    assert to.lower() == "mail_seller@test.com" and subject == "TransferEx — you have an unread message"
    assert "about Deal Player" in html and f"/messages/enquiry/{enquiry}" in html
    for secret in ("secret", "12m", "Mail Buyers", "Mail Sellers"):
        assert secret not in html + subject

    # One email until they've read it, however many messages follow.
    emails.clear()
    await say(buyer, "Hello?", enquiry_id=enquiry)
    assert await _later(db) == 0
    await client.post("/conversation/read", params={"enquiry_id": enquiry}, headers=seller)
    await _earlier(db)
    await say(buyer, "One more thing", enquiry_id=enquiry)
    await say(buyer, "And another", enquiry_id=enquiry)
    assert await _later(db) == 1
    assert emails[-1][1] == "TransferEx — you have 2 unread messages"


async def test_no_email_once_read_answered_by_a_colleague_or_switched_off(client: AsyncClient, db, emails):
    seller, buyer, enquire, _bid, say = await _transfer(client, db, "Quietly")
    director = _auth_headers(await _create_staff(client, db, seller, "quietly_sd@test.com", "SPORTING_DIRECTOR"))
    enquiry = await enquire("Is he for sale?", False)
    await _earlier(db)
    await say(director, "Make us an offer", enquiry_id=enquiry)
    # The owner never opened it, but a colleague has answered. The buyer has a reply to read.
    assert await _later(db) == 1
    assert [to.lower() for to, subject, _ in emails if "unread" in subject] == ["quietly_buyer@test.com"]

    # Read in time: nothing.
    emails.clear()
    await client.post("/conversation/read", params={"enquiry_id": enquiry}, headers=buyer)
    await _earlier(db)
    await say(seller, "Still there?", enquiry_id=enquiry)
    await client.post("/conversation/read", params={"enquiry_id": enquiry}, headers=buyer)
    assert await _later(db) == 0

    # Switched off: nothing, though it's unread.
    db.add(NotificationPreference(user_id=await _id(client, buyer), type=NotificationType.ENQUIRY_REPLIED, email_enabled=False))
    await _earlier(db)
    await say(seller, "Last call", enquiry_id=enquiry)
    assert (await _conv(client, buyer, enquiry_id=enquiry))["unread"] == 1
    assert await _later(db) == 0 and emails == []


async def test_an_agent_is_never_emailed_about_a_message(client: AsyncClient, db, emails):
    ctx = await _setup_negotiation(client, db)
    from app.agents.models import AgentNegotiation

    deal_id = str((await db.get(AgentNegotiation, uuid.UUID(ctx["negotiation_id"]))).deal_id)
    await client.post("/conversation/read", params={"deal_id": deal_id}, headers=_headers(ctx["seller"]))
    r = await client.post("/conversation", json={"deal_id": deal_id, "audience": "deal_everyone", "body": "Hello all"},
                          headers=_headers(ctx["buyer"]))
    assert r.status_code == 200, r.text
    await _later(db)
    seller_email = (await db.get(User, await _id(client, _headers(ctx["seller"])))).email
    assert [to for to, subject, _ in emails if "unread" in subject] == [seller_email]


# ── Closing the enquiry ───────────────────────────────────────────────────────


async def test_an_offer_closes_the_enquiry_and_the_talk_goes_on(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Follow")
    enquiry = await enquire("Is he for sale?", False)
    offer = await bid(5_000_000, False)
    got = (await client.get(f"/enquiries/{enquiry}", headers=seller)).json()
    assert (got["status"], got["offer_id"], got["whose_move"]) == ("CLOSED", offer, "neither")
    await say(seller, "Too low", enquiry_id=enquiry)  # goes on the offer
    assert [m["body"] for m in (await _conv(client, buyer, offer_id=offer))["messages"]] == ["Is he for sale?", "Too low"]
    # The seller has one thing to answer, and history doesn't list the enquiry as gone nowhere.
    waiting = (await client.get("/clubs/me/dashboard", headers=seller)).json()["waiting_on_you"]
    assert [w["kind"] for w in waiting] == ["offer"]
    assert (await client.get("/board/history", headers=buyer)).json()["total"] == 0

    # Asking again while the offer is open points to it; once it's rejected they can.
    again = {"player_id": got["player_id"], "body": "Hello?", "is_anonymous": False}
    r = await client.post("/enquiries", json=again, headers=buyer)
    assert r.status_code == 409 and r.json()["detail"]["offer_id"] == offer
    await client.post(f"/offers/{offer}/reject", headers=seller)
    assert (await client.post("/enquiries", json=again, headers=buyer)).status_code == 201


@pytest.mark.parametrize("enquiry_hidden", [True, False])
async def test_closing_never_gives_a_hidden_buyer_away(client: AsyncClient, db, enquiry_hidden):
    seller, buyer, enquire, bid, _say = await _transfer(client, db, f"Clue{enquiry_hidden}")
    enquiry = await enquire("Is he for sale?", enquiry_hidden)
    offer = await bid(5_000_000, not enquiry_hidden)
    # The seller would see one go as the other came.
    assert (await client.get(f"/enquiries/{enquiry}", headers=seller)).json()["status"] == "OPEN"
    # Accepting names the buyer, so it can close.
    assert (await client.post(f"/offers/{offer}/accept", headers=seller)).status_code == 200
    db.expire_all()
    e = await db.get(Enquiry, uuid.UUID(enquiry))
    assert e.status.value == "CLOSED" and str(e.offer_id) == offer


# ── Who wrote it ──────────────────────────────────────────────────────────────


async def test_a_colleague_is_named_to_their_own_club_only(client: AsyncClient, db):
    seller, buyer, enquire, bid, say = await _transfer(client, db, "Named")
    director = _auth_headers(await _create_staff(client, db, buyer, "named_sd@test.com", "SPORTING_DIRECTOR"))
    user = await db.get(User, await _id(client, director))
    user.first_name, user.last_name = "Dana", "Director"
    await db.commit()
    enquiry = await enquire("Asked by the owner", False)
    await say(director, "Asked by the director", enquiry_id=enquiry)
    offer = await bid(5_000_000, False)
    await say(director, "On the offer", offer_id=offer)

    def seen(conv):
        return {m["body"]: (m["author"], m["mine"], m["ours"]) for m in conv["messages"]}

    assert seen(await _conv(client, buyer, offer_id=offer)) == {
        "Asked by the owner": ("You", True, True), "Asked by the director": ("Dana Director", False, True),
        "On the offer": ("Dana Director", False, True)}
    assert seen(await _conv(client, director, offer_id=offer))["Asked by the director"] == ("You", True, True)
    theirs = await _conv(client, seller, offer_id=offer)
    assert set(seen(theirs).values()) == {("Named Buyers", False, False)} and "Dana" not in str(theirs)
    assert "Dana" not in (await client.get(f"/offers/{offer}", headers=seller)).text
    # A colleague's message to the other club isn't unread news.
    assert (await _conv(client, buyer, offer_id=offer))["unread"] == 0

    # Written before anyone was recorded: the club's.
    from app.offers.models import OfferMessage

    (await db.execute(select(OfferMessage))).scalars().one().sender_user_id = None
    await db.commit()
    assert seen(await _conv(client, director, offer_id=offer))["On the offer"] == ("Your club", False, True)


# ── Deal notes ────────────────────────────────────────────────────────────────


async def test_a_moved_note_reads_as_its_clubs_message(client: AsyncClient, db):
    from app.deals.room_models import DealComment

    seller, buyer, _enquire, bid, _say = await _transfer(client, db, "Notes")
    offer = await bid(5_000_000, False)
    await client.post(f"/offers/{offer}/accept", headers=seller)
    deal = (await db.execute(select(Deal).where(Deal.offer_id == uuid.UUID(offer)))).scalar_one()
    # As migration 0137 leaves one: a club, no person.
    db.add(DealComment(deal_id=deal.id, author_club_id=deal.buyer_club_id, body="Medical on Tuesday"))
    await db.commit()
    [mine] = (await _conv(client, buyer, deal_id=str(deal.id)))["messages"]
    [theirs] = (await _conv(client, seller, deal_id=str(deal.id)))["messages"]
    assert (mine["author"], mine["ours"], mine["audience"]) == ("Your club", True, "deal_everyone")
    assert (theirs["author"], theirs["ours"]) == ("Notes Buyers", False)
    # The deal room's own list, which agents and players read, names the club too.
    assert (await client.get(f"/deals/{deal.id}/comments", headers=seller)).json()[0]["author_label"] == "Notes Buyers"
