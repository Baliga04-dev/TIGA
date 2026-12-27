import httpx

import sitecheck

OLD = """<html><head><title>Sri Bakery</title></head><body>
<p>Call us!</p><a href="/contact-us">Contact</a><footer>(c) 2016 Sri Bakery</footer></body></html>"""
CONTACT = """<html><body>Write to <a href="mailto:Orders@SriBakery.in?subject=hi">us</a> or
info@sribakery.in. Logo: logo@2x.png  tracking: abc@sentry.io</body></html>"""
MODERN = """<html><head><meta name="viewport" content="width=device-width"><title>Modern Cafe, Indiranagar</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "CafeOrCoffeeShop", "name": "Modern"}</script>
</head><body><a href="/menu">Menu</a> hello@modern.in <a href="tel:+919845012345">Call</a> <footer>&copy; 2026 Modern</footer></body></html>"""


async def test_finds_published_emails_on_the_contact_page_and_lists_problems(http):
    http.add("sribakery.in/robots.txt", status=404, text="")
    http.add("sribakery.in/contact-us", text=CONTACT)
    http.add("sribakery.in", text=OLD)
    report = await sitecheck.inspect("http://sribakery.in", year=2026)
    assert report.reachable and not report.https
    assert [e for e, _ in report.emails] == ["orders@sribakery.in", "info@sribakery.in"]
    assert report.emails[0][1].endswith("/contact-us")
    assert set(report.problems) >= {"no_https", "not_mobile", "outdated"}


async def test_a_modern_site_has_no_problems(http):
    http.add("modern.in/robots.txt", text="User-agent: *\nAllow: /\n")
    http.add("modern.in", text=MODERN)
    report = await sitecheck.inspect("https://modern.in", year=2026, area="100 Feet Road, Indiranagar")
    assert report.problems == [] and report.emails == [("hello@modern.in", "https://modern.in")]


async def test_local_search_signals_on_the_homepage(http):
    http.add("sribakery.in/robots.txt", status=404, text="")
    http.add("sribakery.in", text=OLD)
    report = await sitecheck.inspect("http://sribakery.in", year=2026, area="12, CMH Road, Indiranagar, Bengaluru")
    assert {"no_area_in_title", "no_phone_on_site", "no_local_schema"} <= set(report.problems)
    http.add("sri2.in/robots.txt", status=404, text="")
    http.add("sri2.in", text=OLD.replace("<p>Call us!</p>", "<h1>Sri Bakery, Indiranagar</h1><p>Call 080 2525 1234</p>"))
    again = await sitecheck.inspect("http://sri2.in", year=2026, area="12, CMH Road, Indiranagar, Bengaluru")
    assert "no_area_in_title" not in again.problems and "no_phone_on_site" not in again.problems
    assert "no_local_schema" in again.problems


async def test_a_one_page_site_is_named_but_a_site_with_pages_is_not(http):
    http.add("one.in/robots.txt", status=404, text="")
    http.add("one.in", text=MODERN.replace('<a href="/menu">Menu</a>', '<a href="#menu">Menu</a><a href="https://instagram.com/x">Insta</a><a href="/">Home</a>'))
    assert "single_page" in (await sitecheck.inspect("https://one.in", year=2026, area="Indiranagar")).problems
    http.add("many.in/robots.txt", status=404, text="")
    http.add("many.in", text=MODERN.replace('<a href="/menu">Menu</a>', '<a href="/menu">Menu</a><a href="/catering">Catering</a>'))
    assert "single_page" not in (await sitecheck.inspect("https://many.in", year=2026, area="Indiranagar")).problems


async def test_robots_disallow_is_respected(http):
    http.add("private.in/robots.txt", text="User-agent: *\nDisallow: /\n")
    report = await sitecheck.inspect("https://private.in", year=2026)
    assert report.robots_blocked and report.emails == []
    assert [str(r.url) for r in http.requests] == ["https://private.in/robots.txt"]


async def test_no_solicitation_notice_is_detected(http):
    http.add("shy.in/robots.txt", status=404, text="")
    http.add("shy.in", text='<meta name="viewport" content="x">No solicitation please. ask@shy.in &copy; 2026')
    assert (await sitecheck.inspect("https://shy.in", year=2026)).no_solicit


async def test_a_dead_site_is_a_problem_not_a_crash(http):
    http.add("dead.in/robots.txt", exc=httpx.ConnectError("nope"))
    http.add("dead.in", exc=httpx.ConnectError("nope"))
    report = await sitecheck.inspect("https://dead.in", year=2026)
    assert not report.reachable and report.problems == ["site_down"]


async def test_only_web_urls_are_inspected():
    report = await sitecheck.inspect("file:///etc/passwd", year=2026)
    assert not report.reachable and report.emails == []


def test_a_mailto_link_with_a_stray_space_still_gives_a_clean_address():
    from bs4 import BeautifulSoup

    html = '<a href="mailto:%20principal@rcis.in">write</a>'
    assert sitecheck._emails(html, BeautifulSoup(html, "lxml"), "p") == [("principal@rcis.in", "p")]


def test_the_bengaluru_office_comes_before_other_cities():
    found = [("info-delhi@firm.in", "p"), ("info@firm.in", "p"), ("info-blore@firm.in", "p")]
    assert [e for e, _ in sitecheck._nearest_first(found)] == ["info-blore@firm.in", "info@firm.in", "info-delhi@firm.in"]


SELLER = """<html><head><meta name="viewport" content="width=device-width"><title>SriBakery.com — Premium Domain For Sale | Seller</title></head>
<body><a href="/dashboard">My Dashboard</a> Write to service@seller.example</body></html>"""


async def test_nothing_is_taken_from_a_web_address_that_is_for_sale(http):
    http.add("sribakery.com/robots.txt", status=404, text="")
    http.add("sribakery.com", text=SELLER)
    report = await sitecheck.inspect("http://sribakery.com", year=2026)
    assert report.for_sale and report.emails == [] and report.problems == []


async def test_a_shop_that_sells_things_is_not_mistaken_for_a_domain_seller(http):
    http.add("sri3.in/robots.txt", status=404, text="")
    http.add("sri3.in", text=OLD.replace("Call us!", "Plots for sale. Cakes available. Visit our domain of taste."))
    assert not (await sitecheck.inspect("http://sri3.in", year=2026)).for_sale
