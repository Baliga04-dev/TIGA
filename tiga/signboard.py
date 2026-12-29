"""Pictures for Instagram, painted like the enamel boards over Bengaluru's shops.

Interface:
  draw(card, colour, n=1, of=1) -> JPEG bytes, 1080 x 1350
  profile_picture() -> JPEG bytes, 1080 x 1080 (Instagram crops it to a circle)
  problems(card) -> what is wrong with a card's words, before anything is drawn
  COLOURS, KINDS

A card is a dict: `kind` (KINDS), `head` (the big words; a line break is a new line on the board), and what its kind
needs. The same card always gives the same picture, so what the owner approves is what gets posted.
  sign     head, body
  list     head, rows (up to 5 short lines)
  browser  head, body, address, says (what the browser shows instead of the shop)
  phone    head, body, screen (a picture in signboard/, or empty for a drawn shop page with its hours)
"""
from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent / "signboard"
SIZE = (1080, 1350)
KINDS = {"sign", "list", "browser", "phone"}
HEAD_LIMIT, BODY_LIMIT, ROW_LIMIT, ROWS = 90, 200, 64, 5
FOOT = ("ADITHYA", "Websites and apps for shops", "Bengaluru")

# Enamel paints: the board, its lettering, the smaller text, and the strip along the bottom with its own lettering.
COLOURS = {
    "yellow": {"board": "#F5B81B", "head": "#A81E1A", "text": "#1B1A3A", "strip": "#1B2A6B", "on": "#FBE9BE"},
    "blue": {"board": "#1D3C93", "head": "#FFD447", "text": "#F3EFE2", "strip": "#B3241C", "on": "#FFF1D0"},
    "red": {"board": "#B3241C", "head": "#FFF1D0", "text": "#FFE2B8", "strip": "#F5B81B", "on": "#3A1210"},
    "green": {"board": "#0E5A45", "head": "#FFF1D0", "text": "#E4F0DC", "strip": "#F5B81B", "on": "#12352A"},
    "cream": {"board": "#F6EAD0", "head": "#1D3C93", "text": "#2A2540", "strip": "#0E5A45", "on": "#FFF1D0"},
}


def problems(card: dict) -> list[str]:
    out = []
    if card.get("kind") not in KINDS:
        return [f"a card must be one of: {', '.join(sorted(KINDS))}"]
    if not str(card.get("head", "")).strip():
        out.append("the board has no big words")
    for name, limit in (("head", HEAD_LIMIT), ("body", BODY_LIMIT), ("address", 28), ("says", 60)):
        if len(str(card.get(name, ""))) > limit:
            out.append(f"{name} is longer than {limit} characters")
    rows = card.get("rows", [])
    if card["kind"] == "list" and not 1 <= len(rows) <= ROWS:
        out.append(f"a list has 1 to {ROWS} lines")
    if any(len(str(r)) > ROW_LIMIT for r in rows):
        out.append(f"a line is longer than {ROW_LIMIT} characters")
    return out


# --------------------------------------------------------------------------------------------- the brush
@lru_cache(maxsize=256)
def _font(size: int, weight: int, width: int):
    from PIL import ImageFont   # only here: Tiga starts without Pillow, and says so when a picture is asked for

    font = ImageFont.truetype(str(HERE / "bricolage-grotesque.woff2"), size)
    font.set_variation_by_axes([max(12, min(96, size)), weight, width])
    return font


def _wrap(text: str, font, width: float) -> list[str]:
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            longer = f"{line} {word}".strip()
            if line and font.getlength(longer) > width:
                out.append(line)
                line = word
            else:
                line = longer
        out.append(line)
    return out


class _Board:
    def __init__(self, colour: str, size=SIZE):
        from PIL import Image, ImageDraw

        self.paint = COLOURS[colour]
        self.scale = 2   # drawn at twice the size, then reduced, so edges are smooth
        self.w, self.h = size
        self.image = Image.new("RGB", (self.w * 2, self.h * 2), self.paint["board"])
        self.pen = ImageDraw.Draw(self.image)

    def box(self, x0, y0, x1, y1, fill=None, line=None, thick=0, radius=0):
        self.pen.rounded_rectangle([v * 2 for v in (x0, y0, x1, y1)], radius=radius * 2, fill=fill, outline=line, width=int(thick * 2))

    def dot(self, x, y, r, fill):
        self.pen.ellipse([(x - r) * 2, (y - r) * 2, (x + r) * 2, (y + r) * 2], fill=fill)

    def stroke(self, points, fill, thick):
        self.pen.line([(x * 2, y * 2) for x, y in points], fill=fill, width=int(thick * 2), joint="curve")

    def words(self, x, y, text, size, fill, weight=500, width=90, anchor="ls"):
        self.pen.text((x * 2, y * 2), text, font=_font(int(size * 2), weight, width), fill=fill, anchor=anchor)

    def length(self, text, size, weight=500, width=90) -> float:
        return _font(int(size * 2), weight, width).getlength(text) / 2

    def fill_box(self, text, x0, y0, x1, y1, *, biggest, fill, weight=800, width=75, tight=0.92) -> float:
        """Big lettering, as large as the space allows. Returns where it ends."""
        size = biggest
        while size > 30:
            font = _font(int(size * 2), weight, width)
            lines = _wrap(text, font, (x1 - x0) * 2)
            if all(font.getlength(s) <= (x1 - x0) * 2 for s in lines) and len(lines) * size * tight <= y1 - y0:
                break
            size -= 2
        for i, s in enumerate(lines):
            self.words(x0, y0 + size * 0.76 + i * size * tight, s, size, fill, weight, width)
        return y0 + size * 0.76 + (len(lines) - 1) * size * tight + size * 0.2

    def paragraph(self, text, x0, y, x1, size, fill, weight=500, width=92, lead=1.3) -> float:
        for s in _wrap(text, _font(int(size * 2), weight, width), (x1 - x0) * 2):
            self.words(x0, y + size * 0.8, s, size, fill, weight, width)
            y += size * lead
        return y

    def jpeg(self) -> bytes:
        from PIL import Image

        out = io.BytesIO()
        self.image.resize((self.w, self.h), Image.LANCZOS).save(out, "JPEG", quality=92, subsampling=0, optimize=True)
        return out.getvalue()


def _screw(b: _Board, x: float, y: float, turn: int) -> None:
    b.dot(x + 1.5, y + 2, 13, "#00000055" if b.image.mode == "RGBA" else _mix(b.paint["board"], "#000000", 0.28))
    b.dot(x, y, 12, "#C9CDD3")
    b.dot(x - 1.5, y - 2, 9.5, "#E9ECEF")
    dx, dy = ((7, 3), (3, 7), (7, -3), (2, 7.5))[turn % 4]
    b.stroke([(x - dx, y - dy), (x + dx, y + dy)], "#7D838C", 2.6)


def _mix(a: str, b: str, part: float) -> str:
    pa, pb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * part):02X}" for x, y in zip(pa, pb))


EDGE, STRIP = 72, 1206   # where words start, and the top of the strip along the bottom


def _frame(b: _Board, n: int, of: int) -> None:
    p = b.paint
    b.box(26, 26, 1054, 1324, line=p["head"], thick=5, radius=20)
    b.pen.rounded_rectangle([v * 2 for v in (40, STRIP, 1040, 1310)], radius=16, fill=p["strip"])
    b.words(EDGE, STRIP + 68, FOOT[0], 50, p["on"], 800, 80)
    x = EDGE + b.length(FOOT[0], 50, 800, 80) + 28
    b.words(x, STRIP + 66, FOOT[1], 34, p["on"], 500, 84)
    b.words(1008, STRIP + 66, FOOT[2], 34, p["on"], 500, 84, anchor="rs")
    for i, (x, y) in enumerate(((58, 58), (1022, 58))):
        _screw(b, x, y, i + n)
    if of > 1:
        for i in range(of):   # which board of the row this is
            x = 540 + (i - (of - 1) / 2) * 30
            b.dot(x, 60, 8, p["head"])
            if i != n - 1:
                b.dot(x, 60, 5, p["board"])


def draw(card: dict, colour: str, n: int = 1, of: int = 1) -> bytes:
    if wrong := problems(card):
        raise ValueError("; ".join(wrong))
    b = _Board(colour)
    _frame(b, n, of)
    {"sign": _sign, "list": _list, "browser": _browser, "phone": _phone}[card["kind"]](b, card)
    return b.jpeg()


def _sign(b: _Board, card: dict) -> None:
    body = str(card.get("body", ""))
    font = _font(92, 500, 92)
    tall = len(_wrap(body, font, (1008 - EDGE) * 2)) * 46 * 1.32 if body else 0
    b.fill_box(card["head"], EDGE, 122, 1008, STRIP - 66 - tall - (40 if body else 0), biggest=230, fill=b.paint["head"])
    if body:
        b.paragraph(body, EDGE, STRIP - 56 - tall, 1008, 46, b.paint["text"], lead=1.32)


def _list(b: _Board, card: dict) -> None:
    rows = [str(r) for r in card["rows"]]
    end = b.fill_box(card["head"], EDGE, 122, 1008, 480, biggest=150, fill=b.paint["head"])
    y, room = end + 34, (STRIP - 50 - end - 34) / len(rows)
    room = min(room, 190)
    for i, row in enumerate(rows):
        top = y + i * room
        b.box(EDGE, top, 1008, top + 3, fill=b.paint["head"])
        b.words(EDGE, top + room * 0.5 + 25, str(i + 1), 72, b.paint["head"], 800, 75)
        lines = _wrap(row, _font(88, 550, 90), (1008 - EDGE - 96) * 2)
        for j, s in enumerate(lines):
            b.words(EDGE + 96, top + room * 0.5 + 16 + (j - (len(lines) - 1) / 2) * 52, s, 44, b.paint["text"], 550, 90)


def _browser(b: _Board, card: dict) -> None:
    end = b.fill_box(card["head"], EDGE, 122, 1008, 560, biggest=190, fill=b.paint["head"])
    body = str(card.get("body", ""))
    tall = len(_wrap(body, _font(84, 500, 92), (1008 - EDGE) * 2)) * 42 * 1.3 if body else 0
    top, bottom = end + 30, STRIP - 60 - tall - (28 if body else 0)
    b.box(EDGE + 8, top + 10, 1016, bottom + 10, fill=_mix(b.paint["board"], "#000000", 0.25), radius=22)
    b.box(EDGE, top, 1008, bottom, fill="#FBFBF8", radius=22)
    b.pen.rounded_rectangle([v * 2 for v in (EDGE, top, 1008, top + 92)], radius=44, fill="#DDE0E3", corners=(True, True, False, False))
    for i in range(3):
        b.dot(EDGE + 40 + i * 30, top + 46, 9, "#A9AEB5")
    b.box(EDGE + 140, top + 20, 980, top + 72, fill="#FFFFFF", radius=26)
    b.words(EDGE + 172, top + 57, card.get("address", "yourshop.in"), 32, "#3C4148", 500, 92)
    middle, says = (top + 92 + bottom) / 2, str(card.get("says", "This site can't be reached"))
    b.box(500, middle - 98, 580, middle - 2, line="#9BA1A9", thick=5, radius=8)   # a page with a sad face
    for x in (524, 556):
        b.dot(x, middle - 62, 5, "#9BA1A9")
    b.pen.arc([v * 2 for v in (522, middle - 42, 558, middle - 14)], 200, 340, fill="#9BA1A9", width=9)
    lines = _wrap(says, _font(80, 650, 90), 760 * 2)
    for i, s in enumerate(lines):
        b.words(540, middle + 58 + i * 48, s, 40, "#3C4148", 650, 90, anchor="ms")
    if body:
        b.paragraph(body, EDGE, STRIP - 48 - tall, 1008, 42, b.paint["text"], lead=1.3)


def _phone(b: _Board, card: dict) -> None:
    from PIL import Image, ImageDraw

    x0, x1, top = 556, 1000, 150
    b.fill_box(card["head"], EDGE, 122, 520, 760, biggest=150, fill=b.paint["head"])
    body = str(card.get("body", ""))
    tall = len(_wrap(body, _font(76, 500, 90), (520 - EDGE) * 2)) * 38 * 1.3 if body else 0
    if body:
        b.paragraph(body, EDGE, STRIP - 48 - tall, 520, 38, b.paint["text"], width=90, lead=1.3)
    b.box(x0 + 10, top + 12, x1 + 10, STRIP, fill=_mix(b.paint["board"], "#000000", 0.25), radius=56)
    screen = Image.new("RGB", (int(x1 - x0 - 28) * 2, int(STRIP - top - 14) * 2), "#FFFFFF")
    if card.get("screen"):
        with Image.open(HERE / Path(str(card["screen"])).name) as picture:
            picture = picture.convert("RGB")
            tall_as = round(picture.height * screen.width / picture.width)
            screen.paste(picture.resize((screen.width, tall_as), Image.LANCZOS), (0, 0))
    else:
        _shop_page(screen)
    b.pen.rounded_rectangle([v * 2 for v in (x0, top, x1, STRIP)], radius=108, fill="#15161B", corners=(True, True, False, False))
    mask = Image.new("L", screen.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, *screen.size], radius=84, fill=255, corners=(True, True, False, False))
    b.image.paste(screen, (int(x0 + 14) * 2, int(top + 14) * 2), mask)


def _shop_page(screen) -> None:
    """The top of a shop's page with what people came for: open or not, until when, and a button to call."""
    from PIL import ImageDraw

    pen, w = ImageDraw.Draw(screen), screen.width
    say = lambda x, y, t, s, c, wt=500, wd=92, a="ls": pen.text((x, y), t, font=_font(s, wt, wd), fill=c, anchor=a)
    pen.rectangle([0, 0, w, 150], fill="#F4EFE4")
    say(48, 104, "Your shop", 58, "#1B1A3A", 750, 85)
    pen.ellipse([48, 226, 76, 254], fill="#1E8E4F")
    say(96, 256, "Open now", 50, "#1E8E4F", 700)
    say(48, 372, "till 9 PM", 128, "#1B1A3A", 800, 75)
    for i, (day, hours) in enumerate((("Mon to Sat", "10 AM - 9 PM"), ("Sunday", "10 AM - 2 PM"), ("Festivals", "Check here first"))):
        y = 486 + i * 78
        say(48, y, day, 40, "#5B5870")
        say(w - 48, y, hours, 40, "#1B1A3A", 600, 88, "rs")
        pen.line([48, y + 28, w - 48, y + 28], fill="#E5E1D6", width=3)
    for i, (label, fill, ink) in enumerate((("Call the shop", "#1D3C93", "#FFFFFF"), ("WhatsApp", "#1E8E4F", "#FFFFFF"), ("Directions", "#EDE8DB", "#1B1A3A"))):
        y = 760 + i * 142
        pen.rounded_rectangle([48, y, w - 48, y + 116], radius=58, fill=fill)
        say(w / 2, y + 76, label, 50, ink, 650, 92, "ms")
    pen.rounded_rectangle([48, 1220, w - 48, 1220 + 700], radius=36, fill="#F4EFE4")
    say(84, 1310, "Today's specials", 46, "#1B1A3A", 700)
    for i in range(4):
        pen.rounded_rectangle([84, 1366 + i * 70, w - 84 - i * 60, 1390 + i * 70], radius=12, fill="#DDD5C2")


def profile_picture() -> bytes:
    """A round yellow board with one letter, readable at the size of a fingernail."""
    b = _Board("yellow", (1080, 1080))
    b.dot(540, 540, 500, b.paint["head"])
    b.dot(540, 540, 474, b.paint["board"])
    b.words(540, 752, "A", 660, b.paint["head"], 800, 100, anchor="ms")
    b.box(300, 796, 780, 830, fill=b.paint["strip"], radius=6)
    return b.jpeg()
