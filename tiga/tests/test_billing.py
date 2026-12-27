from datetime import date

import pytest

import billing
from store import Store

TODAY = date(2026, 10, 22)
BIZ = {"name": "Adithya P Baliga", "email": "ymitigaa@gmail.com", "upi": "adithya@okaxis", "address": "Bengaluru"}


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


def deal(**kw):
    return {"id": 7, "email": "ravi@sri.in", "contact": "Ravi", "company": "Sri Bakery", "amount": 0,
            "advance_paid": 0, "balance_paid": 0, **kw}


def test_starter_rates_exist_and_can_be_edited(store):
    rates = billing.get_rates(store)
    assert {r["id"] for r in rates} >= {"one_page", "business_site", "redesign", "photo_edit"}
    assert all(r["price"] > 0 for r in rates if r["id"] in ("one_page", "business_site", "care"))
    edited = [{**r, "price": 18000} if r["id"] == "business_site" else r for r in rates]
    billing.set_rates(store, edited)
    assert next(r for r in billing.get_rates(store) if r["id"] == "business_site")["price"] == 18000


def test_bad_rate_cards_are_rejected(store):
    with pytest.raises(ValueError):
        billing.set_rates(store, [{"id": "x", "name": "", "price": 100, "unit": "project", "days": 1}])
    with pytest.raises(ValueError):
        billing.set_rates(store, [{"id": "x", "name": "X", "price": -5, "unit": "project", "days": 1}])


def test_proposal_totals_advance_timeline_and_what_the_client_sends(store):
    p = billing.build_proposal(deal(), [{"rate_id": "business_site", "qty": 1}, {"rate_id": "photo_edit", "qty": 20}],
                               billing.get_rates(store), BIZ, TODAY)
    business = next(r for r in billing.get_rates(store) if r["id"] == "business_site")["price"]
    photo = next(r for r in billing.get_rates(store) if r["id"] == "photo_edit")["price"]
    assert p["total"] == business + 20 * photo
    assert p["advance"] == p["total"] // 2 and p["balance"] == p["total"] - p["advance"]
    assert p["valid_until"] == "2026-11-05" and p["days"] >= 7
    assert any("logo" in r.lower() for r in p["client_provides"])
    text = billing.proposal_text(p)
    assert "Sri Bakery" in text and f"{p['advance']:,}" in text and "50%" in text


def test_proposal_needs_known_items(store):
    with pytest.raises(ValueError):
        billing.build_proposal(deal(), [{"rate_id": "nope", "qty": 1}], billing.get_rates(store), BIZ, TODAY)
    with pytest.raises(ValueError):
        billing.build_proposal(deal(), [], billing.get_rates(store), BIZ, TODAY)


def test_invoices_are_numbered_in_sequence_per_year(store):
    assert billing.next_invoice_number(store, TODAY) == "INV-2026-0001"
    assert billing.next_invoice_number(store, TODAY) == "INV-2026-0002"
    assert billing.next_invoice_number(store, date(2027, 1, 2)) == "INV-2027-0001"


def test_advance_and_balance_invoices_charge_the_right_amount_with_a_upi_link():
    adv = billing.build_invoice(deal(amount=20000), "advance", "INV-2026-0001", BIZ, TODAY)
    assert adv["amount"] == 10000
    assert adv["upi_link"] == "upi://pay?pa=adithya%40okaxis&pn=Adithya+P+Baliga&am=10000.00&cu=INR&tn=INV-2026-0001"
    bal = billing.build_invoice(deal(amount=20000, advance_paid=10000), "balance", "INV-2026-0002", BIZ, TODAY)
    assert bal["amount"] == 10000
    with pytest.raises(ValueError, match="nothing"):
        billing.build_invoice(deal(amount=20000, advance_paid=10000, balance_paid=10000), "balance", "X", BIZ, TODAY)
    with pytest.raises(ValueError, match="UPI"):
        billing.build_invoice(deal(amount=20000), "advance", "X", {**BIZ, "upi": ""}, TODAY)


def test_printable_pages_escape_client_text_and_embed_the_qr():
    nasty = deal(company='<script>alert(1)</script>', amount=20000)
    inv = billing.build_invoice(nasty, "advance", "INV-2026-0001", BIZ, TODAY)
    page = billing.render_html("invoice", inv)
    assert "<script>alert" not in page and "&lt;script&gt;" in page
    assert "<svg" in page and "INV-2026-0001" in page and "10,000" in page


# --- the trust-first quote ------------------------------------------------------------------------
def test_a_proposal_states_every_trust_term_and_the_year_two_renewal(store):
    rates = billing.get_rates(store)
    p = billing.build_proposal(deal(), [{"rate_id": "business_site", "qty": 1}], rates, BIZ, TODAY,
                               terms=billing.get_terms(store))
    text, page = billing.proposal_text(p), billing.render_html("proposal", p)
    for words in ("domain is registered in your name", "No auto-debit", "balance only after the site is live",
                  "Rs 1,200 a year", "one all-in price"):
        assert words.lower() in text.lower(), words
    assert "₹1,200 a year" in page and "registered in your name" in page
    launch = TODAY.toordinal() + p["days"]
    assert p["renewal"]["due"] == date.fromordinal(launch + 365).strftime("%B %Y")


def test_renewal_terms_are_a_setting_with_limits(store):
    assert billing.get_terms(store)["renewal_yearly"] == 1200
    billing.set_terms(store, {"renewal_yearly": 900, "renewal_what": "the .in domain"})
    assert billing.get_terms(store) == {"renewal_yearly": 900, "renewal_what": "the .in domain"}
    with pytest.raises(ValueError):
        billing.set_terms(store, {"renewal_yearly": -1, "renewal_what": "x"})


def test_the_handover_sheet_lists_what_the_client_owns_and_never_asks_for_passwords():
    sheet = billing.build_handover(deal(company="<b>Sri</b> Bakery"), BIZ, {"renewal_yearly": 1200, "renewal_what": "domain"}, TODAY)
    page = billing.render_html("handover", sheet)
    assert "&lt;b&gt;Sri&lt;/b&gt; Bakery" in page and "<b>Sri</b>" not in page
    for row in ("Domain name", "Registered in the name of", "Renews on", "Google Business Profile", "WhatsApp number"):
        assert row in page, row
    assert "password" in page.lower() and "Passwords are not written here" in page
    assert "<input" not in page


def test_the_starter_rates_include_a_google_listing_tune_up_as_a_low_price_first_job(store):
    tune = next(r for r in billing.get_rates(store) if r["id"] == "gbp_tuneup")
    assert tune["price"] <= 2000 and "Google" in tune["name"] and "review" in tune["description"].lower()


def test_a_review_card_for_a_clients_shop_has_the_qr_the_link_and_no_incentive():
    card = billing.build_review_card(deal(company="<i>Sri</i> Bakery"), "https://g.page/r/CbX9sriBakery/review", BIZ, TODAY)
    page = billing.render_html("review_card", card)
    assert "&lt;i&gt;Sri&lt;/i&gt; Bakery" in page and "<svg" in page and "g.page/r/CbX9sriBakery/review" in page
    assert "WhatsApp" in page and "photo" in card["whatsapp"].lower()   # reviews with photos count for more
    for bribe in ("discount", "free", "offer", "% off"):
        assert bribe not in page.split("For the shop")[0].lower()


@pytest.mark.parametrize("link", ["http://g.page/r/x/review", "https://evil.example/review", "javascript:alert(1)", ""])
def test_a_review_card_only_takes_a_google_review_link(link):
    with pytest.raises(ValueError):
        billing.build_review_card(deal(), link, BIZ, TODAY)


def test_the_photo_refresh_is_a_monthly_add_on(store):
    refresh = next(r for r in billing.get_rates(store) if r["id"] == "photo_refresh")
    assert refresh["unit"] == "month" and "Google" in refresh["name"] and "photos" in refresh["description"]
    assert "never generated or stock" in refresh["description"]   # AI or stock photos count against a listing


# --- offers without a price yet ----------------------------------------------------------------------
UNPRICED = {"plan_start", "plan_starter", "plan_business", "plan_growth", "service_pages"}


def test_new_services_wait_for_the_owners_price_before_they_can_be_proposed(store):
    rates = billing.get_rates(store)
    assert {r["id"] for r in rates if not billing.is_priced(r)} == UNPRICED
    with pytest.raises(ValueError, match="Set your price for Service pages"):
        billing.build_proposal(deal(), [{"rate_id": "service_pages", "qty": 1}], rates, BIZ, TODAY)
    billing.set_rates(store, [{**r, "price": 4000} if r["id"] == "service_pages" else r for r in rates])
    p = billing.build_proposal(deal(), [{"rate_id": "service_pages", "qty": 1}], billing.get_rates(store), BIZ, TODAY)
    assert p["total"] == 4000


def test_a_free_setup_goes_into_a_proposal_as_included_and_stays_free_when_saved(store):
    billing.set_rates(store, billing.get_rates(store))
    items = [{"rate_id": "one_page", "qty": 1}, {"rate_id": "whatsapp_setup", "qty": 1}]
    p = billing.build_proposal(deal(), items, billing.get_rates(store), BIZ, TODAY)
    assert "- WhatsApp Business setup: included" in billing.proposal_text(p) and "Rs 0" not in billing.proposal_text(p)
    assert "Included" in billing.render_html("proposal", p)


def test_a_card_saved_before_a_service_existed_still_gets_it(store):
    old = [r for r in billing.get_rates(store) if r["id"] == "one_page"]
    billing.set_rates(store, [{**old[0], "price": 7000}])
    rates = {r["id"]: r for r in billing.get_rates(store)}
    assert rates["one_page"]["price"] == 7000 and "service_pages" in rates


def test_the_handover_sheet_has_a_row_for_the_whatsapp_setup():
    sheet = billing.build_handover(deal(), BIZ, {}, TODAY)
    assert any(r.startswith("WhatsApp Business") for r in sheet["rows"])
