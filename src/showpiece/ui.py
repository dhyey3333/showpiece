"""UI screens: an app's screens from a JSON spec, as responsive HTML (one file per screen) and PNGs of each at
desktop (1440 px) and phone (390 px) width.

The spec names a layout per screen and fills it in; the app's name, navigation and user are shared, so the screens
read as one product. Layouts are made of a small set of parts (stat, chart, table, form field, badge...) with one
spacing scale, one radius scale and one accent. A browser check then looks at what was drawn: text that is cut off
or lies on other text, a page that scrolls sideways, contrast, tap targets under 44 px on a phone, fields without
labels, fonts that didn't load."""
from __future__ import annotations

import base64
import difflib
import io
import json
import math
import re
import zlib
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageOps

from . import ui_style as U
from .icons import ICONS, guess, icon
from .layouts import SpecError
from .svgchart import nice_ticks, tick_fmt
from .text import Style, smart_spec, width
from .theme import Theme, mix

DEVICES = {"desktop": (1440, 900), "phone": (390, 844)}

# Desktop content width at 1440: the page minus the sidebar and the page's side padding (ui_style).
CONTENT_W = 1440 - 240 - 2 * 32
PHONE_W = 390 - 2 * 16

# The app's mark beside its name: a plain geometric shape in the text colour, on a 20 px grid. Never a letter in a
# coloured square (the template logo). `ui.app.mark` picks one, "none" sets the name alone, `ui.app.logo` a picture.
MARKS = {
    "split": '<circle cx="10" cy="10" r="7.6" fill="none" stroke="currentColor" stroke-width="1.8"/>'
             '<path d="M10 2.4a7.6 7.6 0 0 1 0 15.2z"/>',
    "ring": '<circle cx="10" cy="10" r="6.4" fill="none" stroke="currentColor" stroke-width="3.2"/>',
    "corner": '<path d="M3 17V3a14 14 0 0 1 14 14z"/>',
    "slant": '<path d="M7.5 3H18l-5.5 14H2z"/>',
    "arch": '<path d="M3.5 17.5V10a6.5 6.5 0 0 1 13 0v7.5z"/>',
    "tally": '<path d="M4.5 3.5v13M8.5 3.5v13M12.5 3.5v13M16.5 3.5v13M2.5 14 18 6" fill="none" stroke="currentColor" '
             'stroke-width="1.7" stroke-linecap="round"/>',
}


def e(s) -> str:
    return escape(str(s), quote=True)


# ---------------------------------------------------------------------------------------------------------
# context


@dataclass
class UCtx:
    theme: Theme
    base: Path
    app: dict
    site: dict
    k: dict                                 # colours (ui_style.colors)
    f: dict                                 # fonts (ui_style.fonts)
    screen: dict = field(default_factory=dict)
    others: dict = field(default_factory=dict)   # name -> HTML of the screens built so far (landing previews)
    images: dict = field(default_factory=dict)
    radius: str = "soft"
    failed: set = field(default_factory=set)      # screens with a problem of their own (a preview of one says nothing)

    def img(self, src: str, size: int, what: str) -> str:
        """A picture as a data URI, cut to a square of `size` px (2x for sharp screens): avatars and logos."""
        key = (src, size)
        if key not in self.images:
            p = (self.base / src).resolve()
            if not p.exists():
                raise SpecError(f"{what}: image not found: {src}")
            with PILImage.open(p) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im = ImageOps.fit(im, (size * 2, size * 2), PILImage.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=86)
            self.images[key] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        return self.images[key]

    def photo(self, img, what: str, maxw: int = 1400) -> str:
        """A photo in a figure, its whole frame kept (at most `maxw` px wide, 2x for a column): CSS crops it to each
        box and screen with object-fit, held on its `focus`, so the subject stays in view at every width."""
        if isinstance(img, str):
            img = {"src": img}
        if not isinstance(img, dict) or not img.get("src"):
            raise SpecError(f"{what}: give the photo as a file name or {{src, alt, focus}}")
        key = (img["src"], "photo", maxw)
        if key not in self.images:
            p = (self.base / img["src"]).resolve()
            if not p.exists():
                raise SpecError(f"{what}: image not found: {img['src']}")
            with PILImage.open(p) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                if im.width > maxw:
                    im = im.resize((maxw, round(im.height * maxw / im.width)), PILImage.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=84, optimize=True)
            self.images[key] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        f = img.get("focus", (0.5, 0.5))
        if not (isinstance(f, (list, tuple)) and len(f) == 2 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in f)):
            raise SpecError(f"{what}: focus is [x, y], each from 0 to 1 (where the subject is: 0.5, 0.5 is the centre)")
        fx, fy = f
        return (f'<figure class="pic"><img src="{self.images[key]}" alt="{e(img.get("alt", ""))}" '
                f'style="object-position:{fx * 100:.0f}% {fy * 100:.0f}%"></figure>')


def opt(d: dict, key: str, tag: str = "p", cls: str = "") -> str:
    """An optional field's element, or nothing when the spec leaves it out."""
    if not d.get(key):
        return ""
    attr = f' class="{cls}"' if cls else ""
    return f"<{tag}{attr}>{e(d[key])}</{tag}>"


class Upstream(SpecError):
    """A screen that can't be built because another screen it shows has a problem: that one is reported, not this."""


def need(s: dict, layout: str, *keys):
    miss = [k for k in keys if not s.get(k)]
    if miss:
        raise SpecError(f"the screen ({layout}) needs: {', '.join(miss)}")


def items(s: dict, key: str, lo: int, hi: int, what: str) -> list:
    v = s.get(key) or []
    if not isinstance(v, list) or not lo <= len(v) <= hi:
        raise SpecError(f"{what} takes {lo} to {hi} entries, not {len(v) if isinstance(v, list) else 'a ' + type(v).__name__}")
    return v


def initials(name: str) -> str:
    parts = [p for p in re.split(r"[\s&]+", name) if p[:1].isalnum()]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


def avatar(c: UCtx, who: dict | str, cls: str = "av") -> str:
    if isinstance(who, str):
        who = {"name": who}
    name = who.get("name") or who.get("text") or ""
    if who.get("image"):
        return f'<span class="{cls}"><img src="{c.img(who["image"], 40, name or "an avatar")}" alt=""></span>'
    return f'<span class="{cls}" aria-hidden="true">{e(initials(name))}</span>'


def ico(name: str | None, size: int = 18, what: str = "an icon") -> str:
    if not name:
        return ""
    if name not in ICONS:
        raise SpecError(f"{what}: unknown icon '{name}'; see `showpiece screens` for the icon names")
    return icon(name, size)


# ---------------------------------------------------------------------------------------------------------
# parts


BAD = ("overdue", "failed", "declined", "cancel", "error", "blocked", "expired", "rejected", "offline", "churned",
       "late", "past due", "unpaid", "suspended", "lost")
GOOD = ("paid", "active", "complete", "done", "approved", "live", "delivered", "success", "published", "healthy",
        "online", "resolved", "accepted", "shipped", "signed", "won", "verified", "in stock", "booked", "confirmed")
WARN = ("pending", "draft", "review", "scheduled", "trial", "due", "progress", "processing", "waiting", "invited",
        "paused", "on hold", "partial", "sent", "low stock", "open", "new", "waitlist", "queued")


def tone(text: str) -> str:
    """The colour a status gets from its words. Words match at their start ("paid" is not in "unpaid", "due" not in
    "overdue"), and the warnings come before the good words so "Partially paid" is amber, not green."""
    low = text.lower()
    for words, t in ((BAD, "bad"), (WARN, "warn"), (GOOD, "good")):
        if any(re.search(r"\b" + re.escape(w), low) for w in words):
            return t
    return ""


def badge(v) -> str:
    if isinstance(v, dict):
        text, t = str(v.get("text", "")), v.get("tone")
    else:
        text, t = str(v), None
    t = t if t in ("good", "warn", "bad", "neutral") else tone(text)
    return f'<span class="badge {t if t != "neutral" else ""}">{e(text)}</span>'


def button(a, default_primary: bool = False, cls: str = "") -> str:
    """A button from a string or {label, icon, primary, kind}."""
    if isinstance(a, str):
        a = {"label": a, "primary": default_primary}
    kind = a.get("kind") or ("p" if a.get("primary") else "s")
    kind = {"primary": "p", "secondary": "s", "quiet": "q", "danger": "d"}.get(kind, kind)
    return (f'<button type="button" class="btn btn-{e(kind)} {cls}">{ico(a.get("icon"), 16, "a button")}'
            f'{e(a.get("label", ""))}</button>')


def actions(acts) -> str:
    acts = acts or []
    if len(acts) > 3:
        raise SpecError("a screen's header takes up to 3 actions (one primary); put the rest in a menu")
    if acts and not any(isinstance(a, dict) and a.get("primary") for a in acts):
        # the last action is the main one, unless one is marked
        acts = [*acts[:-1], {**({"label": acts[-1]} if isinstance(acts[-1], str) else acts[-1]), "primary": True}]
    return f'<div class="acts">{"".join(button(a) for a in acts)}</div>' if acts else ""


def page_head(s: dict, extra_title: str = "") -> str:
    crumb = ""
    if s.get("back"):
        crumb = (f'<nav class="crumb" aria-label="Breadcrumb"><a href="#">{icon("chevron-left", 16)}{e(s["back"])}</a>'
                 f'</nav>')
    sub = f'<p>{e(s["subtitle"])}</p>' if s.get("subtitle") else ""
    return (f'<header class="ph"><div>{crumb}<div class="t"><h1>{e(s["title"])}</h1>{extra_title}</div>{sub}</div>'
            f'{actions(s.get("actions"))}</header>')


NUM = re.compile(r"^[\s+\-−]*[£$€¥₹]?\s?[\d.,]+\s?(%|k|m|bn|h|d|x|pts?)?$|^[\d.,]+\s?[A-Z]{3}$")


CODE = re.compile(r"^[A-Z]{2,6}[-_ ]?\d{2,}$")       # a record's reference: INV-0142, PO2219, ORD 1180


def is_num(v) -> bool:
    return isinstance(v, (int, float)) or (isinstance(v, str) and bool(NUM.match(v.strip())))


def cell_text(v) -> str:
    return str(v.get("text", "")) if isinstance(v, dict) else str(v)


def table(c: UCtx, t: dict, what: str = "the table") -> str:
    """A table on wide screens and the same rows as a list on a phone: the first column leads, the status and the
    first number go on the right, the rest becomes one quiet line."""
    cols = t.get("columns") or []
    rows = t.get("rows") or []
    if not cols or not rows:
        raise SpecError(f"{what} needs columns and rows")
    for i, r in enumerate(rows):
        if len(r) != len(cols):
            raise SpecError(f"{what}: row {i + 1} has {len(r)} cells for {len(cols)} columns")
    status = t.get("status")
    if status is None:
        status = next((i for i, h in enumerate(cols) if h.lower() in ("status", "state", "stage")), None)
    numeric = [all(is_num(cell_text(r[j])) for r in rows) and j != 0 for j in range(len(cols))]
    people = t.get("people")                    # index of a column of names that get avatars
    head = "".join(f'<th scope="col"{" class=n" if numeric[j] else ""}>{e(h)}</th>' for j, h in enumerate(cols))
    body = []
    for r in rows:
        tds = []
        for j, v in enumerate(r):
            sub = v.get("sub") if isinstance(v, dict) else None
            txt = cell_text(v)
            if j == status:
                inner, cls = badge(v), "nw"
            elif j == people:
                inner = (f'<span class="who">{avatar(c, v if isinstance(v, dict) else txt, "av s")}<span>'
                         f'<span class="main">{e(txt)}</span>{f"<span class=sub>{e(sub)}</span>" if sub else ""}'
                         f'</span></span>')
                cls = ""
            else:
                lead = ("main id" if CODE.match(txt) else "main") if j == 0 else ""     # INV-0142 in the figure face
                inner = (f'<span class="{lead}">{e(txt)}</span>'
                         + (f'<span class="sub">{e(sub)}</span>' if sub else ""))
                cls = "n" if numeric[j] else ("nw" if len(txt) <= 14 else "")
            tds.append(f'<td class="{cls}">{inner}</td>')
        body.append(f'<tr>{"".join(tds)}</tr>')
    # the phone list: lead column (with avatar if any), a line of the others, the number and status on the right
    num_j = next((j for j in range(len(cols)) if numeric[j]), None)
    subof = lambda v: str(v.get("sub") or "") if isinstance(v, dict) else ""     # noqa: E731
    lis = []
    for r in rows:
        lead_j = people if people is not None else 0
        # the quiet line: the lead's own second line (a ticket's number), then the other cells, a cell with a second
        # line of its own first (a due date and "21 days late"), each followed by that line; three parts at most
        others = [j for j in range(len(cols)) if j not in (lead_j, status, num_j) and cell_text(r[j])]
        others = [j for j in others if subof(r[j])] + [j for j in others if not subof(r[j])]
        rest = ([subof(r[lead_j])] if subof(r[lead_j]) else []) + \
            [x for j in others for x in (cell_text(r[j]), subof(r[j])) if x]
        line = f"<span>{e(' · '.join(rest[:3]))}</span>" if rest else ""
        av = avatar(c, r[lead_j] if isinstance(r[lead_j], dict) else cell_text(r[lead_j]), "av s") if people is not None else ""
        z = (f'<span class="main">{e(cell_text(r[num_j]))}</span>' if num_j is not None else "") + \
            (badge(r[status]) if status is not None else "")
        lis.append(f'<li><span class="a">{av}<span><b>{e(cell_text(r[lead_j]))}</b>'
                   f'{line}'
                   f'</span></span><span class="z">{z}</span></li>')
    return (f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody>'
            f'</table></div><ul class="mlist">{"".join(lis)}</ul>')


def card(title: str | None, body: str, aside: str = "", pad: bool = True, sub: str = "", cls: str = "") -> str:
    h = ""
    if title:
        h = (f'<div class="card-h"><div><h2>{e(title)}</h2>{f"<p>{e(sub)}</p>" if sub else ""}</div>{aside}</div>')
    return f'<section class="card {cls}">{h}{f"<div class=card-b>{body}</div>" if pad else body}</section>'


# ---------------------------------------------------------------------------------------------------------
# charts: SVG drawn for the width they are shown at (one for desktop, one for a phone), so labels stay 12 px


def axis_label(tf: str, t: float) -> str:
    """A tick label; zero drops its unit and decimals ("£0", not "£0k" or "0.0"), as a designer would write it."""
    s = tf.format(v=t)
    if t != 0:
        return s
    s = re.sub(r"(?<![\d.,])0\.0+(?!\d)", "0", s)
    return re.sub(r"(?<![\d.,])0\s?(k|K|m|M|bn)$", "0", s)


def chart_svg(c: UCtx, ch: dict, w: float, h: float, fs: float = 12.0) -> str:
    kind = ch.get("kind", "line")
    if kind not in ("line", "column"):
        raise SpecError(f"chart kind '{kind}': a screen draws line (a trend) or column (a comparison) charts; "
                        f"show shares as a list")
    cats = [str(x) for x in ch.get("categories") or []]
    series = ch.get("series") or []
    if not cats or not series:
        raise SpecError("the chart needs categories and series [{name, values}]")
    for s_ in series:
        if len(s_.get("values", [])) != len(cats):
            raise SpecError(f"the chart's series '{s_.get('name', '')}' has {len(s_.get('values', []))} values for "
                            f"{len(cats)} categories")
    if len(series) > 2:
        raise SpecError("a screen's chart shows 1 or 2 series (this period and the last): more reads as noise")
    k, fmt = c.k, ch.get("format", "{v:,.0f}")
    vals = [v for s_ in series for v in s_["values"]]
    ticks = nice_ticks(min(0.0, min(vals)), max(vals), 4)
    tf = tick_fmt(fmt, ticks)
    lab = Style(c.f["fig"], 400, fs, 1.2, k["muted"])
    axis_w = max(width(axis_label(tf, t), lab) for t in ticks) + 12
    x0, x1, y0, y1 = axis_w, w - 2, fs * 0.6, h - fs - 14
    lo, hi = ticks[0], ticks[-1]
    sy = lambda v: y1 - (v - lo) / ((hi - lo) or 1) * (y1 - y0)  # noqa: E731
    n = len(cats)
    band = (x1 - x0) / n
    out = [f'<svg viewBox="0 0 {w:.0f} {h:.0f}" font-size="{fs:.0f}" role="img" '
           f'aria-label="{e(ch.get("title") or "chart")}">']
    faint = mix(k["grid"], k["surface"], 0.55)
    for t in ticks:
        col = k["grid"] if t == lo else faint                    # the baseline a hairline, the rest fainter still
        out.append(f'<line x1="{x0:.1f}" x2="{x1:.1f}" y1="{sy(t):.1f}" y2="{sy(t):.1f}" stroke="{col}" '
                   f'stroke-width="1"/>')
        out.append(f'<text x="{x0 - 12:.1f}" y="{sy(t) + fs * 0.35:.1f}" text-anchor="end" fill="{k["muted"]}">'
                   f'{e(axis_label(tf, t))}</text>')
    lw = max(width(x, lab) for x in cats) + 14
    step = max(1, math.ceil(lw / band))
    for i, x in enumerate(cats):
        if (n - 1 - i) % step == 0:
            out.append(f'<text x="{x0 + band * (i + 0.5):.1f}" y="{h - 4:.1f}" text-anchor="middle" '
                       f'fill="{k["muted"]}">{e(x)}</text>')
    if kind == "column":
        hl = ch.get("highlight", n - 1)                 # default: the latest period
        if isinstance(hl, str):
            if hl not in cats:
                raise SpecError(f"chart highlight '{hl}' is not one of its categories: {', '.join(cats)}")
            hl = cats.index(hl)
        bw = band * (0.56 if len(series) == 1 else 0.36)
        for si, s_ in enumerate(series):
            for i, v in enumerate(s_["values"]):
                xa = x0 + band * i + (band - bw * len(series) - (len(series) - 1) * 3) / 2 + si * (bw + 3)
                top, base = sy(max(v, 0)), sy(min(v, 0))
                r = min(2.0, bw / 3, (base - top) / 2)
                col = k["accent"] if (si == 0 and i == hl) else (k["bar"] if si == 0 else k["track"])
                out.append(f'<path d="M{xa:.1f},{base:.1f}V{top + r:.1f}Q{xa:.1f},{top:.1f} {xa + r:.1f},{top:.1f}'
                           f'H{xa + bw - r:.1f}Q{xa + bw:.1f},{top:.1f} {xa + bw:.1f},{top + r:.1f}V{base:.1f}Z" '
                           f'fill="{col}"/>')
    else:
        # a flat line on a quiet grid: no area fill, no gradient. Last period dashed and grey, behind this one.
        for si in reversed(range(len(series))):
            pts = [(x0 + band * (i + 0.5), sy(v)) for i, v in enumerate(series[si]["values"])]
            line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            if si == 0:
                out.append(f'<polyline points="{line}" fill="none" stroke="{k["accent"]}" stroke-width="2" '
                           f'stroke-linejoin="round" stroke-linecap="round"/>')
                lx, ly = pts[-1]
                out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.5" fill="{k["accent"]}" stroke="{k["surface"]}" '
                           f'stroke-width="2"/>')
            else:
                out.append(f'<polyline points="{line}" fill="none" stroke="{k["bar"]}" stroke-width="1.5" '
                           f'stroke-dasharray="3 4" stroke-linejoin="round" stroke-linecap="round"/>')
    out.append("</svg>")
    return "".join(out)


def chart(c: UCtx, ch: dict, desk_w: float) -> str:
    series = ch.get("series") or []
    leg = ""
    if len(series) > 1 or ch.get("legend"):
        sw = [f'<span><i style="background:{c.k["accent"]}"></i>{e(series[0].get("name", ""))}</span>']
        if len(series) > 1:
            dash = "dash" if ch.get("kind", "line") == "line" else ""
            col = c.k["bar"] if dash else c.k["track"]
            sw.append(f'<span><i class="{dash}" style="background:{col}"></i>{e(series[1].get("name", ""))}</span>')
        leg = f'<div class="legend">{"".join(sw)}</div>'
    body = (f'<div class="chart"><div class="on-desk">{chart_svg(c, ch, desk_w, 260)}</div>'
            f'<div class="on-phone">{chart_svg(c, ch, PHONE_W - 32, 200)}</div></div>')
    return card(ch.get("title"), body, leg, sub=ch.get("subtitle", ""))


def rank(c: UCtx, r: dict) -> str:
    its = items(r, "items", 2, 8, "the list")
    vals = [float(it.get("share", 0) or 0) for it in its]
    top = max(vals) or 1
    hl = r.get("highlight", 0)
    lis = "".join(f'<li class="{"hl" if i == hl else ""}"><span class="k">{e(it.get("label", ""))}</span>'
                  f'<span class="val">{e(it.get("value", ""))}</span>'
                  f'<span class="bar"><i style="width:{max(2, v / top * 100):.1f}%"></i></span></li>'
                  for i, (it, v) in enumerate(zip(its, vals)))
    return card(r.get("title"), f'<ol class="rank">{lis}</ol>', sub=r.get("subtitle", ""))


def stat(s: dict) -> str:
    """One figure in the strip: its label, the figure, and the change in words (coloured by whether it is good)."""
    ch = str(s.get("change", "") or "")
    t = s.get("tone")
    sign = ch.strip()[:1]
    if not t and sign in ("+", "-", "−", "–", "↑", "↓"):     # only a signed change is a rise or a fall
        up = sign in ("+", "↑")
        good = up != bool(s.get("invert"))       # invert: a fall is good (costs, churn, wait times)
        t = "good" if good else "bad"
    cmp_ = f'<span>{e(s["compare"])}</span>' if s.get("compare") else ""
    c_ = f'<div class="c"><b class="{t or "flat"}-t">{e(ch)}</b>{cmp_}</div>' if ch else \
        (f'<div class="c">{e(s["compare"])}</div>' if s.get("compare") else "")
    return (f'<div class="kpi"><div class="l">{e(s.get("label", ""))}</div>'
            f'<span class="v">{e(s.get("value", ""))}</span>{c_}</div>')


def stats_strip(st: list) -> str:
    """The figures as one strip divided by hairlines, not a row of identical cards."""
    return f'<section class="kpis" style="--n:{len(st)}" aria-label="Key figures">{"".join(stat(x) for x in st)}</section>'


def field_html(fd: dict, i: str) -> str:
    """A form field with a visible label: text, email, password, number, select, textarea, toggle, choice, check."""
    kind = fd.get("type", "text")
    lab = fd.get("label")
    if not lab:
        raise SpecError("every form field needs a label (a placeholder disappears as soon as someone types)")
    fid = f"f{i}"
    hint = f'<p class="hint" id="{fid}h">{e(fd["hint"])}</p>' if fd.get("hint") else ""
    err = (f'<p class="err" id="{fid}e">{icon("alert", 14)}{e(fd["error"])}</p>' if fd.get("error") else "")
    desc = " ".join(x for x in (f"{fid}h" if hint else "", f"{fid}e" if err else "") if x)
    aria = f' aria-describedby="{desc}"' if desc else ""
    aria += ' aria-invalid="true"' if err else ""
    cls = "fld" + (" half" if fd.get("half") else "") + (" bad" if err else "")
    val, ph = fd.get("value", ""), fd.get("placeholder", "")
    if kind == "toggle":
        on = "true" if fd.get("value") else "false"
        return (f'<div class="{cls}"><div class="trow"><div><b id="{fid}l">{e(lab)}</b>'
                f'{opt(fd, "hint", "span")}</div>'
                f'<button type="button" class="sw" role="switch" aria-checked="{on}" aria-labelledby="{fid}l">'
                f'</button></div></div>')
    if kind == "choice":
        opts = fd.get("options") or []
        if not 2 <= len(opts) <= 5:
            raise SpecError(f"the field '{lab}' (choice) takes 2 to 5 options; use a select for more")
        bs = "".join(f'<button type="button" aria-pressed="{"true" if o == val else "false"}">{e(o)}</button>'
                     for o in opts)
        return (f'<div class="{cls}"><span class="lb" id="{fid}l">{e(lab)}</span><div class="seg" role="group" '
                f'aria-labelledby="{fid}l">{bs}</div>{hint}{err}</div>')
    if kind == "check":
        return (f'<div class="{cls}"><label class="chk"><input type="checkbox" id="{fid}"'
                f'{" checked" if fd.get("value") else ""}>{e(lab)}</label></div>')
    link = (f'<a href="#" class="lnk tl-link">{e(fd["link"])}</a>' if fd.get("link") else "")
    label = (f'<div class="lbrow"><label class="lb" for="{fid}">{e(lab)}</label>{link}</div>' if link
             else f'<label class="lb" for="{fid}">{e(lab)}</label>')
    if kind == "select":
        opts = fd.get("options") or ([val] if val else [])
        o = "".join(f'<option{" selected" if x == val else ""}>{e(x)}</option>' for x in opts)
        ctl = (f'<div class="sel"><select class="inp" id="{fid}"{aria}>{o}</select>{icon("chevron-down", 16)}'
               f'</div>')
    elif kind == "textarea":
        ctl = f'<textarea class="inp" id="{fid}" rows="4" placeholder="{e(ph)}"{aria}>{e(val)}</textarea>'
    else:
        t = kind if kind in ("text", "email", "password", "number", "tel", "url", "date") else "text"
        auto = {"email": "email", "password": "current-password", "tel": "tel"}.get(t, "off")
        ctl = (f'<input class="inp" id="{fid}" type="{t}" value="{e(val)}" placeholder="{e(ph)}" '
               f'autocomplete="{auto}"{aria}>')
    return f'<div class="{cls}">{label}{ctl}{hint}{err}</div>'


# ---------------------------------------------------------------------------------------------------------
# the app shell (sidebar, top bar; a top bar and tab bar on a phone)


def nav_items(app: dict) -> tuple[list[dict], list[dict]]:
    def norm(v):
        v = {"label": v} if isinstance(v, str) else dict(v)
        v["icon"] = v.get("icon") or guess(v.get("label", ""))
        if v["icon"] not in ICONS:
            raise SpecError(f"nav item '{v.get('label')}': unknown icon '{v['icon']}'")
        return v
    main = [norm(v) for v in app.get("nav") or []]
    low = [norm(v) for v in app.get("nav_bottom") or []]
    if not main:
        raise SpecError("ui.app.nav: an app's screens need its navigation (2 to 9 items)")
    if not 2 <= len(main) <= 9:
        raise SpecError(f"ui.app.nav takes 2 to 9 items, not {len(main)}: group the rest under one")
    return main, low


def mark_of(c: UCtx) -> str:
    """The app's mark: its logo picture, a geometric shape from MARKS, or nothing (the name set alone)."""
    app = c.app
    if app.get("logo"):
        return f'<img class="mk logo" src="{c.img(app["logo"], 24, "the app logo")}" alt="">'
    m = app.get("mark")
    if m is None:       # no choice made: a shape from the name, so the same app always gets the same mark
        names = sorted(k for k in MARKS if k != "tally")
        m = names[zlib.crc32(str(app.get("name", "")).encode()) % len(names)]
    if m == "none":
        return ""
    if m not in MARKS:
        raise SpecError(f"ui.app.mark: '{m}'; choose one of: {', '.join(MARKS)}, none")
    return (f'<svg class="mk" width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">'
            f'{MARKS[m]}</svg>')


def wordmark(c: UCtx, tag: str = "div", cls: str = "brand") -> str:
    """The app's name set in type, with its mark: the logo on every screen."""
    name = c.app.get("name")
    if not name:
        raise SpecError("name the product: ui.app.name, or ui.site.name for a site without an app")
    href = ' href="#"' if tag == "a" else ""
    return f'<{tag}{href} class="{cls}">{mark_of(c)}<b>{e(name)}</b></{tag}>'


# The blocks of an app page enter once, in reading order: the header, each figure, each card. Wrappers (grids,
# stacks, the figure strip, a detail page's columns) only hold blocks; the sidebar and top bar stay still.
ENTER_WRAPS = {"g1", "g2", "g3", "stack", "kpis", "g-detail"}
ENTER_STEPS = 8          # blocks after the eighth enter with it


def entrance(body: str) -> str:
    """Give each block of a page's body the classes `en eN`: N, its place in reading order, sets its delay."""
    from html.parser import HTMLParser

    void = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    starts = [0]
    for ln in body.split("\n")[:-1]:
        starts.append(starts[-1] + len(ln) + 1)
    marks: list[tuple[int, str]] = []

    class Walk(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.open: list[tuple[bool, set]] = []      # per open element: do its children enter, its classes

        def handle_starttag(self, tag, attrs):
            cls = set((dict(attrs).get("class") or "").split())
            parent = self.open[-1] if self.open else None
            holds = parent is None or parent[0]
            wrap = bool(ENTER_WRAPS & cls) or (tag == "div" and not cls and parent is not None
                                               and "g-detail" in parent[1])
            if holds and not wrap:
                ln, col = self.getpos()
                marks.append((starts[ln - 1] + col, self.get_starttag_text()))
            if tag not in void:
                self.open.append((holds and wrap, cls))

        def handle_endtag(self, tag):
            if tag not in void and self.open:
                self.open.pop()

    Walk().feed(body)
    out, last = [], 0
    for k, (at, tag) in enumerate(marks):
        add = f"en e{min(k, ENTER_STEPS)}"
        out.append(body[last:at])
        out.append(re.sub(r'class="([^"]*)"', lambda m: f'class="{m.group(1)} {add}"', tag, count=1) if 'class="' in tag
                   else re.sub(r"^<([a-zA-Z0-9]+)", lambda m: f'<{m.group(1)} class="{add}"', tag))
        last = at + len(tag)
    out.append(body[last:])
    return "".join(out)


def shell(c: UCtx, active: str, body: str) -> str:
    app = c.app
    body = entrance(body)
    main, low = nav_items(app)

    def link(v, cls=""):
        cur = ' aria-current="page"' if v["label"] == active else ""
        ct = f'<span class="ct">{e(v["count"])}</span>' if v.get("count") not in (None, "") else ""
        return f'<a href="#"{cur} class="{cls}">{icon(v["icon"], 16)}<span class="lbl">{e(v["label"])}</span>{ct}</a>'

    user = app.get("user") or {}
    me = (f'<div class="me">{avatar(c, user)}<div><b>{e(user.get("name", ""))}</b>'
          f'<span>{e(user.get("email") or user.get("role") or "")}</span></div></div>') if user else ""
    brand = wordmark(c)
    side = (f'<aside class="side">{brand}'
            f'<nav class="nav" aria-label="Main">{"".join(link(v) for v in main)}</nav>'
            + (f'<nav class="nav low" aria-label="More">{"".join(link(v) for v in low)}</nav>' if low else "")
            + f'{me}</aside>')
    search = app.get("search", "Search")
    top = (f'<div class="top"><label class="search"><span class="vh">{e(search)}</span>{icon("search", 16)}'
           f'<input class="inp" type="search" placeholder="{e(search)}"><kbd aria-hidden="true">/</kbd></label>'
           f'<span class="sp"></span>'
           f'<button class="ib" type="button" aria-label="Notifications">{icon("bell")}</button>'
           f'<button class="ib" type="button" aria-label="Help">{icon("help")}</button></div>')
    # a phone shows four sections and More
    tabs = main if len(main) <= 5 else main[:4] + [{"label": "More", "icon": "menu"}]
    act = active if any(t["label"] == active for t in tabs) else ("More" if len(main) > 5 else "")
    mtab = "".join(f'<a href="#"{" aria-current=page" if t["label"] == act else ""}>{icon(t["icon"], 22)}'
                   f'<span>{e(t["label"])}</span></a>' for t in tabs)
    mtop = (f'<header class="mtop">{brand}'
            f'<button class="ib" type="button" aria-label="{e(search)}">{icon("search", 20)}</button>'
            f'<button class="ib" type="button" aria-label="Notifications">{icon("bell", 20)}</button></header>')
    return (f'<div class="app">{side}<div class="mainwrap">{top}{mtop}<main class="page" id="main">{body}</main></div>'
            f'<nav class="mtab" aria-label="Sections" style="--tabs:{len(tabs)}">{mtab}</nav></div>')


def site_nav(c: UCtx) -> str:
    st = c.site
    links = "".join(f'<a href="#">{e(x)}</a>' for x in st.get("links") or [])
    signin = f'<a href="#" class="btn btn-q">{e(st["signin"])}</a>' if st.get("signin") else ""
    cta = f'<a href="#" class="btn btn-p">{e(st["cta"])}</a>' if st.get("cta") else ""
    return (f'<header class="snav">{wordmark(c, "a")}<nav class="links" '
            f'aria-label="Main">{links}</nav><span class="sp"></span><div class="end">{signin}{cta}</div>'
            f'<button class="ib" type="button" aria-label="Menu">{icon("menu", 22)}</button></header>')


def site_foot(c: UCtx) -> str:
    st, name = c.site, c.app.get("name", "")
    links = "".join(f'<a href="#">{e(x)}</a>' for x in st.get("footer_links") or st.get("links") or [])
    line = st.get("footer") if st.get("footer") and st.get("footer") != name else ""      # not the name twice
    return (f'<footer class="foot"><div class="fl">{wordmark(c)}{f"<span>{e(line)}</span>" if line else ""}</div>'
            f'<nav aria-label="Footer">{links}</nav></footer>')


# ---------------------------------------------------------------------------------------------------------
# screens


def dashboard(s: dict, c: UCtx) -> str:
    need(s, "dashboard", "title")
    out = [page_head(s)]
    st = items(s, "stats", 0, 4, "the dashboard's stats") if s.get("stats") else []
    if st:
        out.append(stats_strip(st))
    side = rank(c, s["list"]) if s.get("list") else ""
    if s.get("chart"):
        w = (CONTENT_W - 16) * 2 / 3 - 42 if side else CONTENT_W - 42
        ch = chart(c, s["chart"], w)
        out.append(f'<div class="g2">{ch}{side}</div>' if side else f'<div class="g1">{ch}</div>')
    elif side:
        out.append(f'<div class="g1">{side}</div>')
    if s.get("table"):
        t = s["table"]
        aside = f'<a href="#" class="more">{e(t["link"])}{icon("chevron-right", 14)}</a>' if t.get("link") else ""
        out.append(f'<div class="g1">{card(t.get("title"), table(c, t), aside, pad=False)}</div>')
    return shell(c, s.get("nav") or s["title"], "".join(out))


def table_screen(s: dict, c: UCtx) -> str:
    need(s, "table", "title", "table")
    count = f'<span class="badge num">{e(s["count"])}</span>' if s.get("count") else ""     # a count, not a status
    tabs = ""
    if s.get("tabs"):
        cur = s.get("tab") or (s["tabs"][0]["label"] if isinstance(s["tabs"][0], dict) else s["tabs"][0])
        ts = []
        for t in s["tabs"]:
            t = {"label": t} if isinstance(t, str) else t
            ct = f'<span class="ct">{e(t["count"])}</span>' if t.get("count") not in (None, "") else ""
            ts.append(f'<a href="#" role="tab" aria-selected="{"true" if t["label"] == cur else "false"}">'
                      f'{e(t["label"])}{ct}</a>')
        tabs = f'<div class="tabs" role="tablist">{"".join(ts)}</div>'
    search = s.get("search", "Search")
    tools = (f'<div class="tools"><label class="search"><span class="vh">{e(search)}</span>{icon("search", 16)}'
             f'<input class="inp" type="search" placeholder="{e(search)}"></label><span class="sp"></span>'
             f'{button({"label": s.get("filter", "Filter"), "icon": "filter"})}</div>')
    pager = ""
    if s.get("pagination"):
        pager = (f'<div class="pager"><span>{e(s["pagination"])}</span><div class="acts">'
                 f'{button({"label": "Previous"})}{button({"label": "Next"})}</div></div>')
    body = page_head(s, count) + f'<section class="card">{tabs}{tools}{table(c, s["table"])}{pager}</section>'
    return shell(c, s.get("nav") or s["title"], body)


def detail(s: dict, c: UCtx) -> str:
    need(s, "detail", "title")
    status = badge(s["status"]) if s.get("status") else ""
    left, right = [], []
    if s.get("fields"):
        fs = items(s, "fields", 1, 10, "the detail's fields")
        dl = "".join(f'<div><dt>{e(x.get("label", ""))}</dt><dd>{e(x.get("value", ""))}</dd></div>' for x in fs)
        left.append(card(s.get("fields_title", "Details"), f'<dl class="kv">{dl}</dl>'))
    if s.get("items"):
        it = s["items"]
        tot = ""
        if it.get("totals"):
            rows = it["totals"]
            tot = "".join(f'<dt class="{"last" if i == len(rows) - 1 else ""}">{e(a)}</dt>'
                          f'<dd class="{"last" if i == len(rows) - 1 else ""}">{e(b)}</dd>'
                          for i, (a, b) in enumerate(rows))
            tot = f'<dl class="totals">{tot}</dl>'
        left.append(card(it.get("title", "Items"), table(c, it, "the items") + tot, pad=False))
    if s.get("activity"):
        acts = items(s, "activity", 1, 10, "the activity")
        li = "".join(f'<li><div>{e(a.get("text", ""))}<span>{e(a.get("time", ""))}</span></div></li>' for a in acts)
        right.append(card(s.get("activity_title", "Activity"), f'<ol class="tl">{li}</ol>'))
    if s.get("people"):
        ps = items(s, "people", 1, 6, "the people")
        li = "".join(f'<li><span class="who">{avatar(c, p)}<span><span class="main">{e(p.get("name", ""))}</span>'
                     f'<span class="sub">{e(p.get("role", ""))}</span></span></span></li>' for p in ps)
        right.insert(0, card(s.get("people_title", "People"), f'<ul class="stack" style="list-style:none;margin:0;'
                                                              f'padding:0">{li}</ul>'))
    grid = (f'<div class="g-detail"><div>{"".join(left)}</div><div>{"".join(right)}</div></div>' if right
            else f'<div class="stack">{"".join(left)}</div>')
    return shell(c, s.get("nav") or s["title"], page_head(s, status) + grid)


def form(s: dict, c: UCtx) -> str:
    need(s, "form", "title", "sections")
    secs = items(s, "sections", 1, 5, "the form's sections")
    parts = []
    for si, sec in enumerate(secs):
        fds = items(sec, "fields", 1, 10, f"section {si + 1}'s fields")
        txt = f'<p>{e(sec["text"])}</p>' if sec.get("text") else ""
        parts.append(f'<div class="fs"><div><h2>{e(sec.get("title", ""))}</h2>{txt}</div><div class="fields">'
                     f'{"".join(field_html(fd, f"{si}-{i}") for i, fd in enumerate(fds))}</div></div>')
    foot = (f'<div class="form-foot">{button(s.get("cancel", "Cancel"))}'
            f'{button({"label": s.get("submit", "Save"), "primary": True})}</div>')
    head = page_head({k: v for k, v in s.items() if k != "actions"})
    return shell(c, s.get("nav") or s["title"], head + f'<form class="card" onsubmit="return false">{"".join(parts)}'
                                                      f'{foot}</form>')


def settings(s: dict, c: UCtx) -> str:
    need(s, "settings", "title", "sections")
    tabs = ""
    if s.get("tabs"):
        cur = s.get("tab") or s["tabs"][0]
        tabs = (f'<div class="tabs" role="tablist" style="margin-bottom:20px">'
                + "".join(f'<a href="#" role="tab" aria-selected="{"true" if t == cur else "false"}">{e(t)}</a>'
                          for t in s["tabs"]) + '</div>')
    secs = items(s, "sections", 1, 5, "the settings' sections")
    out = []
    for si, sec in enumerate(secs):
        rows = []
        for ri, r in enumerate(items(sec, "rows", 1, 8, f"section {si + 1}'s rows")):
            ctl, kind = "", r.get("control", "text")
            rid = f"s{si}-{ri}"
            if kind == "toggle":
                ctl = (f'<button type="button" class="sw" role="switch" aria-checked="{"true" if r.get("value") else "false"}"'
                       f' aria-labelledby="{rid}"></button>')
            elif kind == "select":
                opts = r.get("options") or [r.get("value", "")]
                o = "".join(f'<option{" selected" if x == r.get("value") else ""}>{e(x)}</option>' for x in opts)
                ctl = (f'<div class="sel set-sel"><select class="inp" aria-labelledby="{rid}">{o}</select>'
                       f'{icon("chevron-down", 16)}</div>')
            elif kind == "button":
                ctl = button({"label": r.get("value", "Change"), "kind": "danger" if sec.get("danger") else "s"})
            else:
                ctl = f'<span class="val">{e(r.get("value", ""))}</span>'
            txt = f'<span>{e(r["text"])}</span>' if r.get("text") else ""
            rows.append(f'<div class="row ctl-{e(kind)}"><div><b id="{rid}">{e(r.get("label", ""))}</b>{txt}</div>'
                        f'{ctl}</div>')
        h = (f'<div class="set-h"><h2>{e(sec.get("title", ""))}</h2>'
             f'{opt(sec, "text", "p")}</div>')
        out.append(f'<section class="card{" danger" if sec.get("danger") else ""}">{h}{"".join(rows)}</section>')
    return shell(c, s.get("nav") or s["title"], page_head(s) + tabs + f'<div class="stack">{"".join(out)}</div>')


def empty(s: dict, c: UCtx) -> str:
    """An empty list that teaches: the columns it will fill (if given), one line on why it is worth filling, one
    primary action and an optional second way in as a link. Other ways to start, if any, are a quiet list."""
    need(s, "empty", "title", "heading")
    ic = f'<span class="ic">{ico(s["icon"], 20, "the empty state")}</span>' if s.get("icon") else ""
    acts = []
    if s.get("cta"):
        acts.append(button({"label": s["cta"], "icon": "plus", "primary": True}))
    if s.get("cta2"):
        acts.append(f'<a href="#" class="lnk">{e(s["cta2"])}</a>')
    ghost = ""
    if s.get("columns"):
        cols = items(s, "columns", 2, 8, "the empty state's columns")
        ghost = ('<div class="tbl-wrap"><table class="tbl"><thead><tr>'
                 + "".join(f'<th scope="col">{e(x)}</th>' for x in cols) + '</tr></thead></table></div>')
    ways = ""
    if s.get("ideas"):
        ids = items(s, "ideas", 1, 3, "the empty state's ideas")
        ways = (f'<div class="ways"><h3>{e(s.get("ideas_title", "Other ways to start"))}</h3><ul>'
                + "".join(f'<li><a href="#">{ico(x.get("icon", "arrow-right"), 18, "an idea")}<span>'
                          f'<b>{e(x.get("title", ""))}</b>{opt(x, "text", "span")}</span>'
                          f'{icon("chevron-right", 16)}</a></li>' for x in ids)
                + "</ul></div>")
    box = (f'<section class="card empty">{ghost}<div class="empty-b">{ic}<h2>{e(s["heading"])}</h2>'
           f'{opt(s, "text", "p")}'
           + (f'<div class="acts">{"".join(acts)}</div>' if acts else "") + f'</div>{ways}</section>')
    head = page_head({k: v for k, v in s.items() if k not in ("actions",)})
    return shell(c, s.get("nav") or s["title"], head + box)


def onboarding(s: dict, c: UCtx) -> str:
    need(s, "onboarding", "title", "steps")
    st = items(s, "steps", 2, 7, "the setup steps")
    done = sum(1 for x in st if x.get("done"))
    now = next((i for i, x in enumerate(st) if not x.get("done")), None)
    lis = []
    for i, x in enumerate(st):
        cls = "done" if x.get("done") else ("now" if i == now else "")
        mark = icon("check", 14) if x.get("done") else str(i + 1)
        if x.get("done"):
            end = f'<span class="done-t">{icon("check", 14)}{e(x.get("done_text", "Done"))}</span>'
        elif i == now:
            end = button({"label": x.get("action", "Start"), "primary": True})
        else:
            end = button(x["action"]) if x.get("action") else ""
        lis.append(f'<li class="{cls}"><span class="st" aria-hidden="true">{mark}</span><div><h3>{e(x.get("title", ""))}'
                   f'</h3>{opt(x, "text", "p")}</div>{end}</li>')
    pct = done / len(st) * 100
    prog = (f'<section class="card prog"><div class="r"><b>{done} of {len(st)} done</b>'
            f'<span>{e(s.get("progress_note", ""))}</span></div><div class="meter" role="progressbar" '
            f'aria-valuenow="{pct:.0f}" aria-valuemin="0" aria-valuemax="100"><i style="width:{max(pct, 2):.0f}%">'
            f'</i></div></section>')
    body = page_head(s) + f'<div class="stack">{prog}<section class="card"><ol class="steps">{"".join(lis)}</ol>' \
                          f'</section></div>'
    return shell(c, s.get("nav") or s["title"], body)


def signin(s: dict, c: UCtx) -> str:
    """A calm single column: the wordmark, the form, the small print. With `panel` {title, text}, a split with a
    plain field of the product's own words beside the form (no colour slab, no testimonial)."""
    need(s, "signin", "title")
    pv = ""
    if s.get("providers"):
        pv = '<div class="prov">' + "".join(button({"label": f"Continue with {p}"}, cls="btn-w")
                                            for p in s["providers"]) + '</div><div class="or">or</div>'
    forgot = s.get("forgot", "Forgot password?")             # "" or false: no link
    fds = s.get("fields") or [{"label": "Email", "type": "email", "placeholder": "you@company.example"},
                              {"label": "Password", "type": "password"}]
    # the password field carries the way back in, whether the fields are the defaults or written out
    fds = [({**f, "link": forgot} if isinstance(f, dict) and f.get("type") == "password" and "link" not in f and forgot
            else f) for f in fds]
    form_ = (f'<form onsubmit="return false">{"".join(field_html(f, f"a{i}") for i, f in enumerate(fds))}'
             + (field_html({"label": s["remember"], "type": "check"}, "rm") if s.get("remember") else "")
             + f'<button type="submit" class="btn btn-p btn-w">{e(s.get("submit", "Sign in"))}</button></form>')
    alt = ""
    if s.get("footer"):
        link = f' <a href="#" class="lnk">{e(s["footer_link"])}</a>' if s.get("footer_link") else ""
        alt = f'<p class="alt">{e(s["footer"])}{link}</p>'
    sub = f'<p>{e(s["subtitle"])}</p>' if s.get("subtitle") else ""
    box = f'<div class="auth-box"><h1>{e(s["title"])}</h1>{sub}{pv}{form_}{alt}</div>'
    small = "".join(f'<a href="#">{e(x)}</a>' for x in (c.site.get("footer_links") or [])[:3])
    foot = f'<footer class="auth-foot"><nav aria-label="Legal">{small}</nav></footer>' if small else ""
    p = s.get("panel") or {}
    panel = ""
    if p.get("title"):
        panel = (f'<aside class="auth-panel">{wordmark(c)}<div>{opt(p, "title", "h2")}'
                 f'{opt(p, "text", "p", "pt")}</div></aside>')
    return (f'<div class="auth{" split" if panel else ""}">{panel}<div class="auth-col">'
            f'<header class="auth-top">{wordmark(c, "a")}</header>'
            f'<main class="auth-main" id="main">{box}</main>{foot}</div></div>')


def pricing(s: dict, c: UCtx) -> str:
    """Plans as columns of one table-like block. Each column's parts sit on shared rows (CSS subgrid), so every
    price, button and feature list starts at the same height whatever the length of the words above it. The
    recommended plan is marked once: a word beside its name, and the page's one primary button."""
    need(s, "pricing", "title", "plans")
    plans = items(s, "plans", 2, 4, "the plans")
    hl = s.get("highlight")
    b = s.get("billing") or []
    on = s.get("billing_on", 0)
    if isinstance(on, str):                                  # the label itself, as typed in billing
        if on not in b:
            raise SpecError(f"billing_on '{on}' is not one of billing: {', '.join(map(str, b)) or 'none given'}")
        on = b.index(on)
    yearly = any(p.get("yearly") for p in plans)
    if yearly and len(b) != 2:
        raise SpecError("plans with a yearly price need billing: two labels, the monthly one first "
                        "(for example [\"Monthly\", \"Yearly\"])")
    cards = []
    for i, p in enumerate(plans):
        rec = i == hl
        feats = "".join(f'<li>{icon("check", 16)}<span>{e(x)}</span></li>' for x in p.get("features") or [])
        tag = f'<span class="rec">{e(s["badge"])}</span>' if (rec and s.get("badge")) else ""
        cta = button({"label": p.get("cta", "Choose " + p.get("name", "")), "primary": rec}, cls="btn-w")
        price = (f'<span class="price">{e(p.get("price", ""))}</span>'
                 f'<span class="per">{e(p.get("period", ""))}</span>')
        if yearly:                       # both prices are there; the switch shows one (no motion: a price is data)
            y = p.get("yearly") or p.get("price", "")
            y, yp = (y.get("price", ""), y.get("period")) if isinstance(y, dict) else (y, None)
            yp = yp or p.get("yearly_period") or (p.get("period") if not p.get("yearly") else "per year")
            price = (f'<span class="pm">{price}</span><span class="py"><span class="price">{e(y)}</span>'
                     f'<span class="per">{e(yp or "")}</span></span>')
        cards.append(f'<section class="plan{" rec" if rec else ""}"><div class="plan-h"><div class="nm">'
                     f'<h2>{e(p.get("name", ""))}</h2>{tag}</div>{opt(p, "text", "p", "pt")}</div>'
                     f'<div class="pr">{price}</div>'
                     f'<div class="pcta">{cta}</div><ul class="feat">{feats}</ul></section>')
    seg = ""
    if b:
        seg = ('<div class="seg" role="group" aria-label="Billing">' + "".join(
            f'<button type="button" aria-pressed="{"true" if i == on else "false"}">{e(x)}</button>'
            for i, x in enumerate(b)) + '</div>')
    kick = f'<p class="kick">{e(s["kicker"])}</p>' if s.get("kicker") else ""
    head = (f'<header class="phead"><div>{kick}<h1 class="disp">{e(s["title"])}</h1>'
            f'{opt(s, "subtitle", "p", "lead")}</div>{seg}</header>')
    note = f'<p class="mnote">{e(s["note"])}</p>' if s.get("note") else ""
    faq = ""
    if s.get("faq"):
        qs = items(s, "faq", 2, 8, "the pricing page's questions")
        for i, x in enumerate(qs):
            if not isinstance(x, dict) or not x.get("q") or not x.get("a"):
                raise SpecError(f"question {i + 1} of the pricing page needs q (the question) and a (the answer)")
        faq = (f'<section class="faq"><h2>{e(s.get("faq_title", "Questions"))}</h2><dl>'
               + "".join(f'<div><dt>{e(x["q"])}</dt><dd>{e(x["a"])}</dd></div>' for x in qs) + "</dl></section>")
    script = ("<script>{const p=document.querySelector('.plans'),bs=document.querySelectorAll('.phead .seg button');"
              "bs.forEach((x,i)=>x.addEventListener('click',()=>{bs.forEach((y,j)=>y.setAttribute('aria-pressed',"
              "String(i===j)));p.classList.toggle('yr',i===1)}))}</script>") if yearly else ""
    return (f'<div class="site">{site_nav(c)}<main id="main">{head}<div class="plans{" yr" if yearly and on == 1 else ""}"'
            f' style="--n:{len(plans)}">{"".join(cards)}</div>{note}{faq}</main>{site_foot(c)}</div>{script}')


def photo_card(s: dict) -> str:
    """A small card on the hero photo saying the one fact to act on (a trip, its days, its price). It sits in the
    lower corner away from the photo's subject (its focus), or the upper one when the subject is low; on a phone
    it sits under the photo, joined to it, so it covers nothing. Closes the photo's figure."""
    card, img = s["card"], s["image"]
    if not isinstance(card, dict) or not card.get("text"):
        raise SpecError("the landing page's card: give {text} (and a label), such as {\"label\": \"Glacier "
                        "Circuit, 5 days\", \"text\": \"From €1,290 with huts, meals and the guide\"}")
    if len(str(card["text"])) > 90 or len(str(card.get("label") or "")) > 40:
        raise SpecError("the landing page's card covers part of the photo: keep its text to 90 characters and its "
                        "label to 40")
    fx, fy = (img.get("focus") or (0.5, 0.5)) if isinstance(img, dict) else (0.5, 0.5)
    at = ("l" if fx >= 0.5 else "r") + (" t" if fy > 0.7 else "")
    lbl = f'<p class="lbl">{e(card["label"])}</p>' if card.get("label") else ""
    return f'<div class="pcard {at} rv" style="--d:4">{lbl}<p>{e(card["text"])}</p></div></figure>'


def landing(s: dict, c: UCtx) -> str:
    """A stacked hero, the product itself in a plain frame (a hairline, a radius, a soft shadow: no browser dots or
    phone bezel; on a phone the desktop screen runs off the right edge), features under hairlines with plain icons,
    and a closing call on the page, not in a coloured banner."""
    need(s, "landing", "title")
    kick = f'<p class="kick">{e(s["kicker"])}</p>' if s.get("kicker") else ""
    cta = ""
    if s.get("cta") or s.get("cta2"):
        cta = ('<div class="cta">' + (f'<a href="#" class="btn btn-p btn-l">{e(s["cta"])}</a>' if s.get("cta") else "")
               + (f'<a href="#" class="btn btn-q btn-l go">{e(s["cta2"])}{icon("arrow-right", 16)}</a>'
                  if s.get("cta2") else "") + '</div>')
    note = f'<p class="note">{e(s["note"])}</p>' if s.get("note") else ""
    sub = f'<p class="lead">{e(s["subtitle"])}</p>' if s.get("subtitle") else ""
    rv = lambda d: f' rv" style="--d:{d}'                                    # noqa: E731  (an entrance, d-th in turn)
    kick = kick.replace('class="kick"', f'class="kick{rv(0)}"')
    sub = sub.replace('class="lead"', f'class="lead{rv(2)}"')
    cta = cta.replace('class="cta"', f'class="cta{rv(3)}"', 1)
    note = note.replace('class="note"', f'class="note{rv(4)}"')
    copy = f'{kick}<h1 class="disp{rv(1)}">{e(s["title"])}</h1>{sub}{cta}{note}'
    card = s.get("card")
    if card is not None and not s.get("image"):
        raise SpecError("the landing page's card sits on its photo: give image too")
    if s.get("image"):
        pic = c.photo(s["image"], "the landing page's image").replace('class="pic"', f'class="pic{rv(2)}"')
        if card is not None:
            pic = pic.replace('class="pic', 'class="pic has-card', 1).replace("</figure>", photo_card(s), 1)
        hero = f'<section class="hero has-pic"><div class="copy">{copy}</div>{pic}</section>'
    else:
        hero = f'<section class="hero">{copy}</section>'
    shot = ""
    pv = s.get("preview")
    if pv:
        if pv in c.failed:
            raise Upstream(pv)
        if pv not in c.others:
            raise SpecError(f"the landing page's preview '{pv}' is not a screen built before it; list it earlier "
                            f"in ui.screens (screens: {', '.join(c.others) or 'none'})")
        src = e(c.others[pv].replace(f"<script>{REVEAL}</script>", ""))    # the preview stays still
        # the desktop screen in a wide frame; on a phone, the same screen as the phone shows it, in a narrow one
        shot = (f'<div class="shot rv" style="--d:4" aria-hidden="true">'
                f'<div class="frame d"><div class="view"><iframe title="" tabindex="-1" width="1440" height="900" '
                f'srcdoc="{src}"></iframe></div></div>'
                f'<div class="frame m"><div class="view"><iframe title="" tabindex="-1" width="390" height="844" '
                f'srcdoc="{src}"></iframe></div></div></div>')
    feats = ""
    if s.get("features"):
        fs = items(s, "features", 2, 4, "the landing page's features")
        feats = (f'<section class="feats" style="--n:{len(fs)}">'
                 + "".join(f'<div class="rv" style="--d:{i}">{ico(x.get("icon", "bolt"), 20, "a feature")}'
                           f'<h3>{e(x.get("title", ""))}</h3><p>{e(x.get("text", ""))}</p></div>' for i, x in enumerate(fs))
                 + "</section>")
    steps = ""
    if s.get("steps"):
        sts = items(s, "steps", 2, 5, "the landing page's steps")
        for i, x in enumerate(sts):
            if not isinstance(x, dict) or not x.get("title"):
                raise SpecError(f"step {i + 1} of the landing page needs a title")
        h = f'<h2>{e(s["steps_title"])}</h2>' if s.get("steps_title") else ""
        steps = (f'<section class="howto">{h}<ol style="--n:{len(sts)}">'
                 + "".join(f'<li class="rv" style="--d:{i}"><span class="no" aria-hidden="true">{i + 1}</span><div>'
                           f'<h3>{e(x["title"])}</h3>{opt(x, "text")}</div></li>' for i, x in enumerate(sts))
                 + "</ol></section>")
    team = ""
    if s.get("team"):
        tm = items(s, "team", 2, 8, "the landing page's team")
        for i, x in enumerate(tm):
            if not isinstance(x, dict) or not x.get("name"):
                raise SpecError(f"person {i + 1} in the landing page's team needs a name")
        pics = [bool(x.get("image")) for x in tm]
        if any(pics) and not all(pics):
            raise SpecError("the landing page's team takes a photo for everyone or for no one (a mix looks like "
                            "someone is missing)")
        h = f'<h2>{e(s["team_title"])}</h2>' if s.get("team_title") else ""

        def person(i, x):
            face = (c.photo({"src": x["image"], "alt": "", "focus": [0.5, 0.3]} if isinstance(x["image"], str)
                            else x["image"],
                            f"the team's photo of {x['name']}", 800) if pics[0]
                    else f'<span class="av xl" aria-hidden="true">{e(initials(x["name"]))}</span>')
            return (f'<li class="rv" style="--d:{i}">{face}<h3>{e(x["name"])}</h3>{opt(x, "role", "p", "role")}'
                    f'{opt(x, "text", "p", "bio")}</li>')
        team = (f'<section class="team{" pics" if pics[0] else ""}">{h}<ul style="--n:{min(len(tm), 4)}">'
                + "".join(person(i, x) for i, x in enumerate(tm)) + "</ul></section>")
    story = ""
    if s.get("story"):
        rows = items(s, "story", 1, 3, "the landing page's story")
        for i, r in enumerate(rows):
            if not isinstance(r, dict) or not r.get("title") or not r.get("image"):
                raise SpecError(f"story {i + 1} of the landing page needs a title and an image")
        story = ('<section class="story">' + "".join(
            f'<div class="chap rv">{c.photo(r["image"], f"story {i + 1} of the landing page")}<div class="txt">'
            f'{opt(r, "kicker", "p", "kick")}<h2>{e(r["title"])}</h2>{opt(r, "text")}</div></div>'
            for i, r in enumerate(rows)) + "</section>")
    proof = ""
    if s.get("proof"):
        pr = s["proof"]
        if not isinstance(pr, dict) or not (pr.get("stats") or pr.get("quote")):
            raise SpecError("the landing page's proof takes stats (1-4 of {value, label}), a quote "
                            "{text, name, role, image}, or both")
        figs = ""
        if pr.get("stats"):
            st = items(pr, "stats", 1, 4, "the landing page's proof stats")
            # a figure in words ("Same week") takes a row of its own on a phone instead of squeezing its neighbour
            figs = (f'<div class="figs" style="--n:{len(st)}">' + "".join(
                f'<div class="rv{" wide" if len(str(x.get("value", ""))) > 7 else ""}" style="--d:{i}">'
                f'<p class="v">{e(x.get("value", ""))}</p>{opt(x, "label", "p", "l")}</div>'
                for i, x in enumerate(st)) + "</div>")
        say = ""
        if pr.get("quote"):
            q = pr["quote"] if isinstance(pr["quote"], dict) else {"text": pr["quote"]}
            if not q.get("text"):
                raise SpecError("the landing page's proof quote needs its text")
            t = q["text"].strip()
            t = t if t[:1] in "\u201c\"" else f"\u201c{t}\u201d"
            who = (f'<figcaption>{avatar(c, q) if q.get("name") else ""}<span><b>{e(q.get("name", ""))}</b>'
                   + (f' {e(q["role"])}' if q.get("role") else "") + "</span></figcaption>") if q.get("name") else ""
            say = f'<figure class="say rv"><blockquote>{e(t)}</blockquote>{who}</figure>'
        # both: the quote large on the left, the figures in a column beside it; else one alone across the page
        proof = (f'<section class="proof both">{say}{figs}</section>' if figs and say
                 else f'<section class="proof">{figs}{say}</section>')
    close = ""
    if s.get("close"):
        cl = s["close"]
        close = (f'<section class="close rv"><div><h2>{e(cl.get("title", ""))}</h2>'
                 f'{opt(cl, "text", "p")}</div><div class="cta">'
                 f'<a href="#" class="btn btn-p btn-l">{e(cl.get("cta", s.get("cta", "Get started")))}</a>'
                 + (f'<a href="#" class="btn btn-s btn-l">{e(cl["cta2"])}</a>' if cl.get("cta2") else "")
                 + '</div></section>')
    script = ("<script>for(const v of document.querySelectorAll('.view')){const f=v.querySelector('iframe');"
              "const w=+f.getAttribute('width'),h=+f.getAttribute('height');f.style.width=w+'px';f.style.height=h+'px';"
              "const fit=()=>f.style.transform=`scale(${v.clientWidth/w})`;new ResizeObserver(fit).observe(v);fit()}"
              "</script>") if pv else ""
    return (f'<div class="site">{site_nav(c)}<main id="main">{hero}{shot}{feats}{steps}{story}{team}{proof}{close}</main>'
            f'{site_foot(c)}</div>{script}')


APP_LAYOUTS = ("dashboard", "table", "detail", "form", "settings", "empty", "onboarding")   # inside the app's shell
SCREENS = {"dashboard": dashboard, "table": table_screen, "detail": detail, "form": form, "settings": settings,
           "empty": empty, "onboarding": onboarding, "signin": signin, "pricing": pricing, "landing": landing}

FIELDS = {
    "dashboard": "title*, subtitle, actions, stats (up to 4 of {label, value, change, compare, invert}), chart "
                 "{title, kind: line | column, categories, series (1-2 of {name, values}), highlight (a column's category; "
                 "default the last), format}, list {title, "
                 "items: {label, value, share}}, table {title, columns, rows, link}",
    "table": "title*, table* {columns, rows, status, people}, count, tabs, tab, search, filter, pagination, actions",
    "detail": "title*, back, status, subtitle, actions, fields [{label, value}], fields_title, items {title, columns, "
              "rows, totals}, activity [{text, time}], activity_title (default Activity), people [{name, role, image}], "
              "people_title (default People)",
    "form": "title*, sections* [{title, text, fields [{label*, type: text | email | password | number | select | "
            "textarea | toggle | choice | check, value, placeholder, options, hint, error, half}]}], submit, cancel",
    "settings": "title*, sections* [{title, text, danger, rows [{label, text, control: toggle | select | button | "
                "text, value, options}]}], tabs, tab, actions (Save changes, top right)",
    "empty": "title*, heading*, text (one line on why), cta (the one button), cta2 (a second way in, as a link), "
             "icon, columns (2-8: the table's headings, shown empty), ideas (1-3 of {icon, title, text}, a quiet "
             "list), ideas_title",
    "onboarding": "title*, steps* (2-7 of {title, text, done, action}), subtitle, progress_note",
    "signin": "title*, subtitle, providers, fields, submit, forgot (the password field's link; \"\" for none), "
              "remember, footer, footer_link, "
              "panel {title, text} (a plain field beside the form; without it, one calm column)",
    "pricing": "title*, plans* (2-4 of {name, price, period, yearly, yearly_period, text, features, cta}), highlight "
               "(the recommended plan's index), badge (its one word or two), kicker, subtitle, billing (two labels; "
               "with yearly prices the switch works), billing_on (a label or its index), note, faq (2-8 of {q, a}), "
               "faq_title",
    "landing": "title*, kicker, subtitle, cta, cta2, note, image (a photo beside the headline), card {label, text*} "
               "(on the photo: the one fact to act on), preview (an earlier screen's name), features (2-4 of {icon, title, text}), steps (2-5 of {title*, text}: numbered), "
               "steps_title, story (1-3 of {title*, image*, text, kicker}: a photo beside a short paragraph), team (2-8 "
               "of {name*, role, image, text}: photos for all or none), team_title, proof {stats (1-4 of {value, "
               "label}), quote {text, name, role, image}}, close {title, text, cta, cta2}",
}
# Every field each layout reads, so a misspelt or invented one is a spec error, not words that silently vanish.
# Nested objects are checked too where a typo is likely: a plan, the proof, the close, the sign-in panel.
_HEAD = {"layout", "name", "nav", "title", "subtitle", "back", "actions"}
KNOWN = {
    "dashboard": _HEAD | {"stats", "chart", "list", "table"},
    "table": _HEAD | {"table", "count", "tabs", "tab", "search", "filter", "pagination"},
    "detail": _HEAD | {"status", "fields", "fields_title", "items", "activity", "activity_title", "people",
                       "people_title"},
    "form": _HEAD | {"sections", "submit", "cancel"},
    "settings": _HEAD | {"sections", "tabs", "tab"},
    "empty": _HEAD | {"heading", "text", "cta", "cta2", "icon", "columns", "ideas", "ideas_title"},
    "onboarding": _HEAD | {"steps", "progress_note"},
    "signin": {"layout", "name", "title", "subtitle", "providers", "fields", "submit", "forgot", "remember",
               "footer", "footer_link", "panel"},
    "pricing": {"layout", "name", "title", "plans", "highlight", "badge", "kicker", "subtitle", "billing",
                "billing_on", "note", "faq", "faq_title"},
    "landing": {"layout", "name", "title", "kicker", "subtitle", "cta", "cta2", "note", "image", "card", "preview",
                "features", "steps", "steps_title", "story", "team", "team_title", "proof", "close"},
}
KNOWN_IN = {
    ("pricing", "plans"): {"name", "price", "period", "yearly", "yearly_period", "text", "features", "cta"},
    ("pricing", "faq"): {"q", "a"},
    ("landing", "proof"): {"stats", "quote"},
    ("landing", "close"): {"title", "text", "cta", "cta2"},
    ("landing", "steps"): {"title", "text"},
    ("landing", "team"): {"name", "role", "image", "text"},
    ("landing", "card"): {"label", "text"},
    ("signin", "panel"): {"title", "text"},
}


def _unknown(got, allowed: set, where: str):
    bad = [k for k in got if k not in allowed]
    if bad:
        k = bad[0]
        near = difflib.get_close_matches(k, sorted(allowed), 1, 0.6)
        hint = f"; did you mean '{near[0]}'?" if near else f"; it takes: {', '.join(sorted(allowed - {'layout'}))}"
        raise SpecError(f"{where} has no field '{k}'{hint}")


def known_fields(s: dict, lay: str):
    _unknown(s, KNOWN[lay], f"the {lay} layout")
    for (l_, key), allowed in KNOWN_IN.items():
        if l_ != lay or key not in s:
            continue
        v = s[key]
        for i, x in enumerate(v if isinstance(v, list) else [v]):
            if isinstance(x, dict):
                _unknown(x, allowed, f"the {lay} layout's {key}" + (f" {i + 1}" if isinstance(v, list) else ""))


APP_FIELDS = ("ui.app: name*, nav* (2-9 of a label or {label, icon, count}), nav_bottom, user {name, email, image}, "
              f"search, mark ({' | '.join(MARKS)} | none; default one from the name), logo (a picture instead); "
              "ui.site (for signin, pricing, landing): links, signin, cta, footer, footer_links")


# ---------------------------------------------------------------------------------------------------------
# build


# Sections settle in as they come into view (once, 0.8 s, a short rise): only when the reader hasn't asked for less
# motion, and only once the script runs, so a page without it shows everything at once.
REVEAL = ("if(matchMedia('(prefers-reduced-motion: no-preference)').matches&&'IntersectionObserver'in window){"
          "document.documentElement.classList.add('motion');addEventListener('DOMContentLoaded',()=>{"
          "const io=new IntersectionObserver(es=>{for(const x of es)if(x.isIntersecting){x.target.classList.add('in');"
          "io.unobserve(x.target)}},{rootMargin:'0px 0px -6% 0px'});for(const el of document.querySelectorAll('.rv'))"
          "io.observe(el)})}")


@dataclass
class Screen:
    name: str
    layout: str
    html: str
    title: str
    faces: list


_TEXT = re.compile(r">([^<]+)<")
_UNIT = re.compile(r"(?<=\d) (?=[^\W\d_])")
_SCRIPT = re.compile(r"(<script\b.*?</script>)", re.S)


def keep_units(body: str) -> str:
    """A number stays on the line of the word after it ("52 seconds", "£12 a month", "18 Dec"): a no-break space
    in the text a reader sees, never in a script or an attribute."""
    parts = _SCRIPT.split(body)
    return "".join(p if i % 2 else _TEXT.sub(lambda m: ">" + _UNIT.sub("\u00a0", m.group(1)) + "<", p)
                   for i, p in enumerate(parts))


def document(c: UCtx, title: str, body: str, lang: str) -> str:
    f = c.f
    body = keep_units(body)
    return (f'<!doctype html><html lang="{e(lang)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            f'<title>{e(title)}</title><meta name="theme-color" content="{c.k["bg"]}">'
            f'<link rel="preconnect" href="https://fonts.googleapis.com">'
            f'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link rel="stylesheet" href="{e(U.fonts_url(f))}">'
            + (f"<script>{REVEAL}</script>" if 'class="rv' in body or ' rv"' in body or ' en e' in body else "")
            + f'<style>{U.root_css(c.theme, c.radius)}'
            f'{U.CSS}</style></head><body>{body}</body></html>')


def screen_name(s: dict, i: int, seen: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", str(s.get("name") or s.get("layout") or f"screen{i + 1}").lower()).strip("-")
    n, k = base, 2
    while n in seen:
        n, k = f"{base}-{k}", k + 1
    seen.add(n)
    return n


def build_screens(spec: dict, base_dir: Path) -> tuple[list[Screen], Theme | None, list[str]]:
    spec = smart_spec(spec)
    ui = spec.get("ui")
    if not isinstance(ui, dict):
        return [], None, ["'ui' must be an object: app, site and screens (see `showpiece screens`)"]
    th = spec.get("theme") or {}
    try:
        theme = Theme(palette=th.get("palette", "paper"), type=th.get("type", "modern"), accent=th.get("accent"))
    except ValueError as ex:
        return [], None, [str(ex)]
    screens = ui.get("screens")
    if not isinstance(screens, list) or not screens:
        return [], theme, ["ui.screens: list the screens, each a layout and its fields"]
    app, site = dict(ui.get("app") or {}), ui.get("site") or {}
    for k in ("name", "mark", "logo"):          # a site without an app names itself
        if k not in app and site.get(k):
            app[k] = site[k]
    c = UCtx(theme, base_dir, app, site, U.colors(theme), U.fonts(theme))
    c.radius = th.get("radius", "soft")
    if c.radius not in U.RADII:
        return [], theme, [f"theme.radius: '{c.radius}'; choose one of: {', '.join(U.RADII)}"]
    # the shared navigation and mark are checked once, not once per screen that shows them
    try:
        mark_of(c)
        if any(isinstance(s, dict) and s.get("layout") in APP_LAYOUTS for s in screens):
            nav_items(c.app)
    except SpecError as ex:
        return [], theme, [str(ex)]
    out, problems, seen = [], [], set()
    for i, s in enumerate(screens):
        lay = s.get("layout") if isinstance(s, dict) else None
        name = screen_name(s if isinstance(s, dict) else {}, i, seen)
        if lay not in SCREENS:
            problems.append(f"screen {i + 1}: unknown layout '{lay}'; choose one of: {', '.join(SCREENS)}")
            c.failed.add(name)
            continue
        c.screen = s
        try:
            known_fields(s, lay)
            body = SCREENS[lay](s, c)
        except Upstream:
            c.failed.add(name)
            continue
        except SpecError as ex:
            problems.append(f"screen {i + 1} ({name}): {ex}")
            c.failed.add(name)
            continue
        except (TypeError, KeyError, AttributeError, IndexError, ValueError) as ex:
            problems.append(f"screen {i + 1} ({name}, {lay}): a field has the wrong shape ({type(ex).__name__}: "
                            f"{ex}); see `showpiece screens`")
            c.failed.add(name)
            continue
        app_name = c.app.get("name", "")
        title = f"{s.get('title', '')} · {app_name}" if app_name and lay not in ("landing",) else s.get("title", "")
        html = document(c, title, body, spec.get("lang", "en"))
        c.others[name] = html
        out.append(Screen(name, lay, html, s.get("title", ""), []))
    return out, theme, problems


# ---------------------------------------------------------------------------------------------------------
# looking at it: each screen in a frame of the device's width (Chrome won't open a window narrower than ~500 px)


QA = r"""
(async () => {
  const f = document.getElementById('s');
  // the frame starts on a blank page; wait for the screen itself (the frame marks it loaded)
  for (let k = 0; k < 400 && !(window.loaded && f.contentDocument.body && f.contentDocument.body.childElementCount); k++)
    await new Promise(r => setTimeout(r, 50));
  const d = f.contentDocument, w = f.contentWindow;
  d.documentElement.classList.remove('motion');      // measure the settled page, every section in place
  await d.fonts.ready;
  for (const fr of d.querySelectorAll('iframe')) { try { await fr.contentDocument.fonts.ready } catch (e) {} }
  await new Promise(r => setTimeout(r, 400));
  const res = {width: w.innerWidth, height: Math.ceil(d.documentElement.scrollHeight), items: [], faces: []};
  const add = (level, msg) => { if (!res.items.some(x => x.msg === msg)) res.items.push({level, msg}) };
  const phone = w.innerWidth < 760;
  const shown = el => { for (let n = el; n && n !== d.documentElement; n = n.parentElement) {
      const cs = w.getComputedStyle(n); if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return false }
    const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2 };   // .vh labels are 1px
  const say = el => { const t = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.tagName).trim().replace(/\s+/g, ' ');
    return t.length > 40 ? t.slice(0, 38) + '…' : t };
  const rgb = s => { const m = s.match(/[\d.]+/g).map(Number); return {r: m[0], g: m[1], b: m[2], a: m.length > 3 ? m[3] : 1} };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b) };
  const over = (top, under) => ({r: top.r * top.a + under.r * (1 - top.a), g: top.g * top.a + under.g * (1 - top.a), b: top.b * top.a + under.b * (1 - top.a), a: 1});
  const bgOf = el => { const layers = []; for (let n = el; n; n = n.parentElement) { const cs = w.getComputedStyle(n);
      if (cs.backgroundImage !== 'none' && !cs.backgroundImage.startsWith('linear-gradient') && !cs.backgroundImage.startsWith('repeating')) return null;
      const c = rgb(cs.backgroundColor); if (c.a > 0) { layers.push(c); if (c.a >= 1) break } }
    let c = {r: 255, g: 255, b: 255, a: 1}; for (const l of layers.reverse()) c = over(l, c); return c };
  if (d.documentElement.scrollWidth > w.innerWidth + 1)
    add('FAIL', `the page scrolls sideways: it is ${d.documentElement.scrollWidth}px wide in a ${w.innerWidth}px window`);
  const texts = [], faces = new Set();
  const walk = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walk.nextNode());) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (!el || el.closest('svg,script,style,option,iframe') || !shown(el)) continue;
    const cs = w.getComputedStyle(el), size = parseFloat(cs.fontSize), wt = +cs.fontWeight;
    faces.add(cs.fontFamily.split(',')[0].replace(/["']/g, '').trim() + '|' + wt);
    const what = say(el);
    if (size < 12 && !el.closest('.sub-ok')) add('FAIL', `"${what}" is ${size}px: nothing in a UI goes under 12px`);
    const bg = bgOf(el);
    if (bg) { const fg = over(rgb(cs.color), bg); const a = lum(fg), b = lum(bg);
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      const big = size >= 24 || (size >= 18.66 && wt >= 700); const want = big ? 3 : 4.5;
      if (ratio < want - 0.01) add('FAIL', `"${what}" has ${ratio.toFixed(2)}:1 contrast; it needs ${want}:1`) }
    for (let a = el, k = 0; a && k < 4; a = a.parentElement, k++) {
      const s = w.getComputedStyle(a);
      if ((s.overflowX !== 'visible' || s.overflowY !== 'visible') && (a.scrollWidth > a.clientWidth + 1 || (s.overflowY !== 'visible' && s.overflowY !== 'auto' && a.scrollHeight > a.clientHeight + 1))) {
        // one line with an ellipsis is cut short only sideways: a tall face's metrics can overhang its line box
        if (s.textOverflow === 'ellipsis' && a === el) { if (a.scrollWidth > a.clientWidth + 1) add('WARN', `"${what}" is cut short with … at this width`) }
        else if (s.overflowX !== 'auto' && s.overflowX !== 'scroll') add('FAIL', `"${what}" is cut off by its box`);
        break } }
    const range = d.createRange(); range.selectNodeContents(n);
    // a fixed or sticky bar floats over content that scrolls under it: that is not text lying on text
    let pinned = false; for (let a = el; a && a !== d.body; a = a.parentElement) { const p = w.getComputedStyle(a).position; if (p === 'fixed' || p === 'sticky') { pinned = true; break } }
    if (!pinned) for (const r of range.getClientRects()) if (r.width > 1 && r.height > 1) texts.push({r, el, what});
  }
  for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j]; if (a.el === b.el || a.el.contains(b.el) || b.el.contains(a.el)) continue;
    const x = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), y = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
    if (x > 2 && y > 2) add('FAIL', `"${a.what}" lies on "${b.what}"`) }
  if (phone) for (const el of d.querySelectorAll('a,button,input,select,textarea,[role=switch],[role=tab]')) {
    if (!shown(el) || el.closest('p') || el.type === 'checkbox') continue;
    const r = el.getBoundingClientRect();
    if (r.height < 44 - 0.5 || r.width < 44 - 0.5) add('FAIL', `"${say(el)}" is ${Math.round(r.width)}x${Math.round(r.height)}px: a phone target needs 44x44`) }
  // a select or a field shows its value in a box of its own: the walk above never sees that text, so measure it
  const pen = d.createElement('canvas').getContext('2d');
  for (const el of d.querySelectorAll('select,input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=search])')) {
    if (!shown(el)) continue;
    const t = el.tagName === 'SELECT' ? (el.options[el.selectedIndex] || {}).text || '' : el.value;
    if (!t) continue;
    const cs = w.getComputedStyle(el); pen.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    if (pen.measureText(t).width > room + 1) add('FAIL', `"${t.length > 40 ? t.slice(0, 38) + '…' : t}" doesn't fit its ${el.tagName === 'SELECT' ? 'menu' : 'field'}: the end is cut off`) }
  for (const img of d.querySelectorAll('img')) if (!img.hasAttribute('alt')) add('FAIL', 'a picture has no alt text');
  for (const el of d.querySelectorAll('input:not([type=hidden]),select,textarea')) {
    const ok = el.labels && el.labels.length || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby');
    if (!ok) add('FAIL', `a field ("${say(el)}") has no label`) }
  for (const el of d.querySelectorAll('button,a')) if (shown(el) && !(el.innerText.trim() || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')))
    add('FAIL', 'a button or link has no name (screen readers say nothing)');
  const loaded = [...d.fonts].filter(f => f.status === 'loaded');
  for (const fw of faces) { const [fam, wt] = fw.split('|');
    const ok = loaded.some(f => f.family.replace(/["']/g, '') === fam && (() => { const p = f.weight.split(' ').map(Number); return p.length > 1 ? (+wt >= p[0] && +wt <= p[1]) : Math.abs(p[0] - +wt) < 1 })());
    res.faces.push([fam, +wt, ok]) }
  const s = document.createElement('script'); s.type = 'application/json'; s.id = 'qa-result';
  s.textContent = JSON.stringify(res); document.body.append(s);
})();
"""


def frame_page(html: str, w: int, h: int, qa: bool) -> str:
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;overflow:hidden;'
            f'background:#fff}}iframe{{display:block;border:0;width:{w}px;height:{h}px}}</style></head><body>'
            # pictures and the check show the settled page: the entrance (REVEAL) is switched off once it loads
            f'<iframe id="s" onload="window.loaded=true;try{{this.contentDocument.documentElement.classList.remove(\'motion\')}}'
            f'catch(e){{}}" srcdoc="{escape(html, quote=True)}"></iframe>'
            + (f"<script>{QA}</script>" if qa else "") + "</body></html>")


def look(chrome: str, sc: Screen, device: str, work: Path, png: Path | None) -> dict:
    """The browser check at one device width, then (if asked) the PNG of the whole screen at 2x."""
    from PIL import Image
    from .check import _chrome
    w, h = DEVICES[device]
    work.mkdir(parents=True, exist_ok=True)
    qa_page = work / f"{sc.name}-{device}-qa.html"
    qa_page.write_text(frame_page(sc.html, w, h, True), encoding="utf-8")
    dom = _chrome(chrome, ["--virtual-time-budget=20000", f"--window-size={max(w, 600)},{h + 160}", "--dump-dom",
                           qa_page.resolve().as_uri()]).stdout
    m = re.search(r'<script type="application/json" id="qa-result">(.*?)</script>', dom, re.S)
    if not m:
        return {"error": "the page did not report (it may not have finished loading)"}
    res = json.loads(m.group(1))
    res["pngs"] = []
    if png:
        # the first screen as the device shows it (fixed bars in place), and the whole page if it is longer
        for tall, out in ((h, png), (res["height"], png.with_name(png.stem + "-full.png"))):
            if out != png and tall <= h + 1:
                out.unlink(missing_ok=True)
                break
            shot = work / f"{sc.name}-{device}-shot.html"
            shot.write_text(frame_page(sc.html, w, tall, False), encoding="utf-8")
            raw = work / f"{sc.name}-{device}-raw.png"
            raw.unlink(missing_ok=True)
            # headless Chrome's page area is ~96 px shorter than the window it is given: ask for more and crop
            _chrome(chrome, ["--virtual-time-budget=20000", "--force-device-scale-factor=2", "--hide-scrollbars",
                             f"--window-size={max(w, 600)},{tall + 160}", f"--screenshot={raw.resolve()}",
                             shot.resolve().as_uri()])
            if not raw.exists():
                res["items"].append({"level": "FAIL", "msg": "Chrome made no picture"})
                break
            with Image.open(raw) as im:
                im.crop((0, 0, w * 2, tall * 2)).save(out, optimize=True)
            raw.unlink()
            res["pngs"].append(out)
    return res


def contact_sheet(rows: list[tuple[str, Path | None, Path | None]], out: Path, h: int = 520) -> Path:
    """Each screen's desktop and phone pictures side by side, the first screenful of each."""
    from PIL import Image, ImageDraw
    tiles = []
    for label, desk, ph in rows:
        ims = []
        for p, (dw, dh) in ((desk, DEVICES["desktop"]), (ph, DEVICES["phone"])):
            if p and p.exists():
                with Image.open(p) as im:
                    im = im.convert("RGB").crop((0, 0, im.width, min(im.height, dh * 2)))
                    ims.append(im.resize((round(im.width * h / (dh * 2)), round(im.height * h / (dh * 2))),
                                         Image.LANCZOS))
        tiles.append((label, ims))
    gap = 24
    tw = max(sum(i.width for i in ims) + gap * (len(ims) - 1) for _, ims in tiles)
    cols = 2
    rows_n = -(-len(tiles) // cols)
    sheet = Image.new("RGB", (gap + cols * (tw + gap), gap + rows_n * (h + 22 + gap)), "#d9d9d6")
    dr = ImageDraw.Draw(sheet)
    for k, (label, ims) in enumerate(tiles):
        x = gap + (k % cols) * (tw + gap)
        y = gap + (k // cols) * (h + 22 + gap)
        dr.text((x, y), label, fill="#333333")
        for im in ims:
            sheet.paste(im, (x, y + 22))
            x += im.width + gap
    sheet.save(out)
    return out
