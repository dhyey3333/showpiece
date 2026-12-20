"""Motion, decided once for both files.

Modes, for the deck (`"motion"` at the top of the spec) or one slide (`"motion"` on the slide):
- none:  no transitions, no builds.
- morph: shapes that carry the same `key` on two slides in a row move and resize into each other (PowerPoint's
         Morph, the browser's View Transitions); everything else crossfades.
- auto:  morph, then the content arrives in groups by itself (one card, one step, one point after another).
- click: morph, then each group waits for a click or key press: for a speaker who talks through each point. A
         headline that rises word by word (below) and its subtitle still play by themselves.

What morphs (continuity, `links`). The engine pairs, in this order: a figure carried to the next slide (a stat grows
into the hero number of a number slide; the hero number shrinks into a stat, a card, a chart's takeaway or the kicker
over a statement); an agenda row and the section it opens, and back; the same photo; and the furniture: titles and
kickers with the same words, footers and page numbers. Titles with different words are not paired: they fade through
instead of smearing into each other. A shape that arrives by a morph is on its slide from the start; the one it comes
from may be a build, since every build is in when a slide is left. A transition lasts morph_ms(): 600 ms when little
moves, up to 1100 ms for a long move or a large change of size.

How a build arrives. It fades in over FADE_MS (linear) while it moves over MOVE_MS on EASE_ARRIVE, the quint-out
curve cubic-bezier(0.22, 1, 0.36, 1) sampled at twelve points: PowerPoint plays the points as keyframes and the
browser as linear(), so both files move the same way. The opacity is done at half the movement, so a shape can be
read while it settles. How far it moves depends on the shape (effect_of, rise_of):
- text rises clamp(8, 0.35 x its size, 16) pt; a shape inside a panel of its own group rises with the panel, 16 pt;
- a photo or table over a quarter of the slide zooms from 96% instead of travelling;
- markers on a line or in a row (rules, dots, connectors, legend keys, the number in a step's dot) fade in place;
- a cover, section, statement or closing headline that does not arrive by a morph rises word by word, at most
  WORD_SPREAD_MS from its first word to its last; never letter by letter.
Inside a group the container leads and its text follows (FOLLOW_MS: 0, 50, 100 ms). The groups come from the shape
names the layouts give: "card2.title" is part of card 3, so it is build step 3. In auto mode they start STAGGER_MS
apart, each gap 15% shorter, all within SPREAD_MS, so a row arrives as one wave instead of a metronome. A chart builds
part by part (chart_build) on its own clock: axes first, then columns grow up from the baseline and bars out of their
axis one category at a time, lines draw from the left one series at a time, donut slices fade in one by one, and each
label arrives with the slice or line it names (lag). The transition into a slide belongs to that slide, as in
PowerPoint."""
from __future__ import annotations

import hashlib
import math
import re

from .scene import Chart, Ellipse, Image, Rect, Slide, Table, Text
from .text import NBSP, plain

MODES = ("none", "morph", "auto", "click")
W, H = 960.0, 540.0         # the deck's canvas, pt

FADE_MS = 300               # a build's opacity, linear
MOVE_MS = 600               # a build's movement, on EASE_ARRIVE
BUILD_MS = 500              # one part of a chart (S13)
STAGGER_MS = 180            # auto: the gap between one group starting and the next, at first
SPREAD_MS = 600             # auto: the last group starts at most this long after the first
MORPH_MS = (600, 1100)      # the shortest and longest transition
OVERLAP = 0.5               # HTML: auto builds start when the morph is this far through (PowerPoint starts a
                            # slide's builds when its transition has finished)
RISE_PT = 16                # the longest rise, and the rise of panels, photos and cards
ZOOM_FROM = 0.96            # a large box grows from this scale
BIG = 0.25                  # ... when it covers more than this share of the canvas
WORD_GAP_MS = 42            # headline words: the gap between one word starting and the next
WORD_SPREAD_MS = 500        # ... and from the first word to the last, at most
MAX_WORDS = 24              # longer display text arrives as one block

# cubic-bezier(0.22, 1, 0.36, 1) at twelve points (time in thousandths of a percent, progress), denser where it
# moves fastest: drawn as straight lines between them it is never more than 0.7% of the distance off the curve.
EASE_ARRIVE = ((0, 0.0), (4000, 0.1741), (8000, 0.3305), (13000, 0.4969), (19000, 0.6525), (26000, 0.7800),
               (34000, 0.8728), (44000, 0.9384), (56000, 0.9766), (70000, 0.9942), (85000, 0.9994), (100000, 1.0))

FADE_ONLY = re.compile(r"\.(dot|link|key)$|\.rule\d*$|^legend\d|^axis$|^spark\.")
GROUP = re.compile(r"^(point|card|stat|step|event|side|item|person|legend)(\d+)(\.\w+)?$")
# per layout: shapes outside the numbered groups that build, and in which step
LATER = {
    "chart": {"chart": 1, "source": 1, "takeaway.value": 2, "takeaway.text": 2, "takeaway.rule": 2},
    "table": {"table": 1},
    "text": {"body": 1, "aside": 2, "aside.rule": 2},
    "split": {"body": 1},
    "number": {"label": 1, "note": 1},
    "quote": {"name": 1, "role": 1},
    "statement": {"source": 1},
    "image": {"caption": 1},
    "closing": {"contact": 1},
    "figure": {"label": 1, "note": 1},
    "product": {"body": 1},  # the screenshot and its frame stay with the slide
}
# the display text of these layouts may rise word by word; its subtitle follows it
HEADLINE = {"cover": "title", "section": "title", "statement": "statement", "closing": "title"}
# lead and follow inside a group, by the part's name: the container, then what names it, then the detail
FOLLOW_MS = {"panel": 0, "bar": 0, "rule": 0, "dot": 0, "photo": 0, "key": 0, "mark": 0, "link": 0,
             "value": 50, "title": 50, "label": 50, "n": 50, "date": 50, "name": 50, "initials": 50,
             "text": 100, "note": 100, "role": 100, "points": 100, "share": 100}
VALUE = re.compile(r"^(?:(?:stat|card)\d+|takeaway)\.value$")


def mode_problem(value, where: str) -> str | None:
    if value in MODES:
        return None
    return f"{where}motion '{value}' is not one of: {', '.join(MODES)}"


def step_of(layout: str, name: str) -> int:
    m = GROUP.match(name)
    if m:
        kind, i, part = m.group(1), int(m.group(2)), m.group(3)
        if kind == "legend":
            return 1                    # a chart's legend arrives with the chart
        if kind == "step" and part == ".link":
            return i + 2                # the line from step i to step i+1 draws in with step i+1
        return i + 1
    if re.match(r"logo\d+$", name):
        return 1                        # a logo wall arrives as one group: sixteen clicks would be absurd
    if name.startswith("spark."):
        return 2                        # the small trend under a figure follows its label
    return LATER.get(layout, {}).get(name, 0)


def effect_of(layout: str, sh) -> str:
    """How a build arrives: "fade" in place, "rise" into place, "zoom" from 96% (a large photo or table) or
    "words" (a headline, word by word)."""
    if isinstance(sh, Chart) or FADE_ONLY.search(sh.name) or (layout == "process" and sh.name.endswith(".n")):
        return "fade"
    if sh.step and isinstance(sh, Text) and HEADLINE.get(layout) == sh.name:
        return "words"                  # only a headline that builds (apply() decides) rises by word
    if isinstance(sh, (Image, Table)) and sh.w * sh.h > BIG * W * H:
        return "zoom"
    return "rise"


def _inside(a, b, tol: float = 0.5) -> bool:
    return (a.x >= b.x - tol and a.y >= b.y - tol and a.x + a.w <= b.x + b.w + tol
            and a.y + a.h <= b.y + b.h + tol)


def container(sl: Slide, sh):
    """The panel, circle or photo of the same build group that a shape sits inside, if any."""
    best = None
    for o in sl.shapes:
        if (o is not sh and o.step == sh.step and isinstance(o, (Rect, Ellipse, Image)) and o.w * o.h > sh.w * sh.h
                and _inside(sh, o) and (best is None or o.w * o.h < best.w * best.h)):
            best = o
    return best


def rise_of(sl: Slide, sh) -> float:
    """How far a rising build travels, pt: text by its size, everything in a panel with the panel."""
    if container(sl, sh) is not None:
        return float(RISE_PT)
    if isinstance(sh, Text):
        return min(max(8.0, 0.35 * sh.style.size), float(RISE_PT))
    return float(RISE_PT)


def words(sh: Text) -> list[str]:
    """The words a headline rises by: split at spaces and line breaks. Words joined by a no-break space (a unit
    with its number, the last two words of a line kept together) rise as one, so they still wrap as one."""
    return [w for w in re.split(r"[ \t\n]+", plain(sh.text)) if w]


def word_pct(sh: Text) -> int:
    """The gap between one word starting and the next as PowerPoint writes it: thousandths of a percent of the
    movement's duration (7000 = 42 ms of 600 ms), short enough that the last word starts within WORD_SPREAD_MS."""
    n = len(words(sh))
    if n < 2:
        return 0
    return min(round(WORD_GAP_MS / MOVE_MS * 100000), round(WORD_SPREAD_MS / (n - 1) / MOVE_MS * 100000))


def word_gap(sh: Text) -> float:
    """The same gap in ms."""
    return word_pct(sh) * MOVE_MS / 100000


def word_rise(sh: Text) -> float:
    """How far each word of a headline rises, pt: less than a block, as each word is small."""
    return min(max(6.0, 0.15 * sh.style.size), 12.0)


def delays(n: int) -> list[int]:
    """Start times of n auto-build groups, ms: each gap 15% shorter than the one before, never under 100 ms, and
    the whole wave squeezed to start within SPREAD_MS."""
    out, t, gap = [], 0.0, float(STAGGER_MS)
    for _ in range(n):
        out.append(t)
        t += gap
        gap = max(100.0, gap * 0.85)
    if out and out[-1] > SPREAD_MS:
        out = [v * SPREAD_MS / out[-1] for v in out]
    return [round(v) for v in out]


def starts(sl: Slide) -> list[int]:
    """When each build group starts once the slide has arrived, ms (all groups in auto, the first lead() in click):
    delays(), and after a headline that rises by word, the next group waits for its last word."""
    gs = groups(sl)
    at = delays(len(gs))
    if gs:
        first = sl.shapes[gs[0][0]]
        if effect_of(sl.layout, first) == "words":
            spread = round(word_gap(first) * (len(words(first)) - 1))
            at = [0] + [t + spread for t in at[1:]]
    return at


def lead(sl: Slide) -> int:
    """How many of a click slide's groups play by themselves: a headline that rises by word, and its subtitle. The
    headline is the slide's subject; nothing on the slide should wait for a click before it."""
    gs = groups(sl)
    if sl.motion != "click" or not gs or effect_of(sl.layout, sl.shapes[gs[0][0]]) != "words":
        return 0
    n = 0
    for g in gs:
        if not all(sl.shapes[k].name in (HEADLINE[sl.layout], "subtitle") for k in g):
            break
        n += 1
    return n


def chart_build(ch: Chart) -> tuple[str, str, int]:
    """How a chart builds: (by "category" or "series", wipe "up" / wipe "right" / "fade", how many steps). Columns
    grow from the baseline one category at a time, bars from the axis, lines draw from the left one series at a time,
    donut slices fade in one by one. The axes and gridlines come first."""
    if ch.kind == "line":
        return "series", "right", len(ch.series)
    if ch.kind == "donut":
        return "category", "fade", len(ch.categories)
    return "category", "up" if ch.kind == "column" else "right", len(ch.categories)


def chart_delays(n: int) -> list[int]:
    """Start times of a chart's n steps after its axes start, ms: 150 ms in, then gaps from 140 ms shrinking 12%."""
    out, t, gap = [], 150.0, 140.0
    for _ in range(n):
        out.append(round(t))
        t += gap
        gap = max(70.0, gap * 0.88)
    return out


def lag(sl: Slide, sh) -> int:
    """How long after its group a chart's label starts, ms. A donut's labelled row arrives with its slice and a line
    chart's legend entry with its line, so a label never names something that isn't drawn yet. Everything else: 0."""
    m = GROUP.match(sh.name)
    if not m or m.group(1) != "legend":
        return 0
    ch = next((c for c in sl.shapes if isinstance(c, Chart)), None)
    if ch is None or ch.kind not in ("donut", "line"):
        return 0                        # column and bar legends name series that build by category: they come first
    _, _, n = chart_build(ch)
    i = int(m.group(2))
    return chart_delays(n)[i] if i < n else 0


def _part(name: str) -> int:
    if name.startswith("legend"):
        return 0                        # a legend keeps the chart's clock (lag)
    return FOLLOW_MS.get(name.rsplit(".", 1)[-1], 0)


def follow(sl: Slide, sh) -> int:
    """How long after its group's first part a shape starts, ms: the panel, rule or dot leads, the value, title or
    label follows 50 ms later, the text 100 ms later. The group still reads as one, but with a grain."""
    if not sh.step:
        return 0
    return _part(sh.name) - min(_part(o.name) for o in sl.shapes if o.step == sh.step)


def image_key(im: Image) -> str:
    return "img-" + hashlib.sha1(im.src.encode()).hexdigest()[:8]


# --- continuity -------------------------------------------------------------------------------------------------

def norm(s: str) -> str:
    """Text as it reads: no accent marks, one space between words."""
    return " ".join(plain(s).replace(NBSP, " ").split())


def same_words(a: str, b: str) -> bool:
    return norm(a).casefold() == norm(b).casefold()


def _digest(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:6]


def _find(sl: Slide, name: str) -> int | None:
    return next((k for k, sh in enumerate(sl.shapes) if sh.name == name and isinstance(sh, Text)), None)


def figures(sl: Slide) -> list[int]:
    """The shapes that carry a figure: a number slide's number, stat and card values, a chart's takeaway."""
    return [k for k, sh in enumerate(sl.shapes) if isinstance(sh, Text)
            and (VALUE.match(sh.name) or (sl.layout == "number" and sh.name == "number"))]


def links(a: Slide, b: Slide) -> list[tuple[int, int, str, bool]]:
    """Which shape on slide a becomes which on the next slide b: (index on a, index on b, key, carried), at most one
    pair per shape. carried: a continuity pair, whose shape on b is made part of the slide from the start."""
    out, used_a, used_b = [], set(), set()
    A, B = a.shapes, b.shapes

    def pair(i, j, key, carried=False):
        if i in used_a or j in used_b or (B[j].step and not carried):
            return
        out.append((i, j, key, carried))
        used_a.add(i)
        used_b.add(j)

    # a figure carried to the next slide: it grows into the hero number or shrinks into its place among peers
    kicker = _find(b, "kicker")
    for j in figures(b) + ([kicker] if kicker is not None else []):
        for i in figures(a):
            if norm(A[i].text) == norm(B[j].text):
                pair(i, j, "num-" + _digest(norm(B[j].text)), True)
    # an agenda row lifts into the section it opens, and the section settles back into its row
    if {a.layout, b.layout} == {"agenda", "section"}:
        ag, sec = (a, b) if a.layout == "agenda" else (b, a)
        t, n = _find(sec, "title"), _find(sec, "number")
        for r in range(len(ag.shapes)):
            row = _find(ag, f"item{r}.text")
            if row is None:
                break
            if t is not None and same_words(ag.shapes[row].text, sec.shapes[t].text):
                key = "row-" + _digest(norm(sec.shapes[t].text).casefold())
                # The row's number goes with it only if it reads the same: "02" into "2" morphs as a smear of two
                # numbers (PowerPoint's video), so then the title alone carries the move.
                rn = _find(ag, f"item{r}.n")
                both = [(row, t, key)] + ([(rn, n, key + "-n")] if rn is not None and n is not None and same_words(
                    ag.shapes[rn].text, sec.shapes[n].text) else [])
                for x, y, k in both:
                    pair(*((x, y) if ag is a else (y, x)), k, True)
                break
    # the same photo moves or grows into its new place
    for j, sh in enumerate(B):
        if isinstance(sh, Image):
            i = next((i for i, o in enumerate(A) if isinstance(o, Image) and o.src == sh.src and i not in used_a), None)
            if i is not None:
                pair(i, j, image_key(sh))
    # the furniture holds still while the content changes under it
    for name, always in (("title", False), ("kicker", False), ("footer", True), ("page", True)):
        i, j = _find(a, name), _find(b, name)
        if i is not None and j is not None and (always or same_words(A[i].text, B[j].text)):
            pair(i, j, name)
    return out


def _headline(sl: Slide, targets: set[int]) -> None:
    """A headline that does not arrive by a morph rises word by word, as build step 1; its subtitle follows as step
    2 and the slide's other builds after it."""
    name = HEADLINE.get(sl.layout)
    if sl.motion not in ("auto", "click") or not name:
        return
    k = _find(sl, name)
    if k is None or k in targets or not 1 <= len(words(sl.shapes[k])) <= MAX_WORDS:
        return
    sub = _find(sl, "subtitle")
    if sub in targets:
        sub = None
    shift = 2 if sub is not None else 1
    for sh in sl.shapes:
        if sh.step:
            sh.step += shift
    sl.shapes[k].step = 1
    if sub is not None:
        sl.shapes[sub].step = 2


def apply(slides: list[Slide]) -> None:
    """Give each shape its build step and morph key from its slide's motion (set by the layouts' caller)."""
    for sl in slides:
        for sh in sl.shapes:
            sh.step = step_of(sl.layout, sh.name) if sl.motion in ("auto", "click") else 0
            sh.key = ""
    if all(sl.motion == "none" for sl in slides):
        return
    # the transition into a slide belongs to it: a slide without motion has none, so nothing pairs into it
    pairs = [links(a, b) if b.motion != "none" else [] for a, b in zip(slides, slides[1:])]
    for b, ls in zip(slides[1:], pairs):
        for _, j, _, carried in ls:
            if carried:
                b.shapes[j].step = 0
    targets = [set()] + [{j for _, j, *_ in ls} for ls in pairs]
    for sl, tg in zip(slides, targets):
        _headline(sl, tg)
    # One name per chain of pairs: a shape takes the name of the shape it comes from. A new name is unique on its
    # slide and on the slide before, so two shapes that were not paired never share a name across a transition.
    for n, ls in enumerate(pairs):
        a, b = slides[n], slides[n + 1]
        taken = {sh.key for sh in a.shapes if sh.key} | ({sh.key for sh in slides[n - 1].shapes if sh.key} if n else set())
        for i, j, key, _ in ls:
            src = a.shapes[i]
            if not src.key:
                k, c = key, 2
                while k in taken:
                    k, c = f"{key}-{c}", c + 1
                src.key = k
                taken.add(k)
            b.shapes[j].key = src.key
    # A photo on slides in a row has to be one file for PowerPoint to morph it: prepare it for the largest box of
    # the run.
    pics = [{sh.key: sh for sh in sl.shapes if isinstance(sh, Image) and sh.key} for sl in slides]
    runs, open_ = [], {}
    for i, here in enumerate(pics):
        for k, im in here.items():
            if k in open_ and k in pics[i - 1]:
                open_[k].append(im)
            else:
                open_[k] = [im]
                runs.append(open_[k])
    for run in runs:
        if len(run) > 1:
            size = (max(im.w for im in run), max(im.h for im in run))
            for im in run:
                im.prep = size


def pairs_of(a: Slide, b: Slide) -> list[tuple]:
    """The shapes that morph from slide a into slide b: (shape on a, shape on b)."""
    old = {sh.key: sh for sh in a.shapes if sh.key}
    return [(old[sh.key], sh) for sh in b.shapes if sh.key and sh.key in old]


def _scale(o, sh) -> float:
    """How much bigger a shape is on the next slide, by area (text: by its type size)."""
    if isinstance(o, Text) and isinstance(sh, Text):
        return (sh.style.size / o.style.size) ** 2
    return max(sh.w * sh.h, 1e-6) / max(o.w * o.h, 1e-6)


def morph_ms(a: Slide, b: Slide) -> int:
    """How long the transition from a into b lasts, ms: longer for a longer move or a bigger change of size, but
    less than in proportion (Material, Carbon). 600 ms when nothing moves far, 1000 ms for a stat growing into a hero
    number, at most 1100. Rounded to 50 ms."""
    d = s = 0.0
    for o, sh in pairs_of(a, b):
        d = max(d, math.hypot(sh.x + sh.w / 2 - o.x - o.w / 2, sh.y + sh.h / 2 - o.y - o.h / 2))
        s = max(s, min(1.0, abs(math.log2(_scale(o, sh))) / 2))
    ms = round((MORPH_MS[0] + 0.4 * d + 300 * s) / 50) * 50
    return int(min(max(ms, MORPH_MS[0]), MORPH_MS[1]))


def resized(a: Slide, b: Slide) -> dict[str, int]:
    """Keyed text whose type size changes by more than 10% from a to b: key -> 1 if it grows, -1 if it shrinks."""
    return {sh.key: 1 if sh.style.size > o.style.size else -1 for o, sh in pairs_of(a, b)
            if isinstance(o, Text) and isinstance(sh, Text) and abs(sh.style.size / o.style.size - 1) > 0.1}


def groups(sl: Slide) -> list[list[int]]:
    """The slide's shape indexes per build step, in step order."""
    steps = sorted({sh.step for sh in sl.shapes if sh.step > 0})
    return [[i for i, sh in enumerate(sl.shapes) if sh.step == s] for s in steps]
