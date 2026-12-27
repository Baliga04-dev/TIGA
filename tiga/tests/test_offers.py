import re
from datetime import date, datetime, timezone

import pytest

import billing
import marketing
import offers
from store import Store

NOW = datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)
DEMOS = "https://baliga04-dev.github.io/demos/"
MONEY = re.compile(r"₹|\\bRs\\b|rupee|\\d+\\s*%|\\b\\d{3,}\\b", re.I)


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


def by_id(store):
    return {o["id"]: o for o in offers.sheet(store, demos_url=DEMOS)}


def test_the_four_offers_say_no_amounts_even_after_prices_are_set(store):
    billing.set_rates(store, [{**r, "price": r["price"] or 7777} for r in billing.get_rates(store)])
    got = by_id(store)
    assert set(got) == {"founding", "plan", "service_pages", "whatsapp"}
    for offer in got.values():
        words = " ".join([offer["title"], offer["who"], *offer["get"], *offer["ask"], offer["say"], offer["note"]])
        assert not MONEY.search(words), offer["id"]
        assert "price" not in offer and "7777" not in str(offer)
    for page in (offers.founding_note_html("Sri Bakery", owner="Asha", today=date(2026, 12, 27)),
                 offers.whatsapp_setup_html("", today=date(2026, 12, 27))):
        assert "₹" not in page and "Rs " not in page


def test_an_offer_knows_whether_its_price_is_set(store):
    assert {k: o["priced"] for k, o in by_id(store).items()} == {"founding": True, "plan": False, "service_pages": False, "whatsapp": True}
    billing.set_rates(store, [{**r, "price": 5000} if r["id"] == "service_pages" else r for r in billing.get_rates(store)])
    assert by_id(store)["service_pages"]["priced"]


def test_there_are_three_founding_places_and_then_the_offer_stops(store):
    for shop in ("Sri Bakery", "Glow", "Dosa Corner"):
        assert "three founding shops" in by_id(store)["founding"]["say"]
        offers.add_founding_shop(store, shop, NOW)
    full = by_id(store)["founding"]
    assert full["say"] == "" and [t["shop"] for t in full["taken"]] == ["Sri Bakery", "Glow", "Dosa Corner"]
    with pytest.raises(offers.OfferError, match="taken"):
        offers.add_founding_shop(store, "Fourth", NOW)
    offers.remove_founding_shop(store, "glow")
    assert by_id(store)["founding"]["say"] and len(offers.add_founding_shop(store, "Fourth", NOW)) == 3


@pytest.mark.parametrize("shop", ["", "  ", "SRI bakery"])
def test_a_founding_place_needs_a_new_name(store, shop):
    offers.add_founding_shop(store, "Sri Bakery", NOW)
    with pytest.raises(offers.OfferError):
        offers.add_founding_shop(store, shop, NOW)


def test_the_founding_note_escapes_the_name_asks_permission_and_never_trades_for_a_review():
    page = offers.founding_note_html("<i>Sri</i> Bakery", owner="Asha", today=date(2026, 12, 27))
    assert "&lt;i&gt;Sri&lt;/i&gt; Bakery" in page and "<i>Sri" not in page
    assert set(offers.FOUNDING_TICKS) == set(marketing.PROOF_ITEMS)
    assert all(label in page for label in offers.FOUNDING_TICKS.values()) and "Their" not in page
    assert "take any of this back" in page and "isn't about a Google review" in page


def test_the_whatsapp_checklist_covers_the_whole_setup():
    page = offers.whatsapp_setup_html("", today=date(2026, 12, 27))
    for part in ("catalogue", "greeting", "away message", "quick replies", "QR code", "Business AI", "another phone"):
        assert part.lower() in page.lower(), part
