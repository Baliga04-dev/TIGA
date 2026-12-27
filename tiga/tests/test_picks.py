import inspect
import re

import pytest

import config
import nera
import picks
import sitefacts
from mailer import UNCONFIRMED


def row(i, **kw):
    return {"id": i, "email": f"hi@shop{i}.in", "company": f"Shop {i}", "warnings": "", "edited_by": "nera", "parent_id": None,
            "followup_n": 0, "edit_note": "Nera saw: The \"Menu\" link on your website opens a page that isn't there.", **kw}


def shop(kind):
    return {"category": kind}


HOURS = 'Nera saw: Your website lists the opening hours as "11 PM - 8 PM", so the AM and PM look mixed up.'
AREA = "Nera saw: Your website doesn't say which part of Bengaluru you're in."


def ids(drafts, prospects=None, **kw):
    return [p["id"] for p in picks.best(drafts, prospects or {}, **kw)]


def test_the_strongest_finding_comes_first_with_its_reason():
    got = picks.best([row(1, edit_note=AREA), row(2), row(3, edit_note=HOURS)], {3: shop("cafe")})
    assert [p["id"] for p in got] == [3, 2, 1]
    assert got[0]["why"] == "Wrong opening hours on their site (café)" and "broken link" in got[1]["why"]


@pytest.mark.parametrize("why, kw", [
    ("nobody has checked it yet", {"edited_by": "", "edit_note": ""}),
    ("the address is only on the map", {"warnings": UNCONFIRMED}),
    ("nothing is wrong on their site", {"warnings": nera.NOTHING_WRONG, "edit_note": "Nera read their website"}),
    ("a chain", {"company": "Domino's Pizza"}),
])
def test_a_draft_that_is_not_ready_is_never_offered(why, kw):
    assert ids([row(1, **kw)]) == [], why


@pytest.mark.parametrize("email, website, own", [
    ("owner@gmail.com", "https://www.dosacorner.in", True), ("hi@dosacorner.in", "https://dosacorner.in/menu", True),
    ("care@gonative.live", "https://gonative.in", True), ("orders@mail.dosacorner.com", "http://dosacorner.in", True),
    ("service@atom.com", "http://petbonding.com", False), ("ceo@cadohospitality.com", "https://flechazo.in", False),
    ("hi@anything.in", "", True)])
def test_only_the_shops_own_address_is_offered(email, website, own):
    assert picks.own_address(email, website) is own
    assert bool(ids([row(1, email=email)], {1: shop("cafe") | {"website": website}})) is own


def test_schools_and_skipped_kinds_are_never_offered(monkeypatch):
    monkeypatch.setattr(config, "ANALYST_SKIP", {"gym"})
    assert ids([row(1), row(2), row(3), row(4)], {1: shop("school"), 2: shop("coaching"), 3: shop("gym"), 4: shop("cafe")}) == [4]


def test_kinds_of_shop_are_spread_and_only_five_come_back():
    drafts = [row(i) for i in range(1, 8)] + [row(8, edit_note=AREA + " The bottom of your website still says 2019.")]
    kinds = {i: shop("restaurant") for i in range(1, 8)} | {8: shop("clinic")}
    got = ids(drafts, kinds)
    assert len(got) == 5 and got[0] == 1 and 8 in got[:3]


def test_someone_waiting_for_an_answer_comes_before_any_stranger():
    answer = row(9, parent_id=1, edited_by="", edit_note="")
    follow_up = row(10, parent_id=2, followup_n=1, edited_by="", edit_note="")
    assert ids([row(3, edit_note=HOURS), follow_up, answer]) == [9, 3, 10]


def test_the_owners_own_words_count_as_checked():
    assert ids([row(1, edited_by="owner", edit_note="")]) == [1]


def test_every_kind_of_fact_can_be_read_back_from_a_note():
    """The signs live beside the sentences; a reworded sentence must fail here, not drop out of the list quietly."""
    source = inspect.getsource(sitefacts).replace(re.search(r"(?s)_SIGNS = \{.*?\}", inspect.getsource(sitefacts))[0], "")
    said = re.sub(r"[\"']\s*\n\s*f?[\"']", "", source + inspect.getsource(nera)).replace('\\"', '"')
    assert set(sitefacts._SIGNS) == set(sitefacts._ORDER) | {"no_website"} == set(picks.STRENGTH) == set(picks.WORDS)
    for kind, sign in sitefacts._SIGNS.items():
        assert sign in said, kind
        assert sitefacts.kinds_in(f"Nera saw: x {sign} y") == [kind]
