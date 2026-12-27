import asyncio
import json

import pytest

import config
import nera
import services
from nera import Nera, objections
from sitefacts import Fact, Look

HOURS = Fact("hours", 'Your website lists the opening hours for Tuesday to Thursday as "11:00 PM - 08:30 PM", so the AM and '
                      "PM look mixed up.", "11:00 PM - 08:30 PM")
OLD = Fact("old_year", "The bottom of your website still says 2021.", "© 2021")
GOOD = {"subject": "Your website says you open at 11 PM",
        "body": 'Your website lists Tuesday to Thursday as "11:00 PM - 08:30 PM", so the AM and PM look mixed up. Anyone '
                "checking before lunch could think you're closed.\n\nI'm Asha, a web developer in Bengaluru, and I can fix "
                "that. Shall I send you a one-page plan? Just reply yes."}


def answers(*texts):
    left, asked = list(texts), []

    def complete(system, user):
        asked.append(user)
        out = left.pop(0)
        if isinstance(out, Exception):
            raise out
        return out if isinstance(out, str) else json.dumps(out)

    complete.asked = asked
    return complete


def draft(website="https://shop.example", problems=("outdated",), body="Hello,\n\nOld words.\n\nThanks,\nAsha Rao", n=1, **kw):
    store = services.get_store()
    prospect, _ = store.upsert_prospect({"key": f"k{n}", "source": "osm", "name": "Burger Place", "category": "restaurant",
                                         "website": website, "problems": list(problems), "status": "ready"})
    row = store.add_outreach(f"owner{n}@shop.example", "Old subject", body, company="Burger Place", **kw)
    store.update_prospect(prospect["id"], outreach_id=row["id"], status="drafted")
    return row["id"]


def editor(complete=None, seen=Look(opened=True, facts=[HOURS, OLD])):
    async def look(url, **kw):
        if callable(seen):
            seen()
            return Look(opened=True, facts=[HOURS])
        return seen

    return Nera(services.get_store(), look=look, complete=complete, year=2026, sender_name="Asha Rao",
                portfolio_url="https://asha.example")


def row(outreach_id):
    return services.get_store().get_outreach(outreach_id)


def test_a_draft_is_rewritten_around_what_the_site_shows_and_stays_a_draft():
    did, complete = draft(), answers(GOOD)
    asyncio.run(editor(complete).edit(did))
    now = row(did)
    assert now["status"] == "drafted" and now["edited_by"] == "nera" and now["subject"] == GOOD["subject"]
    assert now["body"] == f"Hi Burger Place team,\n\n{GOOD['body']}\n\nThanks,\nAsha Rao\nWeb developer, Bengaluru\nhttps://asha.example"
    assert "11:00 PM - 08:30 PM" in now["edit_note"] and "11:00 PM - 08:30 PM" in complete.asked[0]


@pytest.mark.parametrize("change, why", [
    ({"body": GOOD["body"].replace("11:00 PM - 08:30 PM", "10 PM - 9 PM")}, "not a quote"),
    ({"body": GOOD["body"].replace("Anyone", "In 2014 anyone")}, "number 2014"),
    ({"body": "I hope this finds you well. " + GOOD["body"]}, "sales phrase"),
    ({"body": "I visited your shop last week. " + GOOD["body"]}, "isn't true"),
    ({"body": GOOD["body"].replace(". Anyone", " — anyone")}, "dashes"),
    ({"body": GOOD["body"] + " https://x.example"}, "no greeting"),
    ({"body": "Your hours look wrong. Fix them?"}, "words"),
    ({"subject": "Re: your site"}, "subject"),
    ({"body": GOOD["body"].replace("I'm Asha, a", "I'm a")}, "say who is writing"),
])
def test_what_nera_refuses(change, why):
    text = {**GOOD, **change}
    assert any(why in o for o in objections(text["subject"], text["body"], [HOURS], "Asha")), change


def test_a_good_mail_has_no_objections():
    assert objections(GOOD["subject"], GOOD["body"], [HOURS], "Asha") == []


def test_a_refused_version_is_sent_back_once_with_the_reason():
    did = draft()
    complete = answers({**GOOD, "body": "I love your burgers. " + GOOD["body"]}, GOOD)
    asyncio.run(editor(complete).edit(did))
    assert "I love" in complete.asked[1] and row(did)["subject"] == GOOD["subject"]


def test_two_refusals_fall_back_to_the_plain_facts():
    did = draft()
    asyncio.run(editor(answers("not json", "still not json")).edit(did))
    assert HOURS.say in row(did)["body"] and "Just reply yes." in row(did)["body"]


@pytest.mark.parametrize("fact", [HOURS, OLD, Fact("no_website", "I couldn't find a website for Burger Place, so people looking "
                                                   "for your menu and timings land on a delivery app instead.", "Burger Place")])
def test_the_plain_version_passes_its_own_rules(fact):
    text = nera.plain_version([fact], "Asha")
    assert objections(text["subject"], text["body"], [fact], "Asha") == []


def test_a_shop_without_a_website_keeps_its_demo_and_only_one_link():
    demo = "Here's a demo I built for a restaurant, to show what I mean: https://asha.example/demos/table/"
    did = draft(website="", problems=["no_website"], body=f"Hello,\n\nOld words.\n\n{demo}\n\nThanks,\nAsha Rao")
    asyncio.run(editor().edit(did))
    assert demo in row(did)["body"] and row(did)["body"].count("https://") == 1


def test_nothing_wrong_on_the_site_leaves_the_words_and_warns_the_owner():
    did = draft()
    asyncio.run(editor(answers(), Look(opened=True)).edit(did))
    now = row(did)
    assert now["subject"] == "Old subject" and nera.NOTHING_WRONG in now["warnings"] and now["edited_by"] == "nera"


def test_a_web_address_that_is_for_sale_warns_the_owner_and_keeps_the_words():
    did = draft()
    asyncio.run(editor(answers(), Look(opened=True, for_sale=True)).edit(did))
    assert nera.FOR_SALE in row(did)["warnings"] and "Old words." in row(did)["body"]


def test_a_site_that_would_not_open_is_reported_not_guessed_at():
    did = draft()
    asyncio.run(editor(answers(), Look()).edit(did))
    assert row(did)["subject"] == "Old subject" and "not checked" in row(did)["warnings"]


@pytest.mark.parametrize("status", ["approved", "rejected"])
def test_a_decision_made_while_nera_was_writing_wins(status):
    did = draft()
    decide = lambda: services.get_store().update_outreach(did, status=status)   # noqa: E731
    asyncio.run(editor(answers(GOOD), decide).edit(did))
    assert row(did)["subject"] == "Old subject" and row(did)["status"] == status


def test_nera_skips_follow_ups_answers_and_the_owners_own_mails():
    store = services.get_store()
    first = draft()
    store.update_outreach(first, status="sent")
    draft(n=2, parent_id=first, followup_n=1)
    draft(n=3, parent_id=first)
    edited = draft(n=4)
    store.update_outreach(edited, edited_by="owner")
    store.add_outreach("typed@shop.example", "Mine", "Typed by the owner")
    out = asyncio.run(editor(answers()).tick())
    assert out == {"read": 0, "waiting": 0, "error": ""}


def test_a_round_reads_a_few_newest_first_and_stops_at_the_ai_limit():
    ids = [draft(n=n) for n in range(1, 5)]
    out = asyncio.run(editor(answers(GOOD, RuntimeError("daily AI limit"))).tick(limit=3))
    assert out["read"] == 1 and out["waiting"] == 3 and "limit" in out["error"]
    assert row(ids[-1])["edited_by"] == "nera" and row(ids[-2])["edited_by"] == ""
    assert asyncio.run(editor().tick(limit=3))["read"] == 3   # the next round carries on


# --- through the app ---------------------------------------------------------------------------------------
def test_the_owners_edit_is_kept_from_nera_and_the_address_can_change(client):
    did = draft()
    out = client.patch(f"/api/outreach/{did}", json={"email": "Office@Shop.example"}).json()
    assert out["draft"]["email"] == "office@shop.example" and "owner1@shop.example" in out["draft"]["source_note"]
    assert client.get("/api/nera").json()["waiting"] == 1   # only the address changed: the words are still to be read
    client.patch(f"/api/outreach/{did}", json={"body": "My own words"})
    assert row(did)["edited_by"] == "owner" and client.get("/api/nera").json()["waiting"] == 0


def test_a_new_address_goes_through_the_same_checks(client):
    did, other = draft(), draft(n=2)
    services.get_store().suppress("stop@shop.example", reason="asked")
    for email, why in (("not-an-address", "not an email"), ("stop@shop.example", "suppressed"),
                       ("owner2@shop.example", "already has a mail")):
        out = client.patch(f"/api/outreach/{did}", json={"email": email}).json()
        assert out["ok"] is False and why in out["error"]
    client.post(f"/api/outreach/{other}/approve")
    assert client.patch(f"/api/outreach/{other}", json={"email": "new@shop.example"}).json()["ok"] is False


def test_run_now_never_approves_or_sends(client, monkeypatch):
    did = draft(website="", problems=["no_website"])
    monkeypatch.setattr(config, "SENDER_NAME", "Asha Rao")
    out = client.post("/api/nera/run").json()
    assert out["read"] == 1 and out["waiting"] == 0
    assert row(did)["status"] == "drafted" and not row(did)["sent_at"]


def test_the_analyst_hands_each_new_draft_to_nera(monkeypatch):
    import sitefacts

    async def look(url, **kw):
        return Look(opened=True, facts=[OLD])

    monkeypatch.setattr(sitefacts, "look", look)
    monkeypatch.setattr(config, "SENDER_NAME", "Asha Rao")
    prospect, _ = services.get_store().upsert_prospect({
        "key": "k", "source": "osm", "name": "Burger Place", "category": "cafe", "website": "https://shop.example",
        "problems": ["outdated"], "status": "needs_contact"})
    out = asyncio.run(services.get_analyst().draft_for(prospect["id"], email="owner@shop.example"))
    assert out["edited_by"] == "nera" and "2021" in out["body"] and out["status"] == "drafted"
