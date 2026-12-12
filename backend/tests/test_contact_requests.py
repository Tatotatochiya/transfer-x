"""The marketing page's contact form (feature_spec/marketing-page §9): a
public endpoint that stores a demo booking or a message, quietly drops bots,
limits by visitor and emails the team."""
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.config import settings
from app.marketing import rate_limit

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def fresh_limits():
    rate_limit.reset()
    yield
    rate_limit.reset()


def _demo(**over) -> dict:
    return {"kind": "DEMO", "name": "Sam Example", "email": "Sam@Club-Example.com", "organisation": "Meridian FC",
            "role": "Sporting director", "message": "Our recruitment flow", "website": "", **over}


async def _rows(db):
    from app.marketing.models import ContactRequest

    db.expire_all()
    return (await db.execute(select(ContactRequest))).scalars().all()


async def test_a_demo_request_is_stored_and_the_team_emailed(client: AsyncClient, db, monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "contact_requests_to", "team@transferex.example")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example")
    monkeypatch.setattr("app.notifications.email._send_sync", lambda to, subject, body: sent.append((to, subject, body)))

    r = await client.post("/public/contact-requests", json=_demo(message="<script>x</script>"))
    assert r.status_code == 201 and r.json() == {"ok": True}  # nothing stored is echoed
    [row] = await _rows(db)
    assert (row.kind.value, row.email, row.organisation, row.role) == ("DEMO", "sam@club-example.com", "Meridian FC", "Sporting director")
    assert len(row.ip_hash) == 32
    import asyncio
    for _ in range(20):
        if sent:
            break
        await asyncio.sleep(0.05)
    [(to, subject, body)] = sent
    assert to == "team@transferex.example" and subject == "New demo request: Meridian FC"
    assert "&lt;script&gt;" in body and "<script>" not in body


async def test_a_message_needs_no_role(client: AsyncClient, db):
    r = await client.post("/public/contact-requests", json=_demo(kind="CONTACT", role=None, message="A question"))
    assert r.status_code == 201
    assert (await _rows(db))[0].role is None


@pytest.mark.parametrize("over, field", [
    ({"role": None}, "role"),                                   # a demo needs a role
    ({"kind": "CONTACT", "role": None, "message": ""}, "message"),  # a message needs a message
    ({"email": "not-an-email"}, "email"),
    ({"message": "x" * 2001}, "message"),
    ({"role": "Chairman"}, "role"),                             # one of the six
    ({"name": "Sam\x07"}, "name"),                              # control characters
])
async def test_invalid_requests_are_refused_per_field(client: AsyncClient, db, over, field):
    r = await client.post("/public/contact-requests", json=_demo(**over))
    assert r.status_code == 422, r.text
    assert any(e["loc"][-1] == field or field in e["loc"] for e in r.json()["detail"]), r.json()
    assert await _rows(db) == []


async def test_the_honeypot_says_thanks_and_keeps_nothing(client: AsyncClient, db):
    r = await client.post("/public/contact-requests", json=_demo(website="http://spam.example"))
    assert r.status_code == 201 and r.json() == {"ok": True}
    assert await _rows(db) == []


async def test_five_an_hour_per_visitor_counted_by_real_ip(client: AsyncClient, db, monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hops", 1)
    one = {"X-Forwarded-For": "203.0.113.7"}
    for i in range(5):
        assert (await client.post("/public/contact-requests", json=_demo(email=f"a{i}@x.example"), headers=one)).status_code == 201
    over = await client.post("/public/contact-requests", json=_demo(email="a6@x.example"), headers=one)
    assert over.status_code == 429 and over.json() == {"detail": "Too many requests"}
    # Behind the proxy, another visitor isn't caught by the first one's limit.
    other = await client.post("/public/contact-requests", json=_demo(email="b@x.example"), headers={"X-Forwarded-For": "198.51.100.9"})
    assert other.status_code == 201
    assert len(await _rows(db)) == 6


# ── Admin list (§9.3) and retention (§9.4a) ──────────────────────────────────


async def _superuser(client: AsyncClient, db) -> dict:
    from app.auth.models import User
    from tests.conftest import _register

    tokens = await _register(client, "cr_admin@test.com", club_name="CR Admin FC")
    user = (await db.execute(select(User).where(User.email == "cr_admin@test.com"))).scalar_one()
    user.is_superuser = True
    await db.commit()
    return tokens


@pytest.mark.asyncio
async def test_only_superusers_see_the_requests_and_mark_them_handled(client: AsyncClient, db):
    from tests.conftest import _auth_headers, _register

    assert (await client.post("/public/contact-requests", json=_demo())).status_code == 201
    club = _auth_headers(await _register(client, "cr_club@test.com", club_name="CR Club FC"))
    assert (await client.get("/admin/contact-requests", headers=club)).status_code == 403

    admin = _auth_headers(await _superuser(client, db))
    page = (await client.get("/admin/contact-requests?handled=false", headers=admin)).json()
    assert page["total"] == 1 and page["page"] == 1
    item = page["items"][0]
    assert item["organisation"] == "Meridian FC" and item["handled_at"] is None
    assert "ip_hash" not in item

    rid = item["id"]
    assert (await client.post(f"/admin/contact-requests/{rid}/handled", headers=club)).status_code == 403
    done = await client.post(f"/admin/contact-requests/{rid}/handled", headers=admin)
    assert done.status_code == 200 and done.json()["handled_at"] is not None
    row = (await _rows(db))[0]
    assert row.handled_by_user_id is not None

    assert (await client.get("/admin/contact-requests?handled=false", headers=admin)).json()["total"] == 0
    assert (await client.get("/admin/contact-requests?handled=true", headers=admin)).json()["total"] == 1
    missing = await client.post("/admin/contact-requests/00000000-0000-0000-0000-000000000000/handled", headers=admin)
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_requests_older_than_a_year_are_purged(client: AsyncClient, db):
    from datetime import datetime, timedelta, timezone

    from app.marketing.service import purge_old

    for email in ("old@x.example", "recent@x.example"):
        assert (await client.post("/public/contact-requests", json=_demo(email=email))).status_code == 201
    now = datetime.now(timezone.utc)
    for row in await _rows(db):
        row.created_at = now - timedelta(days=366 if row.email.startswith("old") else 364)
    await db.commit()
    assert await purge_old(db, now) == 1
    await db.commit()
    assert [r.email for r in await _rows(db)] == ["recent@x.example"]
