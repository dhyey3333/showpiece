"""Checks a built deck before anyone sees it. Two passes:

1. static (always, no browser): text off the safe area, text boxes that overlap, text too small, contrast of
   every text box against whatever is under it (solid fills, and photos sampled pixel by pixel through any scrim),
   words per slide, and a deck that runs too long on one layout or without a visual;
2. browser (needs Chrome or Edge): the HTML is opened headless with its real fonts, every text box is measured
   for overflow, and a contact sheet of all slides is saved for the agent to look at.

FAIL items must be fixed. WARN items are judgement calls the report should mention."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageOps

from .scene import Chart, Ellipse, Image, Rect, Slide, Table, Text
from .svgchart import named_in, needs_highlight
from .text import MARK, ink, plain
from .theme import contrast, hex_rgb, rgb_hex

SAFE = 20.0          # pt from the slide edge that text must keep clear of
WORDS_WARN = 60      # words of slide text (tables and notes excluded) before a slide reads as a document


def _overlap(a, b) -> float:
    ax0, ay0, ax1, ay1 = a.box
    bx0, by0, bx1, by1 = b.box
    w, h = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    return w * h if w > 0 and h > 0 else 0.0


def _image_color(im: Image, region) -> str:
    """Average colour of the part of the photo under `region` (pt), after the same cover-crop the renderers use."""
    x0, y0, x1, y1 = region
    with PILImage.open(im.src) as src:
        src = ImageOps.exif_transpose(src).convert("RGB")
        pw, ph = src.size
        ri, rb = pw / ph, im.w / im.h
        fx, fy = im.focus
        if ri > rb:   # cropped left/right
            vis_w = ph * rb
            left = min(max(fx * pw - vis_w / 2, 0), pw - vis_w)
            sx, sy, scale = left, 0.0, vis_w / im.w
        else:
            vis_h = pw / rb
            top = min(max(fy * ph - vis_h / 2, 0), ph - vis_h)
            sx, sy, scale = 0.0, top, vis_h / im.h
        crop = (sx + (max(x0, im.x) - im.x) * scale, sy + (max(y0, im.y) - im.y) * scale,
                sx + (min(x1, im.x + im.w) - im.x) * scale, sy + (min(y1, im.y + im.h) - im.y) * scale)
        crop = tuple(int(round(v)) for v in crop)
        if crop[2] - crop[0] < 1 or crop[3] - crop[1] < 1:
            return "#808080"
        # The text must read on the lightest part under it, not just on the average: take the 85th percentile.
        small = src.crop(crop).resize((32, 32))
        px = sorted((small.getpixel((x, y)) for y in range(32) for x in range(32)), key=sum)
        p = px[int(len(px) * 0.85)]
        return rgb_hex(p)


def focus_point(im: Image) -> tuple[float, float]:
    """Where the photo's focus lands on the page (pt), after the same cover-crop the renderers use."""
    pw, ph = im.px if im.px and im.px[0] and im.px[1] else (im.w, im.h)
    fx, fy = im.focus
    rb = im.w / im.h
    if pw / ph > rb:                                    # cropped left/right
        vis_w = ph * rb
        left = min(max(fx * pw - vis_w / 2, 0), pw - vis_w)
        return im.x + (fx * pw - left) * im.w / vis_w, im.y + fy * im.h
    vis_h = pw / rb
    top = min(max(fy * ph - vis_h / 2, 0), ph - vis_h)
    return im.x + fx * im.w, im.y + (fy * ph - top) * im.h / vis_h


def covering(sl: Slide) -> list[tuple[str, str]]:
    """(text or rule, picture) pairs where words or a rule lie over the subject a spec marked with `focus`: words
    on a face or a line through the runner are legible and still wrong."""
    out = []
    for im in (s for s in sl.shapes if isinstance(s, Image) and s.subject):
        px, py = focus_point(im)
        r = 0.06 * min(im.w, im.h)                      # the subject is an area round its centre (a person, a face)
        for t in sl.shapes:
            if isinstance(t, Text):
                x0, y0, x1, y1 = inked(t)
            elif type(t).__name__ == "Line":
                x0, y0, x1, y1 = t.box
            else:
                continue
            if x0 - r < px < x1 + r and y0 - r < py < y1 + r:
                out.append((t.name, im.name))
    return out


def _blend(under: str, over: str, alpha: float) -> str:
    u, o = hex_rgb(under), hex_rgb(over)
    return rgb_hex([uu * (1 - alpha) + oo * alpha for uu, oo in zip(u, o)])


def _scrim_alpha(r: Rect, x: float, y: float) -> float:
    c1, a1, c2, a2, ang = r.gradient
    t = (x - r.x) / r.w if ang % 180 == 0 else (y - r.y) / r.h
    t = min(max(t, 0), 1)
    return a1 + (a2 - a1) * t


def background_under(sl: Slide, idx: int, t: Text) -> tuple[str, str]:
    """The colour behind text shape number idx: walk the shapes drawn before it, bottom to top."""
    bg, how = sl.bg, "slide"
    cx, cy = t.x + t.w / 2, t.y + t.h / 2
    for sh in sl.shapes[:idx]:
        if _overlap(sh, t) <= 0:
            continue
        if isinstance(sh, Image):
            # under the text, the lighter or darker extreme matters depending on the text colour
            bg, how = _image_color(sh, t.box), "photo"
        elif isinstance(sh, Rect):
            if sh.gradient:
                a = _scrim_alpha(sh, cx, t.y + t.h)  # judge at the text's weakest point (its bottom or edge)
                a = min(a, _scrim_alpha(sh, cx, t.y), _scrim_alpha(sh, t.x + t.w, cy))
                bg, how = _blend(bg, sh.gradient[0], a), how + "+scrim"
            elif sh.x <= cx <= sh.x + sh.w and sh.y <= cy <= sh.y + sh.h and sh.h > 8:
                bg = _blend(bg, sh.fill, sh.opacity)
                how = "panel"
        elif isinstance(sh, Ellipse):
            if sh.x <= cx <= sh.x + sh.w and sh.y <= cy <= sh.y + sh.h:
                bg, how = sh.fill, "shape"
    return bg, how


def inked(t: Text) -> tuple[float, float, float, float]:
    """The box the letters actually cover: big type at a tight line height draws above its box (text.ink)."""
    a, b = ink(t.style, max(1, round(t.h / t.style.lh)))
    return t.x, t.y - a, t.x + t.w, t.y + t.h + b


def _ink_overlap(a: Text, b: Text) -> float:
    ax0, ay0, ax1, ay1 = inked(a)
    bx0, by0, bx1, by1 = inked(b)
    w, h = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    return w * h if w > 0 and h > 0 else 0.0


def furniture(t: Text) -> bool:
    """Page number, footer and decorative marks (quote marks, step numbers, initials): not slide copy."""
    return t.name in ("page", "footer") or t.role == "mark"


def chart_without_highlight(ch: Chart, title: str) -> str:
    """A chart whose title doesn't say which part it is about, so nothing in it takes the accent."""
    several = len(ch.series) > 1
    noun = "line" if ch.kind == "line" else "series" if several else "slice" if ch.kind == "donut" else "bar"
    pool = [se.get("name") or "" for se in ch.series] if several else ch.categories
    hits = named_in(title, pool)
    why = f" (the title names {' and '.join(repr(pool[i]) for i in hits)})" if len(hits) > 1 else ""
    return (f"chart without highlight: say which {noun} the title is about{why}; set highlight to its name, or "
            f"leave every {noun} neutral on purpose")


def _group(name: str) -> str:
    """What a shape belongs to, from its name: "card1.bar" and "card1.value" are card 1; a chart's legend and
    takeaway belong to the chart."""
    g = name.split(".")[0]
    return "chart" if g in ("chart", "takeaway") or re.match(r"legend\d+$", g) else g


def accent_groups(sl: Slide, accents) -> list[str]:
    """The things on a slide drawn in the accent colours: text, marked words, bullet dots, fills, lines, chart
    series. Shapes of one item ("stat0.rule" and "stat0.value") count once."""
    acc = {a.upper() for a in accents}
    found = []
    for sh in sl.shapes:
        cols = []
        if isinstance(sh, Text):
            cols.append(sh.style.color)
            if MARK.search(sh.text) or sh.bullets:
                cols.append(sh.accent)
        elif isinstance(sh, Rect):
            cols += [sh.line] + ([] if sh.gradient else [sh.fill])
        elif isinstance(sh, Ellipse):
            cols += [sh.fill, sh.line]
        elif isinstance(sh, Chart):
            cols += list(sh.colors) + list(sh.point_colors or [])
        elif hasattr(sh, "color"):                                  # Line
            cols.append(sh.color)
        if any(c and c.upper() in acc for c in cols) and _group(sh.name) not in found:
            found.append(_group(sh.name))
    return found


def static(slides: list[Slide], W: float = 960.0, H: float = 540.0, rules: dict | None = None) -> list[dict]:
    """`rules` changes the limits for a poster (poster.rules()): its safe area (left, top, right, bottom margins),
    the smallest body text and the smallest text of all, the word limit, and a check that one thing is far bigger
    than everything else."""
    r = rules or {}
    sl_, st_, sr_, sb_ = r.get("safe", (SAFE, SAFE, SAFE, SAFE))
    body_min, any_min, words_max = r.get("body", 16), r.get("any", 11), r.get("words", WORDS_WARN)
    unit = r.get("unit", "slide")
    out = []

    def add(level, n, msg):
        out.append({"level": level, "slide": n, "msg": msg})

    for n, sl in enumerate(slides, 1):
        texts = [(i, s) for i, s in enumerate(sl.shapes) if isinstance(s, Text)]
        words = 0
        for i, t in texts:
            x0, y0, x1, y1 = inked(t)
            if not furniture(t) and (x0 < sl_ - 0.5 or y0 < st_ - 0.5 or x1 > W - sr_ + 0.5
                                                             or y1 > H - sb_ + 0.5):
                add("FAIL", n, f"text '{t.name}' runs into the {r.get('edge', 'slide edge')} "
                               f"({x0:.0f},{y0:.0f})-({x1:.0f},{y1:.0f})")
            if t.role == "body" and t.style.size < body_min - 0.01:
                add("FAIL", n, f"text '{t.name}' is {t.style.size:.3g} pt; body text on a {unit} is {body_min:.3g} pt "
                               f"or more")
            if t.style.size < any_min - 0.01:
                add("FAIL", n, f"text '{t.name}' is {t.style.size:.3g} pt; nothing on a {unit} goes under "
                               f"{any_min:.3g} pt")
            if not furniture(t):
                words += len(plain(t.text).split())
            bg, how = background_under(sl, i, t)
            large = t.style.size >= 24 or (t.style.weight >= 700 and t.style.size >= 18.66)
            need = 3.0 if large else 4.5
            for col, what in [(t.style.color, "text")] + ([(t.accent, "highlighted words")] if MARK.search(t.text) else []):
                cr = contrast(col, bg)
                if cr < need:
                    add("FAIL", n, f"{what} in '{t.name}' has contrast {cr:.1f}:1 on its {how} background "
                                   f"(needs {need:g}:1){'; darken the photo with a scrim or move the text' if 'photo' in how else ''}")
        for a in range(len(texts)):
            for b in range(a + 1, len(texts)):
                ta, tb = texts[a][1], texts[b][1]
                if "mark" in (ta.role, tb.role):
                    continue
                if _overlap(ta, tb) > 4:
                    add("FAIL", n, f"text '{ta.name}' overlaps text '{tb.name}'")
                elif _ink_overlap(ta, tb) > 4:
                    big, other = (ta, tb) if ta.style.size >= tb.style.size else (tb, ta)
                    add("FAIL", n, f"the letters of '{big.name}' reach into '{other.name}' (big type draws above "
                                   f"its box): leave more room between them")
        for s in sl.shapes:
            if not isinstance(s, Text):
                x0, y0, x1, y1 = s.box
                if x0 < -0.5 or y0 < -0.5 or x1 > W + 0.5 or y1 > H + 0.5:
                    add("FAIL", n, f"'{s.name}' sticks out of the slide")
        for name, pic in covering(sl):
            add("WARN", n, f"'{name}' covers the subject of '{pic}' (its focus): move the words (text_at, a "
                           f"shorter text, fewer details for this size) or choose a photo with room for them")
        for ch in (s for s in sl.shapes if isinstance(s, Chart)):
            if ch.highlight is None and needs_highlight(ch):
                add("WARN", n, chart_without_highlight(ch, next((t.text for _, t in texts if t.name == "title"), "")))
        if words > words_max:
            add("WARN", n, f"{words} words: a {unit} over {words_max} reads as a document; "
                           + ("split it or move detail to the speaker notes" if unit == "slide" else
                              "cut it to what someone walking past needs, and put the rest on the website"))
        # One accent per slide: the colour means "look here", so two things in it compete and five mean nothing.
        # A deck slide knows its accent colours (layouts.build_slides sets them); a poster has its own rules.
        if not rules and getattr(sl, "accents", None):
            groups = accent_groups(sl, sl.accents)
            if len(groups) > 1:
                add("WARN", n, f"{len(groups)} things are in the accent colour ({', '.join(groups)}): keep it for "
                               f"the one thing to look at")
        if r.get("focal"):
            # one thing far bigger than the rest is what makes a poster read from across a room
            sizes = sorted({round(t.style.size, 1) for _, t in texts if not furniture(t)}, reverse=True)
            if len(sizes) > 1 and sizes[0] < r["focal"] * sizes[1]:
                add("WARN", n, f"the largest text ({sizes[0]:g} pt) is less than {r['focal']:g} times the next "
                               f"({sizes[1]:g} pt): nothing stands out from a distance; shorten the headline so it "
                               f"can be set bigger")
    # deck-level rhythm
    lays = [s.layout for s in slides]
    for i in range(len(lays) - 2):
        if lays[i] == lays[i + 1] == lays[i + 2] and lays[i] not in ("image",):
            add("WARN", i + 1, f"slides {i + 1}-{i + 3} all use '{lays[i]}': vary the layouts so the deck has rhythm")
            break
    visual = {"chart", "image", "split", "number", "stats", "quote", "team", "timeline", "process", "cover",
              "section", "statement", "closing", "figure", "product", "logos"}
    run = 0
    for i, lay in enumerate(lays, 1):
        run = 0 if lay in visual else run + 1
        if run == 4:
            add("WARN", i, f"four text slides in a row ending at slide {i}: add a number, chart, photo or statement")
    return out


# ---------------------------------------------------------------------------------------------------------
# browser pass

def find_chrome() -> str | None:
    if os.environ.get("SHOWPIECE_CHROME"):
        p = os.environ["SHOWPIECE_CHROME"]
        if Path(p).exists() or shutil.which(p):
            return p
        print(f"WARN SHOWPIECE_CHROME is set to {p}, which does not exist; looking for Chrome, Edge or Chromium "
              f"in the usual places instead")
    sysname = platform.system()
    cands = []
    if sysname == "Windows":
        for base in (os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                     os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
                     os.environ.get("LOCALAPPDATA", "")):
            cands += [Path(base) / "Google/Chrome/Application/chrome.exe",
                      Path(base) / "Microsoft/Edge/Application/msedge.exe",
                      Path(base) / "Chromium/Application/chrome.exe"]
    elif sysname == "Darwin":
        cands += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                  Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                  Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    for c in cands:
        if c.exists():
            return str(c)
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    return None


def _chrome(chrome: str, args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory(prefix="showpiece-chrome-") as prof:
        return subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                               "--hide-scrollbars", f"--user-data-dir={prof}", *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def browser(html: Path, n_slides: int, out_dir: Path, slides: list[int] | None = None, sheet: bool = True) -> dict:
    chrome = find_chrome()
    if not chrome:
        return {"skipped": "no Chrome, Edge or Chromium found (set SHOWPIECE_CHROME to its path)"}
    html, out_dir = html.resolve(), out_dir.resolve()  # Chrome ignores our working folder for --screenshot paths
    url = html.as_uri()
    dom = _chrome(chrome, ["--virtual-time-budget=15000", "--dump-dom", url + "#qa"]).stdout
    m = re.search(r'<script type="application/json" id="qa-result">(.*?)</script>', dom, re.S)
    qa = json.loads(m.group(1)) if m else {"error": "the page did not report (fonts may not have loaded)"}
    if not sheet:
        return {"qa": qa}
    cols = 3 if n_slides > 4 else 2
    rows = -(-n_slides // cols)
    w, h = 28 * 2 + cols * 640 + (cols - 1) * 24, 28 * 2 + rows * 360 + (rows - 1) * 28
    sheet = out_dir / "contact-sheet.png"
    sheet_url = url.replace(html.name, html.name) + "#sheet"
    if cols != 3:
        # the sheet's column count comes from a CSS variable; a copy with it set keeps the deck file unchanged
        tmp = out_dir / f".sheet-{html.stem}.html"
        tmp.write_text(html.read_text(encoding="utf-8").replace("<body>", f'<body style="--cols:{cols}">', 1),
                       encoding="utf-8")
        sheet_url = tmp.resolve().as_uri() + "#sheet"
    _chrome(chrome, ["--virtual-time-budget=15000", f"--window-size={w},{h}", f"--screenshot={sheet}", sheet_url])
    if cols != 3:
        tmp.unlink(missing_ok=True)
    shots, bad = [], []
    for k in slides or []:
        if not 1 <= k <= n_slides:      # the viewer clamps to the last slide: a wrong number would copy that one
            bad.append(k)
            continue
        p = out_dir / f"slide-{k:02d}.png"
        # "!": every build shown, as on the contact sheet (a click slide would otherwise show only its title)
        _chrome(chrome, ["--virtual-time-budget=10000", "--window-size=1920,1080", f"--screenshot={p}", f"{url}#{k}!"])
        shots.append(str(p))
    res = {"qa": qa, "sheet": str(sheet) if sheet.exists() else None, "shots": shots}
    if bad:
        res["bad_shots"] = bad
    return res
