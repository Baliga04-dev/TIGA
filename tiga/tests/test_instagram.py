from datetime import datetime, timedelta, timezone

import pytest

import instagram
import marketing
import services
from instagram import InstagramError

NOON = datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc)


@pytest.fixture
def store():
    return services.get_store()


def shop(store, n=1, **kw):
    fields = {"key": f"osm:node/{n}", "source": "osm", "name": f"Corner Cafe {n}", "category": "cafe", "address": "Indiranagar",
              "website": f"https://corner{n}.in", **kw}
    return store.upsert_prospect(fields)[0]


def add(store, p, **kw):
    return instagram.add(store, p["id"], **{"handle": f"corner.{p['id']}", "finding": "The site does not open.",
                                            "page": p["website"], "text": "Hi! Your site does not open.", **kw})


def test_a_sent_message_is_recorded_and_counted_and_can_be_undone(store):
    dm = add(store, shop(store))
    assert instagram.shops(store)[0]["profile_url"] == f"https://www.instagram.com/{dm['handle']}/"
    instagram.mark(store, dm["id"], "sent", NOON)
    contact = store.find_contact(prospect_id=dm["prospect_id"])
    assert [(t["channel"], t["direction"]) for t in store.list_touches(contact["id"])] == [("instagram", "out")]
    got = instagram.summary(store, NOON)
    assert (got["sent"], got["sent_today"], got["replies"]) == (1, 1, 0)
    with pytest.raises(InstagramError, match="already sent"):
        instagram.reword(store, dm["id"], "Other words")
    instagram.mark(store, dm["id"], "ready", NOON)
    assert instagram.summary(store, NOON)["sent"] == 0 and store.list_touches(contact["id"]) == []


def test_an_answer_counts_once_and_a_no_is_kept_for_good(store):
    dm = add(store, shop(store))
    with pytest.raises(InstagramError, match="sent first"):
        instagram.mark(store, dm["id"], "replied", NOON)
    instagram.mark(store, dm["id"], "sent", NOON)
    instagram.mark(store, dm["id"], "replied", NOON)
    out = instagram.mark(store, dm["id"], "declined", NOON + timedelta(days=1))
    assert out["answered_at"] == marketing._iso(NOON) and store.get_contact(out["contact_id"])["dnc"]
    assert instagram.summary(store, NOON)["replies"] == 1
    channel = next(c for c in marketing.weekly_report(store, NOON.date())["channels"] if c["id"] == "instagram")
    assert (channel["attempts"], channel["results"]) == (1, 1)
    with pytest.raises(InstagramError):
        instagram.mark(store, dm["id"], "ready", NOON)


def test_a_shop_is_asked_one_way_and_once(store):
    mailed = shop(store, 1)
    store.update_prospect(mailed["id"], outreach_id=7)
    with pytest.raises(InstagramError, match="already has a mail"):
        add(store, mailed)
    with pytest.raises(InstagramError, match="chain"):
        add(store, shop(store, 2, name="Domino's Pizza"))
    add(store, shop(store, 3), handle="same")
    with pytest.raises(InstagramError, match="already in the test"):
        add(store, shop(store, 4), handle="Same")


def test_the_verdict_comes_two_weeks_after_the_twentieth_message(store):
    for n in range(instagram.SIZE):
        instagram.mark(store, add(store, shop(store, n))["id"], "sent", NOON + timedelta(days=n // 5))
    for i in range(10):
        store.add_outreach(f"m{i}@x.in", "s", "b", status="sent", sent_at=NOON.isoformat())
    instagram.mark(store, store.list_dms()[0]["id"], "interested", NOON + timedelta(days=4))
    early = instagram.summary(store, NOON + timedelta(days=10))
    assert early["decide_on"] == "2027-01-15" and early["verdict"] == ""
    late = instagram.summary(store, NOON + timedelta(days=18))
    assert late["verdict"] == "1 of 20 answered on Instagram and 0 of 10 by mail. Instagram did better, so another twenty is worth it."


def test_erasing_someone_takes_their_message_too(store):
    dm = add(store, shop(store, email="ravi@corner.in"))
    marketing.erase_person(store, "ravi@corner.in")
    assert store.list_dms() == [] and dm["id"]


def test_over_http(client):
    store = services.get_store()
    dm = add(store, shop(store))
    out = client.post(f"/api/marketing/instagram/{dm['id']}/message", json={"text": " My own words "}).json()
    assert out["items"][0]["message"] == "My own words" and out["items"][0]["name"] == "Corner Cafe 1"
    assert client.post(f"/api/marketing/instagram/{dm['id']}/outcome", json={"outcome": "sent"}).json()["summary"]["sent"] == 1
    bad = client.post("/api/marketing/instagram/99/outcome", json={"outcome": "sent"}).json()
    assert bad["ok"] is False and "isn't in the test" in bad["error"]
    assert client.get("/api/marketing/instagram").json()["items"][0]["status"] == "sent"
