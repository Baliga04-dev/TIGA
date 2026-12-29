from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import pytest

import marketing
from store import Store

IST = timezone(timedelta(hours=5, minutes=30))
NOON = datetime(2026, 10, 27, 12, 0, tzinfo=IST)          # a Tuesday, inside shop hours
EVENING = datetime(2026, 10, 27, 20, 30, tzinfo=IST)      # after 7pm, before 9pm
LATE = datetime(2026, 10, 27, 22, 0, tzinfo=IST)


@pytest.fixture
def store():
    return Store(":memory:")


def contact(store, **kw):
    data = {"name": "Ramesh Kumar", "business": "Sri Ganesh Bakery", "phone": "98450 31762", "source": "map",
            "source_detail": "OpenStreetMap listing", **kw}
    return marketing.add_contact(store, data)


# --- the ledger ---------------------------------------------------------------------------------
def test_phone_numbers_are_normalised_to_wa_me_form(store):
    assert contact(store, phone="098450 31762")["phone"] == "919845031762"
    assert contact(store, name="B", phone="+91 80 4127 3906")["phone"] == "918041273906"


def test_a_contact_needs_a_name_and_a_known_source(store):
    with pytest.raises(marketing.MarketingError):
        marketing.add_contact(store, {"name": " ", "source": "warm"})
    with pytest.raises(marketing.MarketingError):
        marketing.add_contact(store, {"name": "X", "source": "scraped"})


def test_do_not_contact_survives_deleting_and_adding_the_number_again(store):
    c = contact(store)
    marketing.do_not_contact(store, c["id"], "asked at the shop", NOON)
    marketing.delete_contact(store, c["id"])
    again = contact(store)
    assert again["dnc"] and not marketing.can_contact(store, again["id"], "whatsapp", NOON)["ok"]


# --- the gate -----------------------------------------------------------------------------------
def test_a_number_from_the_map_needs_permission_before_whatsapp(store):
    c = contact(store)
    gate = marketing.can_contact(store, c["id"], "whatsapp", NOON)
    assert not gate["ok"] and "permission" in gate["reason"]
    marketing.give_consent(store, c["id"], "whatsapp", "asked in person", NOON, notice=True)
    assert marketing.can_contact(store, c["id"], "whatsapp", NOON)["ok"]


def test_people_the_owner_knows_need_no_recorded_permission(store):
    friend = contact(store, name="Kavya", business="", source="warm", source_detail="college friend")
    assert marketing.can_contact(store, friend["id"], "whatsapp", NOON)["ok"]


def test_shops_only_between_ten_and_seven_friends_until_nine(store):
    shop = contact(store)
    marketing.give_consent(store, shop["id"], "whatsapp", "asked in person", NOON)
    friend = contact(store, name="Kavya", phone="99001 27458", source="warm")
    gate = marketing.can_contact(store, shop["id"], "whatsapp", EVENING)
    assert not gate["ok"] and "10am" in gate["reason"]
    assert marketing.can_contact(store, friend["id"], "whatsapp", EVENING)["ok"]
    assert not marketing.can_contact(store, friend["id"], "whatsapp", LATE)["ok"]


def test_two_unanswered_messages_in_thirty_days_is_the_limit(store):
    c = contact(store, source="warm")
    for days in (5, 2):
        marketing.record_touch(store, c["id"], channel="whatsapp", direction="out", kind="message", now=NOON - timedelta(days=days))
    gate = marketing.can_contact(store, c["id"], "whatsapp", NOON)
    assert not gate["ok"] and "without a reply" in gate["reason"]
    assert marketing.can_contact(store, c["id"], "whatsapp", NOON + timedelta(days=26))["ok"]   # the older one aged out
    marketing.record_touch(store, c["id"], channel="whatsapp", direction="in", kind="message", now=NOON)
    assert marketing.can_contact(store, c["id"], "whatsapp", NOON + timedelta(hours=1))["ok"]


def test_email_needs_permission_unless_the_owner_published_the_address(store):
    listed = contact(store, email="hello@sriganesh.in", owner_published=True)
    found = contact(store, name="Other", phone="99001 27458", email="owner@gmail.com")
    assert marketing.can_contact(store, listed["id"], "email", NOON)["ok"]
    assert not marketing.can_contact(store, found["id"], "email", NOON)["ok"]


def test_do_not_contact_closes_every_channel(store):
    c = contact(store, source="warm")
    marketing.do_not_contact(store, c["id"], "said no", NOON)
    for channel in ("whatsapp", "call", "email"):
        gate = marketing.can_contact(store, c["id"], channel, NOON)
        assert not gate["ok"] and "not to be contacted" in gate["reason"]


def test_whatsapp_links_exist_only_when_the_gate_allows(store):
    c = contact(store)
    assert not marketing.whatsapp_link(store, c["id"], "Hello", NOON)["ok"]
    marketing.give_consent(store, c["id"], "whatsapp", "asked in person", NOON)
    link = marketing.whatsapp_link(store, c["id"], "Hello & welcome", NOON)
    assert link["ok"] and link["url"].startswith("https://wa.me/919845031762?text=")
    assert unquote(link["url"].split("text=")[1]) == "Hello & welcome"


def test_an_outbound_touch_the_gate_refuses_is_not_recorded(store):
    c = contact(store)
    with pytest.raises(marketing.MarketingError):
        marketing.record_touch(store, c["id"], channel="whatsapp", direction="out", kind="message", now=NOON)
    assert store.list_touches(c["id"]) == []


# --- visits, inbound ------------------------------------------------------------------------------
def prospect(store, n=1, lat=12.9300, lon=77.5830, **kw):
    row, _ = store.upsert_prospect({"key": f"osm:node/{n}", "source": "osm", "name": f"Shop {n}", "category": "bakery",
                                    "phone": "", "status": "no_contact", "lat": lat, "lon": lon, **kw})
    return row


def test_a_visit_creates_the_contact_and_records_what_was_agreed(store):
    p = prospect(store)
    c = marketing.log_visit(store, p["id"], outcome="interested", name="Suresh", phone="98860 44217",
                            consent=["whatsapp"], notice=True, note="wants a menu page", dnc=False, now=NOON)
    assert c["source"] == "walk_in" and c["prospect_id"] == p["id"] and c["business"] == "Shop 1"
    assert c["consent"]["whatsapp"]["how"] == "asked in person" and c["notice_at"]
    assert [t["outcome"] for t in store.list_touches(c["id"])] == ["interested"]
    again = marketing.log_visit(store, p["id"], outcome="come_back", name="", phone="", consent=[], notice=False,
                                note="", dnc=False, now=NOON + timedelta(days=3))
    assert again["id"] == c["id"] and len(store.list_touches(c["id"])) == 2


def test_a_visit_where_they_said_no_marks_do_not_contact(store):
    p = prospect(store)
    c = marketing.log_visit(store, p["id"], outcome="not_interested", name="", phone="98860 44217", consent=[],
                            notice=False, note="", dnc=True, now=NOON)
    assert c["dnc"] and store.is_suppressed("tel:+919886044217")


def test_a_message_with_a_reference_code_records_permission(store):
    p = prospect(store, n=42)
    c = marketing.inbound(store, f"Ref T{p['id']}", name="Latha", phone="97411 50382", note="saw the sheet", now=NOON)
    assert c["source"] == "inbound" and c["prospect_id"] == p["id"]
    assert c["consent"]["whatsapp"]["how"] == "messaged first"
    with pytest.raises(marketing.MarketingError):
        marketing.inbound(store, "T99999", name="", phone="97411 50382", note="", now=NOON)


# --- walk-in routes ---------------------------------------------------------------------------------
def test_a_route_lists_nearby_shops_in_walking_order(store):
    centre = marketing.LOCALITIES["Jayanagar"]
    far = prospect(store, n=1, lat=centre[0] + 0.006, lon=centre[1])          # about 670 m north
    near = prospect(store, n=2, lat=centre[0] + 0.002, lon=centre[1])         # about 220 m
    prospect(store, n=3, lat=centre[0] + 0.1, lon=centre[1])                  # 11 km away
    prospect(store, n=4, lat=centre[0], lon=centre[1] + 0.001, status="disqualified")
    said_no = prospect(store, n=5, lat=centre[0] - 0.001, lon=centre[1])
    marketing.log_visit(store, said_no["id"], outcome="not_interested", name="", phone="", consent=[], notice=False,
                        note="", dnc=True, now=NOON)
    visited = prospect(store, n=6, lat=centre[0] - 0.002, lon=centre[1])
    marketing.log_visit(store, visited["id"], outcome="not_met", name="", phone="", consent=[], notice=False,
                        note="", dnc=False, now=NOON - timedelta(days=10))
    prospect(store, n=7, lat=None, lon=None)
    out = marketing.route(store, "Jayanagar", "all", 1.0, NOON)
    assert [s["id"] for s in out["stops"]] == [near["id"], far["id"]]
    assert out["stops"][0]["walk_m"] < out["stops"][1]["walk_m"] + 1000 and out["without_coordinates"] == 1
    assert out["stops"][0]["ref"] == f"T{near['id']}"


def test_an_unknown_locality_is_refused(store):
    with pytest.raises(marketing.MarketingError):
        marketing.route(store, "Atlantis", "all", 1.0, NOON)


# --- printables ------------------------------------------------------------------------------------
def test_the_audit_sheet_escapes_names_and_carries_the_qr_ref_and_notice(store):
    p = prospect(store, name="<script>x</script> Dosa Corner", category="restaurant", problems=["site_down", "not_mobile"],
                 website="http://dosacorner.in")
    page = marketing.audit_sheet_html(p, owner="Adithya Baliga", whatsapp="917795052550",
                                      demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())
    assert "<script>x" not in page and "&lt;script&gt;" in page
    assert f"Ref T{p['id']}" in page and "<svg" in page and "malnad-table" in page
    assert "didn't open" in page and "phones" in page
    assert "delete" in page.lower()      # the one-line privacy notice: how to have your number removed


def test_the_route_sheet_lists_every_stop(store):
    centre = marketing.LOCALITIES["Jayanagar"]
    prospect(store, n=1, lat=centre[0] + 0.001, lon=centre[1], name="Annapoorna & Sons")
    stops = marketing.route(store, "Jayanagar", "all", 1.0, NOON)["stops"]
    page = marketing.route_sheet_html("Jayanagar", stops, today=NOON.date())
    assert "Annapoorna &amp; Sons" in page and "Jayanagar" in page


# --- the warm message and the scorecard ------------------------------------------------------------------
def test_the_warm_message_is_personal_short_and_links_the_demos():
    text = marketing.warm_message({"name": "Kavya Rao", "source_detail": "college friend"}, owner="Adithya",
                                  demos_url="https://baliga04-dev.github.io/demos/")
    assert text.startswith("Hi Kavya") and "https://baliga04-dev.github.io/demos/" in text and len(text) < 600


def test_the_scorecard_counts_the_week_and_says_when_there_is_too_little_data(store):
    friend = contact(store, name="Kavya", phone="99001 27458", source="warm")
    marketing.record_touch(store, friend["id"], channel="whatsapp", direction="out", kind="message", now=NOON)
    p = prospect(store)
    marketing.log_visit(store, p["id"], outcome="talked", name="Suresh", phone="98860 44217", consent=["whatsapp"],
                        notice=True, note="", dnc=False, now=NOON)
    marketing.log_visit(store, prospect(store, n=2)["id"], outcome="not_met", name="", phone="", consent=[],
                        notice=False, note="", dnc=False, now=NOON)
    card = marketing.scorecard(store, NOON.date())
    week = card["weeks"][0]
    assert len(card["weeks"]) == 4 and week["start"] == "2026-10-26"
    assert (week["warm_sent"], week["visits"], week["conversations"], week["consents"]) == (1, 2, 1, 1)
    assert not card["enough_data"]


def test_the_audit_sheet_names_the_kind_of_shop_properly(store):
    gadgets = prospect(store, n=8, category="electronics")
    page = marketing.audit_sheet_html(gadgets, owner="Adithya", whatsapp="917795052550",
                                      demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())
    assert "search for an electronics shop" in page and "a electronics" not in page
    assert "Websites I built for Bengaluru shops" in page     # no demo of this kind yet: the index, said honestly


# --- Google's hours against the board at the door -----------------------------------------------------
def audit(store, pid):
    return marketing.audit_sheet_html(marketing.with_hours(store, pid), owner="Adithya", whatsapp="917795052550",
                                      demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())


def hours(store, pid, verdict, listed="", actual="", holidays_missing=False):
    return marketing.save_hours(store, pid, verdict=verdict, listed=listed, actual=actual,
                                holidays_missing=holidays_missing, now=NOON)


def test_wrong_hours_lead_the_audit_sheet_and_give_the_opening_line(store):
    centre = marketing.LOCALITIES["Jayanagar"]
    p = prospect(store, n=1, lat=centre[0] + 0.001, lon=centre[1], category="cafe", website="http://x.in",
                 problems=["not_mobile", "slow", "no_https"])
    hours(store, p["id"], "wrong", "9 am to 7 pm", "9 am to <b>10 pm</b>")
    page = audit(store, p["id"])
    noticed = page.split("What I noticed")[1].split("What would fix it")[0]
    assert noticed.index("Google says you're open 9 am to 7 pm") < noticed.index("phones") and noticed.count("<li>") == 3
    assert "<b>10 pm" not in page
    stop = marketing.route(store, "Jayanagar", "all", 1.0, NOON)["stops"][0]
    assert stop["opener"].startswith("I looked you up on Google. It says you're open 9 am to 7 pm") and stop["hours_first"]
    assert "Did you know?" in marketing.route_sheet_html("Jayanagar", [stop], today=NOON.date())


def test_nothing_is_said_about_hours_nobody_checked_or_that_are_right(store):
    p = prospect(store, n=1, category="cafe")
    assert "Google says" not in audit(store, p["id"])
    hours(store, p["id"], "right", "9 to 9", "9 to 9")
    assert "Google says" not in audit(store, p["id"]) and marketing.opener(marketing.hours_check(store, p["id"])) == ""
    hours(store, p["id"], "right", holidays_missing=True)
    assert "no holiday hours" in audit(store, p["id"])


@pytest.mark.parametrize("verdict, listed, actual", [("wrong", "9 to 9", ""), ("wrong", "", "9 to 9"),
                                                     ("wrong", "9 to 9", "9 TO 9"), ("maybe", "", "")])
def test_a_claim_about_hours_needs_both_sides(store, verdict, listed, actual):
    p = prospect(store, n=1)
    with pytest.raises(marketing.MarketingError):
        hours(store, p["id"], verdict, listed, actual)
    assert marketing.hours_check(store, p["id"]) is None


def test_the_route_sheet_asks_for_the_hours_first_at_cafes_restaurants_and_salons(store):
    centre = marketing.LOCALITIES["Jayanagar"]
    for n, kind in ((1, "salon"), (2, "electronics")):
        prospect(store, n=n, lat=centre[0] + n / 1000, lon=centre[1], category=kind, name=f"Shop {n} & Co")
    stops = marketing.route(store, "Jayanagar", "all", 1.0, NOON)["stops"]
    page = marketing.route_sheet_html("Jayanagar", stops, today=NOON.date())
    assert page.count("Check the hours first.") == 1 and page.count("Board: ____") == 2 and "Before you go in" in page
    assert stops[0]["maps_url"].startswith("https://www.google.com/maps/search/?api=1&query=Shop%201%20%26%20Co%2C%20")


def test_a_one_page_site_always_hears_about_service_pages(store):
    p = prospect(store, n=1, category="salon", website="http://x.in",
                 problems=["not_mobile", "slow", "no_https", "no_phone_on_site", "single_page"])
    assert "one for each main service" in audit(store, p["id"])


# --- follow-ups after a visit ----------------------------------------------------------------------
def visit_with(store, n, consent, *, when=NOON, outcome="interested", name="Suresh Rao", phone=None):
    p = prospect(store, n=n, category="bakery")
    return marketing.log_visit(store, p["id"], outcome=outcome, name=name, phone=phone or f"98860 4{n:04d}",
                               consent=consent, notice=True, note="", dnc=False, now=when)


def test_follow_ups_are_owed_to_owners_who_agreed_to_whatsapp(store):
    yes = visit_with(store, 1, ["whatsapp"])
    visit_with(store, 2, [])                                            # agreed to nothing: never listed
    visit_with(store, 3, ["whatsapp"], when=NOON - timedelta(days=9))   # too long ago to count as a follow-up
    out = marketing.followups(store, NOON + timedelta(hours=3))
    assert [f["contact"]["id"] for f in out["items"]] == [yes["id"]]
    first = out["items"][0]
    assert not first["overdue"] and first["text"].startswith("Hi Suresh") and "/demos/malnad-table/" in first["text"]
    assert marketing.followups(store, NOON + timedelta(hours=49))["items"][0]["overdue"]


def test_a_follow_up_sent_after_the_visit_clears_it_and_counts_toward_the_week(store):
    c = visit_with(store, 1, ["whatsapp"])
    later = NOON + timedelta(hours=2)
    marketing.record_touch(store, c["id"], channel="whatsapp", direction="out", kind="message", now=later)
    out = marketing.followups(store, later + timedelta(minutes=5))
    assert out["items"] == [] and out["sent_this_week"] == 1 and out["weekly_cap"] == 10


def test_a_follow_up_without_a_known_name_says_hello_without_one(store):
    c = visit_with(store, 1, ["whatsapp"], name="")
    text = marketing.followups(store, NOON + timedelta(hours=1))["items"][0]["text"]
    assert text.startswith("Hi, this is") and "(owner)" not in text and c["business"] in text


# --- commission maths for restaurants -------------------------------------------------------------
def test_commission_maths_shows_what_moving_regulars_to_direct_orders_saves():
    out = marketing.commission_maths(orders=600, average=350, commission=25, direct_share=20, site_price=15000)
    assert out["app_sales"] == 210000 and out["commission"] == 52500
    assert out["saved_monthly"] == 10500 and out["saved_yearly"] == 126000 and out["payback_months"] == 2
    none = marketing.commission_maths(orders=600, average=350, commission=25, direct_share=0, site_price=15000)
    assert none["saved_monthly"] == 0 and none["payback_months"] is None


def test_commission_maths_refuses_impossible_numbers():
    with pytest.raises(marketing.MarketingError):
        marketing.commission_maths(orders=600, average=350, commission=80, direct_share=20, site_price=15000)
    with pytest.raises(marketing.MarketingError):
        marketing.commission_maths(orders=-1, average=350, commission=25, direct_share=20, site_price=15000)


def test_the_commission_sheet_is_honest_about_the_apps():
    out = marketing.commission_maths(orders=600, average=350, commission=25, direct_share=20, site_price=15000)
    page = marketing.commission_sheet_html("Udupi <Tiffins>", out, today=NOON.date())
    assert "Udupi &lt;Tiffins&gt;" in page and "₹52,500" in page and "₹10,500" in page
    assert "keep" in page.lower() and "new customers" in page   # the apps still bring new customers


# --- owner interviews and the price ladder -----------------------------------------------------------
def ladder(cheap, bargain, expensive, too):
    return {"too_cheap": cheap, "bargain": bargain, "expensive": expensive, "too_expensive": too}


def test_an_interview_keeps_answers_and_a_rising_price_ladder(store):
    row = marketing.add_interview(store, {"business": "Sri Ganesh Bakery", "category": "bakery",
                                          "answers": {"find_you": "Word of mouth and Swiggy"},
                                          "prices": {"basic_site": ladder(2000, 5000, 9000, 15000)}}, NOON)
    assert row["prices"]["basic_site"]["bargain"] == 5000
    with pytest.raises(marketing.MarketingError):
        marketing.add_interview(store, {"business": "X", "category": "bakery", "answers": {},
                                        "prices": {"basic_site": ladder(9000, 5000, 4000, 1000)}}, NOON)
    with pytest.raises(marketing.MarketingError):
        marketing.add_interview(store, {"business": "X", "category": "bakery", "answers": {}, "prices": {"yacht": ladder(1, 2, 3, 4)}}, NOON)


def test_the_interview_summary_gives_each_offer_a_price_range_and_counts_kinds_of_shop(store):
    for bargain, expensive, cat in ((4000, 9000, "bakery"), (6000, 12000, "salon"), (5000, 10000, "bakery")):
        marketing.add_interview(store, {"business": "Shop", "category": cat, "answers": {},
                                        "prices": {"basic_site": ladder(1000, bargain, expensive, 20000)}}, NOON)
    summary = marketing.interview_summary(store.list_owner_interviews())
    assert summary["count"] == 3 and summary["by_category"] == {"bakery": 2, "salon": 1} and summary["goal"] == 15
    basic = summary["offers"]["basic_site"]
    assert basic["answers"] == 3 and basic["range"] == [5000, 10000]
    assert summary["offers"]["photos"]["answers"] == 0 and summary["offers"]["photos"]["range"] is None


# --- proof: permissions, drafts and the asks owed after a project ---------------------------------
def a_deal(store, **kw):
    d = store.create_deal({"email": "ravi@sribakery.in", "contact": "Ravi Kumar", "company": "Sri Bakery",
                           "phone": "98450 31762", "service": "Business website", "amount": 15000, **kw})
    return d


def test_no_proof_draft_without_permission_or_a_real_number(store):
    d = a_deal(store)
    marketing.save_proof(store, d["id"], permissions={"name": False, "quote": False, "numbers": False},
                         facts={"problem": "No website", "built": "A menu site", "results": "Customers liked it", "quote": ""})
    out = marketing.proof_drafts(store, d["id"], owner="Adithya")
    assert not out["ok"] and "number or a quote" in out["reason"]


def test_proof_drafts_use_only_what_was_allowed_and_fit_google(store):
    d = a_deal(store)
    marketing.save_proof(store, d["id"], permissions={"name": False, "numbers": True, "quote": True},
                         facts={"problem": "Orders only came through apps at 25% commission",
                                "built": "A menu page with WhatsApp ordering. Call 98450 31762 to order",
                                "results": "42 direct orders in the first month",
                                "quote": "Regulars order straight from us now. " * 80})
    out = marketing.proof_drafts(store, d["id"], owner="Adithya")
    assert out["ok"] and "Sri Bakery" not in out["case_study"] and "42 direct orders" in out["case_study"]
    assert len(out["gbp"]) <= 1500 and "98450" not in out["gbp"] and "31762" not in out["gbp"]
    assert len(out["status"]) == 3 and out["linkedin"]


def test_the_name_appears_only_with_permission(store):
    d = a_deal(store)
    marketing.save_proof(store, d["id"], permissions={"name": True, "numbers": True}, facts={"results": "3x more calls"})
    assert "Sri Bakery" in marketing.proof_drafts(store, d["id"], owner="Adithya")["case_study"]


def test_asks_owed_after_payment_a_review_now_and_a_referral_after_two_weeks(store):
    d = a_deal(store)
    for stage in ("proposal_sent", "won", "in_progress", "delivered", "paid"):
        store.move_deal(d["id"], stage, actor="user")
    paid_day = datetime.fromisoformat(store.get_deal(d["id"])["paid_at"]).astimezone(IST)
    now = paid_day + timedelta(hours=1)
    asks = marketing.asks_owed(store, now, review_link="https://g.page/r/abc/review")
    assert [a["kind"] for a in asks] == ["review"]
    assert "https://g.page/r/abc/review" in asks[0]["text"] and asks[0]["contact"]["source"] == "client"
    later = marketing.asks_owed(store, paid_day + timedelta(days=15), review_link="")
    assert sorted(a["kind"] for a in later) == ["referral", "review"]
    marketing.ask_done(store, d["id"], "review", now)
    assert [a["kind"] for a in marketing.asks_owed(store, paid_day + timedelta(days=15), review_link="")] == ["referral"]


def test_a_client_can_be_messaged_in_shop_hours_without_a_separate_permission(store):
    d = a_deal(store)
    c = marketing.client_contact(store, store.get_deal(d["id"]))
    assert c["source"] == "client" and marketing.can_contact(store, c["id"], "whatsapp", NOON)["ok"]
    assert not marketing.can_contact(store, c["id"], "whatsapp", EVENING)["ok"]
    assert marketing.client_contact(store, store.get_deal(d["id"]))["id"] == c["id"]


# --- the weekly "what worked" report and the purge ------------------------------------------------------
class Mailbox:
    def __init__(self):
        self.sent = []

    def __call__(self, to, subject, body):
        self.sent.append((to, subject, body))
        return {"ok": True}


def test_the_weekly_report_retires_a_channel_that_got_nothing_and_names_one_experiment(store):
    for n in range(5):   # five walk-ins, nobody home
        visit_with(store, 100 + n, [], outcome="not_met", when=NOON - timedelta(days=n))
    friend = contact(store, name="Kavya", phone="99001 27458", source="warm")
    marketing.record_touch(store, friend["id"], channel="whatsapp", direction="out", kind="message", now=NOON)
    marketing.record_touch(store, friend["id"], channel="whatsapp", direction="in", kind="message", now=NOON + timedelta(hours=1))
    report = marketing.weekly_report(store, NOON.date() + timedelta(days=6))
    walk = next(c for c in report["channels"] if c["id"] == "walk_in")
    assert walk["attempts"] == 5 and walk["results"] == 0 and walk["retire"]
    warm = next(c for c in report["channels"] if c["id"] == "warm")
    assert (warm["attempts"], warm["results"], warm["retire"]) == (1, 1, False)
    assert report["experiment"] and isinstance(report["experiment"], str)
    assert 3 <= len(report["next_steps"]) <= 5
    assert "Not enough data yet" in report["body"] and "Walk-ins" in report["body"]


def test_the_weekly_report_runs_once_a_week_and_is_saved_without_gmail(store):
    first = marketing.run_weekly(store, send=Mailbox(), to="", today=NOON.date())
    again = marketing.run_weekly(store, send=Mailbox(), to="", today=NOON.date() + timedelta(days=2))
    assert first["ok"] and again.get("skipped")
    saved = store.list_reports("marketing")
    assert len(saved) == 1 and saved[0]["subject"].startswith("Tiga marketing: what worked")
    box = Mailbox()
    marketing.run_weekly(store, send=box, to="me@work.in", today=NOON.date() + timedelta(days=7))
    assert box.sent and box.sent[0][0] == "me@work.in"


def test_the_purge_deletes_only_old_unengaged_contacts_and_keeps_every_no(store):
    old = NOON - timedelta(days=200)
    stale = marketing.log_visit(store, prospect(store, n=1)["id"], outcome="not_met", name="", phone="98860 40001",
                                consent=[], notice=False, note="", dnc=False, now=old)
    agreed = marketing.log_visit(store, prospect(store, n=2)["id"], outcome="talked", name="", phone="98860 40002",
                                 consent=["whatsapp"], notice=True, note="", dnc=False, now=old)
    said_no = marketing.log_visit(store, prospect(store, n=3)["id"], outcome="not_interested", name="", phone="98860 40003",
                                  consent=[], notice=False, note="", dnc=True, now=old)
    friend = contact(store, name="Kavya", phone="99001 27458", source="warm")
    recent = marketing.log_visit(store, prospect(store, n=4)["id"], outcome="not_met", name="", phone="98860 40004",
                                 consent=[], notice=False, note="", dnc=False, now=NOON - timedelta(days=20))
    gone = marketing.purge_unengaged(store, NOON)
    remaining = {c["id"] for c in store.list_contacts()}
    assert gone == 1 and stale["id"] not in remaining
    assert {agreed["id"], said_no["id"], friend["id"], recent["id"]} <= remaining
    assert store.is_suppressed("tel:+919886040003")


# --- walk-ins at scale ------------------------------------------------------------------------------
def test_neighbourhoods_are_ranked_by_how_many_shops_are_left_to_visit(store):
    jay, mal = marketing.LOCALITIES["Jayanagar"], marketing.LOCALITIES["Malleshwaram"]
    for n in range(3):
        prospect(store, n=200 + n, lat=jay[0] + 0.001 * n, lon=jay[1])
    prospect(store, n=210, lat=mal[0], lon=mal[1])
    prospect(store, n=211, lat=mal[0], lon=mal[1] + 0.001, name="Vodafone Store")   # chains never count
    ranked = marketing.best_localities(store, "all", 1.0, NOON)
    assert ranked[0] == {"locality": "Jayanagar", "shops": 3}
    assert {"locality": "Malleshwaram", "shops": 1} in ranked and all(r["shops"] > 0 for r in ranked)


def test_a_route_can_start_from_where_the_owner_is(store):
    jay = marketing.LOCALITIES["Jayanagar"]
    here = (jay[0] + 0.004, jay[1])
    near_me = prospect(store, n=300, lat=here[0] + 0.0005, lon=here[1])
    near_centre = prospect(store, n=301, lat=jay[0] + 0.0005, lon=jay[1])
    out = marketing.route(store, None, "all", 1.0, NOON, start=here)
    assert out["locality"] == "Where you are" and [s["id"] for s in out["stops"]] == [near_me["id"], near_centre["id"]]
    with pytest.raises(marketing.MarketingError):
        marketing.route(store, None, "all", 1.0, NOON, start=(28.61, 77.21))   # Delhi is outside Bengaluru


def test_one_printable_holds_an_audit_sheet_per_stop_each_on_its_own_page(store):
    jay = marketing.LOCALITIES["Jayanagar"]
    a = prospect(store, n=400, lat=jay[0] + 0.001, lon=jay[1], name="First & Co")
    b = prospect(store, n=401, lat=jay[0] + 0.002, lon=jay[1], name="Second Stores")
    page = marketing.audit_sheets_html([a, b], owner="Adithya", whatsapp="917795052550",
                                       demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())
    assert page.count("<!doctype html>") == 1 and page.count("break-after:page") == 1
    assert "First &amp; Co" in page and "Second Stores" in page and f"Ref T{a['id']}" in page and f"Ref T{b['id']}" in page


def test_the_audit_sheet_carries_a_google_listing_checklist_to_tick_at_the_shop(store):
    p = prospect(store, n=500, category="bakery")
    page = marketing.audit_sheet_html(p, owner="Adithya", whatsapp="917795052550",
                                      demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())
    assert "Your Google listing" in page and page.count("☐") >= 5 and "review" in page.lower()
    assert "Main category" in page and "Extra categories" in page and "Competitors use" in page
    assert "Latest review" in page and "board" in page    # hours on the listing against the board at the door


def test_the_audit_sheet_names_local_search_gaps_on_the_shops_own_site(store):
    p = prospect(store, n=501, category="bakery", website="https://sri.in",
                 problems=["no_area_in_title", "no_phone_on_site", "no_local_schema"])
    page = marketing.audit_sheet_html(p, owner="Adithya", whatsapp="917795052550",
                                      demos_url="https://baliga04-dev.github.io/demos/", today=NOON.date())
    assert "which area" in page and "phone number" in page and "Google" in page


# --- erasure on request (DPDP, R&D #14) ----------------------------------------------------------------
def test_erasing_a_person_removes_them_everywhere_and_keeps_only_a_hash(store):
    from mailer import Mailer
    c = contact(store, name="Ravi", phone="98450 12345", email="ravi@shop.in")
    mailer = Mailer(store, lambda *a: {"ok": True}, postal_address="x")
    mailer.draft(email="ravi@shop.in", subject="Hi", body="Hello there")
    p, _ = store.upsert_prospect({"key": "osm:node/9", "source": "osm", "name": "Ravi Stores", "phone": "+91 98450 12345",
                                  "status": "needs_contact"})
    store.suppress("ravi@shop.in", reason="unsubscribed")
    out = marketing.erase_person(store, "+91 98450-12345, ravi@shop.in")
    assert out == {"contacts": 1, "mails": 1, "shops": 1, "chats": 0}
    assert store.list_contacts() == [] and store.list_outreach() == [] and store.list_prospects(limit=10) == []
    held = " ".join(str(r) for r in store.suppressions() + store.audit_log())
    assert "ravi@shop.in" not in held and "9845012345" not in held and "Ravi" not in held
    assert store.is_suppressed("ravi@shop.in") and store.is_suppressed("tel:+919845012345")
    with pytest.raises(Exception):
        mailer.draft(email="ravi@shop.in", subject="Hi again", body="Hello")
    assert c["id"]   # the contact existed before


def test_erasing_needs_an_email_or_a_phone(store):
    with pytest.raises(marketing.MarketingError):
        marketing.erase_person(store, "ravi")


def test_cold_email_is_not_written_off_after_a_handful_of_tries(store):
    def mails(n, status="sent"):
        for i in range(n):
            row = store.add_outreach(f"{status}{i}@shop.in", "s", "b")
            store.update_outreach(row["id"], status=status, sent_at=NOON.isoformat())

    mails(5), mails(2, "bounced")
    cold = next(c for c in marketing.weekly_report(store, NOON.date())["channels"] if c["id"] == "cold_email")
    assert (cold["attempts"], cold["retire"]) == (5, False)   # a mail that bounced was never a try
    for i in range(50):
        row = store.add_outreach(f"more{i}@shop.in", "s", "b")
        store.update_outreach(row["id"], status="sent", sent_at=NOON.isoformat())
    cold = next(c for c in marketing.weekly_report(store, NOON.date())["channels"] if c["id"] == "cold_email")
    assert cold["retire"]


def test_the_weekly_report_lists_bounces_by_where_the_address_came_from(store):
    rows = [{"label": "On the shop's own website", "sent": 6, "bounced": 0, "held": False, "waiting": 67},
            {"label": "Only on OpenStreetMap", "sent": 5, "bounced": 2, "held": True, "waiting": 32}]
    marketing.run_weekly(store, send=Mailbox(), to="", today=NOON.date(), by_source=rows)
    body = store.list_reports("marketing")[0]["body"]
    assert "- On the shop's own website: 0 of 6 bounced\n" in body
    assert "- Only on OpenStreetMap: 2 of 5 bounced; 32 held back until you check the address" in body
