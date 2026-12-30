"""The player's agent on a deal, and the agent-stage next steps.

The deal names the agent representing the player at every stage, and the
next steps at the agent negotiation stage follow the negotiation: the agent
proposes, then the buying club answers, then either club moves it on.
"""

import uuid
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.ai.assist import deal_steps
from app.common.schemas import WhoseMove
from app.deals.models import DealStage, DealStatus
from app.deals.service import compute_deal_whose_move
from tests.test_agent_negotiation import _headers, _setup_invited_deal


@pytest.mark.asyncio
async def test_deal_names_the_invited_agent(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    resp = await client.get(f"/deals/{ctx['deal_id']}", headers=_headers(ctx["buyer"]))
    assert resp.status_code == 200, resp.text
    agent = resp.json()["agent"]
    assert agent["display_name"] == "Test Agent" and agent["agency_name"] == "Agency"


@pytest.mark.asyncio
async def test_agent_stage_steps_follow_the_negotiation(client: AsyncClient, db):
    ctx = await _setup_invited_deal(client, db)
    url = f"/ai/deals/{ctx['deal_id']}/next-steps"

    async def steps():
        resp = await client.get(url, headers=_headers(ctx["buyer"]))
        assert resp.status_code == 200, resp.text
        return [(s["label"], s["owner"]) for s in resp.json()["steps"]]

    # Invited, nothing proposed: the agent's move.
    assert await steps() == [("Propose the commission terms", "agent")]

    resp = await client.patch(
        f"/deals/{ctx['deal_id']}/agent-negotiation/terms",
        json={"commission_pct": 0.05, "commission_payer": "BUYER"}, headers=_headers(ctx["invited_agent"]),
    )
    assert resp.status_code == 200, resp.text
    assert await steps() == [("Answer the agent's commission proposal", "you")]

    resp = await client.post(
        f"/deals/{ctx['deal_id']}/agent-negotiation/club-respond",
        json={"agreement": "AGREED"}, headers=_headers(ctx["buyer"]),
    )
    assert resp.status_code == 200, resp.text
    assert await steps() == [("Move the deal on to personal terms", "either")]


@pytest.mark.asyncio
async def test_deadline_day_and_lite_wait_for_the_agent_too(client: AsyncClient, db):
    """They said "Your move" while the agent had yet to propose."""
    ctx = await _setup_invited_deal(client, db)
    buyer = _headers(ctx["buyer"])

    async def seen():
        view = (await client.get("/deadline", headers=buyer)).json()
        [item] = [i for i in view["items"] if i["id"] == ctx["deal_id"]]
        lite = (await client.get(f"/lite/deals/{ctx['deal_id']}/progress", headers=buyer)).json()
        [now] = [s for s in lite["steps"] if s["state"] == "current"]
        return item["needs_you"], item["next_step"]["owner"], view["counts"]["needs_you"], now["hint"]

    assert await seen() == (False, "agent", 0, "Waiting for the agent")
    url = f"/deals/{ctx['deal_id']}/agent-negotiation"
    resp = await client.patch(f"{url}/terms", json={"commission_pct": 0.05, "commission_payer": "BUYER"},
                              headers=_headers(ctx["invited_agent"]))
    assert resp.status_code == 200, resp.text
    assert await seen() == (True, "you", 1, "Answer the agent's commission proposal")
    # The club counters: the agent's move again.
    resp = await client.post(f"{url}/club-counter", json={"commission_pct": 0.03, "commission_payer": "BUYER"}, headers=buyer)
    assert resp.status_code == 200, resp.text
    assert await seen() == (False, "agent", 0, "Waiting for the agent")


@pytest.mark.parametrize("neg,step", [
    (None, ("Propose the commission terms", "agent")),
    (dict(commission_pct=0.05, proposed_by="AGENT"), ("Answer the agent's commission proposal", "you")),
    (dict(commission_pct=0.05, proposed_by="BUYER"), ("Answer the buying club's commission counter", "agent")),
    (dict(commission_pct=0.05, proposed_by="BUYER", club_agreement="AGREED"), ("Move the deal on to personal terms", "either")),
])
def test_the_commission_step_and_whose_move_agree(neg, step):
    buyer = uuid.uuid4()
    deal = SimpleNamespace(
        status=DealStatus.IN_PROGRESS, stage=DealStage.AGENT_NEGOTIATION, buyer_club_id=buyer, seller_club_id=uuid.uuid4(),
        agent_negotiation=neg and SimpleNamespace(**{"commission_amount": None, "club_agreement": "PENDING", **neg}))
    [s] = deal_steps(deal, buyer)
    assert (s["label"], s["owner"]) == step
    assert (compute_deal_whose_move(deal, buyer) == WhoseMove.YOUR) == (step[1] in ("you", "either"))
    # The seller hears the same thing in every round (ADR 0012), and never has a move.
    [s] = deal_steps(deal, deal.seller_club_id)
    assert (s["label"], s["owner"]) == ("Agree the commission with the agent", "them")
    assert compute_deal_whose_move(deal, deal.seller_club_id) == WhoseMove.NEITHER


@pytest.mark.parametrize("by,agent,step", [
    ("PLAYER", uuid.uuid4(), ("Answer the player's terms", "you")),
    ("BUYER", uuid.uuid4(), ("Get the player's answer on the proposed terms", "agent")),
])
def test_the_personal_terms_step_and_whose_move_agree(by, agent, step):
    buyer = uuid.uuid4()
    deal = SimpleNamespace(
        status=DealStatus.IN_PROGRESS, stage=DealStage.PERSONAL_TERMS, buyer_club_id=buyer, seller_club_id=uuid.uuid4(),
        commission_agent_id=agent, player_profile=None,
        personal_terms=SimpleNamespace(player_consent="PENDING", proposed_by=by, agent_id=agent))
    [s] = deal_steps(deal, buyer)
    assert (s["label"], s["owner"]) == step
    assert (compute_deal_whose_move(deal, buyer) == WhoseMove.YOUR) == (step[1] == "you")
