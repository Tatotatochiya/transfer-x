"""TX-01: a fee the clubs agreed to keep undisclosed (D1) stays undisclosed
everywhere a completed deal's fee is read, not only on /transfers: the
player's last fee, the deal summary on his page, AI comparables, the
analyst's recent transfers and the valuation model's comparables. The two
clubs still see it."""
import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from tests.conftest import _auth_headers, _register
from tests.test_capabilities import _give_budget
from tests.test_deals import _create_deal_via_offer, _make_superuser

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def secret(client: AsyncClient, db) -> dict:
    """Two completed deals between the same clubs: £10m disclosed, £40m undisclosed."""
    buyer = await _register(client, "tx01_b@test.com", club_name="TX01 Buyer FC")
    seller = await _register(client, "tx01_s@test.com", club_name="TX01 Seller FC")
    outsider = await _register(client, "tx01_o@test.com", club_name="TX01 Outsider FC")
    await _give_budget(db)
    public = await _create_deal_via_offer(client, buyer, seller, db, fee=10_000_000)
    hidden = await _create_deal_via_offer(client, buyer, seller, db, fee=40_000_000)
    r = await client.patch(f"/deals/{hidden['id']}/fee-visibility", json={"fee_undisclosed": True},
                           headers=_auth_headers(buyer))
    assert r.status_code == 200, r.text
    await _make_superuser(db)  # everyone, just to complete the deals
    for d in (public, hidden):
        assert (await client.post(f"/deals/{d['id']}/staff/complete", headers=_auth_headers(seller))).status_code == 200
    from app.auth.models import User

    for user in (await db.execute(select(User))).scalars():
        user.is_superuser = False
    await db.commit()
    return {"buyer": buyer, "seller": seller, "outsider": outsider, "public": public, "hidden": hidden}


async def test_the_players_last_fee_isnt_the_undisclosed_one_nor_an_older_one(client: AsyncClient, db, secret):
    from app.players.last_fee import last_transfer_fees
    from app.players.models import PlayerTransfer

    hidden_player = uuid.UUID(secret["hidden"]["player_id"])
    public_player = uuid.UUID(secret["public"]["player_id"])
    # An older, publicly reported fee he has since moved on from.
    db.add(PlayerTransfer(player_id=hidden_player, vendor="api-football", transfer_date=date(2022, 7, 1),
                          transfer_type="Transfer", fee_display="€ 5M", team_out_name="Ajax", team_in_name="TX01 Seller FC"))
    await db.commit()

    fees = await last_transfer_fees(db, [hidden_player, public_player])
    assert hidden_player not in fees
    assert fees[public_player]["fee_gbp"] == 10_000_000

    # The ledger is what clubs and visitors read.
    ledger = (await client.get(f"/players/market/{hidden_player}/ledger", headers=_auth_headers(secret["outsider"]))).json()
    assert ledger["last_transfer"] is None

    # A fee reported publicly after the move is public already, so it shows.
    db.add(PlayerTransfer(player_id=hidden_player, vendor="api-football",
                          transfer_date=date.today().replace(year=date.today().year + 1),
                          transfer_type="Transfer", fee_display="€ 60M", team_out_name="TX01 Buyer FC", team_in_name="Ajax"))
    await db.commit()
    assert (await last_transfer_fees(db, [hidden_player]))[hidden_player]["source"] == "API-Football"


async def test_the_deal_summary_on_his_page_hides_the_fee_from_other_clubs_only(client: AsyncClient, db, secret):
    pid = secret["hidden"]["player_id"]
    other = (await client.get(f"/players/market/{pid}", headers=_auth_headers(secret["outsider"]))).json()["active_deal"]
    assert other["status"] == "COMPLETED"
    assert other["agreed_fee"] is None and other["fee_undisclosed"] is True
    assert other["buyer_club"]["name"] == "TX01 Buyer FC"  # the move itself is public

    own = (await client.get(f"/players/market/{pid}", headers=_auth_headers(secret["buyer"]))).json()["active_deal"]
    assert Decimal(str(own["agreed_fee"])) == Decimal("40000000")

    disclosed = (await client.get(f"/players/market/{secret['public']['player_id']}",
                                  headers=_auth_headers(secret["outsider"]))).json()["active_deal"]
    assert Decimal(str(disclosed["agreed_fee"])) == Decimal("10000000")


async def test_ai_comparables_leave_it_out(db, secret):
    from app.ai.assist import _comparables
    from app.players.models import Player

    probe = Player(name="TX01 Probe", position="MID", age=24)
    db.add(probe)
    for key in ("public", "hidden"):
        row = await db.get(Player, uuid.UUID(secret[key]["player_id"]))
        row.position, row.age = "MID", 24
    await db.commit()
    comps = await _comparables(db, {"position": "MID", "age": 24}, probe.id)
    assert [c["fee"] for c in comps] == [10_000_000]


async def test_the_analysts_recent_transfers_show_it_to_the_two_clubs_only(db, secret):
    from app.ai.analyst.tools import Ctx, run_tool
    from app.auth.models import User
    from app.clubs.models import Club

    async def rows_for(email):
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        club = (await db.execute(select(Club).where(Club.user_id == user.id))).scalar_one()
        result = await run_tool(Ctx(db=db, club=club, user=user), "recent_transfers", {})
        return {r["player_id"]: r for r in result.rows if r["source"] == "TransferEx"}

    outsider = await rows_for("tx01_o@test.com")
    hidden = outsider[secret["hidden"]["player_id"]]
    assert hidden["fee"] is None and hidden["fee_reported"] == "Undisclosed"
    assert outsider[secret["public"]["player_id"]]["fee"] == 10_000_000

    buyer = await rows_for("tx01_b@test.com")
    assert buyer[secret["hidden"]["player_id"]]["fee"] == 40_000_000


async def test_the_valuation_models_comparables_leave_it_out(db, secret, monkeypatch):
    """Which TransferEx moves reach the model as comparables. (Each one then
    needs seasons of stats to become a CompRecord; recording the players it
    considers is enough here.)"""
    from app.valuation import features_v2

    considered = set()

    def spy(player, on, today):
        considered.add(str(player.id))
        return None  # stop there

    monkeypatch.setattr(features_v2, "_age_at", spy)
    await features_v2.build_comparables_index(db)
    assert secret["public"]["player_id"] in considered
    assert secret["hidden"]["player_id"] not in considered
