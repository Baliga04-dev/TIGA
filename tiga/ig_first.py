"""The first nine posts, written by hand on 29 December 2026 and waiting for the owner's yes.

Interface: `POSTS`, `seed(store)` puts each one in as a draft, once: a post the owner left out doesn't come back.

Every fact here was checked: the count in "gone" is from looking up each address twice, seven minutes apart, and
Mallige Salon is one of the owner's own samples and says so. No prices anywhere, by the owner's rule.
"""
from store import Store

POSTS = [
    {"key": "who", "title": "Who I am", "colour": "yellow",
     "cards": [{"kind": "sign", "head": "I make websites for Bengaluru's shops",
                "body": "Phone apps too, when a shop really needs one. I'm Adithya, and I work alone, so you always talk to the person who builds it."}],
     "caption": "I'm Adithya. I build websites and phone apps for small shops in Bengaluru: cafes, salons, bakeries, clinics, boutiques.\n\n"
                "I'll use this page for short things worth checking on your own shop's website and map listing. Most take five minutes, and you won't need me for them.\n\n"
                "Got a question about your site? Send me a message.\n\n#bengaluru #smallbusiness"},
    {"key": "hours", "title": "Opening hours", "colour": "blue",
     "cards": [{"kind": "phone", "head": "Are you open right now?", "screen": "",
                "body": "Someone standing outside wants to know that first. Put it at the top of your site, with today's closing time."}],
     "caption": "Open your own website on your phone. Without scrolling, can you tell if the shop is open right now, and until when?\n\n"
                "If you can't, move the hours to the top of the first page. Add festival days as well, because that's when people check.\n\n"
                "Then open your shop on Google Maps. If the two show different hours, nobody knows which one to believe.\n\n#bengaluru #shopowners"},
    {"key": "tap", "title": "Tap your number", "colour": "red",
     "cards": [{"kind": "sign", "head": "Tap your own phone number",
                "body": "On your website, from a phone. If nothing happens, every caller has to copy it out by hand."}],
     "caption": "A quick test: open your website on your phone and tap the phone number.\n\n"
                "It should offer to call. If it doesn't, the number is only text, or part of a picture.\n\n"
                "Whoever looks after your site can fix it with one line. Send them this: make the number a link that starts with tel:+91\n\n"
                "Do the same with your address, so that a tap opens it in Maps.\n\n#bengaluru #smallbusiness"},
    {"key": "mallige", "title": "A salon's site", "colour": "green",
     "cards": [{"kind": "phone", "head": "A salon's site can look like this", "screen": "mallige-salon.webp",
                "body": "I built this sample to show the idea. Mallige Salon isn't a real shop."}],
     "caption": "This is a sample I made. Mallige Salon doesn't exist, but the site works and you can click through it.\n\n"
                "I wanted a salon's page to answer three things before you scroll: what they do, when they're open, and how to book.\n\n"
                "It's at baliga04-dev.github.io/demos, next to samples for a restaurant, a clinic, a boutique, a hotel and a daycare. "
                "What would you want your page to say first?\n\n#bengaluru #salon #webdesign"},
    {"key": "domain", "title": "Whose name is the domain in?", "colour": "cream",
     "cards": [{"kind": "list", "head": "Is your domain really yours?",
                "rows": ["Find out where it was bought, and log in", "The owner should be you, not your web person",
                         "The email on it should be one you read", "Switch on auto-renew", "Write down the day it runs out"]}],
     "caption": "Your domain is your shop's address on the internet, like yourshop.in.\n\n"
                "It's often bought by whoever made the first website, in their own name. Years later that person has moved on, the renewal mail goes to them, and the address is lost.\n\n"
                "Ask for the login today, while it's easy. You're not being rude. It's like asking for the papers to your own shop.\n\n#bengaluru #smallbusiness #shopowners"},
    {"key": "gone", "title": "139 addresses that go nowhere", "colour": "yellow",
     "cards": [{"kind": "browser", "head": "139 of 1,079 go nowhere", "address": "yourshop.in", "says": "This site can't be reached",
                "body": "Website addresses that Bengaluru businesses have on OpenStreetMap. Looked up on 29 December 2026."}],
     "caption": "On 29 December 2026 I looked up the 1,079 website addresses that Bengaluru businesses have on OpenStreetMap. 139 of them, about one in eight, go nowhere: the domain isn't there any more.\n\n"
                "Some of those places have probably closed or changed their address. Others may not know.\n\n"
                "Check yours in a minute:\n1. Type your address into a phone that's on mobile data.\n2. Look at the website link on your Google listing and tap it.\n"
                "3. If either one fails, ask whoever bought the domain when it ran out.\n\n#bengaluru #smallbusiness"},
    {"key": "enough", "title": "Instagram or a website?", "colour": "red",
     "cards": [{"kind": "sign", "head": "Is an Instagram page enough?",
                "body": "For plenty of shops, yes. You need a site when people want a menu, a booking or directions without scrolling through posts."}],
     "caption": "I build websites, and I still think plenty of shops are fine with Instagram alone.\n\n"
                "A site starts to earn its place when:\n- people search for what you do in your area, not for your name\n- you answer the same question ten times a day\n"
                "- customers need a menu, a list of services or a booking\n- some of your customers aren't on Instagram\n\n"
                "If none of that is you, keep posting and put your hours and phone number in your bio.\n\n#bengaluru #smallbusiness"},
    {"key": "secure", "title": "The warning page", "colour": "blue",
     "cards": [{"kind": "browser", "head": "Does your site scare people away?", "address": "yourshop.in",
                "says": "Your connection is not private",
                "body": "This often means a security certificate has run out. Your hosting company can renew it."}],
     "caption": "If your website opens with a big warning, most people will close it. It looks like the shop did something wrong.\n\n"
                "Often it's only a certificate that has run out. It's a small file that proves the site is yours, and it has to be renewed.\n\n"
                "Write to your hosting company: \"The SSL certificate on my site has expired. Please renew it and switch on automatic renewal.\" Many hosts do this at no charge.\n\n#bengaluru #shopowners"},
    {"key": "ready", "title": "Before you ask for a website", "colour": "cream",
     "cards": [{"kind": "list", "head": "Before you ask anyone for a website",
                "rows": ["Your hours, festival days too", "Ten good photos of the real shop", "What you sell, in your own words",
                         "The phone number you actually answer", "The login for your domain, if you have one"]}],
     "caption": "Building the pages is rarely what holds up a small website. Waiting for photos and details is.\n\n"
                "Collect these five first and whoever you hire, me or anyone else, can start the same day.\n\n"
                "Photos from your phone are fine. Take them in the morning with the lights on, and show the real place, not a stock picture.\n\n#bengaluru #smallbusiness #webdesign"},
]


def seed(store: Store) -> int:
    return sum(store.add_ig_post(p["key"], title=p["title"], colour=p["colour"], cards=p["cards"], caption=p["caption"], by="system")
               for p in POSTS)
