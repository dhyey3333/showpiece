"""Slide layouts. Each takes the slide's content (a dict from the spec) and places it on the 12-column grid of a
960 x 540 pt canvas. Text is fitted, never squeezed: a title steps down a few sizes and then the build fails with
a message saying how many words to cut, because shrinking text until it fits is what makes generated decks look
generated. Shape names are stable roles so PowerPoint's Morph can pair them across slides.

Most layouts have more than one composition (VARIANTS). A spec can name one with "variant"; otherwise the layout
ranks the ones that suit its content and takes the first that fits, swapping the first two when the last slide of
the same layout used the first, so two slides of one layout don't look the same. A deck has one text scale:
build_slides picks the largest at which every slide fits, so body text is one size on every slide, and only display
text (cover, section, closing, statement, quote) and figures grow into the room a slide has."""
from __future__ import annotations

import re
from pathlib import Path

from PIL import Image as PILImage

from .baseline import shift
from .check import _blend, _image_color
from .metrics import FONTS
from .motion import apply as apply_motion, mode_problem
from .scene import Chart, Ellipse, Image, Line, Rect, Slide, Table, Text
from .text import (MARK, NBSP, SLACK, FitError, Style, balanced, fit, height, ink, keep_groups, plain, smart_spec,
                   widont, width, wrap)
from .theme import DECK, MIN_SIZE, SIZES, Theme, contrast, mix, readable


class SpecError(ValueError):
    pass


BALANCE = ("display", "title", "h3", "lead", "quote")  # headings and lead lines are balanced when they wrap
HANG = 186.0    # content under a title at the top starts on this line on every slide, as on a printed grid
GAP = 36.0      # the least room between a title and what follows it


HEADINGS = ("display", "title")      # roles whose figures stay on a line with the word they count (keep_groups)


class Ctx:
    """Everything a layout needs: the theme, the grid, styles, and helpers that place fitted text."""

    def __init__(self, theme: Theme, base_dir: Path, cache: Path, deck: dict):
        self.t, self.c, self.f = theme, theme.colors, theme.fonts
        self.W, self.H = DECK["w"], DECK["h"]
        self.x0, self.x1 = DECK["mx"], DECK["w"] - DECK["mx"]
        self.top, self.bottom = DECK["mt"], DECK["h"] - DECK["mb"]
        self.colw = (self.x1 - self.x0 - (DECK["cols"] - 1) * DECK["gutter"]) / DECK["cols"]
        self.gut = DECK["gutter"]
        self.base, self.cache, self.deck = base_dir, cache, deck
        self.radius = {"sharp": 0.0, "soft": 8.0, "round": 16.0}[deck.get("radius", "soft")]
        self.sizes, self.mins = SIZES, MIN_SIZE   # posters (poster.py) bring their own scale
        self.k = 1.0                              # the deck's text scale: build_slides picks one per deck
        self.last: dict[str, str] = {}            # layout -> the composition its last slide used

    # grid ----------------------------------------------------------------------------------------------
    def col(self, start: int, span: int) -> tuple[float, float]:
        """x and width of `span` columns starting at column `start` (1-based)."""
        x = self.x0 + (start - 1) * (self.colw + self.gut)
        return x, span * self.colw + (span - 1) * self.gut

    def split(self, n: int, x: float | None = None, w: float | None = None, gap: float | None = None):
        """n equal boxes across x..x+w."""
        x = self.x0 if x is None else x
        w = (self.x1 - self.x0) if w is None else w
        gap = self.gut * 2 if gap is None else gap
        bw = (w - gap * (n - 1)) / n
        return [(x + i * (bw + gap), bw) for i in range(n)]

    # type ----------------------------------------------------------------------------------------------
    def style(self, role: str, color: str | None = None, align: str = "left", size: float | None = None) -> Style:
        f = self.f
        serif_head = f["kind"] == "serif"
        sz, lh = self.sizes[role]
        size = size or sz
        # headings are tracked by size (Theme.track): 0 at 24 pt, the pairing's tightest from 96 pt
        if role in ("display", "title", "number", "stat"):
            fam, wt, track, upper = f["head"], f["head_w"], self.t.track(size), f["upper"]
        elif role == "h3":
            fam, wt, track, upper = (f["head"], f["head_w"], self.t.track(size), False) if serif_head \
                else (f["body"], 700, self.t.track(size, head=False), False)
        elif role == "quote":
            ok = f"{f['head']}|400" in FONTS and not f["upper"]
            fam, wt, track, upper = (f["head"], 400, self.t.track(size), False) if ok \
                else (f["body"], 400, self.t.track(size, head=False), False)
        elif role == "label":
            fam, wt, track, upper = f["label"], 700, 0.01, False
        else:  # lead, body, small
            fam, wt, track, upper = f["body"], 400, 0.0, False
        return Style(fam, wt, size, lh, color or self.c["ink"], align, track, upper)

    def text(self, sl: Slide, name: str, s: str, x: float, y: float, w: float, role: str, *, what: str,
             color: str | None = None, lines: int = 2, min_size: float | None = None, align: str = "left",
             size: float | None = None, h: float | None = None, valign: str = "top", para_gap: float = 0.0,
             bullets: bool = False, accent: str | None = None, kind: str | None = None,
             weight: int | None = None) -> Text:
        s = keep_groups(s, numbers=role in HEADINGS)
        st = self.style(role, color, align, size)
        if weight:                      # set before fitting, so the text is measured at the weight it is drawn in
            st.weight = weight
        floor = min_size if min_size is not None else st.size   # text keeps its size unless a layout allows less
        bw = w - (18 if bullets else 0)
        st = fit(s, st, bw, lines + plain(s).count("\n"), floor, what)
        if role in BALANCE and align == "left" and not bullets and h is None:
            w = bw = balanced(s, st, bw)
        elif align == "left" and role in ("lead", "body", "small"):
            s = widont(s, st, bw)
        need = height(s, st, bw, para_gap)
        mark = accent or self.c["accent_text"]
        if MARK.search(s) and mark.upper() == st.color.upper():
            # mono: the accent is the ink, so **marked** words would vanish into the sentence; the rest goes muted
            # instead (bold would widen the text past what was measured)
            st.color = self.c["muted"]
        t = Text(x, y, w, h if h is not None else need, name=name, text=s, style=st, valign=valign,
                 para_gap=para_gap, bullets=bullets, role=kind or ("title" if role in ("display", "title", "number", "stat")
                                                                 else "label" if role == "label" else "body"),
                 accent=accent or self.c["accent_text"])
        sl.add(t)
        return t

    def sz(self, base: float, floor: float = 16) -> int:
        """A text size at the deck's scale: the same on every slide."""
        return sz(base, self.k, floor)

    def bullet(self, body: str) -> str:
        """The colour of bullet dots: quiet, unless the text marks words, which take the accent."""
        return self.c["accent_text"] if MARK.search(body) else self.c["muted"]

    # pictures ------------------------------------------------------------------------------------------
    def image(self, src: str, what: str) -> tuple[str, tuple[int, int]]:
        # The scripts make no network calls: a picture is a file next to the spec (S17)
        if re.match(r"https?://", src):
            raise SpecError(f"{what}: '{src}' is a web address; save the picture next to the spec (with its "
                            f"licence checked) and give its file name")
        p = (self.base / src).resolve()
        if not p.exists():
            raise SpecError(f"{what}: image not found: {src}")
        with PILImage.open(p) as im:
            if im.format == "WEBP" or im.mode not in ("RGB", "RGBA", "L"):  # PowerPoint can't read WebP
                q = self.cache / (p.stem + ".png")
                self.cache.mkdir(parents=True, exist_ok=True)
                im.convert("RGBA" if "A" in im.mode else "RGB").save(q)
                p = q
            size = im.size
        return str(p), size

    def picture(self, sl: Slide, name: str, img, x, y, w, h, what: str, radius: float = 0.0, shape: str = "rect",
                focus: tuple | None = None):
        if isinstance(img, str):
            img = {"src": img}
        path, px = self.image(img["src"], what)
        focus = tuple(img.get("focus", focus or (0.5, 0.5)))
        return sl.add(Image(x, y, w, h, name=name, src=path, radius=radius, shape=shape, focus=focus,
                            subject="focus" in img, alt=img.get("alt", ""), px=px))

    # pieces --------------------------------------------------------------------------------------------
    def head(self, sl: Slide, s: dict, n: int, x: float | None = None, w: float | None = None,
             y: float | None = None, color: str | None = None, lines: int = 2) -> float:
        """Kicker and title at the top. Returns the y where content may start. The kicker is quiet: the accent
        is kept for the one thing on the slide that matters."""
        x = self.x0 if x is None else x
        w = self.col(1, 10)[1] if w is None else w
        y = self.top if y is None else y
        if s.get("kicker"):
            k = self.text(sl, "kicker", s["kicker"], x, y, w, "label", what=f"slide {n} kicker",
                          color=self.c["muted"] if color is None else color, lines=1)
            y = k.y + k.h + 10
        if s.get("title"):
            t = self.text(sl, "title", s["title"], x, y, w, "title", what=f"slide {n} title",
                          color=color, lines=lines, min_size=28)
            y = t.y + t.h
        return y

    def footer(self, sl: Slide, n: int, total: int, color: str | None = None, area: tuple | None = None):
        """Footer text left, page number right, set quietly (regular weight, muted), inside `area` (x0, x1) when
        part of the slide is a photo. A deck turns them off with "footer": "" and "page_numbers": false. Display
        slides (cover, section, statement, closing, quote, a photo, a figure on its own) have neither."""
        col = color or self.c["muted"]
        x0, x1 = area or (self.x0, self.x1)
        y = self.H - 30
        if self.deck.get("footer") and x1 - x0 > 260:
            try:
                self.text(sl, "footer", self.deck["footer"], x0, y, min(500, x1 - x0 - 80), "label", what="footer",
                          color=col, lines=1, size=11, min_size=11, weight=400)
            except FitError:
                pass  # a long footer on a half-width slide is dropped there, never squeezed
        if self.deck.get("page_numbers", True) is not False:
            self.text(sl, "page", f"{n:02d}", x1 - 60, y, 60, "label", what="page", color=col, lines=1, size=11,
                      min_size=11, align="right", weight=400)


SCALES = (1.2, 1.12, 1.06, 1.0, 0.94)   # the deck's text scale, largest first: body 20, 19, 18, 17, 16 pt


def sz(base: float, scale: float, floor: float = 16) -> int:
    """A text size at a scale."""
    return max(int(floor), round(base * scale))


# vertical metrics: where the letters sit in their box, so type lines up by cap height and baseline ------------
def _face(st: Style) -> str:
    return f"{st.family}|{st.weight}"


def base_off(st: Style) -> float:
    """pt from the top of a text box to its first baseline (both renderers put it there, baseline.py)."""
    f = FONTS[_face(st)]
    asc, desc = f["asc"] / 1000, f["desc"] / 1000
    return ((st.line - asc - desc) / 2 + asc + shift(_face(st), st.line)) * st.size


def cap_off(st: Style) -> float:
    """pt from the top of a text box to the top of its first line's capitals (negative: above the box)."""
    return base_off(st) - FONTS[_face(st)]["cap"] / 1000 * st.size


def nlines(t: Text) -> int:
    return max(1, round((t.h - plain(t.text).count("\n") * t.para_gap) / t.style.lh))


def cap_top(t: Text) -> float:
    return t.y + cap_off(t.style)


def last_base(t: Text) -> float:
    return t.y + base_off(t.style) + (nlines(t) - 1) * t.style.lh


def at_cap(t: Text, y: float) -> Text:
    """Move a text so the top of its capitals is at y."""
    t.y = y - cap_off(t.style)
    return t


def at_base(t: Text, y: float) -> Text:
    """Move a text so its last baseline is at y."""
    t.y = y - base_off(t.style) - (nlines(t) - 1) * t.style.lh
    return t


def fill_size(ctx: Ctx, s: str, role: str, w: float, cap_h: float | None = None, hi: float = 400,
              lo: float = 40, drop: float | None = None) -> int:
    """The size at which a one-line text (a figure) spans width w, no taller than cap_h from cap top to baseline
    and no more than `drop` from cap top to the bottom of its box (texts must not share boxes: the checker
    compares boxes, and a figure's box runs a quarter of its size below the baseline)."""
    parts = plain(keep_groups(s)).split("\n")

    def ems_at(sz: float) -> tuple[float, Style]:
        # headings are tracked by size (S19), so a text's width per point changes with its size: measure each
        # candidate size with its own tracking, as ctx.text will set it
        st = ctx.style(role, size=float(sz))
        return max(width(p, st) for p in parts) / sz, st

    size = 100.0
    for _ in range(4):
        ems, _ = ems_at(size)
        size = max(1.0, w * SLACK / max(ems, 0.01) - 0.5)
    st = ctx.style(role, size=100.0)  # heights per point don't depend on tracking: read them at 100 pt
    if cap_h is not None:
        size = min(size, cap_h / (FONTS[_face(st)]["cap"] / 1000))
    if drop is not None:
        size = min(size, drop / ((st.lh - cap_off(st) + ink(st)[1]) / 100.0))
    size = int(max(lo, min(hi, size)))
    while size > lo and ems_at(size)[0] * size > w * SLACK:
        size -= 1
    return size


def tint(fg: str, bg: str, target: float = 3.0) -> str:
    """The faintest mix of fg into bg that still reads at `target` contrast: a big numeral set as a graphic."""
    for i in range(1, 21):
        col = mix(bg, fg, i / 20)
        if contrast(col, bg) >= target + 0.15:
            return col
    return fg


def hold_marks(s: str) -> str:
    """A **marked** phrase of up to three words is one unit: "trial / box" broken over two lines reads as two."""
    return MARK.sub(lambda m: f"**{m.group(1).replace(' ', NBSP)}**" if len(m.group(1).split()) <= 3 else m.group(0),
                    s)


def centre_balance(t: Text, x: float, w: float) -> Text:
    """A centred heading's box narrowed to its balanced width, centred in x..x+w (same lines, even lengths)."""
    bw = balanced(t.text, t.style, w)
    t.x, t.w = x + (w - bw) / 2, bw
    return t


_SAMPLES: dict = {}


def _under(im: Image, box) -> str:
    """check._image_color, remembered: the deck's scale is found by building slides more than once."""
    key = (im.src, im.x, im.y, im.w, im.h, im.focus, tuple(round(v, 1) for v in box))
    if key not in _SAMPLES:
        _SAMPLES[key] = _image_color(im, box)
    return _SAMPLES[key]


def scrim(ctx: Ctx, sl: Slide, im: Image, texts: list, edge: str) -> float:
    """The lightest scrim that lets every text over a photo reach its contrast, measured on the photo under each
    text the way the checker measures it: a flat band behind the text and a fade into the photo. A photo dark
    enough where the text sits gets none. Returns the band's opacity."""
    need = 0.0
    for t in texts:
        under = _under(im, t.box)
        large = t.style.size >= 24 or (t.style.weight >= 700 and t.style.size >= 18.66)
        target = (3.0 if large else 4.5) + 0.3
        a = 0.0
        while a < 0.9 and contrast(t.style.color, _blend(under, "#000000", a)) < target:
            a += 0.02
        need = max(need, round(a, 2))
    if need <= 0:
        return 0.0
    at = sl.shapes.index(im) + 1
    if edge == "bottom":
        y = max(0.0, min(t.y for t in texts) - 28)
        fy = max(0.0, y - 120)
        add = [Rect(0, fy, ctx.W, y - fy, name="scrim.fade", fill="#000000", gradient=("#000000", 0.0, "#000000",
                                                                                        need, 90))] if y - fy > 8 else []
        add.append(Rect(0, y, ctx.W, ctx.H - y, name="scrim", fill="#000000", opacity=need))
    else:
        y = min(ctx.H, max(t.y + t.h for t in texts) + 24)
        fh = min(120.0, ctx.H - y)
        add = [Rect(0, 0, ctx.W, y, name="scrim", fill="#000000", opacity=need)]
        if fh > 8:
            add.append(Rect(0, y, ctx.W, fh, name="scrim.fade", fill="#000000",
                            gradient=("#000000", need, "#000000", 0.0, 90)))
    sl.shapes[at:at] = add
    return need


def fitted(sl: Slide, ctx: Ctx, y0: float, body, n: int, layout: str, settle: float = 0.0,
           y_min: float | None = None) -> float:
    """Lay out a slide's body at the deck's text scale with its top at y0 (the hang line under a title) or, if it
    runs past the bottom from there, at y_min (just under the title). `body(slide, scale, y)` draws into the slide
    it is given. `settle` moves it down into the room left below (0: it stays up). Returns its bottom."""
    bot = y0
    for y in [y0] + ([y_min] if y_min is not None and y_min < y0 - 1 else []):
        trial = Slide()
        body(trial, ctx.k, y)
        if not trial.shapes:
            return y
        bot = max(s.y + s.h for s in trial.shapes)
        if bot <= ctx.bottom + 0.5:
            down = max(0.0, (ctx.bottom - bot) * settle)
            for s in trial.shapes:
                s.y += down
            sl.shapes.extend(trial.shapes)
            return bot + down
    raise SpecError(f"slide {n} ({layout}) runs {bot - ctx.bottom:.0f} pt past the bottom: shorten the texts or "
                    f"split the slide")


def top_head(ctx: Ctx, sl: Slide, s: dict, n: int, **kw) -> tuple[float, float]:
    """Kicker and title at the top. Returns where the content goes: the hang line, and the highest it may start
    when it is too tall for that."""
    y = ctx.head(sl, s, n, **kw)
    if y <= ctx.top + 0.5:
        return ctx.top, ctx.top
    return max(HANG, y + GAP), y + GAP


def side_head(ctx: Ctx, sl: Slide, s: dict, n: int, span: int = 5, lines: int = 4) -> float:
    """Kicker and title in a column at the left, for a composition whose content runs down the right. Returns the
    line the content's top aligns to: the top of the first line's capitals."""
    ctx.head(sl, s, n, w=ctx.col(1, span)[1], lines=lines)
    first = next((t for t in sl.shapes if isinstance(t, Text) and t.name in ("kicker", "title")), None)
    return cap_top(first) if first else ctx.top


def align_rows(blocks: list[list], y: float, gaps: list[float]) -> float:
    """blocks[c][k] is column c's k-th text block, or None. Block k starts at the same height in every column (a
    title that wraps in one column pushes every column's text down, so the texts line up); a row no column uses is
    skipped with its gap. Returns the bottom."""
    bottom = y
    for k, gap in enumerate(gaps + [0]):
        row = [col[k] for col in blocks if k < len(col) and col[k] is not None]
        if not row:
            continue
        for b in row:
            b.y = y
        bottom = y + max(b.h for b in row)
        y = bottom + gap
    return bottom


def need(s: dict, n: int, layout: str, *keys):
    missing = [k for k in keys if not s.get(k)]
    if missing:
        raise SpecError(f"slide {n} ({layout}) needs: {', '.join(missing)}")


def items(s: dict, key: str, n: int, layout: str, lo: int, hi: int) -> list:
    v = s.get(key) or []
    if not lo <= len(v) <= hi:
        raise SpecError(f"slide {n} ({layout}) takes {lo} to {hi} {key}; it has {len(v)}. "
                        + ("Split it over two slides." if len(v) > hi else ""))
    return [x if isinstance(x, dict) else {"text": str(x)} for x in v]


def pick(s: dict, n: int, layout: str, count: int, noun: str, key: str = "highlight", default=None):
    """The highlighted item's index, or None: with no highlight nothing on the slide takes the accent."""
    hl = s.get(key, default)
    if hl is not None and not (isinstance(hl, int) and not isinstance(hl, bool) and 0 <= hl < count):
        raise SpecError(f"slide {n} ({layout}): {key} is the number of {noun} counted from 0 (0 to {count - 1})")
    return hl


def display_title(ctx: Ctx, sl: Slide, s, x: float, w: float, n: int, color: str, lines: int,
                  caps: tuple = (1.6, 1.6), room: float | None = None, align: str = "left") -> Text:
    """A cover, section or closing title at the display size or bigger: the largest size at which it keeps to
    `lines` lines, at most caps[k-1] times the display size when it takes k lines (k past the end of caps: the
    display size) and no taller than `room`. A product name alone on a cover is set like a poster; a long title
    is not blown up."""
    t = ctx.text(sl, "title", s["title"], x, 0, w, "display", what=f"slide {n} title", color=color, lines=lines,
                 min_size=40, align=align)
    base = ctx.style("display").size
    if t.style.size < base:
        return t
    for size in range(int(max(caps) * base), int(base), -2):
        try:
            big = ctx.text(Slide(), "title", s["title"], x, 0, w, "display", what=f"slide {n} title", color=color,
                           lines=lines, size=size, min_size=size, align=align)
        except FitError:
            continue
        k = nlines(big)
        if k > len(caps) or size > caps[k - 1] * base + 0.01 or (room is not None and big.h > room):
            continue
        sl.shapes.remove(t)
        sl.add(big)
        return big
    return t


def stack_height(blocks: list[tuple[float, float]]) -> float:
    return sum(h + g for h, g in blocks) - (blocks[-1][1] if blocks else 0)


# Compositions per layout; the first is the default. compose() picks one.
VARIANTS = {
    "cover": ("plain", "accent", "split", "full"),
    "section": ("accent", "plain"),
    "statement": ("left", "center"),
    "number": ("hero", "center", "side"),
    "stats": ("columns", "rows", "grid"),
    "points": ("columns", "list", "grid"),
    "text": ("wide", "sidebar"),
    "split": ("half", "wide"),
    "image": ("overlay", "inset"),
    "quote": ("display", "center", "image"),
    "compare": ("columns", "panels"),
    "timeline": ("axis",),
    "process": ("steps", "rows"),
    "cards": ("columns", "rows"),
    "agenda": ("sidebar", "list"),
    "team": ("portraits", "names", "list"),
    "closing": ("plain", "accent", "center"),
    "figure": ("side",),
    "logos": ("wall",),
    "product": ("screen", "phone"),
}


def compose(s: dict, n: int, ctx: Ctx, layout: str, ranked: list[str], draw) -> Slide:
    """Draw the slide in the composition the spec names ("variant"), or else in the first of `ranked` (the ones
    that suit the content, best first) that fits. When the last slide with this layout used the first, the first
    two swap, so a deck's two point slides or two numbers don't look the same."""
    allowed = VARIANTS[layout]
    v = s.get("variant")
    if v is not None:
        if v not in allowed:
            raise SpecError(f"slide {n} ({layout}): variant '{v}' is not one of: {', '.join(allowed)}")
        order = [v]
    else:
        order = [r for r in ranked if r in allowed] or [allowed[0]]
        if len(order) > 1 and ctx.last.get(layout) == order[0]:
            order[0], order[1] = order[1], order[0]
    errors = []
    for v in order:
        try:
            sl = draw(v)
        except (FitError, SpecError) as e:
            errors.append(e)
            continue
        sl.variant = v
        ctx.last[layout] = v
        return sl
    raise errors[-1]


# ---------------------------------------------------------------------------------------------------------
# layouts. Every one: (spec dict, slide number, total, ctx) -> Slide


def masthead(ctx: Ctx, sl: Slide, s: dict, n: int, x: float, w: float, color: str) -> list[Text]:
    """The kicker at the top left and the meta line (author, date) at the top right on the same baseline, or
    under the kicker when the two don't fit side by side."""
    out, k = [], None
    mw = width(plain(keep_groups(s["meta"])), ctx.style("small")) / SLACK + 2 if s.get("meta") else 0
    kw = width(plain(keep_groups(s["kicker"])), ctx.style("label")) / SLACK + 2 if s.get("kicker") else 0
    beside = bool(mw) and mw + kw + 48 <= w
    if s.get("kicker"):
        k = ctx.text(sl, "kicker", s["kicker"], x, ctx.top, min(w, kw) if beside else w, "label",
                     what=f"slide {n} kicker", color=color, lines=1)
        out.append(k)
    if s.get("meta"):
        if beside:
            m = ctx.text(sl, "meta", s["meta"], x + w - mw, ctx.top, mw, "small", what=f"slide {n} meta",
                         color=color, lines=1, align="right")
            if k:
                at_base(m, last_base(k))
        else:
            m = ctx.text(sl, "meta", s["meta"], x, k.y + k.h + 6 if k else ctx.top, w, "small",
                         what=f"slide {n} meta", color=color, lines=2)
        out.append(m)
    return out


def cover(s, n, total, ctx: Ctx):
    need(s, n, "cover", "title")
    return compose(s, n, ctx, "cover", ["split", "full"] if s.get("image") else ["plain"],
                   lambda v: _cover(s, n, ctx, v))


def _cover(s, n, ctx: Ctx, v):
    """A masthead along the top and the title as large as the page allows, standing on the bottom margin with the
    subtitle under it. No accent dash, no slab unless asked for."""
    c = ctx.c
    im = None
    if v in ("split", "full"):
        need(s, n, f"cover ({v})", "image")
    if v == "full":
        sl = Slide(bg="#111111", layout="cover")
        im = ctx.picture(sl, "image", s["image"], 0, 0, ctx.W, ctx.H, f"slide {n} image")
        ink_, sub = "#FFFFFF", "#EDEDED"
        x, w = ctx.col(1, 10)
    elif v == "split":
        sl = Slide(bg=c["bg"], layout="cover")
        ix = ctx.col(8, 1)[0] - ctx.gut
        ctx.picture(sl, "image", s["image"], ix, 0, ctx.W - ix, ctx.H, f"slide {n} image")
        ink_, sub = c["ink"], c["muted"]
        x, w = ctx.col(1, 6)
    else:
        bg = c["slab"] if v == "accent" else c["bg"]
        sl = Slide(bg=bg, layout="cover")
        ink_ = c["on_slab"] if v == "accent" else c["ink"]
        sub = readable(mix(ink_, bg, 0.25), bg) if v == "accent" else c["muted"]
        x, w = ctx.col(1, 12)
    # over a full photo the masthead spans the page (the date line on the right margin); the title keeps its columns
    mast = masthead(ctx, sl, s, n, x, ctx.col(1, 12)[1] if v == "full" else w, sub)
    subt = None
    if s.get("subtitle"):
        subt = ctx.text(sl, "subtitle", s["subtitle"], x, 0, min(w, ctx.col(1, 8)[1]), "lead",
                        what=f"slide {n} subtitle", color=sub, lines=3)
    roof = max((t.y + t.h for t in mast), default=ctx.top - 40) + 44
    room = ctx.bottom - (subt.h + 22 if subt else 0) - roof
    title = display_title(ctx, sl, s, x, w, n, ink_, 3, caps=(2.6, 1.9, 1.45), room=room)
    y = ctx.bottom
    if subt:
        subt.y = y - subt.h
        y = subt.y - 22
    title.y = y - title.h
    if im is not None:
        if mast:
            scrim(ctx, sl, im, mast, "top")
        scrim(ctx, sl, im, [t for t in (title, subt) if t], "bottom")
    return sl


def section(s, n, total, ctx: Ctx):
    need(s, n, "section", "title")
    return compose(s, n, ctx, "section", ["accent"], lambda v: _section(s, n, ctx, v))


def _section(s, n, ctx: Ctx, v):
    """The title on the bottom margin; the section's number set as a graphic, as tall as the room above it."""
    c = ctx.c
    plain_bg = v == "plain"
    bg = c["bg"] if plain_bg else c["slab"]
    ink_ = c["ink"] if plain_bg else c["on_slab"]
    sl = Slide(bg=bg, layout="section")
    x, w = ctx.col(1, 10)
    sub = None
    if s.get("subtitle"):
        sub = ctx.text(sl, "subtitle", s["subtitle"], x, 0, ctx.col(1, 8)[1], "lead", what=f"slide {n} subtitle",
                       color=c["muted"] if plain_bg else readable(mix(ink_, bg, 0.2), bg), lines=2)
    t = display_title(ctx, sl, s, x, w, n, ink_, 2, caps=(1.35, 1.15) if s.get("number") else (1.6, 1.4))
    y = ctx.bottom
    if sub:
        sub.y = y - sub.h
        y = sub.y - 16
    t.y = y - t.h
    if s.get("number"):
        nx, nw = ctx.col(6, 7)
        roof = t.y - ink(t.style, nlines(t))[0] - 36
        size = fill_size(ctx, str(s["number"]), "number", nw, drop=roof - ctx.top, hi=360, lo=40)
        num = ctx.text(sl, "number", str(s["number"]), nx, 0, nw, "number", what=f"slide {n} number",
                       color=tint(c["accent_text"] if plain_bg else ink_, bg, 3.0), lines=1, size=size,
                       min_size=size, align="right")
        at_cap(num, ctx.top)
    return sl


def statement(s, n, total, ctx: Ctx):
    need(s, n, "statement", "text")
    return compose(s, n, ctx, "statement", ["left", "center"], lambda v: _statement(s, n, ctx, v))


def _statement(s, n, ctx: Ctx, v):
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="statement")
    centre = v == "center"
    x, w = ctx.col(2, 10) if centre else ctx.col(1, 11)
    al = "center" if centre else "left"
    text = hold_marks(s["text"])
    st = None
    for size in (76, 72, 68, 64):      # a short statement is set larger, on up to three lines
        try:
            st = ctx.text(Slide(), "statement", text, x, 0, w, "display", what=f"slide {n} statement", lines=3,
                          size=size, min_size=size, align=al)
        except FitError:
            continue
        sl.add(st)
        break
    if st is None:
        st = ctx.text(sl, "statement", text, x, 0, w, "display", what=f"slide {n} statement", lines=4, size=60,
                      min_size=36, align=al)
    if centre:
        centre_balance(st, x, w)
    blocks = [(st.h, 0)]
    k = a = None
    if s.get("kicker"):
        k = ctx.text(sl, "kicker", s["kicker"], x, 0, w, "label", what=f"slide {n} kicker", color=c["muted"],
                     lines=1, align=al)
        blocks.insert(0, (k.h, 18))
    if s.get("source"):
        a = ctx.text(sl, "source", s["source"], x, 0, w, "small", what=f"slide {n} source", color=c["muted"],
                     lines=2, align=al)
        blocks[-1] = (blocks[-1][0], 28)
        blocks.append((a.h, 0))
    y = (ctx.H - stack_height(blocks)) / 2 - 8
    for shape, (hh, gap) in zip([b for b in (k, st, a) if b], blocks):
        shape.y = y
        y += hh + gap
    return sl


def number(s, n, total, ctx: Ctx):
    need(s, n, "number", "value", "label")
    ranked = ["side", "hero"] if s.get("title") else ["hero", "center", "side"]
    return compose(s, n, ctx, "number", ranked, lambda v: _number(s, n, total, ctx, v))


def _number(s, n, total, ctx: Ctx, v):
    """One figure at keynote scale: as large as the width and the free height allow, with its label lined up on
    the figure's capitals (beside it) or under its baseline."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="number")
    value = str(s["value"])
    lead, body = ctx.sz(24, 20), ctx.sz(17)
    centre = v == "center"
    if centre:
        y_top = ctx.top
        if s.get("kicker") or s.get("title"):
            y_top = ctx.head(sl, s, n) + GAP
    else:
        y_top = ctx.head(sl, s, n)
        y_top = ctx.top if y_top <= ctx.top + 0.5 else y_top + GAP
    if v == "side":
        fx, fw = ctx.col(1, 8)
        lx, lw = ctx.col(9, 4)
    elif centre:
        fx, fw = ctx.x0, ctx.x1 - ctx.x0
        lx, lw = (ctx.W - ctx.col(1, 8)[1]) / 2, ctx.col(1, 8)[1]
    else:
        fx, fw = ctx.x0, ctx.x1 - ctx.x0
        lx, lw = ctx.col(1, 8)
    al = "center" if centre else "left"
    lab = ctx.text(sl, "label", s["label"], lx, 0, lw, "lead", what=f"slide {n} label", size=lead,
                   lines=3 if v == "side" else 2, align=al)
    note = ctx.text(sl, "note", s["note"], lx, 0, lw, "body", what=f"slide {n} note", color=c["muted"], size=body,
                    lines=5 if v == "side" else 3, align=al) if s.get("note") else None
    if centre:
        centre_balance(lab, lx, lw)
        if note:
            centre_balance(note, lx, lw)
    under = lab.h + (12 + note.h if note else 0)
    if v == "side":
        size = fill_size(ctx, value, "number", fw, cap_h=ctx.bottom - 12 - y_top, hi=300, lo=72)
    else:
        size = fill_size(ctx, value, "number", fw, drop=ctx.bottom - under - 6 - y_top, hi=330 if centre else 380,
                         lo=72)
    num = ctx.text(sl, "number", value, fx, 0, fw, "number", what=f"slide {n} value", color=c["accent_text"],
                   lines=1, size=size, min_size=size, align=al)
    cap_h = FONTS[_face(num.style)]["cap"] / 1000 * size
    if v == "side":
        base = ctx.bottom - 12 if s.get("title") else (y_top + ctx.bottom + cap_h) / 2
        at_base(num, base)
        at_cap(lab, cap_top(num))
        if note:
            note.y = lab.y + lab.h + 12
    else:
        below = num.h + ink(num.style)[1] + 6      # under the figure's box and any ink that hangs below it
        block = below - cap_off(num.style) + under
        top = ctx.bottom - block if not centre else y_top + (ctx.bottom - y_top - block) / 2 - 6
        at_cap(num, top)
        lab.y = num.y + below
        if note:
            note.y = lab.y + lab.h + 12
        if centre and s.get("kicker") and not s.get("title"):
            k = next(t for t in sl.shapes if t.name == "kicker")
            k.style.align, k.x, k.w = "center", ctx.x0, ctx.x1 - ctx.x0
            k.y = top - 30 - k.h
    if v == "side":
        ctx.footer(sl, n, total)
    return sl


def stats(s, n, total, ctx: Ctx):
    its = items(s, "stats", n, "stats", 2, 4)
    for i, it in enumerate(its):
        if "value" not in it:
            raise SpecError(f"slide {n} (stats) item {i + 1} needs a value")
    hi = pick(s, n, "stats", len(its), "a stat")
    ranked = {2: ["columns", "rows"], 3: ["columns", "rows"], 4: ["columns", "grid"]}[len(its)]
    return compose(s, n, ctx, "stats", ranked, lambda v: _stats(s, n, total, ctx, v, its, hi))


def _stats(s, n, total, ctx: Ctx, v, its, hi):
    """Figures set large, each on a hairline: in a row, as rows of a table (figure left, what it means right),
    or a two-by-two grid. Only the highlighted one takes the accent."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="stats")
    y0, y_min = top_head(ctx, sl, s, n)
    k = len(its)
    size = [0.0]      # the figures' size, set by _fit_figures for each try

    def figure(tr, i, it, x, w, y, vs):
        on = i == hi
        tr.add(Line(x, y, w, 0, name=f"stat{i}.rule", color=c["accent"] if on else c["line"], weight=2 if on else 1))
        val = ctx.text(tr, f"stat{i}.value", str(it["value"]), x, 0, w, "stat", what=f"slide {n} stat {i + 1} value",
                       color=c["accent_text"] if on else c["ink"], lines=1, size=vs, min_size=vs)
        return at_cap(val, y + 26)

    def words(tr, i, it, x, w, lead=False):
        lab = ctx.text(tr, f"stat{i}.label", it["label"], x, 0, w, "lead" if lead else "body",
                       what=f"slide {n} stat {i + 1} label", lines=2,
                       size=ctx.sz(21, 18) if lead else ctx.sz(17)) if it.get("label") else None
        note = ctx.text(tr, f"stat{i}.note", it["note"], x, 0, w, "small", what=f"slide {n} stat {i + 1} note",
                        color=c["muted"], lines=3, size=ctx.sz(15, 16)) if it.get("note") else None
        return lab, note

    if v == "rows":
        fx, fw = ctx.col(1, 6)
        lx, lw = ctx.col(7, 6)
        vs = min(fill_size(ctx, str(it["value"]), "stat", fw, hi=88, lo=36) for it in its)

        def draw(tr, sc, y):
            vs = size[0]
            for i, it in enumerate(its):
                tr.add(Line(ctx.x0, y, ctx.x1 - ctx.x0, 0, name=f"stat{i}.rule",
                            color=c["accent"] if i == hi else c["line"], weight=2 if i == hi else 1))
                val = ctx.text(tr, f"stat{i}.value", str(it["value"]), fx, 0, fw, "stat",
                               what=f"slide {n} stat {i + 1} value",
                               color=c["accent_text"] if i == hi else c["ink"], lines=1, size=vs, min_size=vs)
                at_cap(val, y + 24)
                lab, note = words(tr, i, it, lx, lw, lead=True)
                bot = val.y + val.h + 6
                if lab:
                    at_cap(lab, cap_top(val))
                    bot = max(bot, lab.y + lab.h)
                if note:
                    note.y = (lab.y + lab.h + 6) if lab else cap_top(val)
                    bot = max(bot, note.y + note.h)
                y = bot + 22
        return _fit_figures(sl, ctx, y0, draw, n, total, y_min, vs, size)

    rows = [its[:2], its[2:]] if v == "grid" else [its]
    ncol = 2 if v == "grid" else k
    cols = ctx.split(ncol, gap=40)
    vs = min(fill_size(ctx, str(it["value"]), "stat", cols[0][1], hi={2: 120, 3: 96, 4: 72}[ncol] if v != "grid"
                       else 80, lo=36) for it in its)

    def draw(tr, sc, y):
        for r, row in enumerate(rows):
            blocks, vals = [], []
            for j, it in enumerate(row):
                i = r * ncol + j
                x, w = cols[j]
                vals.append(figure(tr, i, it, x, w, y, size[0]))
                blocks.append(list(words(tr, i, it, x, w)))
            under = max(t.y + t.h + ink(t.style)[1] for t in vals) + 6
            bottom = align_rows(blocks, under, [6])
            y = max(bottom, under) + 36

    return _fit_figures(sl, ctx, y0, draw, n, total, y_min, vs, size)


def _fit_figures(sl, ctx: Ctx, y0, draw, n, total, y_min, vs, size: list):
    """Figures are sized to fill their column's width, which can make a stack of them (rows, a grid) too tall for
    the slide: step them down until it fits, but not below twice the label's size, where a figure stops reading as
    the point of the slide. The words keep their size, and the last try's error stands."""
    floor = max(44.0, min(vs, 2 * ctx.sz(21, 18)))
    sizes = [vs] + [float(v) for v in range(int(vs) - 4, int(floor) - 1, -4)]
    for k, v in enumerate(sizes):
        size[:] = [v]
        try:
            return _finish(sl, ctx, y0, draw, n, total, y_min)
        except SpecError:
            if k == len(sizes) - 1:
                raise


# A short body sits in the room between its title and the bottom margin, a little above the middle (the optical
# centre), instead of hanging under the title over an empty lower third. Text and agendas stay up: they are read
# from the top.
SETTLE = {k: 0.45 for k in ("stats", "points", "compare", "timeline", "process", "cards", "table", "team", "logos")}


def _finish(sl, ctx: Ctx, y0, draw, n, total, y_min, settle=None, footer=True):
    settle = SETTLE.get(sl.layout, 0.0) if settle is None else settle
    fitted(sl, ctx, y0, draw, n, sl.layout, settle=settle, y_min=y_min)
    if footer:
        ctx.footer(sl, n, total)
    return sl


def points(s, n, total, ctx: Ctx):
    its = items(s, "points", n, "points", 2, 6)
    ranked = {2: ["list", "columns"], 3: ["columns", "list"], 4: ["list", "grid"], 5: ["grid"], 6: ["grid"]}[len(its)]
    if len(its) == 3 and all(len(plain(it.get("text", "")).split()) <= 12 for it in its):
        ranked = ["list", "columns"]     # three short points read better as a list than as three thin columns
    return compose(s, n, ctx, "points", ranked, lambda v: _points(s, n, total, ctx, v, its))


def _points(s, n, total, ctx: Ctx, v, its):
    """Points under a hairline each, no numbers: across in columns, two or three to a row in a grid, or down the
    right of a title set in the left column."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="points")
    has_heads = any(it.get("title") for it in its)

    def point(tr, i, it, x, w, lines):
        t_ = ctx.text(tr, f"point{i}.title", it["title"], x, 0, w, "h3", what=f"slide {n} point {i + 1} title",
                      lines=2, size=ctx.sz(22, 18)) if it.get("title") else None
        t2 = ctx.text(tr, f"point{i}.text", it["text"], x, 0, w, "body" if has_heads else "lead",
                      what=f"slide {n} point {i + 1} text", color=c["muted"] if has_heads else c["ink"],
                      lines=lines, size=ctx.sz(17) if has_heads else ctx.sz(21, 18)) if it.get("text") else None
        return [t_, t2]

    if v == "list":
        y_line = side_head(ctx, sl, s, n)
        x, w = ctx.col(7, 6)

        def draw(tr, sc, y):
            for i, it in enumerate(its):
                tr.add(Line(x, y, w, 0, name=f"point{i}.rule", color=c["line"], weight=1))
                y = align_rows([point(tr, i, it, x, w, 4)], y + 16, [8]) + 26

        return _finish(sl, ctx, y_line, draw, n, total, None)

    y0, y_min = top_head(ctx, sl, s, n)
    k = len(its)
    ncols = k if v == "columns" else {4: 2, 5: 3, 6: 3, 2: 2, 3: 3}[k]
    rows = [its[i:i + ncols] for i in range(0, k, ncols)]

    def draw(tr, sc, y):
        cols = ctx.split(ncols, gap=40)
        for r, row in enumerate(rows):
            blocks = []
            for j, (it, (x, w)) in enumerate(zip(row, cols)):
                i = r * ncols + j
                tr.add(Line(x, y, w, 0, name=f"point{i}.rule", color=c["line"], weight=1))
                blocks.append(point(tr, i, it, x, w, 5 if len(rows) == 1 else 3))
            y = align_rows(blocks, y + 16, [8]) + 36

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def text_layout(s, n, total, ctx: Ctx):
    need(s, n, "text", "title")
    body = s.get("body") or ""
    bullets = s.get("bullets")
    if bullets:
        if not 1 <= len(bullets) <= 6:
            raise SpecError(f"slide {n} (text) takes up to 6 bullets; it has {len(bullets)}")
        body = "\n".join(bullets)
    short = len(plain(body).split()) <= 40 and body.count("\n") <= 3
    return compose(s, n, ctx, "text", ["sidebar", "wide"] if short else ["wide", "sidebar"],
                   lambda v: _text(s, n, total, ctx, v, body, bool(bullets)))


def _text(s, n, total, ctx: Ctx, v, body, bullets):
    """Wide: the title on top, the text in eight columns, an aside in the last three. Sidebar: the title in the
    left five columns with the aside under it at the foot, the text down the right."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="text")
    size = ctx.sz(24, 20)
    if v == "sidebar":
        y = side_head(ctx, sl, s, n)
        x, w = ctx.col(7, 6)
    else:
        y, y_min = top_head(ctx, sl, s, n)
        x, w = ctx.col(1, 8)

    def draw(tr, sc, y):
        if body:
            room = int((ctx.bottom - y) // (size * SIZES["lead"][1]))
            b = ctx.text(tr, "body", body, x, y, w, "lead", what=f"slide {n} body", size=size,
                         lines=max(1, room - body.count("\n")), para_gap=round(14 * sc), bullets=bullets,
                         accent=ctx.bullet(body))
            if v == "sidebar":
                at_cap(b, y)
        if s.get("aside"):
            if v == "sidebar":
                ax, aw = ctx.col(1, 4)
                a = ctx.text(tr, "aside", s["aside"], ax, 0, aw, "body", what=f"slide {n} aside", color=c["muted"],
                             lines=5, size=ctx.sz(17))
                a.y = ctx.bottom - a.h
                tr.add(Line(ax, a.y - 14, 40, 0, name="aside.rule", color=c["line"], weight=1))
            else:
                ax, aw = ctx.col(10, 3)
                a = ctx.text(tr, "aside", s["aside"], ax + 16, y, aw - 16, "body", what=f"slide {n} aside",
                             color=c["muted"], lines=8, size=ctx.sz(17))
                tr.add(Line(ax, y, 0, a.h, name="aside.rule", color=c["line"], weight=1))

    if v == "sidebar":
        title = next((t for t in sl.shapes if t.name == "title"), None)
        if s.get("aside") and title:
            # the aside must clear the title: measure it the way draw() places it
            ax, aw = ctx.col(1, 4)
            probe = ctx.text(Slide(), "aside", s["aside"], ax, 0, aw, "body", what=f"slide {n} aside", lines=5,
                             size=ctx.sz(17))
            if ctx.bottom - probe.h - 30 < title.y + title.h:
                raise SpecError(f"slide {n} (text): the aside doesn't fit under the title")
        return _finish(sl, ctx, y, draw, n, total, None)
    return _finish(sl, ctx, y, draw, n, total, y_min)


def split(s, n, total, ctx: Ctx):
    need(s, n, "split", "title", "image")
    side = s.get("side") or ("left" if ctx.last.get("split.side") == "right" else "right")
    sl = compose(s, n, ctx, "split", ["half", "wide"], lambda v: _split(s, n, total, ctx, v, side))
    ctx.last["split.side"] = side
    return sl


def _split(s, n, total, ctx: Ctx, v, side):
    """A photo to the edge on one side, the text centred in the other. Half: the photo takes half; wide: seven
    twelfths, for a photo that carries the slide."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="split")
    left = side == "left"
    pw = ctx.W / 2 if v == "half" else round(ctx.W * 7 / 12)
    ctx.picture(sl, "image", s["image"], 0 if left else ctx.W - pw, 0, pw, ctx.H, f"slide {n} image")
    inner = 48
    x = pw + inner if left else ctx.x0
    w = ctx.W - pw - inner - ctx.x0
    shapes = []
    if s.get("kicker"):
        shapes.append((ctx.text(sl, "kicker", s["kicker"], x, 0, w, "label", what=f"slide {n} kicker",
                                color=c["muted"], lines=1), 10))
    shapes.append((ctx.text(sl, "title", s["title"], x, 0, w, "title", what=f"slide {n} title",
                            lines=3 if v == "half" else 4, min_size=28), 20))
    body = s.get("body") or ("\n".join(s["bullets"]) if s.get("bullets") else "")
    if body:
        shapes.append((ctx.text(sl, "body", body, x, 0, w, "body", what=f"slide {n} body", color=c["muted"],
                                lines=9 - body.count("\n"), para_gap=10, bullets=bool(s.get("bullets")),
                                size=ctx.sz(17), accent=ctx.bullet(body)), 0))
    total_h = sum(t.h + g for t, g in shapes) - shapes[-1][1]
    y = (ctx.H - total_h) / 2
    for t, g in shapes:
        t.y = y
        y += t.h + g
    if y > ctx.bottom + 0.5:
        raise SpecError(f"slide {n} (split): the text runs past the bottom; shorten it")
    ctx.footer(sl, n, total, area=(x, x + w))
    return sl


def image_layout(s, n, total, ctx: Ctx):
    need(s, n, "image", "image")
    words = s.get("title") or s.get("caption")
    return compose(s, n, ctx, "image", ["overlay", "inset"] if words else ["overlay"],
                   lambda v: _image(s, n, ctx, v))


def _image(s, n, ctx: Ctx, v):
    """Overlay: the photo to every edge, the words over its darker end (top or bottom, measured) on the lightest
    scrim that makes them read. Inset: the photo inside the margins, the words under it on the page."""
    c = ctx.c
    if v == "inset":
        need(s, n, "image (inset)", "title")
        sl = Slide(bg=c["bg"], layout="image")
        tx, tw = ctx.col(1, 7)
        title = ctx.text(sl, "title", s["title"], tx, 0, tw, "title", what=f"slide {n} title", lines=2, min_size=28)
        cx, cw = ctx.col(9, 4)
        cap = ctx.text(sl, "caption", s["caption"], cx, 0, cw, "body", what=f"slide {n} caption",
                       color=c["muted"], lines=4, size=ctx.sz(17)) if s.get("caption") else None
        title.y = ctx.bottom - title.h
        if cap:
            at_cap(cap, cap_top(title))
            if cap.y + cap.h > ctx.bottom:
                cap.y = ctx.bottom - cap.h
                title.y = min(title.y, cap_top(cap) - cap_off(title.style))
        ph = min(cap_top(title), cap.y if cap else 1e9) - 30 - ctx.top
        im = ctx.picture(sl, "image", s["image"], ctx.x0, ctx.top, ctx.x1 - ctx.x0, ph, f"slide {n} image",
                         radius=ctx.radius)
        sl.shapes.remove(im)
        sl.shapes.insert(0, im)
        return sl
    sl = Slide(bg="#111111", layout="image")
    im = ctx.picture(sl, "image", s["image"], 0, 0, ctx.W, ctx.H, f"slide {n} image")
    if not (s.get("title") or s.get("caption")):
        return sl
    x, w = ctx.col(1, 9)
    blocks = []
    if s.get("title"):
        blocks.append((ctx.text(sl, "title", s["title"], x, 0, w, "title", what=f"slide {n} title", color="#FFFFFF",
                                lines=2, size=44, min_size=30), 12))
    if s.get("caption"):
        blocks.append((ctx.text(sl, "caption", s["caption"], x, 0, w, "body", what=f"slide {n} caption",
                                color="#EDEDED", lines=2, size=ctx.sz(19)), 0))
    texts = [t for t, _ in blocks]

    def place(edge):
        y = ctx.top if edge == "top" else ctx.bottom - (sum(t.h + g for t, g in blocks) - blocks[-1][1])
        for t, g in blocks:
            t.y = y
            y += t.h + g

    def cost(edge):
        place(edge)
        trial = Slide(shapes=[im] + texts)
        return scrim(ctx, trial, im, texts, edge)

    edge = s.get("text_at") if s.get("text_at") in ("top", "bottom") else min(
        ("bottom", "top"), key=lambda e: cost(e) + (0.0 if e == "bottom" else 0.08))
    place(edge)
    scrim(ctx, sl, im, texts, edge)
    return sl


def quote(s, n, total, ctx: Ctx):
    need(s, n, "quote", "text")
    return compose(s, n, ctx, "quote", ["image"] if s.get("image") else ["display", "center"],
                   lambda v: _quote(s, n, ctx, v))


def _quote(s, n, ctx: Ctx, v):
    """The quote at display size with its opening mark hung in the margin (the same face and size as the quote,
    so it reads as punctuation, not as an ornament), and who said it under it."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="quote")
    words = s["text"].strip().strip("\u201c\u201d\"").strip()
    centre = v == "center"
    if v == "image":
        need(s, n, "quote (image)", "image")
        ix = ctx.col(9, 1)[0]
        ctx.picture(sl, "image", s["image"], ix, 0, ctx.W - ix, ctx.H, f"slide {n} image")
        x, w = ctx.col(1, 7)
        sizes, lines = (48, 44, 40, 36, 32, 28), 6
    else:
        x, w = ctx.col(2, 10) if centre else ctx.col(1, 11)
        sizes, lines = (60, 56, 52, 48, 44, 40, 36, 32), 5
    text = ("\u201c" if centre else "") + words + "\u201d"
    al = "center" if centre else "left"
    q = None
    for size in sizes:
        try:
            q = ctx.text(Slide(), "quote", text, x, 0, w, "quote", what=f"slide {n} quote", lines=lines if size <= 40
                         else 4, size=size, min_size=size, align=al)
        except FitError:
            continue
        break
    if q is None:
        q = ctx.text(Slide(), "quote", text, x, 0, w, "quote", what=f"slide {n} quote", lines=lines,
                     size=sizes[-1], min_size=sizes[-1], align=al)
    sl.add(q)
    if centre:
        centre_balance(q, x, w)
    blocks = [(q.h, 30)]
    who = role = None
    if s.get("name"):
        who = ctx.text(sl, "name", s["name"], x, 0, w, "body", what=f"slide {n} name", lines=1, size=ctx.sz(17),
                       weight=700, align=al)
        blocks.append((who.h, 2))
    if s.get("role"):
        role = ctx.text(sl, "role", s["role"], x, 0, w, "small", what=f"slide {n} role", color=c["muted"], lines=2,
                        size=ctx.sz(15, 16), align=al)
        blocks.append((role.h, 0))
    if not (who or role):
        blocks[0] = (q.h, 0)
    y = (ctx.H - stack_height(blocks)) / 2 - 10
    for t, (hh, g) in zip([b for b in (q, who, role) if b], blocks):
        t.y = y
        y += hh + g
    if not centre:
        mw = width("\u201c", q.style)
        sl.add(Text(x - mw, q.y, mw / SLACK + 2, q.style.lh, name="mark", text="\u201c",
                    style=Style(**{**q.style.__dict__, "align": "left"}), role="mark", accent=c["accent_text"]))
    return sl


def chart(s, n, total, ctx: Ctx):
    """A chart that makes one point: the series or bar the title is
    about in the accent and the rest in quiet neutrals, lines labelled at their ends instead of a legend, a donut
    with its figure in the middle, and an optional note with a hairline leader at the point that proves the title."""
    from .svgchart import FEW, HOLE, fmt as chart_fmt, geometry, marks, named_in, place_note, spread, tick_fmt
    need(s, n, "chart", "title", "categories", "series")
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="chart")
    y0 = ctx.head(sl, s, n) + 28
    kind = s.get("kind", "column")
    if kind not in ("column", "bar", "line", "donut"):
        raise SpecError(f"slide {n} (chart) kind must be column, bar, line or donut")
    cats = [str(x) for x in s["categories"]]
    raw = s["series"]
    if isinstance(raw, dict):
        series = [raw]
    elif isinstance(raw, list) and raw and all(isinstance(v, (int, float)) for v in raw):
        series = [{"name": "", "values": raw}]          # a plain list of numbers is one series
    else:
        series = [x if isinstance(x, dict) else {"name": "", "values": x} for x in raw]
    for se in series:
        if not isinstance(se.get("values"), list) or not all(isinstance(v, (int, float)) for v in se["values"]):
            raise SpecError(f"slide {n} (chart): series values must be a list of numbers")
        if len(se["values"]) != len(cats):
            raise SpecError(f"slide {n} (chart): series '{se.get('name', '')}' has {len(se['values'])} values for "
                            f"{len(cats)} categories")
    if not 2 <= len(cats) <= 12:
        raise SpecError(f"slide {n} (chart) takes 2 to 12 categories")
    if kind == "donut" and len(cats) > 6:
        raise SpecError(f"slide {n} (chart): a donut reads up to 6 slices, this one has {len(cats)}; put the smallest "
                        f"together as 'Other'")
    if len(series) > 4:
        raise SpecError(f"slide {n} (chart) takes up to 4 series; a chart with more can't be read on a slide")
    one = len(series) == 1
    names = [se.get("name") or f"Series {i + 1}" for i, se in enumerate(series)]

    def pick(v, pool: list[str], what: str, field: str) -> int:
        """A category or series named in the spec, by name (any case) or by its number counted from 0."""
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise SpecError(f"slide {n} (chart): {field} is the name of a {what}")
        if isinstance(v, int):
            if not 0 <= v < len(pool):
                raise SpecError(f"slide {n} (chart): {field} {v} is not a {what}: count them from 0 (0 to "
                                f"{len(pool) - 1}) or give the name")
            return v
        found = [i for i, p in enumerate(pool) if p == v] or [i for i, p in enumerate(pool) if p.lower() == v.lower()]
        if not found:
            raise SpecError(f"slide {n} (chart): {field} '{v}' is not one of the {what} names: {', '.join(pool)}")
        return found[0]

    # The highlight: what the title is about. With several series it names a series, with one a category. Left
    # out, it is found in the title when the title names exactly one; otherwise nothing takes the accent.
    pool, what = (cats, "category") if one else (names, "series")
    hl = s.get("highlight", None if one else s.get("highlight_series"))
    if one and kind == "line":
        if hl is not None and hl != series[0].get("name") and hl != 0:
            raise SpecError(f"slide {n} (chart): a line chart with one series is already about its line; to point "
                            f"at '{hl}', use annotate {{\"at\": ..., \"text\": ...}}")
        hl = None
    elif hl is not None:
        hl = pick(hl, pool, what, "highlight")
    else:
        hits = named_in(s["title"], pool)
        hl = hits[0] if len(hits) == 1 else None

    def colours(k: int, h: int | None, distinct: bool) -> list[str]:
        """The theme's colours for k parts, the accent only on h; neutrals told apart when a reader must."""
        cols = ctx.t.series(k, h) if h is not None else ctx.t.series(k + 1, k)[:k]
        rest = [i for i in range(k) if i != h]
        if distinct and len(rest) > 1 and len({cols[i] for i in rest}) < len(rest):
            dark, light = mix(cols[rest[0]], c["ink"], 0.3), mix(cols[rest[0]], c["bg"], 0.45)
            for j, i in enumerate(rest):
                cols[i] = mix(dark, light, j / (len(rest) - 1))
        return cols

    point_colors = None
    if kind == "line":
        colors = ctx.t.series(1) if one else colours(len(series), hl, hl is None)
        if not one and hl is not None:
            # the line that matters is drawn last, over the others, and builds last
            order = [i for i in range(len(series)) if i != hl] + [hl]
            series, names, colors = [series[i] for i in order], [names[i] for i in order], [colors[i] for i in order]
            hl = len(series) - 1
    elif one:
        point_colors = colours(len(cats), hl, kind == "donut" and hl is None)
        colors = [point_colors[hl if hl is not None else 0]]
    else:
        colors = colours(len(series), hl, True)
    labels = s.get("labels")
    if labels not in (None, "all", "highlight"):
        raise SpecError(f"slide {n} (chart): labels is 'all' (every bar shows its value) or 'highlight' (only the "
                        f"highlighted one, with a scale for the rest)")
    d = s.get("decimals", 0)
    fmt = f"{s.get('prefix', '')}{{v:,.{d}f}}{s.get('suffix', '')}"
    side = s.get("takeaway")
    bottom = ctx.bottom - (24 if s.get("source") else 0)
    top = y0
    LS = 15  # chart label size

    def chart_shape(x, y, w, h, pc, **kw):
        return Chart(x, y, w, h, name="chart", kind=kind, categories=cats, series=series, colors=colors,
                     point_colors=pc, fmt=fmt, ink=c["ink"], muted=c["muted"], grid=c["line"], font=ctx.f["body"],
                     label_size=LS, legend=False, highlight=hl, bg=c["bg"],
                     base=c["ink"] if kind in ("bar", "column") else c["muted"], **kw)

    if kind == "donut":
        vals = series[0]["values"]
        tot = sum(vals) or 1
        pc = point_colors
        tk = side

        def centre(dd: float, into: Slide) -> bool:
            """The figure in the hole: the highlighted slice's share and name, or the takeaway."""
            hole = dd * HOLE
            if hl is not None:
                val, sub, nm = f"{vals[hl] / tot:.0%}", cats[hl], (f"legend{hl}.centre", f"legend{hl}.centre_name")
            elif tk and tk.get("value"):
                val, sub, nm = str(tk["value"]), tk.get("text", ""), ("takeaway.value", "takeaway.text")
            else:
                return False
            try:
                v = ctx.text(into, nm[0], val, 0, 0, hole * 0.8, "stat", what=f"slide {n} donut figure",
                             color=c["accent_text"], lines=1, size=min(64, round(hole * 0.3)), min_size=28,
                             align="center")
                t = ctx.text(into, nm[1], sub, 0, 0, hole * 0.72, "small", what=f"slide {n} donut label",
                             color=c["muted"], lines=3, align="center") if sub else None
            except FitError:
                return False
            return [v, t]

        # the takeaway goes in the middle of a donut with no highlight, if its words fit there
        trial = Slide()
        in_centre = hl is None and side and side.get("value") and centre(min(bottom - y0, (ctx.x1 - ctx.x0) * 0.46),
                                                                           trial)
        if in_centre:
            side = None
        cx, cw = ctx.col(1, 9) if side else (ctx.x0, ctx.x1 - ctx.x0)
        dd = min(bottom - y0, cw * 0.46)
        ry = y0 + (bottom - y0 - dd) / 2
        sl.add(chart_shape(cx, ry, dd, dd, pc))
        got = centre(dd, sl)
        if got:
            v, t = got
            gap = (ink(v.style, 1)[1] + 8) if t else 0
            hh = v.h + gap + (t.h if t else 0)
            v.x, v.y = cx + dd / 2 - v.w / 2, ry + dd / 2 - hh / 2
            if t:
                t.x, t.y = cx + dd / 2 - t.w / 2, v.y + v.h + gap
        # The labelled rows sit next to the ring, each share right after the longest name (PowerPoint can't put
        # shares in a legend, so both files draw them as text). As large as the row count allows.
        ls = 24 if len(cats) <= 4 else 21
        st = ctx.style("body", size=ls)
        shares = [f"{v_ / tot:.0%}" for v_ in vals]
        key = round(ls * 0.62)
        lx = cx + dd + 44
        name_w = max(width(x, st) for x in cats) / SLACK + 2
        share_w = max(width(x, st) for x in shares) / SLACK + 2
        name_w = min(name_w, cx + cw - lx - key - 14 - 28 - share_w)
        rh = round(ls * SIZES["body"][1] + 14)
        ly = y0 + (bottom - y0 - len(cats) * rh) / 2
        for i, (cat, sh) in enumerate(zip(cats, shares)):
            y = ly + i * rh
            sl.add(Ellipse(lx, y + (ls * SIZES["body"][1] - key) / 2, key, key, name=f"legend{i}.key", fill=pc[i]))
            ctx.text(sl, f"legend{i}.name", cat, lx + key + 14, y, name_w, "body", what=f"slide {n} legend", size=ls,
                     lines=1)
            ctx.text(sl, f"legend{i}.share", sh, lx + key + 14 + name_w + 28, y, share_w, "body", what="share",
                     size=ls, lines=1, align="right", color=c["accent_text"] if i == hl else c["ink"])
        if s.get("annotate"):
            raise SpecError(f"slide {n} (chart): a donut says its point with the figure in its middle; annotate "
                            f"works on column, bar and line charts")
    else:
        cx, cw = ctx.col(1, 9) if side else (ctx.x0, ctx.x1 - ctx.x0)
        end_room, ends = 0.0, []
        if kind == "line":
            # each line is named at its end (a single line shows its last value), in its own colour
            for si, se in enumerate(series):
                main = si == hl if hl is not None else one
                if one:
                    v = se["values"][-1]
                    txt = chart_fmt(tick_fmt(fmt, [v], grow=False), v)
                else:
                    txt = names[si]
                col = c["accent_text"] if main else readable(colors[si], c["bg"])
                st = ctx.style("small", col, size=LS)
                st.weight = 700 if main else 400
                ends.append((txt, col, st.weight, width(txt, st) / SLACK + 2))
            end_room = max(w for *_, w in ends) + 5 + 8
        elif not one:
            x = cx
            st = ctx.style("small", c["ink"], size=LS)
            for i in range(len(series)):
                sl.add(Rect(x, y0 + 4.5, 11, 11, name=f"legend{i}.key", fill=colors[i % len(colors)], radius=2))
                tw = width(names[i], st) / SLACK + 2
                ctx.text(sl, f"legend{i}", names[i], x + 19, y0, tw, "small", what=f"slide {n} legend", size=LS,
                         min_size=LS, lines=1, color=c["ink"], kind="label")
                x += 19 + tw + 28
            y0 += round(LS * SIZES["small"][1]) + 16
        ch = chart_shape(cx, y0, cw, bottom - y0, point_colors, end_room=end_room)
        if kind != "line":
            # every bar shows its value when there are few and they fit; otherwise the highlighted one does and a
            # scale reads the rest
            ch.labels = labels or "all"
            if labels is None:
                m = marks(ch)
                boxes = [lb["box"] for lb in m["labels"]]
                bars = sum(len(r) for r in m["bars"])
                clash = any(a[0] < b[0] + b[2] + 3 and b[0] < a[0] + a[2] + 3 and a[1] < b[1] + b[3] and
                            b[1] < a[1] + a[3] for i, a in enumerate(boxes) for b in boxes[i + 1:])
                if bars > FEW or clash:
                    ch.labels = "highlight" if hl is not None else "none"
            g = geometry(ch)
            if g["used_h"] < ch.h - 0.5:   # thick bars capped: a shorter chart, kept near its title
                ch.y += (ch.h - g["used_h"]) * 0.25
                ch.h = g["used_h"]
        sl.add(ch)
        m = marks(ch)
        g = m["g"]
        boxes, segments = [], []
        if kind == "line":
            lh = LS * SIZES["small"][1]
            want = [ch.y + pts[-1][1] - lh / 2 for pts in m["pts"]]
            ys = spread(want, lh, ch.y, ch.y + g["y1"] + LS)
            for si, (txt, col, wt, w) in enumerate(ends):
                x = ch.x + m["pts"][si][-1][0] + 5 + 8
                ctx.text(sl, f"legend{si}", txt, x, ys[si], w, "small", what=f"slide {n} line label", size=LS,
                         min_size=LS, lines=1, color=col, kind="label", weight=wt)
                boxes.append((x - ch.x, ys[si] - ch.y, w, lh))
            for pts in m["pts"]:
                segments += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
                boxes += [(x - 6, y - 6, 12, 12) for x, y in (pts[0], pts[-1])]
        else:
            boxes += [r for row in m["bars"] for r in row] + [lb["box"] for lb in m["labels"]]
        ann = s.get("annotate")
        if ann is not None:
            if not isinstance(ann, dict) or ann.get("at") is None or not ann.get("text"):
                raise SpecError(f"slide {n} (chart): annotate is {{\"at\": a category, \"text\": a short note}}")
            ci = pick(ann["at"], cats, "category", "annotate at")
            si = 0 if one else pick(ann["series"], names, "series", "annotate series") if ann.get("series") \
                else hl if hl is not None else 0
            reach = 0.0
            if kind == "line":
                ch.note_at = (si, ci)
                m = marks(ch)
                g = m["g"]
                tx, ty = m["pts"][si][ci]
                reach = (g["dots"][si][1] if ci in (0, len(cats) - 1) else 8) / 2 + 4
            else:
                bx, by, bw, bh = m["bars"][si][ci]
                lab = next((lb["box"] for lb in m["labels"] if lb["si"] == si and lb["ci"] == ci), None)
                neg = series[si]["values"][ci] < 0
                if kind == "bar":
                    tx = (lab[0] + lab[2] if lab else bx + bw) + 2 if not neg else bx - 2
                    ty = by + bh / 2
                else:
                    tx = bx + bw / 2
                    ty = (lab[1] if lab else by) - 2 if not neg else (lab[1] + lab[3] if lab else by + bh) + 2
            k = si if kind == "line" else ci
            note = ctx.text(sl, f"legend{k}.note", str(ann["text"]), 0, 0, 200, "small", what=f"slide {n} annotate",
                            color=c["ink"], lines=3)
            # the shapes the note can take: as few lines as fit 200 pt, and a narrower one a line longer
            sizes = []
            for maxw in (200.0, 120.0):
                n_lines = len(wrap(note.text, note.style, maxw))
                if n_lines > 3:
                    break
                w_ = balanced(note.text, note.style, maxw) if n_lines > 1 else \
                    width(plain(note.text), note.style) / SLACK + 2
                sizes.append((w_, height(note.text, note.style, w_)))
            right = g["x1"] if kind == "column" else ch.w
            pick_, box, align, lead = place_note((tx, ty), sizes, kind, boxes, segments,
                                                 (g["x0"], 0.0, right, g["y1"]), reach)
            note.w, note.h = sizes[pick_]
            note.x, note.y = ch.x + box[0], ch.y + box[1]
            note.style.align = align
            sl.add(Line(ch.x + lead[0], ch.y + min(lead[1], lead[3]), lead[2] - lead[0], abs(lead[3] - lead[1])
                        if lead[0] == lead[2] else 0, name=f"legend{k}.lead", color=c["muted"], weight=0.75))
            sl.shapes.remove(note)
            sl.add(note)
    if side:
        sx, sw = ctx.col(10, 3)
        sl.add(Line(sx, top, 0, bottom - top, name="takeaway.rule", color=c["line"], weight=1))
        yy = top + 4
        if side.get("value"):
            v = ctx.text(sl, "takeaway.value", str(side["value"]), sx + 20, yy, sw - 20, "stat",
                         what=f"slide {n} takeaway value", color=c["accent_text"], lines=1, size=48, min_size=32)
            yy = v.y + v.h + 10
        if side.get("text"):
            ctx.text(sl, "takeaway.text", side["text"], sx + 20, yy, sw - 20, "body", what=f"slide {n} takeaway",
                     color=c["muted"], lines=8)
    if s.get("source"):
        ctx.text(sl, "source", s["source"], ctx.x0, ctx.bottom - 14, 600, "label", what="source", color=c["muted"],
                 lines=1, size=11, min_size=11, weight=400)
    ctx.footer(sl, n, total)
    return sl


def compare(s, n, total, ctx: Ctx):
    sides = items(s, "sides", n, "compare", 2, 2)
    for side in sides:
        if len(side.get("points") or []) > 5:
            raise SpecError(f"slide {n} (compare) takes up to 5 points a side")
    hi = pick(s, n, "compare", 2, "a side")
    return compose(s, n, ctx, "compare", ["columns", "panels"], lambda v: _compare(s, n, total, ctx, v, sides, hi))


def _compare(s, n, total, ctx: Ctx, v, sides, hi):
    """Both sides set the same way, side by side: under a hairline each, or in two identical panels. The
    highlighted side is marked once (its hairline, or its panel's top edge, in the accent)."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="compare")
    y0, y_min = top_head(ctx, sl, s, n)
    boxed = v == "panels"

    def draw(tr, sc, y):
        pad = 28 if boxed else 0
        cols = ctx.split(2, gap=ctx.gut * 2 if boxed else 64)
        blocks, frames = [], []
        for i, (side, (x, w)) in enumerate(zip(sides, cols)):
            on = i == hi
            if boxed:
                if on:
                    frames.append(tr.add(Rect(x, y, w, 10, name=f"side{i}.bar", fill=c["accent"], radius=ctx.radius)))
                frames.append(tr.add(Rect(x, y + (4 if on else 0), w, 10, name=f"side{i}.panel", fill=c["surface"],
                                          radius=ctx.radius, line=None if c["dark"] else c["line"])))
            else:
                tr.add(Line(x, y, w, 0, name=f"side{i}.rule", color=c["accent"] if on else c["line"],
                            weight=2 if on else 1))
            iw = w - 2 * pad
            lb = ctx.text(tr, f"side{i}.label", side["label"], x + pad, 0, iw, "label", what="compare label",
                          color=c["muted"], lines=1) if side.get("label") else None
            t_ = ctx.text(tr, f"side{i}.title", side["title"], x + pad, 0, iw, "h3",
                          what=f"slide {n} side {i + 1} title", lines=2, size=ctx.sz(24, 20)) if side.get("title") \
                else None
            pts = side.get("points") or []
            body = "\n".join(pts)
            b = ctx.text(tr, f"side{i}.points", body, x + pad, 0, iw, "body", what=f"slide {n} side {i + 1} points",
                         lines=8 - len(pts), para_gap=round(10 * sc), bullets=True, size=ctx.sz(17),
                         accent=ctx.bullet(body)) if pts else None
            blocks.append([lb, t_, b])
        bottom = align_rows(blocks, y + (pad + 4 if boxed else 18), [10, 14])
        for f in frames:
            f.h = bottom + pad - f.y

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def timeline(s, n, total, ctx: Ctx):
    evs = items(s, "events", n, "timeline", 3, 6)
    hi = pick(s, n, "timeline", len(evs), "an event", default=len(evs) - 1)
    return compose(s, n, ctx, "timeline", ["axis"], lambda v: _timeline(s, n, total, ctx, evs, hi))


def _timeline(s, n, total, ctx: Ctx, evs, hi):
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="timeline")
    y0, y_min = top_head(ctx, sl, s, n)

    def draw(tr, sc, y):
        cols = ctx.split(len(evs), gap=ctx.gut)
        ds = 15
        ly = y + ds * SIZES["label"][1] + 22
        tr.add(Line(ctx.x0, ly, ctx.x1 - ctx.x0, 0, name="axis", color=c["line"], weight=1.5))
        blocks = []
        for i, (ev, (x, w)) in enumerate(zip(evs, cols)):
            on = i == hi
            r = 7 if on else 5
            tr.add(Ellipse(x - r + 1, ly - r, 2 * r, 2 * r, name=f"event{i}.dot", fill=c["accent"] if on else c["ink"]))
            if ev.get("date"):
                ctx.text(tr, f"event{i}.date", str(ev["date"]), x, y, w, "label", what="timeline date",
                         color=c["accent_text"] if on else c["muted"], lines=1, size=ds)
            t_ = ctx.text(tr, f"event{i}.title", ev["title"], x, 0, w, "h3", what=f"slide {n} event {i + 1} title",
                          lines=2, size=ctx.sz(20 if len(evs) > 4 else 22, 17)) if ev.get("title") else None
            t2 = ctx.text(tr, f"event{i}.text", ev["text"], x, 0, w, "small", what=f"slide {n} event {i + 1} text",
                          color=c["muted"], lines=4, size=ctx.sz(16)) if ev.get("text") else None
            blocks.append([t_, t2])
        align_rows(blocks, ly + 26, [8])

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def process(s, n, total, ctx: Ctx):
    steps = items(s, "steps", n, "process", 3, 5)
    hl = pick(s, n, "process", len(steps), "a step")
    return compose(s, n, ctx, "process", ["steps", "rows"], lambda v: _process(s, n, total, ctx, v, steps, hl))


def _process(s, n, total, ctx: Ctx, v, steps, hl):
    """Steps: numbered marks on a line, all alike unless one is highlighted. Rows: a table of steps, the number
    large at the left, the step's name, then what happens."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="process")
    y0, y_min = top_head(ctx, sl, s, n)
    if v == "rows":
        nx, nw = ctx.x0, ctx.col(1, 1)[1] + 20
        tx, tw = ctx.col(2, 4)
        bx, bw = ctx.col(6, 7)

        def draw(tr, sc, y):
            for i, st in enumerate(steps):
                on = i == hl
                tr.add(Line(ctx.x0, y, ctx.x1 - ctx.x0, 0, name=f"step{i}.rule", color=c["line"], weight=1))
                num = ctx.text(tr, f"step{i}.n", str(i + 1), nx, 0, nw, "stat", what="step number",
                               color=c["accent_text"] if on else c["muted"], lines=1, size=ctx.sz(30, 26), kind="mark")
                at_cap(num, y + 20)
                bot = last_base(num) + 8
                if st.get("title"):
                    t_ = ctx.text(tr, f"step{i}.title", st["title"], tx, 0, tw, "h3",
                                  what=f"slide {n} step {i + 1} title", lines=2, size=ctx.sz(22, 18))
                    at_cap(t_, y + 20)
                    bot = max(bot, t_.y + t_.h)
                if st.get("text"):
                    t2 = ctx.text(tr, f"step{i}.text", st["text"], bx, 0, bw, "body",
                                  what=f"slide {n} step {i + 1} text", color=c["muted"], lines=3, size=ctx.sz(17))
                    at_cap(t2, y + 20)
                    bot = max(bot, t2.y + t2.h)
                y = bot + 20

        return _finish(sl, ctx, y0, draw, n, total, y_min)

    def draw(tr, sc, y):
        cols = ctx.split(len(steps), gap=ctx.gut * 2)
        d = 36
        blocks = []
        for i, (st, (x, w)) in enumerate(zip(steps, cols)):
            on = i == hl
            if i < len(steps) - 1:
                nx = cols[i + 1][0]
                tr.add(Line(x + d + 10, y + d / 2, nx - x - d - 20, 0, name=f"step{i}.link", color=c["line"],
                            weight=1))
            tr.add(Ellipse(x, y, d, d, name=f"step{i}.dot", fill=c["accent"] if on else c["bg"],
                           line=None if on else c["line"], line_w=1.0))
            ctx.text(tr, f"step{i}.n", str(i + 1), x, y, d, "label", what="step number",
                     color=c["on_accent"] if on else c["ink"], lines=1, size=15, align="center", h=d,
                     valign="middle", kind="mark")
            t_ = ctx.text(tr, f"step{i}.title", st["title"], x, 0, w, "h3", what=f"slide {n} step {i + 1} title",
                          lines=2, size=ctx.sz(22, 18)) if st.get("title") else None
            t2 = ctx.text(tr, f"step{i}.text", st["text"], x, 0, w, "body", what=f"slide {n} step {i + 1} text",
                          color=c["muted"], lines=5, size=ctx.sz(17)) if st.get("text") else None
            blocks.append([t_, t2])
        align_rows(blocks, y + d + 24, [8])

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def cards(s, n, total, ctx: Ctx):
    its = items(s, "cards", n, "cards", 2, 4)
    hl = s.get("highlight")
    if hl is not None and not (isinstance(hl, int) and 0 <= hl < len(its)):
        raise SpecError(f"slide {n} (cards): highlight is the number of a card counted from 0 (0 to {len(its) - 1})")
    ranked = {2: ["rows", "columns"], 3: ["columns", "rows"], 4: ["columns"]}[len(its)]
    return compose(s, n, ctx, "cards", ranked, lambda v: _cards(s, n, total, ctx, v, its, hl))


def _cards(s, n, total, ctx: Ctx, v, its, hl):
    """Typographic columns (or rows) divided by hairlines, each led by its figure set large. No boxes: the one
    card to recommend gets a panel, its top edge in the accent and following the panel's corners."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="cards")
    y0, y_min = top_head(ctx, sl, s, n)
    k = len(its)

    def lead(tr, i, it, x, w, vs):
        if it.get("value"):
            return ctx.text(tr, f"card{i}.value", str(it["value"]), x, 0, w, "stat",
                            what=f"slide {n} card {i + 1} value", color=c["accent_text"] if i == hl else c["ink"],
                            lines=1, size=vs, min_size=vs)
        if it.get("label"):
            return ctx.text(tr, f"card{i}.label", it["label"], x, 0, w, "label", what="card label",
                            color=c["muted"], lines=1)
        return None

    def panel(tr, i, x, y, w, h):
        tr.add(Rect(x, y, w, h, name=f"card{i}.bar", fill=c["accent"], radius=ctx.radius))
        tr.add(Rect(x, y + 4, w, h - 4, name=f"card{i}.panel", fill=c["surface"], radius=ctx.radius))

    if v == "rows":
        fx, fw = ctx.col(1, 4)
        tx, tw = ctx.col(5, 8)
        vs = min([fill_size(ctx, str(it["value"]), "stat", fw - 24, hi=64, lo=28) for it in its if it.get("value")]
                 or [40])

        def draw(tr, sc, y):
            for i, it in enumerate(its):
                on = i == hl
                start = len(tr.shapes)
                if not on:
                    tr.add(Line(ctx.x0, y, ctx.x1 - ctx.x0, 0, name=f"card{i}.rule", color=c["line"], weight=1))
                top = lead(tr, i, it, fx, fw, vs)
                if top:
                    at_cap(top, y + 26)
                t_ = ctx.text(tr, f"card{i}.title", it["title"], tx, 0, tw, "h3", what=f"slide {n} card {i + 1} title",
                              lines=1, size=ctx.sz(22, 18)) if it.get("title") else None
                t2 = ctx.text(tr, f"card{i}.text", it["text"], tx, 0, tw, "body",
                              what=f"slide {n} card {i + 1} text", color=c["muted"], lines=3,
                              size=ctx.sz(17)) if it.get("text") else None
                yy = y + 26
                if t_:
                    at_cap(t_, yy)
                    yy = t_.y + t_.h + 4
                elif t2:
                    yy -= cap_off(t2.style)
                if t2:
                    t2.y = yy
                bot = max([sh.y + sh.h for sh in (top, t_, t2) if sh] + [y + 40])
                if on:
                    shapes = tr.shapes[start:]
                    del tr.shapes[start:]
                    panel(tr, i, ctx.x0 - 20, y, ctx.x1 - ctx.x0 + 40, bot + 22 - y)
                    tr.shapes.extend(shapes)
                y = bot + 26

        return _finish(sl, ctx, y0, draw, n, total, y_min)

    cols = ctx.split(k, gap=48)
    vs = min([fill_size(ctx, str(it["value"]), "stat", cols[0][1], hi={2: 88, 3: 72, 4: 56}[k], lo=28)
              for it in its if it.get("value")] or [40])

    def draw(tr, sc, y):
        start = len(tr.shapes)
        blocks = []
        for i, (it, (x, w)) in enumerate(zip(its, cols)):
            top = lead(tr, i, it, x, w, vs)
            t_ = ctx.text(tr, f"card{i}.title", it["title"], x, 0, w, "h3", what=f"slide {n} card {i + 1} title",
                          lines=2, size=ctx.sz(22, 18)) if it.get("title") else None
            t2 = ctx.text(tr, f"card{i}.text", it["text"], x, 0, w, "body", what=f"slide {n} card {i + 1} text",
                          color=c["muted"], lines=6, size=ctx.sz(17)) if it.get("text") else None
            blocks.append([top, t_, t2])
        texts = tr.shapes[start:]
        del tr.shapes[start:]
        y_text = y + (24 if hl is not None else 0)
        bottom = align_rows(blocks, y_text, [16, 8])
        if any(b[0] is not None and b[0].name.endswith(".value") for b in blocks):
            for b in blocks:
                if b[0] is not None:
                    b[0].y = y_text            # figures share a top line whatever their row needed
        for i, (x, w) in enumerate(cols):
            if hl is not None and i == hl:
                panel(tr, i, x - 22, y, w + 44, bottom + 24 - y)
            elif i < k - 1 and hl not in (i, i + 1):
                tr.add(Line(x + w + 24, y_text, 0, bottom - y_text, name=f"card{i}.rule", color=c["line"], weight=1))
        tr.shapes.extend(texts)

    return _finish(sl, ctx, y0, draw, n, total, y_min)


NUMERIC = re.compile(r"^[\s$€£₹+\-−]*[\d.,]+\s*[%kKmMbBx×]?$")


def table(s, n, total, ctx: Ctx):
    need(s, n, "table", "rows")
    rows = [[str(v) for v in r] for r in s["rows"]]
    c = ctx.c
    if not 2 <= len(rows) <= 9:
        raise SpecError(f"slide {n} (table) takes a header and 1 to 8 rows")
    ncol = len(rows[0])
    if any(len(r) != ncol for r in rows) or not 2 <= ncol <= 6:
        raise SpecError(f"slide {n} (table): every row needs the same number of cells (2 to 6)")
    sl = Slide(bg=c["bg"], layout="table")
    y0, y_min = top_head(ctx, sl, s, n)
    w = ctx.x1 - ctx.x0
    align = ["left"] + ["right" if all(NUMERIC.match(r[j]) for r in rows[1:]) else "left" for j in range(1, ncol)]
    hl = s.get("highlight_col")
    pad = 32                                    # 16 pt each side of a cell

    def draw(tr, sc, y):
        head = ctx.style("label", c["muted"], size=sz(14, sc, 14))
        cell = ctx.style("body", c["ink"], size=sz(18 if len(rows) <= 6 else 16, sc))
        # Each column as wide as its widest text, measured (the header in its own, smaller style), and the spare
        # width shared out in proportion. Counting characters instead gave a column of "Yes" too little room for its
        # header, and the whole table dropped a size for it.
        nat = [max([width(rows[0][j], head)] + [width(r[j], cell) for r in rows[1:]]) / SLACK + pad
               for j in range(ncol)]
        if sum(nat) > w:
            longest = max(range(ncol), key=lambda j: nat[j])
            raise SpecError(f"slide {n} (table): the cells are too long for the table's width; shorten column "
                            f"{longest + 1} ('{max((r[longest] for r in rows), key=len)[:30]}')")
        col_w = [x + (w - sum(nat)) * x / sum(nat) for x in nat]
        for j in range(ncol):
            for i, r in enumerate(rows):
                if len(wrap(r[j], head if i == 0 else cell, col_w[j] - pad)) > 1:
                    raise SpecError(f"slide {n} (table): cell '{r[j][:30]}' is too long for its column; keep cells "
                                    f"short")
        row_h = round(cell.size * 2.6)
        # the highlighted column is a plain panel (the cards' surface), not a tint of the accent
        tr.add(Table(ctx.x0, y, w, row_h * len(rows), name="table", rows=rows, col_w=col_w, row_h=row_h, head=head,
                     cell=cell, line=c["line"], highlight_col=hl, highlight_fill=c["surface"], align=align))

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def agenda(s, n, total, ctx: Ctx):
    its = items(s, "items", n, "agenda", 2, 8)
    s = {"title": "Agenda", **s}
    return compose(s, n, ctx, "agenda", ["sidebar", "list"] if len(its) <= 5 else ["list"],
                   lambda v: _agenda(s, n, total, ctx, v, its))


def _agenda(s, n, total, ctx: Ctx, v, its):
    """Sidebar: the title large in the left columns, the items down the right on hairlines. List: the items under
    the title, in two columns when there are more than four."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="agenda")
    cur = s.get("current")
    size = sz(24, min(ctx.k, 1.0), 20)      # list type, not body: it doesn't grow with the deck's scale
    rh = round(size * SIZES["lead"][1] + 30)
    nw = round(size * 2.2)
    if v == "sidebar":
        lx, lw = ctx.col(1, 5)
        if s.get("kicker"):
            ctx.text(sl, "kicker", s["kicker"], lx, ctx.top, lw, "label", what=f"slide {n} kicker",
                     color=c["muted"], lines=1)
        t = display_title(ctx, sl, s, lx, lw, n, c["ink"], 2, caps=(1.0,))
        t.y = ctx.top + (30 if s.get("kicker") else 0)
        y0 = cap_top(t)
        cols, per, y_min = [ctx.col(7, 6)], len(its), None
    else:
        y0, y_min = top_head(ctx, sl, s, n)
        two = len(its) > 4
        per = (len(its) + 1) // 2 if two else len(its)
        cols = ctx.split(2, gap=ctx.gut * 3) if two else [ctx.col(1, 9)]

    def draw(tr, sc, y):
        for i, it in enumerate(its):
            x, w = cols[i // per]
            yy = y + (i % per) * rh
            on = cur is None or cur == i + 1
            tr.add(Line(x, yy, w, 0, name=f"item{i}.rule", color=c["line"], weight=1))
            a = ctx.text(tr, f"item{i}.n", f"{i + 1:02d}", x, 0, nw, "lead", what="agenda number",
                         color=c["accent_text"] if (cur == i + 1) else c["muted"], lines=1, size=size)
            b = ctx.text(tr, f"item{i}.text", it["text"] if "text" in it else it.get("title", ""), x + nw, 0, w - nw,
                         "lead", what=f"slide {n} agenda item {i + 1} text", color=c["ink"] if on else c["muted"],
                         lines=1, size=size)
            at_cap(a, yy + 18)
            at_cap(b, yy + 18)

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def team(s, n, total, ctx: Ctx):
    people = items(s, "people", n, "team", 2, 6)
    have = sum(bool(p.get("image")) for p in people)
    ranked = ["portraits", "list"] if have == len(people) else ["names", "list"] if have == 0 else ["list"]
    return compose(s, n, ctx, "team", ranked, lambda v: _team(s, n, total, ctx, v, people))


def _team(s, n, total, ctx: Ctx, v, people):
    """Portraits when every person has a photo; otherwise the names lead, set large on hairlines (no initials
    in grey discs). List: a row each, with a small photo where there is one."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="team")
    y0, y_min = top_head(ctx, sl, s, n)
    k = len(people)
    per_row = k if k <= 4 else 3
    nrows = -(-k // per_row)

    def words(tr, i, p, x, w, big):
        nm = ctx.text(tr, f"person{i}.name", p.get("name", ""), x, 0, w, "h3", what=f"slide {n} person {i + 1} name",
                      lines=2 if big else 1, size=ctx.sz(28, 22) if big else ctx.sz(21, 18))
        ro = ctx.text(tr, f"person{i}.role", p["role"], x, 0, w, "small", what=f"slide {n} person {i + 1} role",
                      color=c["muted"], lines=3 if big else 2, size=ctx.sz(15, 16)) if p.get("role") else None
        return nm, ro

    if v == "portraits":
        def draw(tr, sc, y):
            cols = ctx.split(per_row, gap=32)
            w = cols[0][1]
            ph = min(w * 1.2, (ctx.bottom - y - nrows * 84 - (nrows - 1) * 28) / nrows)
            if ph < 90:
                raise SpecError(f"slide {n} (team): no room for the portraits; use fewer people or a shorter title")
            for r in range(nrows):
                blocks = []
                for j, p in enumerate(people[r * per_row:(r + 1) * per_row]):
                    i = r * per_row + j
                    x, _ = cols[j]
                    need(p, n, "team", "image")
                    ctx.picture(tr, f"person{i}.photo", p["image"], x, y, w, ph, f"slide {n} person {i + 1} photo",
                                radius=ctx.radius, focus=(0.5, 0.3))
                    blocks.append(list(words(tr, i, p, x, w, False)))
                y = align_rows(blocks, y + ph + 16, [4]) + 28
        return _finish(sl, ctx, y0, draw, n, total, y_min)

    if v == "names":
        def draw(tr, sc, y):
            cols = ctx.split(per_row, gap=40)
            for r in range(nrows):
                blocks = []
                for j, p in enumerate(people[r * per_row:(r + 1) * per_row]):
                    i = r * per_row + j
                    x, w = cols[j]
                    tr.add(Line(x, y, w, 0, name=f"person{i}.rule", color=c["line"], weight=1))
                    blocks.append(list(words(tr, i, p, x, w, True)))
                y = align_rows(blocks, y + 18, [8]) + 40
        return _finish(sl, ctx, y0, draw, n, total, y_min)

    two = k > 3
    d = 48

    def draw(tr, sc, y):
        cols = ctx.split(2, gap=48) if two else [(ctx.x0, ctx.x1 - ctx.x0)]
        per = -(-k // len(cols))
        for ci, (x, w) in enumerate(cols):
            yy = y
            for i in range(ci * per, min(k, (ci + 1) * per)):
                p = people[i]
                tr.add(Line(x, yy, w, 0, name=f"person{i}.rule", color=c["line"], weight=1))
                if p.get("image"):
                    ctx.picture(tr, f"person{i}.photo", p["image"], x, yy + 16, d, d,
                                f"slide {n} person {i + 1} photo", shape="circle", focus=(0.5, 0.3))
                tx = x + d + 20
                if two or not p.get("role"):
                    nm, ro = words(tr, i, p, tx, w - d - 20, False)
                else:
                    nm, _ = words(tr, i, {"name": p.get("name", "")}, tx, ctx.col(1, 6)[1] - d - 20, False)
                    ro = ctx.text(tr, f"person{i}.role", p["role"], *ctx.col(7, 6)[:1], 0, ctx.col(7, 6)[1], "body",
                                  what=f"slide {n} person {i + 1} role", color=c["muted"], lines=2, size=ctx.sz(17))
                if two or not ro:
                    nm.y = yy + 16 + max(0.0, (d - nm.h - (ro.h + 2 if ro else 0)) / 2)
                    if ro:
                        ro.y = nm.y + nm.h + 2
                    bot = max(yy + 16 + d, (ro or nm).y + (ro or nm).h)
                else:
                    # one column: the role beside the name, from the middle of the row
                    nm.y = yy + 16 + (d - nm.h) / 2
                    at_base(ro, last_base(nm)) if nlines(ro) == 1 else at_cap(ro, cap_top(nm))
                    bot = max(yy + 16 + d, ro.y + ro.h)
                yy = bot + 16

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def closing(s, n, total, ctx: Ctx):
    need(s, n, "closing", "title")
    return compose(s, n, ctx, "closing", ["plain"], lambda v: _closing(s, n, ctx, v))


def _closing(s, n, ctx: Ctx, v):
    """Unlike the cover: the title in the middle of the page, large, and how to get in touch along the foot."""
    c = ctx.c
    accent = v == "accent"
    centre = v == "center"
    bg = c["slab"] if accent else c["bg"]
    ink_ = c["on_slab"] if accent else c["ink"]
    sub = readable(mix(ink_, bg, 0.2), bg) if accent else c["muted"]
    sl = Slide(bg=bg, layout="closing")
    x, w = ctx.col(1, 11) if not centre else (ctx.x0, ctx.x1 - ctx.x0)
    al = "center" if centre else "left"
    foot = ctx.bottom
    if s.get("contact"):
        lines = s["contact"] if isinstance(s["contact"], list) else [s["contact"]]
        one = "\u2003\u00b7\u2003".join(lines)
        try:
            ct = ctx.text(sl, "contact", one, x, 0, w, "body", what=f"slide {n} contact", color=ink_, lines=1,
                          size=ctx.sz(17), align=al)
        except FitError:
            ct = ctx.text(sl, "contact", "\n".join(lines), x, 0, w, "body", what=f"slide {n} contact", color=ink_,
                          lines=1, para_gap=4, size=ctx.sz(17), align=al)
        ct.y = ctx.bottom - ct.h
        foot = ct.y - 40
    st = None
    if s.get("subtitle"):
        st = ctx.text(sl, "subtitle", s["subtitle"], x, 0, min(w, ctx.col(1, 8)[1]) if not centre else w, "lead",
                      what=f"slide {n} subtitle", color=sub, lines=2, size=ctx.sz(24, 20), align=al)
        if centre:
            centre_balance(st, x, w)
    room = foot - ctx.top - (st.h + 22 if st else 0)
    t = display_title(ctx, sl, s, x, w, n, ink_, 3, caps=(2.0, 1.6, 1.15), room=room, align=al)
    if centre:
        centre_balance(t, x, w)
    block = t.h + (22 + st.h if st else 0)
    y = ctx.top + (foot - ctx.top - block) * 0.45
    t.y = y
    if st:
        st.y = y + t.h + 22
    return sl


def figure(s, n, total, ctx: Ctx):
    need(s, n, "figure", "value", "label")
    vals = s.get("series") or []
    if vals and not (isinstance(vals, list) and 3 <= len(vals) <= 24
                     and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)):
        raise SpecError(f"slide {n} (figure): series is 3 to 24 numbers, the trend behind the figure")
    cats = [str(x) for x in s.get("categories") or []]
    if cats and len(cats) != len(vals):
        raise SpecError(f"slide {n} (figure): {len(cats)} categories for {len(vals)} numbers in the series")
    hl = pick(s, n, "figure", len(vals), "a bar", default=len(vals) - 1) if vals else None
    return compose(s, n, ctx, "figure", ["side"], lambda v: _figure(s, n, ctx, vals, cats, hl))


def _figure(s, n, ctx: Ctx, vals, cats, hl):
    """A number at keynote scale, the one-line claim it proves under it, and the trend behind it as a small bar
    chart in plain shapes at the right, its last (or highlighted) bar the one thing in the accent."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="figure")
    fx, fw = ctx.col(1, 8) if vals else (ctx.x0, ctx.x1 - ctx.x0)
    y_top = ctx.top
    if s.get("kicker"):
        k = ctx.text(sl, "kicker", s["kicker"], fx, ctx.top, fw, "label", what=f"slide {n} kicker", color=c["muted"],
                     lines=1)
        y_top = k.y + k.h + 30
    lab = ctx.text(sl, "label", s["label"], fx, 0, fw, "lead", what=f"slide {n} label", size=ctx.sz(24, 20), lines=2)
    note = ctx.text(sl, "note", s["note"], fx, 0, fw, "small", what=f"slide {n} note", color=c["muted"], lines=2,
                    size=ctx.sz(15, 16)) if s.get("note") else None
    under = lab.h + (10 + note.h if note else 0)
    value = str(s["value"])
    size = fill_size(ctx, value, "number", fw, drop=ctx.bottom - under - 6 - y_top, hi=300, lo=72)
    num = ctx.text(sl, "number", value, fx, 0, fw, "number", what=f"slide {n} value", lines=1, size=size,
                   min_size=size)
    below = num.h + ink(num.style)[1] + 6
    at_cap(num, ctx.bottom - (below - cap_off(num.style) + under))
    lab.y = num.y + below
    if note:
        note.y = lab.y + lab.h + 10
    if vals:
        bx, bw = ctx.col(10, 3)
        base = last_base(lab)
        if cats:  # the category names hang 10 pt under the bars: with no note the label's baseline is at the margin
            base = min(base, ctx.bottom - 10 - ctx.style("label", size=13).lh)
        top = max(cap_top(num), base - 190)
        lo, hi_ = min(0.0, min(vals)), max(max(vals), 0.0)
        span = (hi_ - lo) or 1.0
        gap = 0.35
        w1 = bw / (len(vals) + gap * (len(vals) - 1))
        quiet = mix(c["ink"], c["bg"], 0.72)
        zero = base - (0 - lo) / span * (base - top)
        for i, v in enumerate(vals):
            y1, y2 = sorted((zero, base - (v - lo) / span * (base - top)))
            sl.add(Rect(bx + i * w1 * (1 + gap), y1, w1, max(1.0, y2 - y1), name=f"spark.bar{i}",
                        fill=c["accent"] if i == hl else quiet))
        sl.add(Line(bx, zero, bw, 0, name="spark.axis", color=c["line"], weight=1))
        if cats:
            half = bw / 2 - 4
            for key, txt, x, al in (("spark.first", cats[0], bx, "left"), ("spark.last", cats[-1], bx + bw - half,
                                                                              "right")):
                t = ctx.text(sl, key, txt, x, 0, half, "label", what=f"slide {n} categories", color=c["muted"],
                             lines=1, size=13, min_size=13, align=al, weight=400)
                t.y = base + 10
                if t.y + t.h > ctx.bottom + 0.5:
                    raise SpecError(f"slide {n} (figure): no room under the bars for the category names")
    return sl


def logos(s, n, total, ctx: Ctx):
    its = items(s, "logos", n, "logos", 3, 16)
    return compose(s, n, ctx, "logos", ["wall"], lambda v: _logos(s, n, total, ctx, its))


def _logos(s, n, total, ctx: Ctx, its):
    """Customers: each logo at one height in a cell, or, without a logo file, the name set quietly in the headline
    face; rows divided by hairlines."""
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="logos")
    y0, y_min = top_head(ctx, sl, s, n)
    k = len(its)
    per = k if k <= 4 else 3 if k in (5, 6, 9) else 4
    nrows = -(-k // per)
    cols = ctx.split(per, gap=0)
    ch = max(84.0, min(124.0, (ctx.bottom - 24 - y0) / nrows))   # the wall fills the page, rows no taller than 124

    def draw(tr, sc, y):
        for r in range(nrows):
            yy = y + r * ch
            tr.add(Line(ctx.x0, yy, ctx.x1 - ctx.x0, 0, name=f"logos.rule{r}", color=c["line"], weight=1))
            for j in range(per):
                i = r * per + j
                if i >= k:
                    break
                x, w = cols[j]
                it = its[i]
                if it.get("image"):
                    src = it["image"] if isinstance(it["image"], str) else it["image"]["src"]
                    _, (pw, ph) = ctx.image(src, f"slide {n} logo {i + 1}")
                    aspect = pw / max(ph, 1)
                    h = min(34.0, (w - 40) / aspect)
                    ctx.picture(tr, f"logo{i}", it["image"], x, yy + (ch - h) / 2, h * aspect, h,
                                f"slide {n} logo {i + 1}")
                else:
                    t = ctx.text(tr, f"logo{i}", it.get("name") or it.get("text", ""), x, 0, w - 28, "title",
                                 what=f"slide {n} logo {i + 1}", color=c["muted"], lines=2, size=ctx.sz(26, 22),
                                 min_size=ctx.sz(26, 22))
                    t.y = yy + (ch - t.h) / 2
        tr.add(Line(ctx.x0, y + nrows * ch, ctx.x1 - ctx.x0, 0, name=f"logos.rule{nrows}", color=c["line"],
                    weight=1))

    return _finish(sl, ctx, y0, draw, n, total, y_min)


def product(s, n, total, ctx: Ctx):
    need(s, n, "product", "title", "image")
    src = s["image"] if isinstance(s["image"], str) else s["image"].get("src", "")
    _, (pw, ph) = ctx.image(src, f"slide {n} image")
    side = s.get("side") or "right"
    return compose(s, n, ctx, "product", ["phone", "screen"] if ph > pw else ["screen", "phone"],
                   lambda v: _product(s, n, total, ctx, v, side, pw / max(ph, 1)))


def _product(s, n, total, ctx: Ctx, v, side, aspect):
    """A screenshot in a plain device frame (a dark bezel with the screen inset, nothing drawn on it) beside the
    title and text. The screen keeps the picture's own shape, so nothing of it is cropped. A wide screen (a desktop
    app, a site) takes eight of the twelve columns, so its details can be read from the back of the room, when the
    words fit in the other four; otherwise screen and words share the slide."""
    if v == "screen" and aspect >= 1.3:
        try:
            return _product_at(s, n, total, ctx, v, side, aspect, wide=True)
        except (FitError, SpecError):
            pass
    return _product_at(s, n, total, ctx, v, side, aspect, wide=False)


def _product_at(s, n, total, ctx: Ctx, v, side, aspect, wide: bool):
    c = ctx.c
    sl = Slide(bg=c["bg"], layout="product")
    right = side != "left"
    if wide:
        rx, rw = ctx.col(5, 8) if right else ctx.col(1, 8)
        tx, tw = ctx.col(1, 4) if right else ctx.col(9, 4)
    else:
        rx, rw = ctx.col(7, 6) if right else ctx.col(1, 6)
        tx, tw = ctx.col(1, 5) if right else ctx.col(8, 5)
    room_h = ctx.bottom - ctx.top
    if v == "phone":
        bez, r_out, r_in = 9.0, 34.0, 26.0
        ih = room_h - 2 * bez
        iw = ih * aspect
        if iw + 2 * bez > rw:
            iw = rw - 2 * bez
            ih = iw / aspect
    else:
        bez, r_out, r_in = 10.0, 14.0, 5.0
        iw = rw - 2 * bez
        ih = iw / aspect
        if ih + 2 * bez > room_h:
            ih = room_h - 2 * bez
            iw = ih * aspect
    fw_, fh = iw + 2 * bez, ih + 2 * bez
    fx = rx + (rw - fw_) / 2 if v == "phone" else (rx + rw - fw_ if right else rx)
    fy = ctx.top + (room_h - fh) / 2
    sl.add(Rect(fx, fy, fw_, fh, name="device", fill="#141517" if not c["dark"] else c["surface"],
                radius=r_out, line=c["line"] if c["dark"] else None))
    ctx.picture(sl, "image", s["image"], fx + bez, fy + bez, iw, ih, f"slide {n} image", radius=r_in)
    shapes = []
    if s.get("kicker"):
        shapes.append((ctx.text(sl, "kicker", s["kicker"], tx, 0, tw, "label", what=f"slide {n} kicker",
                                color=c["muted"], lines=1), 10))
    shapes.append((ctx.text(sl, "title", s["title"], tx, 0, tw, "title", what=f"slide {n} title", lines=4,
                            min_size=28), 20))
    body = s.get("body") or ("\n".join(s["bullets"]) if s.get("bullets") else "")
    if body:
        shapes.append((ctx.text(sl, "body", body, tx, 0, tw, "body", what=f"slide {n} body", color=c["muted"],
                                lines=9 - body.count("\n"), para_gap=10, bullets=bool(s.get("bullets")),
                                size=ctx.sz(17), accent=ctx.bullet(body)), 0))
    total_h = sum(t.h + g for t, g in shapes) - shapes[-1][1]
    y = (ctx.H - total_h) / 2
    for t, g in shapes:
        t.y = y
        y += t.h + g
    if y > ctx.bottom + 0.5:
        raise SpecError(f"slide {n} (product): the text runs past the bottom; shorten it")
    ctx.footer(sl, n, total, area=(tx, tx + tw))
    return sl


# ---------------------------------------------------------------------------------------------------------

LAYOUTS = {
    "cover": cover, "section": section, "statement": statement, "number": number, "stats": stats,
    "points": points, "text": text_layout, "split": split, "image": image_layout, "quote": quote, "chart": chart,
    "compare": compare, "timeline": timeline, "process": process, "cards": cards, "table": table,
    "agenda": agenda, "team": team, "closing": closing, "figure": figure, "logos": logos, "product": product,
}


def _v(layout: str) -> str:
    return "variant: " + " | ".join(VARIANTS[layout])


FIELDS = {
    "cover": f"title*, subtitle, kicker, meta, image, {_v('cover')}",
    "section": f"title*, number, subtitle, {_v('section')}",
    "statement": f"text* (one sentence; **words** in the accent), kicker, source, {_v('statement')}",
    "number": f"value*, label*, note, kicker, title, {_v('number')}",
    "stats": f"stats*: 2-4 of {{value*, label, note}}, highlight (index), kicker, title, {_v('stats')}",
    "points": f"points*: 2-6 of {{title, text}} or strings, kicker, title, {_v('points')}",
    "text": f"title*, body or bullets (up to 6), aside, kicker, {_v('text')}",
    "split": f"title*, image*, body or bullets, kicker, side: right | left (alternates when not given), "
             f"{_v('split')}",
    "image": f"image*, title, caption, text_at: top | bottom (over the photo; else its darker end), {_v('image')}",
    "quote": f"text*, name, role, image, {_v('quote')}",
    "chart": "title*, categories*, series* ({name, values} or a list of values), kind: column | bar | line | "
             "donut (up to 6 slices), highlight (the category, or with several series the series, the title is about; "
             "found in the title when it names exactly one), annotate {at* (category), text* (a short note), series}, "
             "labels: all | highlight (bar values; default all when they fit), prefix, suffix, decimals, "
             "takeaway {value, text}, source, kicker",
    "compare": f"sides*: 2 of {{label, title, points (up to 5)}}, highlight (0 or 1), kicker, title, "
               f"{_v('compare')}",
    "timeline": "events*: 3-6 of {date, title, text}, highlight (index; default the last), kicker, title",
    "process": f"steps*: 3-5 of {{title, text}}, highlight (index), kicker, title, {_v('process')}",
    "cards": f"cards*: 2-4 of {{value or label, title, text}}, highlight (index: the one to recommend), kicker, "
             f"title, {_v('cards')}",
    "table": "rows* (first row is the header; up to 8 rows, 6 columns), highlight_col, kicker, title",
    "agenda": f"items*: 2-8 strings, current (number), title, {_v('agenda')}",
    "team": f"people*: 2-6 of {{name, role, image}}, kicker, title, {_v('team')} (portraits needs every photo)",
    "closing": f"title*, subtitle, contact (string or list), {_v('closing')}",
    "figure": "value* (the number), label* (the one-line claim), series (3-24 numbers: the trend, drawn as small "
              "bars), categories (names for the series; the first and last are shown), highlight (the bar in the "
              "accent; default the last), note, kicker",
    "logos": "logos*: 3-16 of names or {name, image} (a logo file, set at one height), kicker, title",
    "product": f"title*, image* (a screenshot, never cropped), body or bullets, kicker, side: right | left, "
               f"{_v('product')} (from the picture's shape when not given)",
}
COMMON = ("every slide: notes (speaker notes), motion: none | morph | auto | click (overrides the deck's motion), "
          "variant (a composition from the layout's list; left out, one is chosen from the content and varied "
          "across the deck)\n  deck (top of the spec): footer (text; \"\" for none), page_numbers: false to leave "
          "them off; covers, sections, statements, quotes, photos, closings and lone figures never have either")


def build_slides(spec: dict, base_dir: Path, cache: Path) -> tuple[list[Slide], Theme, list[str]]:
    """All slides, or every problem found (not just the first), so one fix round covers them all."""
    spec = smart_spec(spec)
    th = spec.get("theme") or {}
    theme = Theme(palette=th.get("palette", "paper"), type=th.get("type", "modern"), accent=th.get("accent"))
    deck = {"footer": spec.get("footer", ""), "radius": th.get("radius", "soft"),
            "page_numbers": spec.get("page_numbers", True)}
    slides, problems = [], []
    specs = spec.get("slides") or []
    if not specs:
        problems.append("the spec has no slides")
    deck_motion = spec.get("motion", "none")
    if bad := mode_problem(deck_motion, ""):
        problems.append(bad)
    # One text scale for the deck: the largest at which every slide fits, so body text is the same size on every
    # slide. A slide that fits at none pulls the deck to the smallest, where its problem is reported.
    best = []
    for i, s in enumerate(specs, 1):
        if s.get("layout") not in LAYOUTS:
            continue
        k_ok = SCALES[-1]
        for k in SCALES:
            probe = Ctx(theme, base_dir, cache, deck)
            probe.k = k
            try:
                LAYOUTS[s["layout"]](s, i, len(specs), probe)
            except (SpecError, FitError, TypeError, KeyError, AttributeError, IndexError, ValueError):
                continue
            k_ok = k
            break
        best.append(k_ok)
    ctx = Ctx(theme, base_dir, cache, deck)
    ctx.k = min(best, default=1.0)
    # what check.static counts as the accent: in mono the accent is the ink itself (emphasis there is by size
    # and weight), so ink type isn't an accent and there is nothing to count
    accents = {theme.colors["accent"].upper(), theme.colors["accent_text"].upper()} - {theme.colors["ink"].upper()}
    for i, s in enumerate(specs, 1):
        lay = s.get("layout")
        if lay not in LAYOUTS:
            problems.append(f"slide {i}: unknown layout '{lay}'; choose one of: {', '.join(LAYOUTS)}")
            continue
        try:
            sl = LAYOUTS[lay](s, i, len(specs), ctx)
            sl.notes = s.get("notes", "")
            sl.motion = s.get("motion", deck_motion)
            sl.accents = accents            # check.static counts the things in these colours (one per slide)
            if bad := mode_problem(sl.motion, f"slide {i}: "):
                problems.append(bad)
            slides.append(sl)
        except (SpecError, FitError) as e:
            problems.append(str(e))
        except (TypeError, KeyError, AttributeError, IndexError) as e:
            # a field of the wrong shape (a number where a list goes, a missing key in an item)
            problems.append(f"slide {i} ({lay}): a field has the wrong shape ({type(e).__name__}: {e}); "
                            f"see `showpiece layouts` for this layout's fields")
    if not problems:
        apply_motion(slides)
    return slides, theme, problems
