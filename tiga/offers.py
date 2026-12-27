"""The four offers beyond a website, in words the owner can say at a shop: what it is, who for, what to say.

Interface: `sheet(store) -> [offer]` for the Offers tab; `add_founding_shop` / `remove_founding_shop` for the three
founding places; `founding_note_html` and `whatsapp_setup_html` for the two pages to print.

No amounts, anywhere in this file: the owner sets every price on the rate card (Settings) and says it in person or in
a proposal. An offer only knows whether its prices have been set. The founding offer stops being offered once three
shops have said yes, so "three founding shops" stays true.
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime

import billing
import marketing
from store import Store

FOUNDING_PLACES = 3
_FOUNDING_KEY = "offers.founding"
# The same permissions Tiga records for a finished job (marketing.PROOF_ITEMS), said to the shop.
FOUNDING_TICKS = {"name": "Your business name", "logo": "Your logo", "screenshots": "Screenshots of your site",
                  "quote": "Your words about working with me", "numbers": "Results with numbers, like orders in a month"}
SERVICE_PAGE_DEMO = "mallige-salon/bridal-makeup/"

# Menu names checked on Meta's own pages on 27 December 2026 (whatsappbusiness.com "Automation 101",
# faq.whatsapp.com "How to create short links", about.fb.com on Business AI in India, May 2026).
WHATSAPP_STEPS = [
    ("Move the number to WhatsApp Business",
     "It's a separate, free app. A number works in one of the two apps at a time, so this switches it over. Back up the chats first."),
    ("Fill in the business profile", "Name, address, opening hours, one line about the shop, and the website link."),
    ("Add five catalogue items", "Tools, then Catalog. A photo, a name and one line for each. The price box can stay empty."),
    ("Turn on the greeting", "Tools, then Greeting message. New customers get it when they first write."),
    ("Turn on the away message", "Tools, then Away message. Choose \"outside business hours\" and say when they'll hear back."),
    ("Save three quick replies", "Tools, then Quick replies. Hours, directions, and delivery or booking."),
    ("Print the QR code", "Tools, then the three dots, then Short link, then View QR code. Print it for the counter."),
    ("Look for Business AI",
     "Tools, then Your Business AI. Meta opens it account by account, so check before you promise it. It answers customers "
     "from the profile and catalogue. Ask it five things a customer would, and one thing that isn't in the catalogue. The "
     "owner can turn it off in the same place. Tell them first that an AI from Meta will read and answer those chats."),
    ("Test it from another phone", "Scan the QR, write a message while the shop is open, and another after it closes."),
]


class OfferError(ValueError):
    """A request the desk refuses, with a reason the owner can act on."""


def _founding(store: Store) -> list[dict]:
    return json.loads(store.get_value(_FOUNDING_KEY, "") or "[]")


def add_founding_shop(store: Store, shop: str, now: datetime) -> list[dict]:
    shop, taken = marketing._clean(shop, 120), _founding(store)
    if not shop:
        raise OfferError("Write the shop's name.")
    if any(t["shop"].lower() == shop.lower() for t in taken):
        raise OfferError(f"{shop} already has a founding place.")
    if len(taken) >= FOUNDING_PLACES:
        raise OfferError(f"All {FOUNDING_PLACES} founding places are taken. Remove one first if it fell through.")
    taken.append({"shop": shop, "at": marketing._iso(now)})
    store.set_value(_FOUNDING_KEY, json.dumps(taken))
    store.audit("user", "offers.founding", "offer", shop, "said yes")
    return taken


def remove_founding_shop(store: Store, shop: str) -> list[dict]:
    left = [t for t in _founding(store) if t["shop"].lower() != shop.strip().lower()]
    store.set_value(_FOUNDING_KEY, json.dumps(left))
    return left


def sheet(store: Store, *, demos_url: str) -> list[dict]:
    rates = {r["id"]: r for r in billing.get_rates(store)}
    taken = _founding(store)
    full = len(taken) >= FOUNDING_PLACES
    offers = [
        {"id": "founding", "title": "Three founding shops",
         "who": "People you know who run a shop, or a shop you have already talked to.",
         "get": ["A website or ordering page, with your full attention", "Their Google listing tuned up along with it",
                 "A founding price, agreed on paper"],
         "ask": ["A few honest lines about working with you", "Their OK to show their name and the site as your work"],
         "say": "" if full else
                "I'm starting out as a web developer in Bengaluru, and I'm taking on three founding shops first. I'd build "
                "your website and tidy up your Google listing at a founding price. In return I'd ask for a few honest lines "
                "about working with me, and your OK to show the site as my work. Shall I tell you what I'd make for you?",
         "note": "Ask for words you can quote on your own site, not for a Google review. Google doesn't allow reviews "
                 "given in return for something.",
         "rates": [], "print": "founding", "taken": taken, "places": FOUNDING_PLACES},
        {"id": "plan", "title": "Website and care, paid monthly",
         "who": "Shops that like the site but not one big payment.",
         "get": ["Starter: the website with a WhatsApp button, hosting, and changes when they message you",
                 "Business: Starter, plus the Google listing tune-up and fresh photos every month",
                 "Growth: Business, plus asking their customers for reviews and a one-page report every month"],
         "ask": [],
         "say": "Instead of paying for the whole website at once, you pay a little to start and then monthly. I keep it "
                "running, and change photos and timings when you message me. The domain is in your name, and you can stop "
                "any month.",
         "note": "\"Stop any month\" matches the no lock-in promise on your proposals. Set the start fee so that one month "
                 "is still worth your time.",
         "rates": ["plan_start", "plan_starter", "plan_business", "plan_growth"], "print": ""},
        {"id": "service_pages", "title": "A page for each service",
         "who": "Shops whose whole site is one page: a salon with cuts, facials and bridal in one list, or a clinic with "
                "every treatment together.",
         "get": ["3 to 5 pages, one for each main service", "The service and the area in the title, the way people search",
                 "A booking or WhatsApp button on every page"],
         "ask": [],
         "say": "Someone who wants bridal makeup in Indiranagar types exactly that into Google. Your site has everything on "
                "one page, so there's no page about just that. I'd make a short page for each of your main services. "
                f"Here's one from a demo salon: {demos_url}{SERVICE_PAGE_DEMO}",
         "note": "It gives each service a page that can turn up. Don't promise a place on Google.",
         "rates": ["service_pages"], "print": ""},
        {"id": "whatsapp", "title": "Free WhatsApp Business setup",
         "who": "Any shop you're building for that still uses ordinary WhatsApp. Food and clothes shops gain the most.",
         "get": ["Their items as a catalogue", "A greeting, an away message and quick replies", "A QR code for the counter",
                 "Meta's Business AI, if their account has it"],
         "ask": [],
         "say": "While I'm building your site, I'll set up WhatsApp Business for you as well, at no extra charge: your items "
                "as a catalogue, a hello message, an away message for when you're closed, and a QR code for the counter.",
         "note": "Try it on your own account first, so you know how long it takes and whether Business AI shows up.",
         "rates": ["whatsapp_setup"], "print": "whatsapp-setup", "steps": [{"title": t, "how": h} for t, h in WHATSAPP_STEPS]},
    ]
    for offer in offers:
        offer["priced"] = all(billing.is_priced(rates[r]) for r in offer["rates"] if r in rates)
    return offers


def founding_note_html(shop: str, *, owner: str, today: date) -> str:
    """The one page both sides sign. The price is written by hand, so it is on their copy and nowhere else."""
    e = lambda v: html.escape(str(v or ""), quote=False)
    ticks = "".join(f"<li>☐ {e(FOUNDING_TICKS[key])}</li>" for key in marketing.PROOF_ITEMS)
    line = "<span style='display:inline-block;border-bottom:1px solid #17201c;min-width:{}'>&nbsp;</span>".format
    body = (f"<h1>Founding shop: {e(shop) or line('16rem')}</h1>"
            f"<p class='muted'>{today:%-d %B %Y}, with {e(owner) or 'me'}, web developer, Bengaluru.</p>"
            "<h2>What you get</h2><ul><li>What I'll build: " + line("22rem") + "</li>"
            "<li>Your Google listing tuned up: category, hours, photos and website link</li>"
            f"<li>The agreed price: {line('9rem')}</li><li>Ready by: {line('9rem')}</li></ul>"
            "<h2>What I ask in return</h2><p>A few honest lines about working with me, good or bad, once your site is live. "
            "And your OK to show these as my work. Tick only what you're happy with:</p>"
            f"<ul style='list-style:none;padding-left:0'>{ticks}</ul>"
            "<p class='small muted'>You can take any of this back later: message me and I'll remove it. This isn't about a "
            "Google review; if you ever leave one, that's your own choice.</p>"
            "<h2>How I work</h2><ul>" + "".join(f"<li>{e(t)}</li>" for t in marketing.TRUST_TERMS) + "</ul>"
            f"<div class='grid' style='margin-top:2.2rem'><p>{line('90%')}<br><span class='small'>For the shop, and date</span></p>"
            f"<p>{line('90%')}<br><span class='small'>{e(owner) or 'Web developer'}, and date</span></p></div>")
    return marketing._SHEET.format(title=f"Founding shop: {e(shop) or 'agreement'}", body=body)


def whatsapp_setup_html(shop: str, *, today: date) -> str:
    e = lambda v: html.escape(str(v or ""), quote=False)
    rows = "".join(f"<tr><td class='n'>☐</td><td><b>{i}. {e(title)}</b><br><span class='small'>{e(how)}</span></td></tr>"
                   for i, (title, how) in enumerate(WHATSAPP_STEPS, 1))
    body = (f"<h1>WhatsApp Business setup{': ' + e(shop) if shop else ''}</h1>"
            f"<p class='muted'>{today:%-d %B %Y}. Done on the owner's own phone, with them beside you.</p>"
            f"<table>{rows}</table>"
            "<div class='box' style='margin-top:1rem'>Started ________ &nbsp; Finished ________ &nbsp; Business AI there? Y / N"
            "<br>What was confusing: ____________________________________________</div>"
            "<p class='small muted'>Menu names move between versions of the app. If one isn't where this says, look under "
            "Settings, then Business tools.</p>")
    return marketing._SHEET.format(title="WhatsApp Business setup", body=body)
