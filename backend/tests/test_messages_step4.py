"""Messaging, step 4 (2026-12-27): agents and players have the Messages page,
colleagues can answer a question from Lite, and a selling club can ask another
club whether it wants a player."""
import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.agents.models import AgentNegotiation
from app.deals.models import Deal
from app.enquiries.models import Enquiry
from app.notifications.models import Notification, NotificationType
from tests.conftest import _auth_headers, _register
from tests.test_conversation import _conv, _transfer
from tests.test_deals import _get_club_id
from tests.test_lite_team import _join
from tests.test_messages_step3 import _id, _later, emails  # noqa: F401
from tests.test_negotiation_messages import _headers, _register_agent, _setup_negotiation

pytestmark = pytest.mark.asyncio


async def _rows(client, headers):
    r = await client.get("/conversations", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _alerts(db, user_id, type_):
    db.expire_all()
    return list((await db.execute(select(Notification).where(
        Notification.recipient_user_id == user_id, Notification.type == type_).order_by(Notification.created_at))).scalars())


# ── Agents and players ────────────────────────────────────────────────────────


async def _room(client, db):
    ctx = await _setup_negotiation(client, db)
    deal_id = str((await db.get(AgentNegotiation, uuid.UUID(ctx["negotiation_id"]))).deal_id)
    who = {k: _headers(ctx[k]) for k in ("buyer", "seller", "agent", "player")}

    async def say(name, audience, text):
        return await client.post("/conversation", json={"deal_id": deal_id, "audience": audience, "body": text}, headers=who[name])

    return deal_id, who, say


async def test_everyone_on_a_deal_reads_only_what_is_theirs(client: AsyncClient, db):
    deal_id, who, say = await _room(client, db)
    said = [("buyer", "deal_everyone", "Hello all"), ("buyer", "our_club", "Buyer note"), ("seller", "our_club", "Seller note"),
            ("buyer", "with_agent", "We can do 8%"), ("agent", "with_club", "We want 10%"),
            ("agent", "with_player", "They offer 100k a week"), ("player", "with_my_agent", "I want 120k"),
            ("player", "deal_everyone", "Excited to join")]
    for name, audience, text in said:
        r = await say(name, audience, text)
        assert r.status_code == 200, (name, audience, r.text)

    async def seen(name):
        return {m["body"] for m in (await _conv(client, who[name], deal_id=deal_id))["messages"]}

    everyone = {"Hello all", "Excited to join"}
    commission, terms = {"We can do 8%", "We want 10%"}, {"They offer 100k a week", "I want 120k"}
    assert await seen("agent") == everyone | commission | terms
    assert await seen("player") == everyone | terms
    assert await seen("buyer") == everyone | commission | {"Buyer note"}
    assert await seen("seller") == everyone | {"Seller note"}
    for name in who:  # the list shows no more than the conversation
        [row] = await _rows(client, who[name])
        assert row["last_body"] in await seen(name)

    # Each can write only where they were offered.
    async def options(name):
        return [o["key"] for o in (await _conv(client, who[name], deal_id=deal_id))["can_post_to"]]

    assert await options("agent") == ["deal_everyone", "with_club", "with_player"]
    assert await options("player") == ["deal_everyone", "with_my_agent"]
    for name, audience in [("player", "with_club"), ("player", "with_agent"), ("player", "our_club"), ("agent", "our_club"),
                           ("agent", "with_my_agent"), ("buyer", "with_player"), ("seller", "with_agent"), ("seller", "with_club")]:
        assert (await say(name, audience, "Let me in")).status_code == 409, (name, audience)


async def test_an_agents_and_players_list_unread_and_alerts(client: AsyncClient, db):
    deal_id, who, say = await _room(client, db)
    await say("agent", "with_player", "Call me")
    [row] = await _rows(client, who["player"])
    assert (row["kind"], row["entity_id"], row["side"], row["club_id"]) == ("deal", deal_id, None, None)
    assert " to " in row["parties"] and row["unread"] == 1 and row["last_audience_label"] == "You and your agent"
    count = "/conversations/unread-count"
    assert (await client.get(count, headers=who["player"])).json() == {"count": 1}
    # The alert opens the deal, and reading the conversation clears both.
    player_id = await _id(client, who["player"])
    [alert] = await _alerts(db, player_id, NotificationType.NEGOTIATION_MESSAGE)
    assert alert.link == f"/deals/{deal_id}" and not alert.is_read
    assert (await client.post("/conversation/read", params={"deal_id": deal_id}, headers=who["player"])).status_code == 204
    assert (await client.get(count, headers=who["player"])).json() == {"count": 0}
    assert (await _alerts(db, player_id, NotificationType.NEGOTIATION_MESSAGE))[0].is_read


async def test_another_agent_and_the_enquiry_before_the_deal_stay_out(client: AsyncClient, db):
    deal_id, _who, say = await _room(client, db)
    await say("agent", "with_player", "Between us")
    stranger = _headers(await _register_agent(client, "stranger@negtest.com"))
    assert await _rows(client, stranger) == []
    assert (await client.get("/conversation", params={"deal_id": deal_id}, headers=stranger)).status_code == 403

    # What the clubs said before a deal isn't the player's to read.
    seller, buyer, enquire, bid, tell = await _transfer(client, db, "Before")
    enquiry = await enquire("Is he unhappy there?", False)
    offer = await bid(5_000_000, False)
    await tell(seller, "Between clubs", offer_id=offer)
    await client.post(f"/offers/{offer}/accept", headers=seller)
    deal = (await db.execute(select(Deal).where(Deal.offer_id == uuid.UUID(offer)))).scalar_one()
    r = await client.post("/auth/register", json={"email": "him@test.com", "password": "password123", "user_type": "PLAYER",
                                                  "player_id": str(deal.player_id)})
    him = _headers(r.json())
    conv = await _conv(client, him, deal_id=str(deal.id))
    assert conv["messages"] == [] and [o["key"] for o in conv["can_post_to"]] == ["deal_everyone"]
    for ctx in ({"enquiry_id": enquiry}, {"offer_id": offer}):
        assert (await client.get("/conversation", params=ctx, headers=him)).status_code == 403


# ── Questions between colleagues ──────────────────────────────────────────────


async def test_a_colleague_answers_a_question_and_only_they_can_read_it(client: AsyncClient, db, emails):  # noqa: F811
    owner_tokens = await _register(client, "q_owner@test.com", club_name="Question FC")
    owner = _auth_headers(owner_tokens)
    sam = _auth_headers(await _join(client, owner_tokens, "q_sam@test.com", "SPORTING_DIRECTOR", "Sam"))
    other = _auth_headers(await _join(client, owner_tokens, "q_other@test.com", "MANAGER", "Olu"))
    rival = _auth_headers(await _register(client, "q_rival@test.com", club_name="Rival FC"))
    assert (await client.post("/lite/ask-team", json={"text": "Is £8m too much?"}, headers=owner)).json()["sent_to"] == "Sam"

    [row] = await _rows(client, sam)
    assert (row["kind"], row["player_id"], row["last_body"], row["unread"]) == ("question", None, "Is £8m too much?", 1)
    q = row["entity_id"]
    for who in (other, rival):
        assert await _rows(client, who) == []
        assert (await client.get("/conversation", params={"question_id": q}, headers=who)).status_code == 404
        r = await client.post("/conversation", json={"question_id": q, "audience": "colleagues", "body": "Hi"}, headers=who)
        assert r.status_code == 404

    r = await client.post("/conversation", json={"question_id": q, "audience": "colleagues", "body": "Go to £7m"}, headers=sam)
    assert r.status_code == 200, r.text
    assert [(m["author"], m["mine"]) for m in r.json()["messages"]][1] == ("You", True)
    [row] = await _rows(client, owner)
    assert (row["last_author"], row["last_body"], row["unread"], row["status"]) == ("Sam Test", "Go to £7m", 1, "Your question")
    assert (row["player_name"], row["parties"]) == ("Sam Test", "You and Sam Test")
    owner_id = await _id(client, owner)
    [alert] = await _alerts(db, owner_id, NotificationType.LITE_QUESTION)
    assert alert.message == "Sam Test replied: Go to £7m" and alert.link == f"/messages/question/{q}"

    # Unread for half an hour: emailed, without the text.
    await _later(db)
    [(to, _s, html)] = [e for e in emails if "unread" in e[1] and e[0].lower().startswith("q_owner")]
    assert "from a colleague" in html and "£7m" not in html and f"/messages/question/{q}" in html
    await client.post("/conversation/read", params={"question_id": q}, headers=owner)
    assert (await _rows(client, owner))[0]["unread"] == 0
    assert (await _alerts(db, owner_id, NotificationType.LITE_QUESTION))[0].is_read

    # Someone who leaves the club loses it, and isn't told of replies.
    staff = (await client.get("/clubs/me/staff", headers=owner)).json()["staff"]
    sam_id = next(s["id"] for s in staff if s["email"] == "q_sam@test.com")
    assert (await client.delete(f"/clubs/me/staff/{sam_id}", headers=owner)).status_code in (200, 204)
    assert (await client.get("/conversation", params={"question_id": q}, headers=sam)).status_code in (401, 403, 404)


# ── A selling club asks ───────────────────────────────────────────────────────


async def _approach(client, seller, buyer, player_id, body="Would you want him?"):
    return await client.post("/enquiries/approach", json={
        "player_id": player_id, "club_id": await _get_club_id(client, buyer), "body": body}, headers=seller)


async def _his_id(db) -> str:
    from app.players.models import Player

    return str((await db.execute(select(Player.id).where(Player.name == "Deal Player"))).scalars().first())


async def test_a_selling_club_asks_and_the_other_club_bids(client: AsyncClient, db):
    seller, buyer, _enquire, bid, say = await _transfer(client, db, "Offered")
    player_id = await _his_id(db)
    r = await _approach(client, seller, buyer, player_id)
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["role"], e["started_by_owner"], e["whose_move"], e["is_anonymous"]) == ("owning", True, "their", False)
    [alert] = await _alerts(db, await _id(client, buyer), NotificationType.ENQUIRY_RECEIVED)
    assert alert.message == "Offered Sellers asks if you'd be interested in Deal Player"
    waiting = (await client.get("/clubs/me/dashboard", headers=buyer)).json()["waiting_on_you"]
    assert [(w["kind"], w["reason"], w["side"]) for w in waiting] == [("enquiry", "Asking if you want him", "BUYING")]
    # Once only: asking again opens the same conversation.
    again = await _approach(client, seller, buyer, player_id)
    assert again.status_code == 409 and again.json()["detail"]["enquiry_id"] == e["id"]

    await say(buyer, "Yes, how much?", enquiry_id=e["id"])
    offer = await bid(5_000_000, False)
    got = (await client.get(f"/enquiries/{e['id']}", headers=seller)).json()
    assert (got["status"], got["offer_id"]) == ("CLOSED", offer)
    bodies = [m["body"] for m in (await _conv(client, seller, offer_id=offer))["messages"]]
    assert set(bodies) == {"Would you want him?", "Yes, how much?"}
    assert (await _approach(client, seller, buyer, player_id)).json()["detail"]["offer_id"] == offer


async def test_asking_never_reveals_a_hidden_interest(client: AsyncClient, db):
    seller, buyer, enquire, _bid, _say = await _transfer(client, db, "Secret")
    hidden = await enquire("Asked while hidden", True)
    r = await _approach(client, seller, buyer, await _his_id(db))
    # No "you already have one": that would say who the hidden club is.
    assert r.status_code == 201 and r.json()["id"] != hidden
    for who in (seller, buyer):
        conv = await _conv(client, who, enquiry_id=r.json()["id"])
        assert [m["body"] for m in conv["messages"]] == ["Would you want him?"]
    assert "Secret Buyers" not in str(await _conv(client, seller, enquiry_id=hidden))
    # The buyer asking again is taken to the one of its two that matches.
    for anonymous, theirs in ((True, hidden), (False, r.json()["id"])):
        again = await client.post("/enquiries", json={"player_id": await _his_id(db), "body": "Hi", "is_anonymous": anonymous}, headers=buyer)
        assert again.status_code == 409 and again.json()["detail"]["enquiry_id"] == theirs


async def test_a_no_is_heard_and_respected_for_a_month(client: AsyncClient, db):
    seller, buyer, _enquire, _bid, _say = await _transfer(client, db, "No")
    player_id = await _his_id(db)
    e = (await _approach(client, seller, buyer, player_id)).json()
    assert (await client.post(f"/enquiries/{e['id']}/close", headers=buyer)).status_code == 200
    [alert] = await _alerts(db, await _id(client, seller), NotificationType.ENQUIRY_REPLIED)
    assert alert.message == "No Buyers closed your message about Deal Player"
    r = await _approach(client, seller, buyer, player_id)
    assert r.status_code == 400 and "You can ask again from" in r.json()["detail"]
    row = await db.get(Enquiry, uuid.UUID(e["id"]))
    row.updated_at = row.updated_at - timedelta(days=31)
    await db.commit()
    assert (await _approach(client, seller, buyer, player_id)).status_code == 201


async def test_who_can_be_asked(client: AsyncClient, db):
    from app.clubs.models import Club

    seller, buyer, _enquire, _bid, _say = await _transfer(client, db, "Rules")
    player_id = await _his_id(db)
    assert (await _approach(client, buyer, seller, player_id)).status_code == 400  # not their player
    assert (await _approach(client, seller, seller, player_id)).status_code == 400  # themselves
    r = await client.post("/sales", json={"player_id": player_id, "sale_type": "FIXED_PRICE", "asking_price": 5_000_000,
                                          "excluded_club_ids": [await _get_club_id(client, buyer)]}, headers=seller)
    assert r.status_code == 201, r.text
    r = await _approach(client, seller, buyer, player_id)
    assert r.status_code == 400 and "Change the listing first" in r.json()["detail"]
    third = _auth_headers(await _register(client, "rules_third@test.com", club_name="Rules Third"))
    club = await db.get(Club, uuid.UUID(await _get_club_id(client, third)))
    club.playable = False
    await db.commit()
    r = await _approach(client, seller, third, player_id)
    assert r.status_code == 400 and "isn't taking part" in r.json()["detail"]


async def test_a_clubs_own_approach_isnt_counted_as_interest(client: AsyncClient, db):
    from app.ai.analyst.tools import run_tool
    from tests.test_analyst_tools import _ctx

    seller, buyer, enquire, _bid, _say = await _transfer(client, db, "Count")
    await _approach(client, seller, buyer, await _his_id(db))
    ctx = await _ctx(db, "Count_seller@test.com")
    assert (await run_tool(ctx, "interest_in_my_players", {"days": 7})).rows == []
