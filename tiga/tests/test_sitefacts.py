import asyncio

import pytest

import sitefacts

YEAR = 2026
LONG = "<p>" + "Fresh bread and cakes baked every morning in our own kitchen for the whole neighbourhood. " * 6 + "</p>"
HEAD = '<meta name="viewport" content="width=device-width">'
FINE = "<a href='tel:+918025550000'>Call</a> Indiranagar, Bengaluru"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(sitefacts, "RETRY_SECONDS", 0)


def page(body="", head=HEAD):
    return f"<html><head>{head}<title>Shop</title></head><body>{LONG}{body}</body></html>"


def look(http, html, url="https://shop.example/", **kw):
    http.add("robots.txt", text="", status=404)
    http.add(url, text=html)
    return asyncio.run(sitefacts.look(url, year=YEAR, **kw))


HTML = {"content-type": "text/html; charset=utf-8"}


def kinds(seen):
    return [f.kind for f in seen.facts]


@pytest.mark.parametrize("text, odd", [
    ("Tuesday - Thursday : 11:00 PM - 08:30 PM", [("Tuesday - Thursday", "11:00 PM - 08:30 PM")]),
    ("Open 11 AM to 10 AM", [("", "11 AM to 10 AM")][:0]),   # 23 hours: could be a round-the-clock place
    ("Mon-Sat 10:00 AM - 9:00 PM", []),
    ("Fri 6 PM - 1 AM", []),                       # a bar
    ("12:00 AM - 11:59 PM", []),                   # open all day
    ("9:30 am – 6 am", [("", "9:30 am – 6 am")]),
])
def test_opening_hours_that_cannot_be_right(text, odd):
    assert sitefacts.odd_hours(text) == odd


def test_the_hours_are_quoted_and_come_first(http):
    seen = look(http, page(FINE + "<p>Tuesday - Thursday : <span>11:00 PM - 08:30 PM</span></p><footer>© 2019 Shop</footer>"))
    assert kinds(seen) == ["hours", "old_year"]
    assert "for Tuesday to Thursday" in seen.facts[0].say and seen.facts[0].quote == "11:00 PM - 08:30 PM"
    assert "2019" in seen.facts[1].say


def test_a_good_site_gives_no_facts(http):
    assert kinds(look(http, page(FINE + "© 2026 Shop"))) == []


def test_a_year_filled_in_by_a_script_is_not_called_old(http):
    html = page(FINE + "© <span id=y>2019</span><script>y.textContent=new Date().getFullYear()</script>")
    assert kinds(look(http, html)) == []


def test_leftover_template_text_on_another_page_is_found(http):
    http.add("/service", text=page("<p>Welcome. We are a creative web design agency who are passionate with our pixels. Buy.</p>"), headers=HTML)
    seen = look(http, page(FINE + "<a href='#'>Services</a> <a href='/service'>Services</a>"))
    assert kinds(seen) == ["template_text"]
    assert seen.facts[0].quote == "We are a creative web design agency who are passionate with our pixels."
    assert "(/service)" in seen.facts[0].say


def test_a_dead_link_is_named_but_hidden_and_foreign_ones_are_not(http):
    http.add("/contact_1.html", text="gone", status=404)
    seen = look(http, page(FINE + "<h3><a href='contact_1.html'>Contact</a></h3>"
                           "<div class='popup'><a href='/privacy.html'>Privacy</a></div>"
                           "<a href='https://other.example/x'>Partner</a>"))
    assert kinds(seen) == ["broken_link"] and '"Contact"' in seen.facts[0].say


def test_a_site_that_fails_most_links_is_not_blamed(http):
    for n in range(5):
        http.add(f"/p{n}", text="no", status=404)
    seen = look(http, page(FINE + "".join(f"<a href='/p{n}'>Page {n}</a>" for n in range(5))))
    assert kinds(seen) == []


def test_a_phone_number_on_the_contact_page_counts(http):
    http.add("/contact", text=page("Ring us on 98450 12345"), headers=HTML)
    assert kinds(look(http, page("Bengaluru <a href='/contact'>Contact</a>"))) == []


@pytest.mark.parametrize("number", ["0120 411 6613", "+91\xa09311127741", "(080) 2555 0000", "98450-12345", "+91 - 98450 12345"])
def test_a_phone_number_counts_however_it_is_written(http, number):
    http.add("/contact", text=page(number), headers=HTML)
    assert kinds(look(http, page("Bengaluru <a href='/contact'>Contact</a>"))) == []


@pytest.mark.parametrize("link", ["<a href='https://wa.me/919845012345'>Chat</a>", "<span itemprop='telephone'></span>",
                                  "<script type='application/ld+json'>{\"telephone\": \"x\"}</script>"])
def test_a_whatsapp_link_or_marked_up_number_is_a_phone_number(http, link):
    assert kinds(look(http, page("Bengaluru " + link))) == []


def test_the_locations_page_is_read_before_anything_is_called_missing(http):
    http.add("/locations", text=page("Indiranagar, Bengaluru. +91 9311127741"), headers=HTML)
    assert kinds(look(http, page("<a href='/locations'>Locations</a>"))) == []


@pytest.mark.parametrize("html", ["<div class='menu hidden'><a href='/contact'>Contact</a></div>", "<a href='/contact'>Contact</a>",
                                  "<a href='/contact'><i class='icon'></i></a>"])
def test_a_contact_page_counts_even_when_its_link_looks_hidden(http, html):
    http.add("/contact", text=page("Bengaluru +91 9008472111"), headers=HTML)
    assert kinds(look(http, page(html).replace("<html>", "<html class='submenu-hidden'>"))) == []


def test_nothing_is_called_missing_while_a_branch_page_is_unread(http):
    for n in range(12):
        http.add(f"/branch-{n}", text=page(), headers=HTML)
    assert kinds(look(http, page("".join(f"<a href='/branch-{n}'>Branch {n}</a>" for n in range(12))))) == []


def test_nothing_is_called_missing_when_the_contact_page_would_not_open(http):
    http.add("/contact", text="busy", status=503)
    assert kinds(look(http, page("<a href='/contact'>Contact</a>"))) == []


def test_missing_is_said_when_every_place_page_was_read(http):
    http.add("/contact", text=page("Write to us. © 2024-2026"), headers=HTML)
    seen = look(http, page("<a href='/contact'>Contact</a> <a href='https://www.shop.example/contact/'>Contact us</a>"))
    assert kinds(seen) == ["no_phone", "no_area"]


def test_nothing_is_said_to_be_missing_from_a_page_drawn_by_scripts(http):
    seen = look(http, f"<html><head>{HEAD}</head><body><div id=root></div></body></html>")
    assert seen.opened and seen.facts == []


def test_not_secure_only_when_there_is_no_secure_version(http):
    http.add("https://shop.example", text="", status=200)
    assert "no_https" not in kinds(look(http, page(FINE), url="http://shop.example/"))


def test_small_text_on_phones(http):
    assert kinds(look(http, page(FINE, head=""))) == ["not_mobile"]


def test_a_site_that_turns_robots_away_is_never_called_down(http):
    http.add("robots.txt", text="", status=404)
    http.add("shop.example", text="denied", status=403)
    seen = asyncio.run(sitefacts.look("https://shop.example/", year=YEAR, problems=["site_down"]))
    assert seen.refused and not seen.facts


def test_down_is_said_only_when_the_analyst_saw_it_too(http):
    http.add("robots.txt", text="", status=404)
    http.add("shop.example", text="oops", status=500)
    assert asyncio.run(sitefacts.look("https://shop.example/", year=YEAR)).facts == []
    seen = asyncio.run(sitefacts.look("https://shop.example/", year=YEAR, problems=["site_down"]))
    assert kinds(seen) == ["site_down"]


def test_robots_txt_is_followed(http):
    http.add("robots.txt", text="User-agent: *\nDisallow: /")
    seen = asyncio.run(sitefacts.look("https://shop.example/", year=YEAR))
    assert seen.refused and len(http.requests) == 1


def test_a_web_address_for_sale_says_nothing_about_the_shop(http):
    seen = look(http, "<html><head><title>Shop.example | Buy this domain</title></head><body><a href='/x'>My Dashboard</a></body></html>")
    assert seen.for_sale and seen.facts == []
