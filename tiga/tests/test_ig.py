"""The owner's own Instagram: nothing goes out without a yes, nothing goes out twice, and the token stays put."""
import asyncio
import json
import os
import stat
from datetime import datetime, timedelta, timezone

import pytest

import config
import ig_account
import ig_desk
import ig_first
import ig_inbox
import ig_pictures
import ig_posts
import ig_writer
import instagram
import main
import marketing
import services
import signboard
from ig_client import Instagram, InstagramError
from store import Store, TransitionError

IST = ig_posts.IST
MONDAY = datetime(2027, 1, 4, 11, 0, tzinfo=IST)
TOKEN = "IGAAtest" + "x" * 60
ACCOUNT = {"id": "900", "app_id": "77", "username": "adithya.builds"}
CARD = {"kind": "sign", "head": "Tap your number", "body": "From a phone."}


@pytest.fixture
def store():
    return Store(":memory:")


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def at_once(_seconds):
        pass

    monkeypatch.setattr(ig_posts, "_sleep", at_once)
    monkeypatch.setattr(ig_inbox, "_sleep", at_once)


def run(work):
    return asyncio.run(work)


def draft(store, key="a", cards=None, caption="Hello shops"):
    store.add_ig_post(key, title=key, colour="red", cards=cards or [CARD], caption=caption, by="system")
    return next(p for p in store.list_ig_posts() if p["key"] == key)


def approved(store, *keys):
    for key in keys:
        p = draft(store, key, caption=f"Text of {key}")
        ig_posts.approve(store, [{"id": p["id"], "version": p["version"]}])
    return store.list_ig_posts("approved")


class FakeInstagram:
    def __init__(self, **answers):
        self.calls, self.answers = [], {"readiness": "FINISHED", "publish": "m1", "recent": [], "permalink": "https://www.instagram.com/p/x/", **answers}

    def _answer(self, name, *args):
        self.calls.append((name, *args))
        got = self.answers.get(name)
        if isinstance(got, Exception):
            raise got
        return got

    async def picture(self, account, url, *, caption="", alt="", in_carousel=False):
        self.calls.append(("picture", url, caption, alt, in_carousel))
        refuse = self.answers.get("picture")
        if refuse and refuse(url):
            raise InstagramError("can't fetch", code=9004)
        return f"c{len(self.calls)}"

    async def carousel(self, account, children, *, caption):
        self.calls.append(("carousel", children, caption))
        return "carousel"

    async def readiness(self, container):
        return self._answer("readiness", container)

    async def publish(self, account, container):
        return self._answer("publish", container)

    async def recent(self):
        return self._answer("recent")

    async def permalink(self, media):
        return self._answer("permalink", media)

    def did(self, name):
        return [c for c in self.calls if c[0] == name]


async def put(pictures):
    return [[f"https://one/{i}.jpg", f"https://two/{i}.jpg"] for i, _ in enumerate(pictures)]


# ------------------------------------------------------------------------------------------------ first posts
def test_the_first_posts_fit_the_boards_and_keep_the_owners_rules():
    for p in ig_first.POSTS:
        assert ig_posts.check(colour=p["colour"], cards=p["cards"], caption=p["caption"]) == []
        words = " ".join([p["caption"], p["title"], *(ig_posts.in_words(c) for c in p["cards"])])
        assert not ig_writer._AMOUNT.search(words), p["key"]
        assert not ig_writer._PRETENDING.search(words), p["key"]
        assert "price" not in words.lower() and "—" not in words
        assert all((signboard.HERE / c["screen"]).exists() for c in p["cards"] if c.get("screen"))


def test_seeding_twice_adds_nothing_and_a_left_out_post_stays_out(store):
    assert ig_first.seed(store) == len(ig_first.POSTS)
    ig_posts.skip(store, store.list_ig_posts()[0]["id"])
    assert ig_first.seed(store) == 0
    assert store.list_ig_posts()[0]["status"] == "skipped"


def test_pictures_are_instagram_sized_jpegs_and_always_the_same(store):
    from io import BytesIO

    from PIL import Image

    p = draft(store)
    (jpeg,) = ig_posts.pictures(p)
    with Image.open(BytesIO(jpeg)) as image:
        assert (image.format, image.size) == ("JPEG", (1080, 1350))
    ig_posts._draw.cache_clear()
    assert ig_posts.pictures(p) == [jpeg]


# ----------------------------------------------------------------------------------------------- the owner's yes
def test_an_approval_only_counts_for_the_words_that_were_read(store):
    p = draft(store)
    ig_posts.edit(store, p["id"], cards=[CARD], caption="Other words")
    with pytest.raises(ig_posts.PostError):
        ig_posts.approve(store, [{"id": p["id"], "version": p["version"]}])
    assert store.get_ig_post(p["id"])["status"] == "draft"


def test_an_approved_post_cannot_be_changed_until_it_is_taken_back(store):
    (p,) = approved(store, "a")
    with pytest.raises(ig_posts.PostError):
        ig_posts.edit(store, p["id"], cards=[CARD], caption="Sneaky")
    ig_posts.take_back(store, p["id"])
    assert ig_posts.edit(store, p["id"], cards=[CARD], caption="Better")["version"] == 2


def test_a_posted_post_never_moves_again(store):
    (p,) = approved(store, "a")
    store.move_ig_post(p["id"], "publishing", actor="t")
    store.move_ig_post(p["id"], "posted", actor="t")
    for status in ("draft", "approved", "publishing", "skipped"):
        with pytest.raises(TransitionError):
            store.move_ig_post(p["id"], status, actor="t")


def test_a_post_put_up_by_hand_is_never_posted_again(store):
    (p,) = approved(store, "a")
    ig_posts.posted_by_hand(store, p["id"], MONDAY)
    ig = FakeInstagram()
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY + timedelta(days=9), put)) is None and ig.calls == []


def test_a_token_from_the_other_setup_is_explained(store):
    with pytest.raises(InstagramError, match="API setup with Instagram login"):
        run(ig_account.connect(store, "EAAG" + "x" * 60, MONDAY))


# ------------------------------------------------------------------------------------------------------ when
def test_three_go_out_an_hour_apart_and_then_one_each_monday_wednesday_friday(store):
    approved(store, "a", "b", "c", "d", "e", "f")
    when = [at.astimezone(IST).strftime("%a %H:%M") for at in ig_posts.plan(store, MONDAY).values()]
    assert when == ["Mon 11:00", "Mon 12:00", "Mon 13:00", "Wed 18:30", "Fri 18:30", "Mon 18:30"]


def test_nothing_goes_out_at_night(store):
    approved(store, "a")
    (at,) = ig_posts.plan(store, MONDAY.replace(hour=23)).values()
    assert at.strftime("%a %H:%M") == "Tue 08:00"


def test_a_slot_missed_while_the_laptop_slept_goes_out_when_it_wakes(store):
    for i, key in enumerate("abc"):
        (p,) = approved(store, key)
        store.move_ig_post(p["id"], "publishing", actor="t")
        store.move_ig_post(p["id"], "posted", actor="t", posted_at=(MONDAY + timedelta(hours=i)).isoformat())
    approved(store, "d", "e")
    thursday = MONDAY + timedelta(days=3)
    assert [a.strftime("%a %H:%M") for a in ig_posts.plan(store, thursday).values()] == ["Thu 11:00", "Fri 18:30"]


# --------------------------------------------------------------------------------------------------- posting
def test_only_approved_posts_go_out(store):
    draft(store)
    ig = FakeInstagram()
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put)) is None
    assert ig.calls == []


def test_one_picture_is_posted_with_its_words_and_a_description(store):
    approved(store, "a", "b")
    ig = FakeInstagram()
    post = run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))
    assert (post["status"], post["media"], post["link"]) == ("posted", "m1", "https://www.instagram.com/p/x/")
    _, url, caption, alt, in_carousel = ig.did("picture")[0]
    assert (url, caption, in_carousel) == ("https://one/0.jpg", "Text of a", False)
    assert "Tap your number" in alt
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY + timedelta(minutes=5), put)) is None   # b waits its hour


def test_several_pictures_become_one_carousel(store):
    p = draft(store, cards=[CARD, {**CARD, "head": "Second"}])
    ig_posts.approve(store, [{"id": p["id"], "version": 1}])
    ig = FakeInstagram()
    run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))
    assert [c[4] for c in ig.did("picture")] == [True, True]
    assert ig.did("carousel")[0][2] == "Hello shops"


def test_a_second_address_is_tried_when_instagram_cant_fetch_the_first(store):
    approved(store, "a")
    ig = FakeInstagram(picture=lambda url: "one" in url)
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))["status"] == "posted"
    assert [c[1] for c in ig.did("picture")] == ["https://one/0.jpg", "https://two/0.jpg"]


def test_when_instagram_never_answers_the_profile_is_checked_before_anything_is_sent_again(store):
    approved(store, "a")
    ig = FakeInstagram(publish=InstagramError("timeout", certain=False))
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))["status"] == "publishing"
    ig.answers["recent"] = [{"id": "m9", "caption": "Text of a", "permalink": "https://p/9"}]
    run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY + timedelta(minutes=5), put))
    (p,) = store.list_ig_posts("posted")
    assert (p["media"], len(ig.did("publish"))) == ("m9", 1)


def test_a_post_that_really_did_not_go_up_is_tried_once_more_after_a_while(store):
    approved(store, "a")
    ig = FakeInstagram(publish=InstagramError("timeout", certain=False))
    run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))
    now = datetime.now(timezone.utc)
    run(ig_posts.publish_due(store, ig, ACCOUNT, now + timedelta(minutes=2), put))
    assert store.list_ig_posts("publishing") and len(ig.did("publish")) == 1
    ig.answers["publish"] = "m2"
    later = (now + timedelta(days=1)).astimezone(IST).replace(hour=12)
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, later, put))["media"] == "m2"


def test_a_refusal_is_shown_and_not_repeated(store):
    approved(store, "a")
    ig = FakeInstagram(publish=InstagramError("Too many hashtags", code=100))
    p = run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put))
    assert (p["status"], p["error"]) == ("failed", "Too many hashtags")
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, put)) is None


def test_no_internet_leaves_the_post_approved_and_waits_an_hour(store):
    approved(store, "a")

    async def offline(_pictures):
        raise ig_pictures.PictureError("Couldn't reach GitHub")

    ig = FakeInstagram()
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY, offline))["status"] == "approved"
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY + timedelta(minutes=30), put)) is None
    assert run(ig_posts.publish_due(store, ig, ACCOUNT, MONDAY + timedelta(minutes=61), put))["status"] == "posted"


# ------------------------------------------------------------------------------------------------- pictures
def test_pictures_go_on_their_own_branch_and_never_the_websites(http, monkeypatch):
    monkeypatch.setattr(config, "GITHUB_TOKEN", "gh-secret")
    monkeypatch.setattr(config, "PORTFOLIO_URL", "https://someone.github.io")
    http.add("/branches/instagram-pictures", json={}, status=404)
    http.add("/branches/main", json={"commit": {"sha": "abc"}})
    http.add("/git/refs", json={}, status=201)
    http.add_sequence("/contents/ig/", [(404, {}), (201, {})])
    http.add("api.github.com/repos/someone/someone.github.io", json={"default_branch": "main"})
    ((first, second),) = run(ig_pictures.put([b"jpeg"]))
    assert first.startswith("https://raw.githubusercontent.com/someone/someone.github.io/instagram-pictures/ig/")
    assert second.startswith("https://cdn.jsdelivr.net/gh/someone/someone.github.io@instagram-pictures/ig/")
    writes = [r for r in http.requests if r.method in ("PUT", "POST")]
    assert [json.loads(r.content).get("ref", json.loads(r.content).get("branch")) for r in writes] == [
        "refs/heads/instagram-pictures", "instagram-pictures"]


def test_what_is_missing_for_pictures_is_said(monkeypatch):
    assert "TIGA_INSTAGRAM_PICTURES_REPO" in ig_pictures.ready()
    monkeypatch.setattr(config, "INSTAGRAM_PICTURES_REPO", "me/pictures")
    assert "GITHUB_TOKEN" in ig_pictures.ready()


# ------------------------------------------------------------------------------------------------ the connection
ME = {"user_id": "900", "id": "77", "username": "adithya.builds", "name": "Adithya", "account_type": "BUSINESS",
      "media_count": 0, "followers_count": 3}


def connect(http, store, now=MONDAY, reads=True):
    http.add("/me?", json=ME)
    http.add("/me/conversations", **({"json": {"data": []}} if reads else
                                     {"json": {"error": {"message": "Needs access", "code": 10}}, "status": 403}))
    return run(ig_account.connect(store, f" {TOKEN}\n", now))


def test_connecting_remembers_the_account_and_hides_the_token(http, store):
    assert connect(http, store)["username"] == "adithya.builds"
    assert stat.S_IMODE(os.stat(config.INSTAGRAM_TOKEN_FILE).st_mode) == 0o600
    assert TOKEN not in store.get_value("instagram.account", "")
    assert TOKEN not in json.dumps(ig_desk.overview(store, MONDAY))


def test_posting_still_works_when_messages_are_refused(http, store):
    who = connect(http, store, reads=False)
    assert (who["reads"], who["reads_error"]) == (False, "Needs access")
    assert ig_account.client(store)


def test_a_wrong_token_is_refused_and_nothing_is_kept(http, store):
    http.add("/me?", json={"error": {"message": f"Bad token {TOKEN}", "code": 190}}, status=400)
    with pytest.raises(InstagramError) as error:
        run(ig_account.connect(store, TOKEN, MONDAY))
    assert TOKEN not in str(error.value)
    assert not os.path.exists(config.INSTAGRAM_TOKEN_FILE) and ig_account.account(store) == {}


def test_the_token_is_renewed_after_a_day_and_then_weekly(http, store):
    connect(http, store)
    http.add("/refresh_access_token", json={"access_token": "IGnew" + "y" * 60, "expires_in": 5184000})
    asks = lambda: sum("refresh_access_token" in str(r.url) for r in http.requests)
    run(ig_account.keep_fresh(store, MONDAY + timedelta(hours=20)))
    assert asks() == 0
    run(ig_account.keep_fresh(store, MONDAY + timedelta(hours=26)))
    run(ig_account.keep_fresh(store, MONDAY + timedelta(days=3)))
    assert asks() == 1
    with open(config.INSTAGRAM_TOKEN_FILE) as f:
        assert f.read().startswith("IGnew")


def test_a_revoked_token_stops_everything_and_says_so(http, store):
    connect(http, store)
    approved(store, "a")
    ig_account.lost(store, InstagramError("Session has expired", code=190))
    assert ig_account.client(store) is None
    assert "Paste a new token" in ig_desk.report(store, MONDAY)[0]


def test_a_timeout_is_uncertain_and_no_connection_is_not(http):
    import httpx

    http.add("/media_publish", exc=httpx.ReadTimeout("slow"))
    http.add("/me?", exc=httpx.ConnectError("offline"))
    with pytest.raises(InstagramError) as slow:
        run(Instagram(TOKEN).publish("900", "c"))
    with pytest.raises(InstagramError) as offline:
        run(Instagram(TOKEN).me())
    assert (slow.value.certain, offline.value.certain) == (False, True)


# ---------------------------------------------------------------------------------------------------- messages
class FakeInbox:
    """Conversations as Instagram gives them: {chat id: [(id, mine, text, time), ...]} oldest first."""

    def __init__(self, chats=None, who="cafe_one"):
        self.chats, self.who, self.sent, self.fails = chats or {}, who, [], None

    async def conversations(self, limit=25):
        return [{"id": c, "updated_time": rows[-1][3].isoformat()} for c, rows in self.chats.items()]

    async def message_ids(self, chat):
        return [{"id": r[0]} for r in reversed(self.chats[chat])], True

    async def message(self, message_id):
        chat, row = next((c, r) for c, rows in self.chats.items() for r in rows if r[0] == message_id)
        me, them = {"id": "900", "username": "adithya.builds"}, {"id": f"p-{chat}", "username": self.who}
        return {"id": row[0], "from": me if row[1] else them, "to": {"data": [them if row[1] else me]}, "message": row[2],
                "created_time": row[3].strftime("%Y-%m-%dT%H:%M:%S%z")}

    async def send(self, account, person, text):
        if self.fails:
            raise self.fails
        self.sent.append((person, text))
        return "mid"


def check(store, ig, now=MONDAY, draft=None):
    return run(ig_inbox.check(store, ig, ACCOUNT, now, draft))


def switch_on(store, when=MONDAY - timedelta(days=1)):
    ig_inbox.set_auto(store, on=True, text=ig_inbox.AUTO_TEXT, now=when)


HELLO = {"c1": [("m1", False, "Hi, do you make websites for a bakery?", MONDAY - timedelta(minutes=4))]}


def test_a_new_message_is_saved_with_a_draft_and_a_reminder(store):
    async def write(chat, messages):
        return f"Yes, I do, {chat['handle']}. ({len(messages)})"

    assert check(store, FakeInbox(HELLO), draft=write) == {"new": 1, "auto": 0}
    (chat,) = ig_inbox.chats(store, MONDAY)
    assert (chat["handle"], chat["waiting"], chat["draft"]) == ("cafe_one", True, "Yes, I do, cafe_one. (1)")
    assert "@cafe_one wrote on Instagram" in store.list_reminders()[0]["text"]
    assert check(store, FakeInbox(HELLO)) == {"new": 0, "auto": 0}


def test_no_automatic_reply_until_the_owner_switches_it_on(store):
    ig = FakeInbox(HELLO)
    check(store, ig)
    assert ig.sent == []


def test_the_automatic_reply_says_what_it_is_and_goes_once(store):
    switch_on(store)
    ig = FakeInbox({"c1": list(HELLO["c1"])})
    assert check(store, ig)["auto"] == 1
    assert ig.sent == [("p-c1", ig_inbox.AUTO_TEXT)] and "automatic" in ig_inbox.AUTO_TEXT
    ig.chats["c1"] += [("m2", True, ig_inbox.AUTO_TEXT, MONDAY), ("m3", False, "Hello?", MONDAY + timedelta(minutes=2))]
    check(store, ig, MONDAY + timedelta(minutes=5))
    assert len(ig.sent) == 1
    (chat,) = ig_inbox.chats(store, MONDAY + timedelta(minutes=5))
    assert chat["waiting"]   # the automatic one doesn't count as the owner's answer
    assert [m["direction"] for m in chat["messages"]] == ["in", "auto", "in"]


@pytest.mark.parametrize("rows, since", [
    ([("m0", True, "Your site is down", MONDAY - timedelta(hours=2)), ("m1", False, "Thanks", MONDAY - timedelta(minutes=4))], timedelta(days=1)),
    ([("m1", False, "Stop messaging me", MONDAY - timedelta(minutes=4))], timedelta(days=1)),
    ([("m1", False, "Hi", MONDAY - timedelta(hours=30))], timedelta(days=3)),
    ([("m1", False, "Hi", MONDAY - timedelta(hours=3))], timedelta(hours=1)),
], ids=["the owner wrote first", "they asked to stop", "too long ago", "before it was switched on"])
def test_who_never_gets_the_automatic_reply(store, rows, since):
    switch_on(store, MONDAY - since)
    ig = FakeInbox({"c1": rows})
    check(store, ig)
    assert ig.sent == []


def test_a_failed_automatic_reply_is_not_repeated(store):
    switch_on(store)
    ig = FakeInbox({"c1": list(HELLO["c1"])})
    ig.fails = InstagramError("timeout", certain=False)
    check(store, ig)
    ig.fails = None
    ig.chats["c1"].append(("m2", False, "Hello?", MONDAY))
    check(store, ig, MONDAY + timedelta(minutes=5))
    assert ig.sent == []


def test_the_automatic_reply_must_say_it_is_automatic(store):
    with pytest.raises(ig_inbox.InboxError):
        ig_inbox.set_auto(store, on=True, text="Thanks, I'll be right with you!", now=MONDAY)


def test_the_owners_answer_goes_once_and_only_within_a_day(store):
    ig = FakeInbox(HELLO)
    check(store, ig)
    run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Yes. What's your address?", MONDAY))
    assert ig.sent == [("p-c1", "Yes. What's your address?")]
    assert not ig_inbox.chats(store, MONDAY)[0]["waiting"]
    with pytest.raises(ig_inbox.InboxError, match="already sent"):
        run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Yes. What's your address?", MONDAY))
    with pytest.raises(ig_inbox.InboxError, match="More than a day"):
        run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Still there?", MONDAY + timedelta(hours=24)))
    assert len(ig.sent) == 1


def test_an_answer_nobody_confirmed_is_not_offered_again_blindly(store):
    ig = FakeInbox(HELLO)
    check(store, ig)
    ig.fails = InstagramError("timeout", certain=False)
    with pytest.raises(ig_inbox.InboxError, match="Look in the chat"):
        run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Yes", MONDAY))
    ig.fails = InstagramError("no", code=10)
    with pytest.raises(InstagramError):
        run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Sure", MONDAY))
    ig.fails = None
    run(ig_inbox.send(store, ig, ACCOUNT, "c1", "Sure", MONDAY))   # a clear no may be tried again
    assert ig.sent == [("p-c1", "Sure")]


def shop(store, handle="cafe_one", finding="The website doesn't open: the domain no longer exists.", page="https://cafe.one", key="osm:1"):
    p, _ = store.upsert_prospect({"key": key, "source": "osm", "name": f"Cafe {handle}", "category": "cafe", "website": page,
                                  "email": "", "phone": "", "address": "Indiranagar", "score": 5})
    return instagram.add(store, p["id"], handle=handle, finding=finding, page=page, text="Hi! Your site is down.")


@pytest.mark.parametrize("words, status", [("Oh no, thank you!", "replied"), ("Yes, tell me more", "interested"), ("Not interested", "declined")])
def test_an_answer_from_one_of_the_twenty_is_counted_by_itself(store, words, status):
    dm = shop(store, handle="Cafe_One")
    ig = FakeInbox({"c1": [("m0", True, "Hi! Your site is down.", MONDAY - timedelta(hours=2)), ("m1", False, words, MONDAY)]})
    check(store, ig)
    got = store.get_dm(dm["id"])
    assert (got["status"], bool(got["sent_at"]), bool(got["answered_at"])) == (status, True, True)
    if status == "declined":
        assert store.get_contact(got["contact_id"])["dnc"] and not store.list_reminders()


def test_a_shops_own_instant_reply_is_not_an_answer(store):
    dm = shop(store)
    ig = FakeInbox({"c1": [("m0", True, "Hi! Your site is down.", MONDAY), ("m1", False, "Thanks for contacting us!", MONDAY + timedelta(seconds=3))]})
    check(store, ig, MONDAY + timedelta(minutes=5))
    assert store.get_dm(dm["id"])["status"] == "ready" and not store.list_reminders()


def test_someone_who_asked_to_be_forgotten_stays_forgotten(store):
    dm = shop(store)
    ig = FakeInbox({"C1": list(HELLO["c1"])})
    check(store, ig)
    erased = marketing.erase_person(store, "@cafe_one")
    assert (erased["chats"], erased["shops"]) == (1, 1)
    check(store, ig)
    assert store.list_ig_chats() == [] and store.list_ig_messages("C1") == [] and store.list_reminders() == []
    assert all(d["id"] != dm["id"] for d in store.list_dms())


def test_old_chats_are_deleted_and_dont_come_back(store):
    ig = FakeInbox(HELLO)
    check(store, ig)
    later = MONDAY + timedelta(days=181)
    assert ig_inbox.purge(store, later) == 1
    check(store, ig, later)
    assert store.list_ig_chats() == []


# ----------------------------------------------------------------------------------------------------- writing
def reply(**post):
    good = {"title": "Bio", "colour": "blue", "card": {"kind": "sign", "head": "What's in your bio?", "body": "What you sell, where, until when."},
            "caption": "Open your own profile. Can a stranger tell what you sell and when you close?\n\n#bengaluru"}
    return lambda system, user: json.dumps({"posts": [{**good, **post}]})


def test_new_posts_are_written_only_when_few_are_waiting_and_once_a_day(store):
    asked = []

    def write(system, user):
        asked.append(user)
        return reply(title=f"Bio {len(asked)}", caption=f"Look at your own profile, number {len(asked)}.")(system, user)

    assert ig_writer.top_up(store, write, "guide", MONDAY, "Adithya") == 1
    assert ig_writer.top_up(store, write, "guide", MONDAY, "Adithya") == 0
    assert ig_writer.top_up(store, write, "guide", MONDAY + timedelta(days=1), "Adithya") == 1
    ig_first.seed(store)
    assert ig_writer.top_up(store, write, "guide", MONDAY + timedelta(days=2), "Adithya") == 0
    assert len(asked) == 2 and store.list_ig_posts()[0]["status"] == "draft"


@pytest.mark.parametrize("caption", ["A site from Rs 5,000 this week.", "My past clients doubled their orders.", "75% of shoppers check online first.",
                                     "Get a free website check.", "Elevate your digital presence.", ""])
def test_a_post_that_breaks_a_rule_never_reaches_the_owner(store, caption):
    assert ig_writer.top_up(store, reply(caption=caption), "", MONDAY, "Adithya") == 0
    assert store.list_ig_posts() == []


@pytest.mark.parametrize("text, kept", [("Sure. What should the site do for you?", True), ("It's ₹8,000 for one page.", False), ("My other clients love it.", False)])
def test_a_drafted_answer_never_names_an_amount_or_invents_clients(text, kept):
    got = ig_writer.answer(lambda s, u: json.dumps({"reply": text}), name="Adithya", messages=[{"direction": "in", "text": "How much?"}])
    assert got == (text if kept else "")


# ------------------------------------------------------------------------------------------------- the first messages
def test_a_site_that_works_again_is_flagged_before_its_message_goes_out(http, store):
    fixed, down, hours = (shop(store, "one", page="https://one.in", key="1"), shop(store, "two", page="https://two.in", key="2"),
                          shop(store, "three", finding="The website doesn't give the opening hours.", page="https://three.in", key="3"))
    import httpx

    http.add("one.in", text="<h1>Open</h1>")
    http.add("two.in", exc=httpx.ConnectError("no such host"))
    assert run(instagram.look_again(store, MONDAY)) == 2
    assert run(instagram.look_again(store, MONDAY + timedelta(hours=1))) == 0
    warnings = {d["id"]: d["warning"] for d in store.list_dms()}
    assert warnings == {fixed["id"]: instagram.FIXED, down["id"]: "", hours["id"]: ""}


def test_todays_list_stops_at_five(store):
    for i in range(7):
        shop(store, f"cafe{i}", key=f"osm:{i}")
    assert len(instagram.today(store, MONDAY)) == 5
    for d in instagram.today(store, MONDAY)[:3]:
        instagram.mark(store, d["id"], "sent", MONDAY)
    assert len(instagram.today(store, MONDAY)) == 2


# ------------------------------------------------------------------------------------------------------- routes
def test_the_page_can_approve_edit_and_show_pictures(client):
    ig_first.seed(services.get_store())
    body = client.get("/api/instagram").json()
    assert body["account"] is None and len(body["posts"]) == 9
    picks = [{"id": p["id"], "version": p["version"]} for p in body["posts"]]
    after = client.post("/api/instagram/posts/approve", json={"picks": picks}).json()
    assert after["approved"] == 9 and all(p["goes_out"] for p in after["posts"])
    first = picks[0]["id"]
    assert not client.put(f"/api/instagram/posts/{first}", json={"cards": [CARD], "caption": "New"}).json()["ok"]
    assert client.post(f"/api/instagram/posts/{first}/back").json()["ok"]
    assert client.put(f"/api/instagram/posts/{first}", json={"cards": [CARD], "caption": "New"}).json()["posts"][0]["version"] == 2
    assert client.get(f"/api/instagram/posts/{first}/picture/1").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/instagram/posts/{first}/picture/2").status_code == 404
    assert client.get("/api/instagram/profile-picture").status_code == 200


def test_connecting_from_the_page_never_shows_the_token(client, http):
    http.add("/me?", json=ME)
    http.add("/me/conversations", json={"data": []})
    answer = client.post("/api/instagram/connect", json={"token": TOKEN})
    assert answer.json()["account"]["username"] == "adithya.builds" and TOKEN not in answer.text
    assert client.post("/api/instagram/disconnect").json()["account"] is None
    assert not os.path.exists(config.INSTAGRAM_TOKEN_FILE)


def test_without_a_connection_nothing_is_called(client):
    assert client.post("/api/instagram/check").json()["ok"]   # the http mock isn't installed: a call would really go out
    assert client.post("/api/instagram/chats/c1/send", json={"text": "Hi"}).json() == {"ok": False, "error": "Instagram isn't connected."}


def test_only_a_paired_phone_gets_the_first_messages(client, monkeypatch):
    import phone

    monkeypatch.setattr(config, "PHONE_ENABLED", True)
    store = services.get_store()
    dm = shop(store)
    assert client.get("/api/phone/instagram").status_code == 401
    paired = {"X-Tiga-Phone": phone.token(store)}
    body = client.get("/api/phone/instagram", headers=paired).json()
    assert body["items"][0]["chat_url"] == "https://ig.me/m/cafe_one"
    after = client.post(f"/api/phone/instagram/{dm['id']}", json={"outcome": "sent"}, headers=paired).json()
    assert (after["sent"], after["items"]) == (1, [])
    assert client.post(f"/api/phone/instagram/{dm['id']}", json={"outcome": "interested"}, headers=paired).status_code == 422


def test_other_devices_never_reach_the_instagram_page():
    assert not main._phone_route("/api/instagram") and not main._phone_route("/api/instagram/connect")
