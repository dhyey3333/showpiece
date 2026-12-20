"""Posters: one page built from the same scene primitives as a deck, so the .pptx, the HTML, the PDF and the PNG
all show the same thing and the same checker reads it.

A print poster is laid out on an A4 page and scaled: A3 and A2 are A4 at sqrt(2) and 2 times, with every size and
gap scaled too (a bigger poster is read from proportionally further away), so one layout serves all three and no
line wraps differently. The Instagram post and the story have pages of their own and a type scale about 1.45 times
the print one, because they are read on a phone about 390 px wide (body text there is 13 px on screen).

Every layout follows the same rules: a six-column grid; flush-left, ragged-right type;
one thing at extreme scale (the headline, the number, the photo or the product), set as large as its space allows
instead of at a fixed size; one way to emphasise (the accent colour), used once or twice; and the details (when,
where, how to book) together in one band at the foot, where people look for them."""
from __future__ import annotations

import colorsys
import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageOps

from .baseline import shift
from .layouts import Ctx, SpecError, align_rows, stack_height
from .metrics import FONTS
from .scene import Ellipse, Image, Line, Rect, Slide, Table, Text, Chart
from .text import (NBSP, SLACK, FitError, Style, ink, keep_groups, longest_word_fits, plain, smart_spec, width,
                   wrap)
from .theme import Theme, contrast, hex_rgb, mix, readable

R2 = 2 ** 0.5

# Type sizes (pt, line height) on each base page. "display" is the smallest a headline may be: the one big thing on
# a poster is sized by its space (biggest()), not picked from this table.
PRINT = {"display": (40, 1.0), "title": (30, 1.06), "h3": (15, 1.22), "lead": (17, 1.3), "body": (12, 1.4),
         "small": (11, 1.35), "label": (9.5, 1.3), "number": (60, 0.92), "stat": (40, 1.0), "quote": (26, 1.18)}
SOCIAL = {"display": (46, 1.0), "title": (40, 1.06), "h3": (21, 1.2), "lead": (23, 1.28), "body": (18, 1.38),
          "small": (17, 1.35), "label": (14, 1.3), "number": (80, 0.92), "stat": (54, 1.0), "quote": (33, 1.16)}

# Base pages in pt. safe = text's margins from the edges (left, top, right, bottom): for print, room for trimming
# and for printers that can't print to the edge; for a post, the centred 3:4 crop the profile grid shows
# (1012 of 1080 px); for a story, the top 250 px and bottom 320 px that the app's name, buttons and reply bar cover.
BASES = {
    "print": dict(w=595.28, h=841.89, mx=36.0, mt=36.0, mb=36.0, gut=12.0, u=1.0, sizes=PRINT,
                  mins={"body": 11, "label": 9}, safe=(24, 24, 24, 24), words=60,
                  edge="trim margin (keep text 24 pt in from the edge at A4)"),
    "post": dict(w=540.0, h=675.0, mx=40.0, mt=40.0, mb=40.0, gut=12.0, u=1.45, sizes=SOCIAL,
                 mins={"body": 17, "label": 13}, safe=(26, 24, 26, 24), words=40,
                 edge="part the profile grid crops off (3:4)"),
    "story": dict(w=540.0, h=960.0, mx=40.0, mt=137.0, mb=172.0, gut=12.0, u=1.45, sizes=SOCIAL,
                  mins={"body": 17, "label": 13}, safe=(24, 125, 24, 160), words=40,
                  edge="part the story's name, buttons and reply bar cover"),
}

# The sizes a poster can be made at: base page, scale, what to call it.
PAGES = {
    "a4": ("print", 1.0, "A4, 210 x 297 mm"),
    "a3": ("print", R2, "A3, 297 x 420 mm"),
    "a2": ("print", 2.0, "A2, 420 x 594 mm"),
    "instagram": ("post", 1.0, "Instagram post, 1080 x 1350 px"),
    "story": ("story", 1.0, "story (Instagram, Facebook), 1080 x 1920 px"),
}


class PCtx(Ctx):
    """A layout context on a poster's base page: its grid, type scale and the smallest sizes allowed."""

    def __init__(self, theme: Theme, base_dir: Path, cache: Path, deck: dict, page: str):
        super().__init__(theme, base_dir, cache, deck)
        b = BASES[page]
        self.page, self.u = page, b["u"]
        self.W, self.H = b["w"], b["h"]
        self.x0, self.x1 = b["mx"], b["w"] - b["mx"]
        self.top, self.bottom = b["mt"], b["h"] - b["mb"]
        self.gut = b["gut"]
        self.colw = (self.x1 - self.x0 - 5 * self.gut) / 6
        self.sizes, self.mins = b["sizes"], b["mins"]

    @property
    def measure(self) -> float:
        return self.x1 - self.x0


@dataclass
class Poster:
    size: str          # a3, instagram, ...
    label: str
    slide: Slide
    W: float
    H: float
    scale: float
    page: str


TYPE_LED = ("headline", "number", "list", "facts")   # where a text, not a photo, is what is seen from afar


def rules(p: Poster) -> dict:
    """The checker's limits for this poster, scaled with it."""
    b = BASES[p.page]
    return dict(safe=tuple(v * p.scale for v in b["safe"]), body=b["mins"]["body"] * p.scale,
                any=b["mins"]["label"] * p.scale, words=b["words"], unit="poster", edge=b["edge"],
                focal=1.8 if p.slide.layout in TYPE_LED else None)


# ---------------------------------------------------------------------------------------------------------
# pieces

def require(s: dict, layout: str, *keys):
    missing = [k for k in keys if not s.get(k)]
    if missing:
        raise SpecError(f"the poster ({layout}) needs: {', '.join(missing)}")


# ---------------------------------------------------------------------------------------------------------
# headlines: fitted as large as their space allows, never with a word stranded on a line of its own

LONE = 0.6     # a one-word line shorter than this share of the paragraph's longest line reads as stranded


def _lone(lines: list[str], st: Style) -> list[int]:
    """The lines that hold one short word while the paragraph has more words than lines ("Learn to bake a /
    proper / sourdough loaf"). One word to a line throughout (LATE / JAZZ / FRIDAYS) is a stack, not a stray."""
    if len(lines) < 2 or sum(len(ln.split()) for ln in lines) <= len(lines):
        return []
    widest = max(width(ln, st) for ln in lines)
    return [i for i, ln in enumerate(lines) if len(ln.split()) == 1 and width(ln, st) < LONE * widest]


def stray(s: str, st: Style, w: float) -> bool:
    """A paragraph of s strands a word at the model's width or at the wider ones a renderer may fit (text.widont
    judges runts the same way)."""
    return any(_lone(wrap(para, st, r), st)
               for para in plain(s).split("\n") for r in (w, w / SLACK, w / SLACK * 1.03))


def rejoin(s: str, st: Style, w: float) -> str | None:
    """s with each stranded word tied to its neighbour by a no-break space, so the two break together ("Learn
    to bake / a proper / sourdough loaf"); None if no word was stranded."""
    out, changed = [], False
    for para in s.split("\n"):
        for _ in range(4):
            lines = wrap(para, st, w)
            lone = _lone(lines, st)
            if not lone:
                break
            i = lone[0]
            j = sum(len(ln.split(" ")) for ln in lines[:i])      # its index among wrap()'s words
            words = [x for x in re.split(r"[ \t]+", para) if x]   # the same words, with their **marks**
            a = j - 1 if i else j                                 # tied to the word before it (after it, on line 1)
            if not 0 <= a < len(words) - 1:
                break
            words[a:a + 2] = [words[a] + NBSP + words[a + 1]]
            para, changed = " ".join(words), True
        out.append(para)
    return "\n".join(out) if changed else None


TIE = re.compile(r"(?<![^\s*])([AaI&])[ \t]+(?=\S)")


def ties(s: str) -> str:
    """A one-letter word (a, I, &) joined to the word after it, so big type never ends a line on it ("A model is
    a / building")."""
    return TIE.sub(lambda m: m.group(1) + NBSP, s)


def _fits(s: str, st: Style, w: float, lines: int, hmax: float) -> bool:
    ls = wrap(s, st, w)
    return (len(ls) <= lines and longest_word_fits(s, st, w) and max(width(ln, st) for ln in ls) <= w * SLACK + 0.01
            and len(ls) * st.lh + ink(st, len(ls))[0] <= hmax + 0.01)


def biggest(ctx: PCtx, sl: Slide, name: str, s: str, x: float, w: float, role: str, *, what: str, lines: int,
            hmax: float, hi: float, lo: float | None = None, color: str | None = None, accent: str | None = None,
            align: str = "left", kind: str | None = None, weight: int | None = None) -> Text:
    """s at the largest size from hi down to lo that takes at most `lines` lines and `hmax` pt of height. A
    two-word headline fills the width; a long one steps down until it fits; one that doesn't fit at the smallest
    size is a spec problem that says how much to cut, never squeezed.

    No word is left alone on a line: a stranded word is tied to its neighbour, and if that doesn't fit the size
    steps down (up to a fifth) until the lines break evenly."""
    lo = ctx.sizes[role][0] if lo is None else lo
    src = ties(keep_groups(s))
    size = float(int(max(hi, lo)))
    first = None                                    # the largest size that fits, should no size break evenly
    while size >= max(lo, first.style.size * 0.8 if first else 0) - 1e-6:
        st = ctx.style(role, color, size=size)
        if weight:
            st.weight = weight
        for cand in (src, rejoin(src, st, w)):
            if cand is None or not _fits(cand, st, w, lines, hmax):
                continue
            t = ctx.text(Slide(), name, cand, x, 0, w, role, what=what, color=color, lines=len(wrap(cand, st, w)),
                         size=size, min_size=size, accent=accent, align=align, kind=kind, weight=weight)
            # balance() narrows the box a word at a time; a tied pair must still fit in it
            t.w = min(w, max(t.w, max(width(ln, t.style) for ln in wrap(t.text, t.style, t.w)) / SLACK + 1))
            t.h = len(wrap(t.text, t.style, t.w)) * t.style.lh
            if align != "left" or not stray(t.text, t.style, t.w):
                sl.add(t)
                return t
            first = first or t
        size -= max(1.0, round(size * 0.025))     # 2.5% steps: fine where it matters, quick from 300 pt
    if first:
        sl.add(first)
        return first
    st = ctx.style(role, color, size=lo)
    need = len(wrap(src, st, w))
    room = max(1, min(lines, int(hmax // st.lh)))
    words = len(plain(s).split())
    raise FitError(f"{what} is too long for this poster ({words} words): at {lo:g} pt it needs {need} lines and "
                   f"there is room for {room}. Cut it to about {max(1, int(words * room / max(need, 1)))} words.")


class Stack:
    """A title set one line to a text box, so its lines can differ in weight; placed and measured as one block
    (place(), tall() and over() read y, h and style)."""

    def __init__(self, parts: list[Text]):
        self.parts = parts
        self.name = parts[0].name

    @property
    def style(self) -> Style:
        return self.parts[0].style

    @property
    def x(self) -> float:
        return self.parts[0].x

    @property
    def w(self) -> float:
        return max(t.w for t in self.parts)

    @property
    def y(self) -> float:
        return self.parts[0].y

    @y.setter
    def y(self, v: float):
        d = v - self.parts[0].y
        for t in self.parts:
            t.y += d

    @property
    def h(self) -> float:
        return self.parts[-1].y + self.parts[-1].h - self.parts[0].y


def weights(ctx: PCtx) -> tuple[int, int]:
    """Bold and regular for a stacked title, where the pairing's headline face has both (modern, swiss,
    technical); otherwise its one weight for every line."""
    f = ctx.f
    other = 400 if f["head_w"] >= 700 else 700
    if not f["upper"] and f"{f['head']}|{other}" in FONTS:
        return max(f["head_w"], other), min(f["head_w"], other)
    return f["head_w"], f["head_w"]


def lines_of(s: str, st: Style, w: float) -> list[str]:
    """s broken where wrap() breaks it (no word stranded), each line keeping its **marks**."""
    s = rejoin(s, st, w) or s
    words = [x for x in re.split(r"[ \t]+", s) if x]
    out, i = [], 0
    for ln in wrap(s, st, w):
        n = len(ln.split(" "))
        out.append(" ".join(words[i:i + n]))
        i += n
    return out


def _marks_closed(parts: list[str]) -> list[str]:
    """A **mark** that runs over a line break is closed at the end of the line and opened again on the next."""
    out, open_ = [], False
    for p in parts:
        p = ("**" + p) if open_ else p
        open_ = p.count("**") % 2 == 1
        out.append(p + "**" if open_ else p)
    return out


def stacked(ctx: PCtx, sl: Slide, name: str, s: str, x: float, w: float, role: str, *, what: str, lines: int,
            hmax: float, hi: float, lo: float | None = None, color: str | None = None,
            accent: str | None = None) -> Stack:
    """The title one line to a box at one size, the first line bold and the rest regular (the Swiss stacked
    headline: the name, then what it is):
    broken where the spec breaks it with \\n, else where it wraps. Sized like biggest(); lines sit a line height
    apart plus however far their letters reach out of their boxes, so no line draws into the next."""
    lo = ctx.sizes[role][0] if lo is None else lo
    ws = weights(ctx)
    src = ties(keep_groups(s))
    given = [p.strip() for p in src.split("\n") if p.strip()]
    size = float(int(max(hi, lo)))
    while size >= lo - 1e-6:
        sts = [ctx.style(role, color, size=size) for _ in ws]
        for st, wt in zip(sts, ws):
            st.weight = wt
        parts = _marks_closed(given if len(given) > 1 else lines_of(src, sts[0], w))
        styles = [sts[min(i, 1)] for i in range(len(parts))]       # the first line bold, the rest regular
        if len(parts) <= max(lines, len(given)) and all(
                width(plain(p), st) <= w * SLACK for p, st in zip(parts, styles)):
            gaps = [ink(a, 1)[1] + ink(b, 1)[0] for a, b in zip(styles, styles[1:])]
            if ink(styles[0], 1)[0] + sum(st.lh for st in styles) + sum(gaps) <= hmax + 0.01:
                out, y = [], 0.0
                for i, (p, st) in enumerate(zip(parts, styles)):
                    t = ctx.text(sl, name if i == 0 else f"{name}.{i + 1}", p, x, y, w, role, what=what, color=color,
                                 lines=1, size=size, min_size=size, accent=accent, weight=st.weight)
                    y = t.y + t.h + (gaps[i] if i < len(gaps) else 0)
                    out.append(t)
                return Stack(out)
        size -= max(1.0, round(size * 0.025))
    st = ctx.style(role, size=lo)
    st.weight = ws[0]
    wide = [p for p in given if width(plain(p), st) > w * SLACK] if len(given) > 1 else []
    if wide:
        raise FitError(f"{what} is too long to stack on this poster: \"{plain(wide[0])}\" does not fit one line at "
                       f"{lo:g} pt. Break it into shorter lines with \\n or shorten it.")
    n = max(len(given), len(lines_of(src, st, w)))
    raise FitError(f"{what} is too tall to stack on this poster: {n} lines at {lo:g} pt need about "
                   f"{n * st.lh:.0f} pt and there is room for {hmax:.0f}. Use fewer lines or fewer words elsewhere.")


def heading(ctx: PCtx, sl: Slide, s: dict, x: float, w: float, role: str, **kw) -> Text | Stack:
    """The poster's title: one fitted text, or with "stack": true, one line to a box, bold then regular."""
    if s.get("stack"):
        return stacked(ctx, sl, "title", s["title"], x, w, role, what="the title", **kw)
    return biggest(ctx, sl, "title", s["title"], x, w, role, what="the title", **kw)


def drop(sl: Slide, t: Text | Stack):
    for p in (t.parts if isinstance(t, Stack) else [t]):
        sl.shapes.remove(p)


def first_baseline(st: Style) -> float:
    """pt from the top of a text box to its first baseline (text.ink() uses the same model)."""
    face = f"{st.family}|{st.weight}"
    f = FONTS[face]
    asc, desc = f["asc"] / 1000, f["desc"] / 1000
    return ((st.line - asc - desc) / 2 + asc + shift(face, st.line)) * st.size


def cap_top(st: Style) -> float:
    """pt from the top of a text box to the top of its capitals: two texts line up on this, not on their boxes."""
    return first_baseline(st) - FONTS[f"{st.family}|{st.weight}"]["cap"] / 1000 * st.size


# ---------------------------------------------------------------------------------------------------------
# colour and photos

TREATMENTS = ("none", "duotone", "tint")


def _dark(c: dict) -> str:
    return c["bg"] if c["dark"] else c["ink"]


def _light(c: dict) -> str:
    return c["ink"] if c["dark"] else c["bg"]


def deep(c: dict, t: float) -> str:
    """The page's darkest colour leaned t of the way to the accent, when that stays a deep colour (a blue, violet
    or red accent); an orange, yellow or green accent would turn it brown or olive, so it stays as it is."""
    r, g, b = (v / 255 for v in hex_rgb(c["accent"]))
    hue, _, sat = colorsys.rgb_to_hls(r, g, b)
    hue *= 360
    return mix(_dark(c), c["accent"], t) if sat > 0.25 and (hue >= 190 or hue <= 12) else _dark(c)


def tones(c: dict, how: str) -> tuple[str, str | None, str]:
    """What a treated photo's shadows, midtones and highlights become. duotone: two inks, the page's darkest
    colour in the shadows and the accent in the highlights (words on it stay readable under a light scrim). tint:
    one hue, from a deep shade of the accent to the paper, like a toned black-and-white print."""
    if how == "duotone":
        return _dark(c), None, c["accent"]
    return deep(c, 0.3), None, _light(c)


def scrim_color(c: dict, how: str) -> str:
    """The scrim under words on a photo: a deep colour from the palette, not black (black over a warm photo
    turns it to mud); on a treated photo, the colour of its own shadows."""
    return tones(c, how)[0] if how in ("duotone", "tint") else deep(c, 0.22)


def treated(ctx: PCtx, img, how: str | None, what: str):
    """The picture with its treatment applied (a file in the cache), as an image spec; as given for none. The
    file is what both renderers draw and what the checker samples, so contrast is judged on what is printed."""
    how = how or "none"
    if how not in TREATMENTS:
        raise SpecError(f"{what}: treatment '{how}' is not one of: {', '.join(TREATMENTS)}")
    if how == "none":
        return img
    d = {"src": img} if isinstance(img, str) else dict(img)
    path, _ = ctx.image(d["src"], what)
    lo_, mid, hi_ = tones(ctx.c, how)
    p = Path(path)
    key = hashlib.sha1(f"{p.resolve()}|{p.stat().st_mtime}|{how}|{lo_}|{mid}|{hi_}".encode()).hexdigest()[:16]
    ctx.cache.mkdir(parents=True, exist_ok=True)
    with PILImage.open(p) as im:
        im = ImageOps.exif_transpose(im)
        cut = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        out = ctx.cache / f"{how}-{key}.{'png' if cut else 'jpg'}"
        if not out.exists():
            alpha = im.convert("RGBA").getchannel("A") if cut else None
            grey = ImageOps.autocontrast(im.convert("L"), cutoff=1, mask=alpha)
            col = ImageOps.colorize(grey, black=lo_, white=hi_, **({"mid": mid} if mid else {}))
            if alpha is not None:
                col.putalpha(alpha)
                col.save(out)
            else:
                col.save(out, quality=92)
    d["src"] = str(out)
    return d


def src_of(img) -> str:
    return img if isinstance(img, str) else img["src"]


# ---------------------------------------------------------------------------------------------------------
# pieces

def scheme(ctx: PCtx, accent: bool) -> dict:
    """Colours for a plain poster or a whole-accent one (the palette's slab colour, as on a deck's accent cover)."""
    c = ctx.c
    if accent:
        bg, ink = c["slab"], c["on_slab"]
        return dict(bg=bg, ink=ink, sub=readable(mix(ink, bg, 0.22), bg), acc=ink, rule=mix(ink, bg, 0.55), mark=ink)
    return dict(bg=c["bg"], ink=c["ink"], sub=c["muted"], acc=c["accent_text"], rule=c["line"],
                mark=c["accent_text"])


def details(s: dict) -> list[tuple[str, str]]:
    out = []
    for d in s.get("details") or []:
        if isinstance(d, dict):
            if not d.get("text"):
                raise SpecError("each of the poster's details needs a text (and usually a label: When, Where)")
            out.append((str(d.get("label", "")), str(d["text"])))
        else:
            out.append(("", str(d)))
    if len(out) > 4:
        raise SpecError(f"the poster takes up to 4 details; it has {len(out)}. Keep what someone needs to come "
                        f"(when, where, price) and put the rest on the website")
    return out


def column(ctx: PCtx, x0: float, x1: float) -> PCtx:
    """The same context on one column of the page (beside a picture): six columns of its own, and its details
    and call to action one under another."""
    n = copy.copy(ctx)
    n.x0, n.x1 = x0, x1
    n.colw = (x1 - x0 - 5 * ctx.gut) / 6
    n.narrow = True
    return n


def info(ctx: PCtx, sl: Slide, s: dict, k: dict, bottom: float | None = None) -> float:
    """The foot of the poster: the details (when, where, price) in grid columns under a hairline, then the call to
    action and the organiser. Drawn from the bottom up; returns its top (the bottom margin if there is nothing)."""
    u = ctx.u
    y = ctx.bottom if bottom is None else bottom
    det, cta, org = details(s), s.get("cta"), s.get("org")
    if not (det or cta or org):
        return y
    narrow = getattr(ctx, "narrow", False)
    if (cta or org) and narrow:
        # a column: the organiser under the call to action
        for name, text, role, col, what in (("org", org, "label", k["sub"], "the organiser (org)"),
                                            ("cta", cta, "h3", k["acc"], "the call to action (cta)")):
            if text:
                t = ctx.text(sl, name, text, ctx.x0, 0, ctx.measure, role, what=what, color=col, lines=3)
                t.y = y - t.h
                y = t.y - 6 * u
        y -= 12 * u if det else -6 * u
    elif cta or org:
        row = []
        x, w = ctx.x0, ctx.measure
        if cta:
            cw = ctx.col(1, 4)[1] if org else w
            row.append(ctx.text(sl, "cta", cta, x, 0, cw, "h3", what="the call to action (cta)", color=k["acc"],
                                lines=2))
        if org:
            ox, ow = ctx.col(5, 2) if cta else (x, w)
            org = rejoin(org, ctx.style("label"), ow) or org       # "City Museum / of Design", not "... of / Design"
            row.append(ctx.text(sl, "org", org, ox, 0, ow, "label", what="the organiser (org)", color=k["sub"],
                                lines=2, align="right" if cta else "left"))
        h = max(t.h for t in row)
        for t in row:
            t.y = y - h
        y -= h + (18 * u if det else 0)
    if det:
        n = len(det)
        if narrow:
            return _detail_stack(ctx, sl, det, k, y)
        if ctx.page != "print" and n >= 3:
            # a phone is too narrow for three or four columns of details: one row each, the label beside its text
            return _detail_rows(ctx, sl, det, k, y)
        two_rows = n == 4 and ctx.split(4, gap=ctx.gut)[0][1] < 7.5 * ctx.sizes["h3"][0]
        if two_rows:                                            # too narrow for four across: two rows of two
            cols = [ctx.col(1, 3), ctx.col(4, 3)] * 2
        else:
            cols = {1: [ctx.col(1, 4)], 2: [ctx.col(1, 3), ctx.col(4, 3)],
                    3: [ctx.col(1, 2), ctx.col(3, 2), ctx.col(5, 2)]}.get(n) or ctx.split(4, gap=ctx.gut)
        cells = []
        for i, ((label, text), (cx, cw)) in enumerate(zip(det, cols)):
            lab = ctx.text(sl, f"detail{i}.label", label, cx, 0, cw, "label", what="a detail's label",
                           color=k["sub"], lines=1) if label else None
            val = ctx.text(sl, f"detail{i}.text", text, cx, 0, cw, "h3", what=f"the detail '{label or text}'",
                           color=k["ink"], lines=3)
            cells.append([lab, val])
        for row in reversed([cells[:2], cells[2:]] if two_rows else [cells]):
            # a row's labels on one line and its values on the next, the tallest value setting its height
            h = align_rows(row, 0.0, [3 * u])
            for cell in row:
                for b in cell:
                    if b is not None:
                        b.y += y - h
            y -= h + 14 * u
        y += 14 * u
    y -= 12 * u
    sl.add(Line(ctx.x0, y, ctx.measure, 0, name="rule.foot", color=k["rule"], weight=0.75 * u))
    return y


def _detail_rows(ctx: PCtx, sl: Slide, det: list, k: dict, y: float) -> float:
    """Details as rows (label in the first two columns, its text in the other four), drawn up from y; returns the
    top of the band with its rule."""
    u = ctx.u
    (lx, lw), (tx, tw) = ctx.col(1, 2), ctx.col(3, 4)
    for i, (label, text) in reversed(list(enumerate(det))):
        val = ctx.text(sl, f"detail{i}.text", text, tx, 0, tw, "h3", what=f"the detail '{label or text}'",
                       color=k["ink"], lines=2)
        val.y = y - val.h
        if label:
            lab = ctx.text(sl, f"detail{i}.label", label, lx, 0, lw, "label", what="a detail's label",
                           color=k["sub"], lines=1)
            lab.y = val.y + (val.style.lh - lab.style.lh) * 0.62      # on the first line of its text
        y = val.y - 10 * u
    y -= 2 * u
    sl.add(Line(ctx.x0, y, ctx.measure, 0, name="rule.foot", color=k["rule"], weight=0.75 * u))
    return y


def _detail_stack(ctx: PCtx, sl: Slide, det: list, k: dict, y: float) -> float:
    """Details in a column: each label over its text, drawn up from y; returns the top of the band with its rule."""
    u = ctx.u
    for i, (label, text) in reversed(list(enumerate(det))):
        val = ctx.text(sl, f"detail{i}.text", text, ctx.x0, 0, ctx.measure, "h3", what=f"the detail '{label or text}'",
                       color=k["ink"], lines=3)
        val.y = y - val.h
        y = val.y
        if label:
            lab = ctx.text(sl, f"detail{i}.label", label, ctx.x0, 0, ctx.measure, "label", what="a detail's label",
                           color=k["sub"], lines=1)
            lab.y = y - 3 * u - lab.h
            y = lab.y
        y -= 12 * u
    y += 2 * u
    sl.add(Line(ctx.x0, y, ctx.measure, 0, name="rule.foot", color=k["rule"], weight=0.75 * u))
    return y


def over(t: Text | Stack) -> float:
    """How far a text's letters reach above its box (text.ink): room to leave above it."""
    return ink(t.style, max(1, round(t.h / t.style.lh)))[0]


def place(blocks: list[tuple[Text, float]], y: float) -> float:
    """Stack blocks (text, gap after it) from y down, each moved down by however far its letters reach above its
    box, so the gaps are between the letters people see; returns the bottom of the last."""
    for t, g in blocks:
        t.y = y + over(t)
        y = t.y + t.h + g
    return y - (blocks[-1][1] if blocks else 0)


def tall(blocks: list[tuple[Text, float]]) -> float:
    """The height place() gives these blocks."""
    return sum(over(t) + t.h + g for t, g in blocks) - (blocks[-1][1] if blocks else 0)


def kicker(ctx: PCtx, sl: Slide, s: dict, k: dict, y: float) -> float:
    if not s.get("kicker"):
        return y
    t = ctx.text(sl, "kicker", s["kicker"], ctx.x0, y, ctx.measure, "label", what="the kicker", color=k["acc"],
                 lines=1)
    return y + t.h + 12 * ctx.u


def after_title(ctx: PCtx, sl: Slide, s: dict, k: dict, x: float | None = None) -> list[tuple[Text, float]]:
    """The subtitle and body that follow a headline, at their own sizes (only the headline is fitted). In a
    column beside a picture they take its whole width."""
    x = ctx.x0 if x is None else x
    narrow = getattr(ctx, "narrow", False)
    out = []
    if s.get("subtitle"):
        out.append((ctx.text(sl, "subtitle", s["subtitle"], x, 0, ctx.measure if narrow else ctx.col(1, 5)[1],
                             "lead", what="the subtitle", color=k["ink"], lines=5 if narrow else 3), 12 * ctx.u))
    if s.get("body"):
        out.append((ctx.text(sl, "body", s["body"], x, 0, ctx.measure if narrow else ctx.col(1, 4)[1], "body",
                             what="the body", color=k["sub"], lines=8 if narrow else 6), 0))
    if out:
        out[-1] = (out[-1][0], 0)
    return out


def has_alpha(path: str) -> bool:
    with PILImage.open(path) as im:
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            return im.convert("RGBA").getchannel("A").getextrema()[0] < 250
    return False


def legible(sl: Slide) -> bool:
    """Every text on the poster passes the checker's contrast rule (photos sampled under each text)."""
    from .check import background_under
    for i, t in enumerate(sl.shapes):
        if isinstance(t, Text):
            bg, _ = background_under(sl, i, t)
            large = t.style.size >= 24 or (t.style.weight >= 700 and t.style.size >= 18.66)
            if contrast(t.style.color, bg) < (3.0 if large else 4.5):
                return False
    return True


# ---------------------------------------------------------------------------------------------------------
# layouts: (poster spec, ctx) -> Slide on the base page


def headline(s: dict, ctx: PCtx) -> Slide:
    """Type alone: the headline as large as the page allows, top left, the details at the foot."""
    require(s, "headline", "title")
    accent = s.get("variant") == "accent"
    k = scheme(ctx, accent)
    sl = Slide(bg=k["bg"], layout="headline", kind="poster")
    u = ctx.u
    y = kicker(ctx, sl, s, k, ctx.top)
    foot = info(ctx, sl, s, k)
    rest = after_title(ctx, sl, s, k)
    room = foot - 28 * u - y - (tall(rest) + 20 * u if rest else 0)
    t = heading(ctx, sl, s, ctx.x0, ctx.measure, "display", lines=4, hmax=room, hi=ctx.W * 0.5, color=k["ink"],
                accent=k["mark"])
    place([(t, 20 * u)] + rest, y)
    return sl


def photo(s: dict, ctx: PCtx) -> Slide:
    """A photo across the whole page, the words on a scrim at the bottom (or the top, text_at: top), only as dark
    as the photo needs for the text to pass the contrast check. The scrim is a deep colour from the palette, and
    the photo can be set in the palette's colours (treatment: duotone or tint)."""
    require(s, "photo", "image", "title")
    how = s.get("treatment") or "none"
    img = treated(ctx, s["image"], how, "the poster's image")
    for a in (0.35, 0.45, 0.55, 0.65, 0.75, 0.85):
        sl = _photo(s, ctx, a, img, scrim_color(ctx.c, how))
        if legible(sl):
            break
    return sl


def _photo(s: dict, ctx: PCtx, alpha: float, img, sc: str) -> Slide:
    u, W, H = ctx.u, ctx.W, ctx.H
    k = dict(bg=sc, ink="#FFFFFF", sub="#E6E6E6", acc="#FFFFFF", rule=mix("#FFFFFF", sc, 0.45),
             mark=readable(ctx.c["accent"], mix(sc, "#000000", 0.2)))
    words = Slide()
    foot = info(ctx, words, s, k)
    top = s.get("text_at") == "top"
    rest = after_title(ctx, words, s, k)
    rest_h = tall(rest) + 20 * u if rest else 0
    if top:
        y = kicker(ctx, words, s, k, ctx.top)
        room = min(H * 0.42, foot - 40 * u - y) - rest_h
        t = heading(ctx, words, s, ctx.x0, ctx.measure, "display", lines=4, hmax=room, hi=W * 0.5, color="#FFFFFF",
                    accent=k["mark"])
        text_bot = place([(t, 20 * u)] + rest, y)
    else:
        kick_h = 0.0
        if s.get("kicker"):
            kick_h = ctx.style("label").lh + 12 * u
        room = min(H * 0.45, foot - 28 * u - ctx.top) - rest_h - kick_h
        t = heading(ctx, words, s, ctx.x0, ctx.measure, "display", lines=4, hmax=room, hi=W * 0.5, color="#FFFFFF",
                    accent=k["mark"])
        y = foot - 28 * u - tall([(t, 20 * u)] + rest)
        if s.get("kicker"):
            kicker(ctx, words, s, k, y - kick_h)
        place([(t, 20 * u)] + rest, y)
        text_top = y - kick_h
    sl = Slide(bg=sc, layout="photo", kind="poster")
    ctx.picture(sl, "image", img, 0, 0, W, H, "the poster's image")
    # a solid scrim under the words, faded in above them over a fifth of the page
    fade = H * 0.2
    if top:
        bot = text_bot + 24 * u
        sl.add(Rect(0, 0, W, bot, name="scrim", fill=sc, opacity=alpha))
        sl.add(Rect(0, bot, W, fade, name="scrim.fade", fill=sc, gradient=(sc, alpha, sc, 0.0, 90)))
        if foot < ctx.bottom:
            ft = foot - 24 * u
            sl.add(Rect(0, ft - fade, W, fade, name="scrim.foot.fade", fill=sc, gradient=(sc, 0.0, sc, alpha, 90)))
            sl.add(Rect(0, ft, W, H - ft, name="scrim.foot", fill=sc, opacity=alpha))
    else:
        st = max(0.0, text_top - 24 * u)
        f0 = max(0.0, st - fade)
        if st > f0:
            sl.add(Rect(0, f0, W, st - f0, name="scrim.fade", fill=sc, gradient=(sc, 0.0, sc, alpha, 90)))
        sl.add(Rect(0, st, W, H - st, name="scrim", fill=sc, opacity=alpha))
    sl.shapes.extend(words.shapes)
    return sl


def split(s: dict, ctx: PCtx) -> Slide:
    """The photo across the top, the words below it on the page colour: readable whatever the photo. The photo
    takes half the page (a little less on a phone), down to a third (30% on a phone) when the words need it."""
    require(s, "split", "image", "title")
    k = scheme(ctx, False)
    u = ctx.u
    img = treated(ctx, s["image"], s.get("treatment"), "the poster's image")
    target = {"print": 0.5, "post": 0.42, "story": 0.46}[ctx.page]
    last = None
    least = 0.33 if ctx.page == "print" else 0.3
    for r in [max(least, target - 0.04 * i) for i in range(10) if target - 0.04 * (i - 1) > least]:
        sl = Slide(bg=k["bg"], layout="split", kind="poster")
        ih = round(ctx.H * r)
        y = kicker(ctx, sl, s, k, max(ih + 24 * u, ctx.top))
        foot = info(ctx, sl, s, k)
        rest = after_title(ctx, sl, s, k)
        room = foot - 24 * u - y - (tall(rest) + 16 * u if rest else 0)
        try:
            t = heading(ctx, sl, s, ctx.x0, ctx.measure, "display", lines=3, hmax=room, hi=ctx.W * 0.4,
                        lo=ctx.sizes["title"][0], color=k["ink"], accent=k["mark"])
        except FitError as e:
            last = e
            continue
        place([(t, 16 * u)] + rest, y)
        ctx.picture(sl, "image", img, 0, 0, ctx.W, ih, "the poster's image")
        sl.shapes.insert(0, sl.shapes.pop())          # the photo goes under everything
        return sl
    raise last


def number(s: dict, ctx: PCtx) -> Slide:
    """One figure as the thing seen from across the room (30%, 48 h, 14.03), then what it means. The figure is
    as wide as the page allows; the title grows into the height that leaves, up to under half the figure's size,
    and the words sit on the details band, so what is left over is air between the figure and its words."""
    require(s, "number", "value", "title")
    accent = s.get("variant") == "accent"
    k = scheme(ctx, accent)
    u = ctx.u
    sl = Slide(bg=k["bg"], layout="number", kind="poster")
    y = kicker(ctx, sl, s, k, ctx.top)
    foot = info(ctx, sl, s, k)
    end = foot - 28 * u
    rest = after_title(ctx, sl, s, k)
    tt = heading(ctx, sl, s, ctx.x0, ctx.col(1, 5)[1], "title", lines=3, hmax=ctx.H * 0.2,
                 hi=ctx.sizes["title"][0], lo=ctx.sizes["title"][0] * 0.75, color=k["ink"], accent=k["mark"])
    below = tall([(tt, 14 * u)] + rest)
    room = min(ctx.H * 0.5, end - y - below - 16 * u)
    v = biggest(ctx, sl, "value", str(s["value"]), ctx.x0, ctx.measure, "number", what="the value", lines=2,
                hmax=room, hi=ctx.W * 0.8, color=k["acc"] if not accent else k["ink"])
    spare = end - y - tall([(v, 16 * u), (tt, 14 * u)] + rest)
    if spare > 0 and v.style.size / 2.2 > tt.style.size:
        drop(sl, tt)
        tt = heading(ctx, sl, s, ctx.x0, ctx.measure, "display", lines=4, hmax=tt.h + over(tt) + spare,
                     hi=v.style.size / 2.2, lo=tt.style.size, color=k["ink"], accent=k["mark"])
    top = place([(v, 16 * u)], y) + 16 * u
    words = [(tt, 14 * u)] + rest
    place(words, max(top, end - tall(words)))
    return sl


def listing(s: dict, ctx: PCtx) -> Slide:
    """A headline over rows: a line-up, a schedule, a menu, open roles. meta (a time, a price) sits in its own
    column, left by default or right (meta_side: right) for prices."""
    require(s, "list", "title", "items")
    its = s.get("items") or []
    if not 3 <= len(its) <= 10:
        raise SpecError(f"the poster (list) takes 3 to 10 items; it has {len(its)}")
    its = [i if isinstance(i, dict) else {"text": str(i)} for i in its]
    if any(not i.get("text") for i in its):
        raise SpecError("each item of the poster (list) needs a text")
    accent = s.get("variant") == "accent"
    k = scheme(ctx, accent)
    u = ctx.u
    sl = Slide(bg=k["bg"], layout="list", kind="poster")
    y = kicker(ctx, sl, s, k, ctx.top)
    foot = info(ctx, sl, s, k)
    t = heading(ctx, sl, s, ctx.x0, ctx.measure, "display", lines=3,
                hmax=(ctx.bottom - ctx.top) * (0.28 if ctx.page == "print" else 0.2), hi=ctx.W * 0.3,
                color=k["ink"], accent=k["mark"])
    t.y = y + over(t)
    y = t.y + t.h + 28 * u
    space = foot - 28 * u - y
    metas = any(i.get("meta") for i in its)
    right = s.get("meta_side") == "right"
    if metas:
        (tx, tw), (mx, mw) = ((ctx.col(1, 4), ctx.col(5, 2)) if right else (ctx.col(3, 4), ctx.col(1, 2)))
    else:
        tx, tw = ctx.x0, ctx.measure
    base = ctx.sizes["h3"][0]
    top = t.style.size / (1.85 * base)          # items stay under the headline by the checker's focal margin
    last = None
    for f in [f for f in (2.2, 2.0, 1.8, 1.6, 1.45, 1.3, 1.18, 1.08, 1.0, 0.92, 0.85) if f <= top] or [0.85]:
        tr, starts = Slide(), []
        try:
            yy, pad = 0.0, 7 * u * min(f, 1.3)
            for i, it in enumerate(its):
                starts.append(len(tr.shapes))
                tr.add(Line(ctx.x0, yy, ctx.measure, 0, name=f"item{i}.rule", color=k["rule"], weight=0.75 * u))
                tt = ctx.text(tr, f"item{i}.text", it["text"], tx, yy + pad, tw, "h3", what=f"item {i + 1}",
                              color=k["ink"], lines=2, size=round(base * f, 1), min_size=round(base * f, 1))
                h = tt.h
                if it.get("note"):
                    ns = round(ctx.sizes["small"][0] * max(1.0, min(f, 1.4)), 1)
                    nt = ctx.text(tr, f"item{i}.note", it["note"], tx, yy + pad + tt.h + 2 * u, tw, "small",
                                  what=f"item {i + 1}'s note", color=k["sub"], lines=2, size=ns, min_size=ns)
                    h += 2 * u + nt.h
                if it.get("meta"):
                    m = ctx.text(tr, f"item{i}.meta", str(it["meta"]), mx, yy + pad, mw, "h3",
                                 what=f"item {i + 1}'s meta", color=k["acc"], lines=2, size=round(base * f, 1),
                                 min_size=round(base * f, 1), align="right" if right else "left")
                    h = max(h, m.h)
                yy += h + 2 * pad
        except FitError as e:
            last = e
            continue
        if yy <= space + 0.5:
            # what is left over goes between the rows (up to twice their padding), not in a band under the last
            add = min((space - yy) / len(its), 2 * pad)
            starts.append(len(tr.shapes))
            for i in range(len(its)):
                for sh in tr.shapes[starts[i]:starts[i + 1]]:
                    sh.y += y + i * add + (0 if isinstance(sh, Line) else add / 2)
            sl.shapes.extend(tr.shapes)
            return sl
        last = SpecError(f"the poster's {len(its)} items run {yy - space:.0f} pt past the space at the smallest "
                         f"size: cut items or shorten them")
    raise last


def quote(s: dict, ctx: PCtx) -> Slide:
    """Someone's words, as large as the page allows (and no larger than leaves about two and a half words to a
    line), with who said them (and their photo, in a circle) on the details band."""
    require(s, "quote", "text")
    accent = s.get("variant") == "accent"
    k = scheme(ctx, accent)
    u = ctx.u
    sl = Slide(bg=k["bg"], layout="quote", kind="poster")
    y = kicker(ctx, sl, s, k, ctx.top)
    foot = info(ctx, sl, s, k)
    qsize = ctx.sizes["quote"][0]
    who = []
    av = 64 * u if s.get("image") else 0.0
    tx = ctx.x0 + (av + 16 * u if av else 0)
    tw = ctx.measure - (av + 16 * u if av else 0)
    if s.get("name"):
        who.append((ctx.text(sl, "name", s["name"], tx, 0, tw, "body", what="the name", color=k["ink"], lines=1,
                             size=ctx.sizes["h3"][0], weight=700), 2 * u))
    if s.get("role"):
        who.append((ctx.text(sl, "role", s["role"], tx, 0, tw, "small", what="the role", color=k["sub"], lines=2), 0))
    who_h = max(stack_height([(t.h, g) for t, g in who]), av) if who or av else 0
    most = max(3, min(9, math.ceil(len(plain(s["text"]).split()) / 2.4)))
    # the opening mark is drawn at 1.6 times the quote's size, so it takes more room the larger the quote is set
    want = qsize * 3.2
    for _ in range(4):
        ms = want
        room = foot - 32 * u - y - ms * 0.62 - (who_h + 28 * u if who_h else 0)
        q = biggest(ctx, Slide(), "quote", s["text"], ctx.x0, ctx.measure, "quote", what="the quote", lines=most,
                    hmax=room, hi=qsize * 4, lo=qsize * 0.8, color=k["ink"], accent=k["mark"])
        want = max(qsize * 3.2, q.style.size * 1.6)
        if want <= ms + 1:
            break
    ctx.text(sl, "mark", "\u201c", ctx.x0 - 0.04 * ms, y, ms * 1.5, "display", what="quote mark",
             color=k["mark"] if not accent else k["ink"], lines=1, size=ms, min_size=ms, kind="mark")
    y += ms * 0.62
    sl.add(q)
    q.y = y + over(q)
    yb = max(q.y + q.h + 28 * u, foot - 32 * u - who_h)
    if av:
        ctx.picture(sl, "image", treated(ctx, s["image"], s.get("treatment"), "the quote's photo"), ctx.x0, yb, av,
                    av, "the quote's photo", shape="circle")
    if who:
        place(who, yb + max(0.0, (av - stack_height([(t.h, g) for t, g in who])) / 2))
    return sl


def product(s: dict, ctx: PCtx) -> Slide:
    """The product as the poster: a cut-out (a PNG with a transparent background) stands whole and large on the
    page colour; a photo runs to the page's edges with square corners. It goes across the top, or down the left
    half when that shows more of it (a tall product on a phone post), never squeezed into a strip. Its name is
    the big type, the price in the accent on the grid beside it, then a line about it."""
    require(s, "product", "image", "title")
    img = treated(ctx, s["image"], s.get("treatment"), "the product image")
    path, (pw, ph) = ctx.image(src_of(img), "the product image")
    cut = has_alpha(path)
    best, last = None, None
    for side in (False, True):
        try:
            sl, score = (_product_side if side else _product_top)(s, ctx, img, cut, pw / ph)
        except (FitError, SpecError) as e:
            last = e
            continue
        if best is None or score > best[1]:
            best = (sl, score)
    if best is None:
        raise last
    return best[0]


def _shown(frame_w: float, frame_h: float, ratio: float, cut: bool) -> float:
    """How much of the product a frame shows: a cut-out's area contained in it; a photo's area, less the share
    cropped away to fill it."""
    if cut:
        r = min(frame_w / ratio, frame_h)
        return r * ratio * r
    rf = frame_w / frame_h
    return frame_w * frame_h * min(rf / ratio, ratio / rf)


def _price(ctx: PCtx, tr: Slide, s: dict, k: dict, x: float, w: float, align: str) -> Text | None:
    """The price in the accent at the stat size, in (x, w) if it fits there; None if there is none or it
    doesn't fit."""
    if not s.get("price"):
        return None
    st = ctx.style("stat")
    if width(keep_groups(str(s["price"])), st) > w * SLACK:
        return None
    return ctx.text(tr, "price", str(s["price"]), x, 0, w, "stat", what="the price", color=k["acc"], lines=1,
                    align=align)


def _product_top(s: dict, ctx: PCtx, img, cut: bool, ratio: float) -> tuple[Slide, float]:
    """The product across the top; under it the name (columns 1-4) with the price beside it (5-6), the line
    about it, then the details."""
    k = scheme(ctx, False)
    u = ctx.u
    gap = 28 * u if ctx.page == "print" else 20 * u
    room = ctx.bottom - ctx.top
    want, least = (0.5, 0.33) if ctx.page == "print" else (0.42, 0.3)
    for f in (1.6, 1.3, 1.0):
        sl = Slide(bg=k["bg"], layout="product", kind="poster")
        foot = info(ctx, sl, s, k)
        words = Slide()
        yk = kicker(ctx, words, s, k, 0)
        pr = _price(ctx, words, s, k, *ctx.col(5, 2), "right")
        beside = pr is not None
        tw = ctx.col(1, 4)[1] if beside else ctx.measure
        t = heading(ctx, words, s, ctx.x0, tw, "display", lines=3, hmax=ctx.H * 0.2,
                    hi=ctx.sizes["display"][0] * f, lo=ctx.sizes["title"][0], color=k["ink"], accent=k["mark"])
        stack = [(t, 12 * u)]
        if not beside and s.get("price"):
            pr = _price(ctx, words, s, k, ctx.x0, ctx.measure, "left")
            if pr is None:
                raise SpecError(f"the price '{s['price']}' is too long for the poster: shorten it")
            stack.append((pr, 12 * u))
        stack += after_title(ctx, words, s, k)
        stack[-1] = (stack[-1][0], 0)
        wy = foot - gap - yk - tall(stack)
        img_bot = wy - gap
        if img_bot - ctx.top >= room * want:
            break
    if img_bot - ctx.top < room * least:
        raise SpecError("the poster (product) has too many words to leave the product room: shorten the title, "
                        "subtitle or body")
    for sh in words.shapes:
        sh.y += wy
    place(stack, wy + yk)
    if beside:
        pr.y = t.y + cap_top(t.style) - cap_top(pr.style)     # the price's capitals on the name's
    if cut:
        # contained, never cropped, standing on the words: a cut-out keeps its whole outline
        fw, fh = ctx.measure, img_bot - ctx.top
        r = min(fw / ratio, fh)
        w, h = r * ratio, r
        ctx.picture(sl, "image", img, ctx.x0 + (fw - w) / 2, img_bot - h, w, h, "the product image")
        score = _shown(fw, fh, ratio, True)
    else:
        ctx.picture(sl, "image", img, 0, 0, ctx.W, img_bot, "the product image")
        score = _shown(ctx.W, img_bot, ratio, False)
    sl.shapes.extend(words.shapes)
    return sl, score


def _product_side(s: dict, ctx: PCtx, img, cut: bool, ratio: float) -> tuple[Slide, float]:
    """The product down the left half of the page, the words in the right half: the kicker, name, price and the
    line about it from the top, the details at the foot."""
    k = scheme(ctx, False)
    u = ctx.u
    half = ctx.W / 2
    col = column(ctx, half + ctx.x0 * 0.75, ctx.x1)
    sl = Slide(bg=k["bg"], layout="product", kind="poster")
    foot = info(col, sl, s, k)
    y = kicker(col, sl, s, k, ctx.top)
    stack = []
    t = heading(col, sl, s, col.x0, col.measure, "display", lines=4, hmax=ctx.H * 0.3,
                hi=ctx.sizes["display"][0] * 1.3, lo=ctx.sizes["title"][0], color=k["ink"], accent=k["mark"])
    stack.append((t, 12 * u))
    pr = _price(col, sl, s, k, col.x0, col.measure, "left")
    if pr is not None:
        stack.append((pr, 14 * u))
    elif s.get("price"):
        raise SpecError(f"the price '{s['price']}' is too wide for the column beside the product")
    stack += after_title(col, sl, s, k)
    stack[-1] = (stack[-1][0], 0)
    bot = place(stack, y)
    if bot > foot - 20 * u:
        raise SpecError("the poster (product) has too many words for the column beside the product")
    if cut:
        fw, fh = half - ctx.x0 - ctx.x0 * 0.25, ctx.bottom - ctx.top
        r = min(fw / ratio, fh)
        w, h = r * ratio, r
        ctx.picture(sl, "image", img, ctx.x0 + (fw - w) / 2, ctx.bottom - h, w, h, "the product image")
        score = _shown(fw, fh, ratio, True)
    else:
        ctx.picture(sl, "image", img, 0, 0, half, ctx.H, "the product image")
        score = _shown(half, ctx.H, ratio, False)
    sl.shapes.insert(0, sl.shapes.pop())
    return sl, score


def facts(s: dict, ctx: PCtx) -> Slide:
    """Two to four figures as the thing seen from afar, each with what it means in small type: an awareness or
    results poster. The figures are one size, as large as the page allows, on the grid: each on its own row
    under a hairline, its label under it or (when that leaves the figures bigger) beside it, lined up on its
    capitals. The headline is the second voice, under the figures by the checker's focal margin."""
    require(s, "facts", "title", "stats")
    st = s.get("stats") or []
    if not 2 <= len(st) <= 4:
        raise SpecError(f"the poster (facts) takes 2 to 4 stats; it has {len(st)}")
    if any(not isinstance(x, dict) or not x.get("value") for x in st):
        raise SpecError("each stat of the poster (facts) needs a value (and a label)")
    accent = s.get("variant") == "accent"
    k = scheme(ctx, accent)
    u = ctx.u
    sl = Slide(bg=k["bg"], layout="facts", kind="poster")
    y = kicker(ctx, sl, s, k, ctx.top)
    foot = info(ctx, sl, s, k)
    if s.get("source"):
        src = ctx.text(sl, "source", s["source"], ctx.x0, 0, ctx.measure, "label", what="the source",
                       color=k["sub"], lines=2)
        src.y = foot - 24 * u - src.h
        foot = src.y + 8 * u                       # the figures end 20 pt (at A4) above their source
    end = foot - 28 * u
    best = None
    for side in (False, True):
        got = _figures(ctx, s, k, st, accent, side, y, end)
        if got and (best is None or got[0] > best[0]):
            best = got
    if best is None:
        raise SpecError(f"the poster's {len(st)} stats don't fit under the title at the smallest size: shorten "
                        f"the title, the values or the labels")
    sl.shapes.extend(best[1])
    return sl


FACTS_TITLE = 0.8     # the facts headline may step down to this share of the title size to leave the figures room


def _figures(ctx: PCtx, s: dict, k: dict, st: list, accent: bool, side: bool, y: float,
             end: float) -> tuple[float, list] | None:
    """The largest figure size at which the title, then every figure with its label, fit between y and end; the
    size and the shapes, or None."""
    size = float(int(ctx.W * 0.6))
    while size >= max(ctx.sizes["stat"][0], 1.9 * FACTS_TITLE * ctx.sizes["title"][0]) - 1e-6:
        try:
            got = _figures_at(ctx, s, k, st, accent, side, y, end, size)
        except FitError:
            got = None
        if got:
            return size, got
        size -= max(1.0, round(size * 0.03))
    return None


def _figures_at(ctx: PCtx, s: dict, k: dict, st: list, accent: bool, side: bool, y: float, end: float,
                size: float) -> list | None:
    u = ctx.u
    vals = [str(it["value"]) for it in st]
    vst = ctx.style("stat", size=size)
    vw = max(width(keep_groups(v), vst) for v in vals)
    if side:
        span = next((n for n in range(1, 5) if ctx.col(1, n)[1] * SLACK >= vw), None)
        if span is None:
            return None
        (vx, vwid), (lx, lw) = ctx.col(1, span), ctx.col(span + 1, 6 - span)
    else:
        if vw > ctx.measure * SLACK:
            return None
        (vx, vwid), (lx, lw) = (ctx.x0, ctx.measure), ctx.col(1, 4)
    tr = Slide()
    t = heading(ctx, tr, s, ctx.x0, ctx.measure, "title", lines=3, hmax=(end - y) * 0.3,
                hi=min(size / 1.9, ctx.sizes["display"][0] * 1.5), lo=FACTS_TITLE * ctx.sizes["title"][0],
                color=k["ink"], accent=k["mark"])
    top = place([(t, 0)], y) + 32 * ctx.u
    hl = s.get("highlight", 0)
    pad = 10 * u
    rows = []
    for i, it in enumerate(st):
        rr = Slide()
        rr.add(Line(ctx.x0, 0, ctx.measure, 0, name=f"stat{i}.rule", color=k["rule"], weight=0.75 * u))
        v = ctx.text(rr, f"stat{i}.value", vals[i], vx, 0, vwid, "stat", what=f"stat {i + 1}",
                     color=(k["acc"] if i == hl and not accent else k["ink"]), lines=1, size=size, min_size=size)
        v.y = pad + over(v)
        h = v.y + v.h
        if it.get("label"):
            lb = ctx.text(rr, f"stat{i}.label", it["label"], lx, 0, lw, "lead", what=f"stat {i + 1}'s label",
                          color=k["ink"], lines=4 if side else 2)
            lb.y = (v.y + cap_top(v.style) - cap_top(lb.style)) if side else (v.y + v.h + ink(v.style)[1] + 6 * u)
            h = max(h, lb.y + lb.h)
        rows.append((rr, h))
    free = end - top - sum(h for _, h in rows)
    n = len(rows)
    if free < 14 * u * (n - 1):
        return None
    # the rows spread down to the foot: equal gaps between them, up to the height of a label, the rest above
    g = min(free / max(n - 1, 1), 1.6 * ctx.sizes["lead"][1] * ctx.sizes["lead"][0]) if n > 1 else 0
    yy = top + free - g * (n - 1)
    out = list(t.parts if isinstance(t, Stack) else [t])
    for rr, h in rows:
        for sh in rr.shapes:
            sh.y += yy
        out += rr.shapes
        yy += h + g
    return out


POSTERS = {"headline": headline, "photo": photo, "split": split, "number": number, "list": listing,
           "quote": quote, "product": product, "facts": facts}

DETAILS = ("details (up to 4 of {label, text}: when, where, price), cta (the call to action: a website, "
           "how to book), org (who it's from). Where listed: stack: true sets the title one line to a box, the first "
           "bold and the rest regular (break it with \\n; modern, swiss and technical have both weights); "
           "treatment: none | duotone | tint sets the photo in the palette's colours")
STACK, PICTURE = "stack", "treatment"
FIELDS = {
    "headline": "title* (**words** in the accent), kicker, subtitle, body, variant: plain | accent, " + STACK,
    "photo": f"image*, title*, kicker, subtitle, body, text_at: bottom | top, {STACK}, {PICTURE}",
    "split": f"image*, title*, kicker, subtitle, body, {STACK}, {PICTURE}",
    "number": "value* (30%, 48 h, 14.03), title*, kicker, subtitle, body, variant: plain | accent, " + STACK,
    "list": "title*, items*: 3-10 of {text, meta (time or price), note} or strings, meta_side: left | right, "
            "kicker, variant: plain | accent, " + STACK,
    "quote": f"text*, name, role, image (their photo), kicker, variant: plain | accent, {PICTURE}",
    "product": "image* (a PNG cut-out stands whole; a photo runs to the page's edges), title*, price, kicker, "
               f"subtitle, body, {STACK}, {PICTURE}",
    "facts": "title*, stats*: 2-4 of {value*, label}, highlight (index, or null for none), source, kicker, "
             "variant: plain | accent, " + STACK,
}


# ---------------------------------------------------------------------------------------------------------
# build


def scaled(sl: Slide, k: float) -> Slide:
    """The base page's poster at k times the size: every position, size, type size, gap and line weight."""
    if k == 1:
        return sl
    out = copy.deepcopy(sl)
    done = set()

    def style(st):
        if st is not None and id(st) not in done:
            done.add(id(st))
            st.size *= k

    for sh in out.shapes:
        sh.x, sh.y, sh.w, sh.h = sh.x * k, sh.y * k, sh.w * k, sh.h * k
        if isinstance(sh, Text):
            style(sh.style)
            sh.para_gap *= k
        elif isinstance(sh, Rect):
            sh.radius *= k
            sh.line_w *= k
        elif isinstance(sh, Ellipse):
            sh.line_w *= k
        elif isinstance(sh, Line):
            sh.weight *= k
        elif isinstance(sh, Image):
            sh.radius *= k
            if sh.prep:
                sh.prep = (sh.prep[0] * k, sh.prep[1] * k)
        elif isinstance(sh, Chart):
            sh.label_size *= k
        elif isinstance(sh, Table):
            sh.col_w = [w * k for w in sh.col_w]
            sh.row_h *= k
            style(sh.head)
            style(sh.cell)
    return out


def snapped(sl: Slide) -> Slide:
    """Scrim edges on whole pixels (0.5 pt: 1 px in the HTML, PDF and PNG): a scrim's fade and its solid part
    meeting inside a pixel leave a hairline of bare photo between them."""
    for sh in sl.shapes:
        if isinstance(sh, Rect) and sh.name.startswith("scrim"):
            y0, y1 = round(sh.y * 2) / 2, round((sh.y + sh.h) * 2) / 2
            sh.y, sh.h = y0, y1 - y0
    return sl


def sizes_of(spec: dict) -> list[str]:
    z = spec.get("sizes", spec.get("size", "a3"))
    return [z] if isinstance(z, str) else list(z)


def content(p: dict, overrides: dict, size: str) -> dict:
    """The poster's fields for one size: the shared ones, then the overrides for its group (print or social),
    then those for the size itself; null removes a field. A phone version usually says less than the A3 one."""
    out = dict(p)
    group = "print" if PAGES[size][0] == "print" else "social"
    for key in (group, size):
        for f, v in (overrides.get(key) or {}).items():
            if v is None:
                out.pop(f, None)
            else:
                out[f] = v
    return out


def build_posters(spec: dict, base_dir: Path, cache: Path) -> tuple[list[Poster], Theme | None, list[str]]:
    """The poster at every size the spec asks for, or every problem found."""
    spec = smart_spec(spec)
    p = spec.get("poster")
    if not isinstance(p, dict):
        return [], None, ["'poster' must be an object: a layout and its fields (see `showpiece posters`)"]
    problems = []
    sizes = list(dict.fromkeys(sizes_of(spec)))
    for z in sizes:
        if z not in PAGES:
            problems.append(f"unknown size '{z}'; choose from: {', '.join(PAGES)}")
    ov = spec.get("overrides") or {}
    if not isinstance(ov, dict) or any(not isinstance(v, dict) for v in ov.values()):
        problems.append("'overrides' maps a size (or print, social) to the fields that change for it")
        ov = {}
    for key in ov:
        if key not in PAGES and key not in ("print", "social"):
            problems.append(f"overrides: unknown size '{key}'; use a size ({', '.join(PAGES)}) or print or social")
    th = spec.get("theme") or {}
    try:
        theme = Theme(palette=th.get("palette", "paper"), type=th.get("type", "modern"), accent=th.get("accent"))
    except ValueError as e:
        return [], None, problems + [str(e)]
    if problems:
        return [], theme, problems
    deck = {"footer": "", "radius": th.get("radius", "soft")}
    built: dict[str, Slide | None] = {}
    out = []
    social = [z for z in sizes if PAGES[z][0] != "print"]
    for z in sizes:
        page, k, label = PAGES[z]
        c = content(p, ov, z)
        lay = c.get("layout")
        if lay not in POSTERS:
            problems.append(f"{z}: unknown poster layout '{lay}'; choose one of: {', '.join(POSTERS)}")
            continue
        key = page + json.dumps(c, sort_keys=True, ensure_ascii=False)
        if key not in built:
            built[key] = None
            where = f"{z}: " if len(sizes) > 1 else ""
            hint = (" (or change it for the phone sizes only: \"overrides\": {\"social\": {...}})"
                    if z in social and len(social) < len(sizes) else "")
            try:
                built[key] = POSTERS[lay](c, PCtx(theme, base_dir, cache, deck, page))
            except (SpecError, FitError) as e:
                problems.append(where + str(e) + hint)
            except (TypeError, KeyError, AttributeError, IndexError) as e:
                problems.append(f"{where}the poster ({lay}): a field has the wrong shape ({type(e).__name__}: {e}); "
                                f"see `showpiece posters` for its fields")
        if built[key] is not None:
            b = BASES[page]
            out.append(Poster(z, label, snapped(scaled(built[key], k)), b["w"] * k, b["h"] * k, k, page))
    return out, theme, problems


# ---------------------------------------------------------------------------------------------------------
# PDF, PNG and the contact sheet, all drawn by Chrome from the HTML (so they match it exactly)


def export(chrome: str, html: Path, p: Poster, pdf: Path | None, png: Path | None) -> list[str]:
    """The print PDF (vector text, the page at the poster's own size, from the HTML's print CSS) and the PNG (2 px
    per pt: exactly 1080 px wide for social sizes). Returns what went wrong, if anything."""
    from .check import _chrome
    url, bad = html.resolve().as_uri(), []
    if pdf:
        pdf = pdf.resolve()
        pdf.unlink(missing_ok=True)
        _chrome(chrome, ["--virtual-time-budget=15000", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", url])
        if not pdf.exists():
            bad.append(f"{p.size}: Chrome wrote no PDF")
    if png:
        png = png.resolve()
        png.unlink(missing_ok=True)
        _chrome(chrome, ["--virtual-time-budget=15000", f"--window-size={round(p.W * 2)},{round(p.H * 2)}",
                         f"--screenshot={png}", url])
        if not png.exists():
            bad.append(f"{p.size}: Chrome wrote no PNG")
    return bad


def contact_sheet(items: list[tuple[str, Path]], out: Path, height: int = 900) -> Path:
    """Every size side by side at the same height, to look at before anyone else does."""
    from PIL import ImageDraw
    ims = []
    for label, path in items:
        with PILImage.open(path) as im:
            im = im.convert("RGB")
            ims.append((label, im.resize((round(im.width * height / im.height), height), PILImage.LANCZOS)))
    gap = 28
    sheet = PILImage.new("RGB", (gap + sum(im.width + gap for _, im in ims), height + 2 * gap + 22), "#d9d9d6")
    d = ImageDraw.Draw(sheet)
    x = gap
    for label, im in ims:
        d.text((x, gap - 4), label, fill="#333333")
        sheet.paste(im, (x, gap + 22))
        x += im.width + gap
    sheet.save(out)
    return out
