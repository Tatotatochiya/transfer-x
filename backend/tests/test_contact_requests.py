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
