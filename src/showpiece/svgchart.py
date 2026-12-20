"""Chart geometry shared by both renderers, and the HTML deck's charts as inline SVG.

`geometry()` decides the plot area, the value range, the bar spacing, which category labels show and how heavy each
line is, in points. `marks()` turns it into the place of every point, bar and value label. The SVG is drawn from
them, and the .pptx gets the same numbers as a manual plot-area layout, fixed axis bounds, a gap width, per-point
markers and per-point labels, so a native PowerPoint chart and its HTML twin put every bar and point in the same
place. Legends, the labels at the line ends, a donut's centre figure and the `annotate` note are not part of the
chart: the layout draws them as ordinary shapes from marks(), so both files show them in the same place (S7).

The house style: one colour for the one thing the title is about and
quiet neutrals for the rest; direct labels instead of legends where a line can carry its own name; a chart shows
every value or a scale to read them on, never both; a strong baseline and light gridlines; zero on an axis is "0"."""
from __future__ import annotations

import math
import re
from html import escape

from .text import Style, plain, width

GAP = 0.32          # space between bars (or clusters), as a share of the band each category gets
INNER = 0.06        # space between the bars of one cluster, as a share of one bar (PowerPoint's overlap, negated)
HOLE = 0.64         # a donut's hole, as a share of its diameter
MAX_BAR = {"bar": 3.0, "column": 5.0}   # the thickest bar, in label sizes: three bars stay bars, not slabs
MAX_GAP = 4.9       # PowerPoint's gap width stops at 500% of a bar
FEW = 12            # up to this many bars each carry their value, when the values fit
GRID_W = 0.5        # pt: gridlines
BASE_W = 1.0        # pt: the baseline
HALO_W = 1.5        # pt: the page-coloured ring round the last point of the line that matters, and slice gaps
NOTE_DOT = 8        # pt: the dot on the point an annotate note points at


def fmt(f: str, v: float) -> str:
    """A value in the chart's format. A negative value gets its minus in front ("-$5k"), where Excel puts it."""
    v = v + 0.0
    return "-" + f.format(v=-v) if v < 0 else f.format(v=v)


def tick_label(f: str, v: float) -> str:
    """An axis label. Zero is "0": "$0k" reads as an amount, the axis's zero is only where it starts."""
    return "0" if abs(v) < 1e-9 else fmt(f, v)


def tick_fmt(f: str, ticks: list[float], grow: bool = True) -> str:
    """The value axis's format: the data's, with only as many decimals as the steps need. Data shown to one decimal
    ($4.9k) still gets an axis of 0, $5k, $10k, while steps of 2.5 keep theirs. The steps can also need more decimals
    than the data's format has: values under 1 shown whole would label every step 0 or 1, so steps of 0.2 get one.
    grow=False keeps a single value (a line's end label) to the data's decimals."""
    m = re.search(r"\{v:,\.(\d+)f\}", f)
    if not m:
        return f
    d = int(m.group(1))
    top = max(d, 6) if grow else d
    need = next(k for k in range(top + 1) if k == top or all(abs(round(v, k) - v) < 1e-9 for v in ticks))
    return f.replace(m.group(0), f"{{v:,.{need}f}}")


def nice_ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    span = hi - lo or 1
    step = 10 ** math.floor(math.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (step * m) <= n:
            step *= m
            break
    start = math.floor(lo / step) * step
    ticks, v = [], start
    while v <= hi + step * 0.001:
        ticks.append(round(v, 10))
        v += step
    if ticks[-1] < hi:
        ticks.append(ticks[-1] + step)
    return ticks


CALENDAR = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
            "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def forms(name: str) -> list[str]:
    """The ways a title can name a category: itself, and for a month or weekday its whole and short names, so
    "August filled nine beds in ten" names the column "Aug" (and "Sales in Aug" the column "August")."""
    base = name.rstrip(".")
    full = next((c for c in CALENDAR if len(base) >= 3 and c.startswith(base)), None)
    return sorted({name, base, full, full[:3]} if full else {name}, key=len, reverse=True)


def named_in(title: str, names: list[str]) -> list[int]:
    """Which of `names` the title names, as whole words (a plural or possessive counts), in the order it names
    them. A name inside a longer name that the title also names doesn't count ("Café" in "Café online")."""
    t = plain(title or "").lower()
    hits = []
    for i, nm in enumerate(names):
        nm = (nm or "").strip().lower()
        if nm:
            alts = "|".join(re.escape(f) for f in forms(nm))
            m = re.search(r"(?<!\w)(?:" + alts + r")(?:['\u2019]?s|es)?(?!\w)", t)
            if m:
                hits.append((m.start(), m.end(), i))
    inside = lambda h: any(o is not h and o[0] <= h[0] and h[1] <= o[1] and o[1] - o[0] > h[1] - h[0]  # noqa: E731
                           for o in hits)
    return [i for _, _, i in sorted(h for h in hits if not inside(h))]


def needs_highlight(ch) -> bool:
    """Every chart but a single line has parts to choose between: the title is about one of them."""
    return len(ch.series) > 1 or ch.kind != "line"


def emphasised(ch, si: int, ci: int) -> bool:
    if ch.highlight is None:
        return False
    return si == ch.highlight if len(ch.series) > 1 else ci == ch.highlight


def labelled(ch, si: int, ci: int) -> bool:
    """Does bar (si, ci) carry its value?"""
    if ch.labels == "all":
        return True
    return ch.labels == "highlight" and emphasised(ch, si, ci)


def label_style(ch, si: int, ci: int) -> tuple[str, int]:
    """A value label's colour and weight: the highlighted bar's in ink and bold, the others quieter."""
    if ch.highlight is None:
        return ch.ink, 400
    return (ch.ink, 700) if emphasised(ch, si, ci) else (ch.muted, 400)


def geometry(ch) -> dict:
    """Everything both renderers must agree on, in points relative to the chart's box."""
    W, H, fs = ch.w, ch.h, ch.label_size
    lab = Style(ch.font, 400, fs, 1.2, ch.muted)
    g = {"W": W, "H": H, "kind": ch.kind, "used_h": H}
    ns, nc = len(ch.series), len(ch.categories)
    if ch.kind == "donut":
        r = min(W, H) / 2
        g.update(cx=W / 2, cy=H / 2, r=r, hole=HOLE)
        return g
    vals = [v for se in ch.series for v in se["values"]]
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    scale = ch.kind == "line" or ch.labels != "all"       # every value or a scale to read them on
    g["scale"] = scale
    tw = 0.0
    if scale:
        ticks = nice_ticks(lo, hi)
        lo, hi = ticks[0], ticks[-1]
        g["ticks"], g["tick_fmt"] = ticks, tick_fmt(ch.fmt, ticks)
        tw = max(width(tick_label(g["tick_fmt"], v), lab) for v in ticks)
    elif lo < 0:
        lo -= (hi - lo) * 0.15        # a value label past the end of a negative bar needs room too
    if ch.kind == "line":
        x0, x1, y0, y1 = tw + fs * 0.7, W - ch.end_room, fs * 0.7, H - fs * 2.0
    elif ch.kind == "bar":
        # PowerPoint sets category labels further from the axis than the SVG does: leave it the room
        labw = max(width(c, lab) for c in ch.categories) + fs * 1.6
        shown = [width(fmt(ch.fmt, v), Style(ch.font, label_style(ch, si, ci)[1], fs, 1.2, ch.ink))
                 for si, se in enumerate(ch.series) for ci, v in enumerate(se["values"]) if labelled(ch, si, ci)]
        x0, x1 = labw, W - (max(shown) + fs * 0.7 if shown else tw / 2 + 2)
        y0, y1 = 0.0, H - (fs * 2.0 if scale else 0.0)
    else:  # column
        x0, x1, y0, y1 = (tw + fs * 0.7 if scale else 0.0), W, fs * 1.8, H - fs * 2.0
    band = ((y1 - y0) if ch.kind == "bar" else (x1 - x0)) / nc
    g.update(x0=x0, x1=x1, y0=y0, y1=y1, lo=lo, hi=hi, band=band)
    if ch.kind == "line":
        main = [(si == ch.highlight) if ch.highlight is not None else ns == 1 for si in range(ns)]
        g["lw"] = [2.75 if m else (1.75 if ch.highlight is not None else 2.25) for m in main]
        g["dots"] = [(5, 10) if m else (4, 7) for m in main]     # marker sizes at the first and last point
        g["halo"] = main
        # the point a note points at gets a dot of its own, unless it is already an end
        na = ch.note_at
        g["noted"] = tuple(na) if na and 0 < na[1] < nc - 1 else None
    else:
        inner = 0.0 if ns == 1 else INNER
        k = ns + (ns - 1) * inner                                # a cluster's width, in bars
        b = band * (1 - GAP) / k
        cap = MAX_BAR[ch.kind] * fs
        if b > cap + 1e-6:
            if ch.kind == "bar":                                 # a shorter chart, not wider gaps
                b, band = cap, cap * k / (1 - GAP)
                y1 = y0 + band * nc
                g.update(y1=y1, band=band, used_h=y1 + (fs * 2.0 if scale else 0.0))
            else:
                b = max(cap, band / (k + MAX_GAP))
        gap = round(band / b - k, 2)                             # PowerPoint keeps whole percents
        g.update(bar=band / (k + gap), gap=gap, inner=inner)
    if ch.kind in ("line", "column"):
        # thin the category labels until they don't touch, keeping the last one when a step allows it
        need = max(width(c, lab) for c in ch.categories) + fs * 0.8
        step = max(1, math.ceil(need / g["band"] - 1e-9))
        for s in range(step, min(2 * step, nc)):
            if (nc - 1) % s == 0:
                step = s
                break
        g["skip"] = step
    else:
        g["skip"] = 1
    return g


def marks(ch, g: dict | None = None) -> dict:
    """Where the data lands, in points from the chart box's top left: each line's points, each bar's box, each
    value label (text, anchor point, alignment, colour, weight and the box it covers)."""
    g = g or geometry(ch)
    m = {"g": g}
    if ch.kind == "donut":
        return m
    fs = ch.label_size
    x0, x1, y0, y1, lo, hi = (g[k] for k in ("x0", "x1", "y0", "y1", "lo", "hi"))
    span = (hi - lo) or 1
    sy = lambda v: y1 - (v - lo) / span * (y1 - y0)  # noqa: E731
    sx = lambda v: x0 + (v - lo) / span * (x1 - x0)  # noqa: E731
    m["sx"], m["sy"] = sx, sy
    if ch.kind == "line":
        m["pts"] = [[(x0 + g["band"] * (i + 0.5), sy(v)) for i, v in enumerate(se["values"])] for se in ch.series]
        return m
    band, b = g["band"], g["bar"]
    bars, labels = [], []
    for si, se in enumerate(ch.series):
        row = []
        for ci, v in enumerate(se["values"]):
            start = ci * band + g["gap"] * b / 2 + si * b * (1 + g["inner"])
            if ch.kind == "bar":
                a, bb = sorted((sx(0), sx(v)))
                y = y0 + start
                row.append((a, y, bb - a, b))
                at, anchor = ((bb + fs * 0.4, y + b / 2 + fs * 0.35), "start") if v >= 0 else \
                    ((a - fs * 0.4, y + b / 2 + fs * 0.35), "end")
            else:
                a, bb = sorted((sy(0), sy(v)))
                x = x0 + start
                row.append((x, a, b, bb - a))
                at, anchor = (x + b / 2, a - fs * 0.45 if v >= 0 else bb + fs * 1.15), "middle"
            if labelled(ch, si, ci):
                text = fmt(ch.fmt, v)
                col, wt = label_style(ch, si, ci)
                w = width(text, Style(ch.font, wt, fs, 1.2, col))
                lx = at[0] - {"start": 0, "middle": w / 2, "end": w}[anchor]
                labels.append(dict(si=si, ci=ci, text=text, x=at[0], y=at[1], anchor=anchor, color=col, weight=wt,
                                   box=(lx, at[1] - fs * 0.95, w, fs * 1.2)))
        bars.append(row)
    m["bars"], m["labels"] = bars, labels
    return m


def arc(cx: float, cy: float, r0: float, r1: float, a0: float, a1: float) -> str:
    """An annular sector from angle a0 to a1 (radians, clockwise from 12 o'clock) as an SVG path."""
    p = lambda r, a: f"{cx + r * math.sin(a):.2f},{cy - r * math.cos(a):.2f}"  # noqa: E731
    if a1 - a0 >= 2 * math.pi - 1e-6:
        return (f"M{p(r1, 0)}A{r1:.2f},{r1:.2f} 0 1 1 {p(r1, math.pi)}A{r1:.2f},{r1:.2f} 0 1 1 {p(r1, 0)}Z"
                f"M{p(r0, 0)}A{r0:.2f},{r0:.2f} 0 1 0 {p(r0, math.pi)}A{r0:.2f},{r0:.2f} 0 1 0 {p(r0, 0)}Z")
    big = 1 if a1 - a0 > math.pi else 0
    return (f"M{p(r1, a0)}A{r1:.2f},{r1:.2f} 0 {big} 1 {p(r1, a1)}L{p(r0, a1)}"
            f"A{r0:.2f},{r0:.2f} 0 {big} 0 {p(r0, a0)}Z")


def svg(ch, scale: float = 2.0) -> str:
    """The chart as SVG. The axes, gridlines and labels sit in `g.bg`; each category's bars and values (each series'
    line for line charts, each slice for donuts) in a `g.k` with its start time in --d, so the deck can build the
    chart the way PowerPoint does (motion.chart_build). Drawn whole, the groups change nothing."""
    from .motion import chart_build, chart_delays
    g = geometry(ch)
    m = marks(ch, g)
    S = scale
    W, H = ch.w * S, ch.h * S
    fs = ch.label_size * S
    _, how, n = chart_build(ch)
    wipe = {"up": "sp-up", "right": "sp-right", "fade": "sp-fade"}[how]
    out = [f'<svg class="chart" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" '
           f'font-family="\'{ch.font}\', sans-serif" font-size="{fs:.0f}" role="img" style="--wipe:{wipe}">']
    bg, ks, top = [], [[] for _ in range(n)], []
    base = ch.base or ch.muted

    def t(into, x, y, s, anchor="middle", col=None, weight=400):
        bold = f' font-weight="{weight}"' if weight != 400 else ""
        into.append(f'<text x="{x * S:.1f}" y="{y * S:.1f}" text-anchor="{anchor}" fill="{col or ch.muted}"{bold}>'
                    f'{escape(s)}</text>')

    def hline(into, x0, x1, y, col, w):
        into.append(f'<line x1="{x0 * S:.1f}" y1="{y * S:.1f}" x2="{x1 * S:.1f}" y2="{y * S:.1f}" stroke="{col}" '
                    f'stroke-width="{w * S:.2f}"/>')

    def vline(into, x, y0, y1, col, w):
        into.append(f'<line x1="{x * S:.1f}" y1="{y0 * S:.1f}" x2="{x * S:.1f}" y2="{y1 * S:.1f}" stroke="{col}" '
                    f'stroke-width="{w * S:.2f}"/>')

    def done() -> str:
        d = chart_delays(n)
        parts = [f'<g class="bg">{"".join(bg)}</g>'] if bg else []
        parts += [f'<g class="k" style="--d:{d[i]}">{"".join(k)}</g>' for i, k in enumerate(ks)]
        parts += [f'<g class="bg">{"".join(top)}</g>'] if top else []
        return "".join(out + parts) + "</svg>"

    series, cats = ch.series, ch.categories
    if ch.kind == "donut":
        vals = series[0]["values"]
        total = sum(vals) or 1
        r, cx, cy = g["r"] * S, g["cx"] * S, g["cy"] * S
        cols = ch.point_colors or ch.colors
        acc = 0.0
        for i, v in enumerate(vals):
            a0, a1 = acc / total * 2 * math.pi, (acc + v) / total * 2 * math.pi
            acc += v
            if v > 0:
                # the gaps between slices are page-coloured borders, as PowerPoint draws them
                ks[i].append(f'<path d="{arc(cx, cy, r * g["hole"], r, a0, a1)}" fill="{cols[i % len(cols)]}" '
                             f'fill-rule="evenodd" stroke="{ch.bg}" stroke-width="{HALO_W * S:.1f}" '
                             f'stroke-linejoin="round"/>')
        return done()
    x0, x1, y0, y1 = (g[k] for k in ("x0", "x1", "y0", "y1"))
    sx, sy = m["sx"], m["sy"]
    ns = len(series)

    def colour(si, ci):
        return ch.point_colors[ci] if ch.point_colors and ns == 1 else ch.colors[si % len(ch.colors)]

    def cat_labels(y):
        for ci, c in enumerate(cats):
            if ci % g["skip"] == 0:
                t(bg, x0 + g["band"] * (ci + 0.5), y, c, "middle", ch.ink)

    if g["scale"]:
        for tv in g["ticks"]:
            if abs(tv) < 1e-9:
                continue                # zero is the baseline
            if ch.kind == "bar":
                vline(bg, sx(tv), y0, y1, ch.grid, GRID_W)
            else:
                hline(bg, x0, x1, sy(tv), ch.grid, GRID_W)
        for tv in g["ticks"]:
            s = tick_label(g["tick_fmt"], tv)
            if ch.kind == "bar":
                t(bg, sx(tv), y1 + ch.label_size * 1.4, s, "middle")
            else:
                t(bg, x0 - ch.label_size * 0.5, sy(tv) + ch.label_size * 0.35, s, "end")
    if ch.kind == "line":
        hline(bg, x0, x1, sy(0), base, BASE_W)
        cat_labels(y1 + ch.label_size * 1.4)
        for si, pts in enumerate(m["pts"]):
            col = ch.colors[si % len(ch.colors)]
            ks[si].append(f'<polyline fill="none" stroke="{col}" stroke-width="{g["lw"][si] * S:.2f}" '
                          f'stroke-linejoin="round" stroke-linecap="round" '
                          f'points="{" ".join(f"{x * S:.1f},{y * S:.1f}" for x, y in pts)}"/>')
            for (x, y), size, halo in ((pts[0], g["dots"][si][0], False), (pts[-1], g["dots"][si][1], g["halo"][si])):
                ring = f' stroke="{ch.bg}" stroke-width="{HALO_W * S:.1f}"' if halo else ""
                ks[si].append(f'<circle cx="{x * S:.1f}" cy="{y * S:.1f}" r="{size / 2 * S:.1f}" fill="{col}"{ring}/>')
            if g["noted"] and g["noted"][0] == si:
                x, y = pts[g["noted"][1]]
                ks[si].append(f'<circle cx="{x * S:.1f}" cy="{y * S:.1f}" r="{NOTE_DOT / 2 * S:.1f}" fill="{col}" '
                              f'stroke="{ch.bg}" stroke-width="{HALO_W * S:.1f}"/>')
        return done()
    for si, row in enumerate(m["bars"]):
        for ci, (x, y, w, h) in enumerate(row):
            ks[ci].append(f'<rect x="{x * S:.1f}" y="{y * S:.1f}" width="{w * S:.1f}" height="{h * S:.1f}" '
                          f'fill="{colour(si, ci)}"/>')
    for lb in m["labels"]:
        t(ks[lb["ci"]], lb["x"], lb["y"], lb["text"], lb["anchor"], lb["color"], lb["weight"])
    if ch.kind == "bar":
        for ci, c in enumerate(cats):
            t(bg, x0 - ch.label_size * 0.5, y0 + ci * g["band"] + g["band"] / 2 + ch.label_size * 0.35, c, "end",
              ch.ink)
        vline(top, sx(0), y0, y1, base, BASE_W)
    else:
        cat_labels(y1 + ch.label_size * 1.4)
        hline(top, x0, x1, sy(0), base, BASE_W)
    return done()


# ---------------------------------------------------------------------------------------------------------
# placing the labels the layout draws over a chart

def spread(want: list[float], gap: float, lo: float, hi: float) -> list[float]:
    """Positions as close as they can be to `want` with at least `gap` between neighbours, inside lo..hi: labels
    that would collide move apart around their common centre, not all one way."""
    order = sorted(range(len(want)), key=lambda i: want[i])
    blocks: list[list] = []                 # [start, members in order]
    for i in order:
        blocks.append([want[i], [i]])
        while len(blocks) > 1 and blocks[-2][0] + len(blocks[-2][1]) * gap > blocks[-1][0]:
            last = blocks.pop()
            members = blocks[-1][1] + last[1]
            mean = sum(want[k] for k in members) / len(members)
            blocks[-1] = [mean - (len(members) - 1) * gap / 2, members]
    ys = [0.0] * len(want)
    seq = [k for _, members in blocks for k in members]
    pos = [start + j * gap for start, members in blocks for j in range(len(members))]
    for j in range(len(pos)):                 # inside the bounds, still apart
        pos[j] = max(pos[j], lo if j == 0 else pos[j - 1] + gap)
    for j in reversed(range(len(pos))):
        pos[j] = min(pos[j], hi if j == len(pos) - 1 else pos[j + 1] - gap)
    for k, y in zip(seq, pos):
        ys[k] = y
    return ys


def _overlap(a, b) -> float:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def crosses(seg, box) -> bool:
    """Does the segment (x0, y0, x1, y1) pass through the box (x, y, w, h)? (Liang-Barsky clipping.)"""
    x0, y0, x1, y1 = seg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - box[0]), (dx, box[0] + box[2] - x0), (-dy, y0 - box[1]), (dy, box[1] + box[3] - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
    return True


def place_note(target, sizes, kind: str, boxes, segments, bounds, reach: float = 0.0):
    """Where a note goes beside `target` (x, y): on a short hairline leader above the point, else below it (past
    the bar's end first for horizontal bars), clear of `boxes` (bars, labels) and `segments` (the lines), inside
    `bounds` (x0, y0, x1, y1). `sizes` are the shapes the note can take, (w, h), widest first; `reach` is how far
    from the point the leader starts (past a dot). The note slides along its leader to find room, preferring the
    side away from the nearer edge. Returns (size index, box, align, leader) with the leader as (x0, y0, x1, y1):
    the first clear spot, or the one that collides least."""
    px, py = target
    bx0, by0, bx1, by1 = bounds
    best, score_best = None, None
    for si_, (w, h) in enumerate(sizes):
        cands = []
        if kind == "bar":
            for L in (14, 28, 48):
                cands.append(((px + L, py - h / 2, w, h), "left", (px + reach, py, px + L - 4, py)))
        # where along the note's width the leader meets it: 0 = its left end ... 1 = its right end
        mid = (px - bx0) / max(1.0, bx1 - bx0)
        stops = sorted((0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0), key=lambda f: abs(f - mid))
        for up in (True, False):
            for L in (26, 40, 60, 86):
                top = py - L - h if up else py + L
                end = top + h + 3 if up else top - 3
                for f in stops:
                    x = px - 1 - f * (w - 2)
                    align = "left" if f < 0.2 else "right" if f > 0.8 else "center"
                    cands.append(((x, top, w, h), align, (px, py - reach if up else py + reach, px, end)))
        for box, align, lead in cands:
            if box[0] < bx0 - 0.5 or box[1] < by0 - 0.5 or box[0] + box[2] > bx1 + 0.5 or \
                    box[1] + box[3] > by1 + 0.5:
                continue
            pad = (box[0] - 2.5, box[1] - 2.5, box[2] + 5, box[3] + 5)
            score = sum(_overlap(pad, o) for o in boxes)
            score += 400 * sum(crosses(s, pad) for s in segments)
            lb = (min(lead[0], lead[2]) - 0.5, min(lead[1], lead[3]), abs(lead[2] - lead[0]) + 1,
                  abs(lead[3] - lead[1]))
            score += 400 * sum(crosses(s, lb) for s in segments) + sum(_overlap(lb, o) for o in boxes)
            score += si_ * 0.01             # the widest shape (fewest lines) wins a tie
            if score < 0.05:
                return si_, box, align, lead
            if score_best is None or score < score_best:
                best, score_best = (si_, box, align, lead), score
    if best is None:     # nowhere inside the bounds: above the point, centred
        w, h = sizes[0]
        best = (0, (px - w / 2, py - 26 - h, w, h), "center", (px, py - reach, px, py - 23))
    return best
