"""Draw the same slides as one self-contained HTML file: photos inlined, fonts from Google Fonts, a small viewer
(arrow keys, click, swipe, F for full screen) that plays the deck's motion (View Transitions for morph, the same
builds as the .pptx), print to PDF at 16:9, and two modes the checker uses:
#sheet shows every slide on one page, #qa measures every text box in the real browser and writes the result into
the page, where `chrome --dump-dom` can read it."""
from __future__ import annotations

import base64
import json
import mimetypes
import re
from html import escape
from pathlib import Path
from urllib.parse import quote

from .baseline import shift
from .images import prepared
from .metrics import FONTS
from .motion import (BUILD_MS, EASE_ARRIVE, FADE_MS, MORPH_MS, MOVE_MS, OVERLAP, RISE_PT, ZOOM_FROM, effect_of, follow,
                     lag, lead, morph_ms, pairs_of, resized, rise_of, starts, word_gap, word_rise)
from .scene import Chart, Ellipse, Image, Line, Rect, Slide, Table, Text
from .svgchart import svg
from .text import MARK
from .theme import Theme, hex_rgb

S = 2.0  # px per pt


def px(v: float) -> str:
    return f"{v * S:.1f}px"


def rgba(h: str, a: float) -> str:
    r, g, b = hex_rgb(h)
    return f"rgba({r},{g},{b},{a:.3f})"


def box(sh) -> str:
    return f"left:{px(sh.x)};top:{px(sh.y)};width:{px(sh.w)};height:{px(sh.h)}"


def text_html(t: Text, fit: str = "", words: bool = False) -> str:
    """fit: a morph key carried on the ink (an inline-block around the text) instead of the box, so the browser can
    scale the text's snapshot when its size changes between slides (motion_css). words: each word in a span of its
    own, numbered (--i), to rise one after another; split where motion.words() splits, so both files count the same
    words, and words joined by a no-break space stay one span, so they still wrap as one."""
    st = t.style
    paras, n = [], 0
    for i, para in enumerate(t.text.split("\n")):
        segs, pos = [], 0
        for m in MARK.finditer(para):
            segs += [(para[pos:m.start()], False), (m.group(1), True)]
            pos = m.end()
        segs.append((para[pos:], False))
        paint = lambda x, acc: f'<span style="color:{t.accent}">{escape(x)}</span>' if acc else escape(x)
        if not words:
            parts = [paint(x, acc) for x, acc in segs if x]
        else:
            parts, word = [], []
            for x, acc in segs:
                for piece in filter(None, re.split(r"([ \t]+)", x)):
                    if piece.strip(" \t"):
                        word.append(paint(piece, acc))
                    else:
                        if word:
                            parts.append(f'<span class="w" style="--i:{n}">{"".join(word)}</span>')
                            word, n = [], n + 1
                        parts.append(escape(piece))
            if word:
                parts.append(f'<span class="w" style="--i:{n}">{"".join(word)}</span>')
                n += 1
        gap = f' style="margin-top:{px(t.para_gap)}"' if i and t.para_gap else ""
        inner = "".join(parts) or "&nbsp;"
        if fit:
            inner = f'<span class="fit" data-key="{fit}">{inner}</span>'
        paras.append(f"<p{gap}>{inner}</p>")
    just = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}[t.valign]
    style = (f"{box(t)};font-family:'{st.family}';font-weight:{st.weight};font-size:{px(st.size)};"
             f"line-height:{px(st.lh)};color:{st.color};text-align:{st.align};justify-content:{just};"
             + (f"letter-spacing:{st.track:.3f}em;" if st.track else "")
             + ("text-transform:uppercase;" if st.upper else "")
             + (f"--bu:{t.accent};" if t.bullets else "")
             # move the glyphs to where PowerPoint draws them, so the two files match (see baseline.py)
             + f"--bl:{shift(f'{st.family}|{st.weight}', st.line) * st.size * S:.1f}px;")
    cls = "t b" if t.bullets else "t"
    return f'<div class="{cls}" data-name="{escape(t.name)}" data-role="{t.role}" style="{style}">{"".join(paras)}</div>'


def shape_html(sh, cache: Path, sl: Slide | None = None, scaled: frozenset = frozenset()) -> str:
    fit = sh.key if sh.key in scaled else ""
    fx = effect_of(sl.layout, sh) if sl and sh.step else ""
    html = text_html(sh, fit, fx == "words") if fit or fx == "words" else _shape_html(sh, cache)
    if not (sh.step or sh.key):
        return html
    cut = html.index(" ")   # after "<div" or "<table"
    attrs = (f' data-step="{sh.step}"' if sh.step else "") + (f' data-key="{sh.key}"' if sh.key and not fit else "")
    if fx in ("fade", "zoom", "words"):
        attrs += f' data-fx="{fx}"'
    html = html[:cut] + attrs + html[cut:]
    # how this shape arrives, as CSS variables: its start after its group's (a chart label's lag, a part's follow)
    # and how far it rises when that differs from the default
    var = []
    late = (lag(sl, sh) + follow(sl, sh)) if sl and sh.step else 0
    if late:
        var.append(f"--lag:{late}ms")
    if sl and fx == "rise" and rise_of(sl, sh) != RISE_PT:
        var.append(f"--rise:{rise_of(sl, sh) * S:.0f}px")
    if fx == "words":
        var += [f"--wgap:{word_gap(sh):.0f}ms", f"--wrise:{word_rise(sh) * S:.0f}px"]
    if var:
        at = html.index(' style="')
        assert at < html.index(">"), "the outer element carries the box style"
        html = html[:at] + f' style="{";".join(var)};' + html[at + len(' style="'):]
    return html


def _shape_html(sh, cache: Path) -> str:
    if isinstance(sh, Text):
        return text_html(sh)
    if isinstance(sh, Rect):
        if sh.gradient:
            c1, a1, c2, a2, ang = sh.gradient
            bg = f"linear-gradient({ang + 90:.0f}deg,{rgba(c1, a1)},{rgba(c2, a2)})"
        else:
            bg = rgba(sh.fill, sh.opacity) if sh.opacity < 1 else sh.fill
        border = f"border:{px(sh.line_w)} solid {sh.line};" if sh.line else ""
        return (f'<div class="r" data-name="{escape(sh.name)}" style="{box(sh)};background:{bg};'
                f'border-radius:{px(sh.radius)};{border}"></div>')
    if isinstance(sh, Ellipse):
        border = f"border:{px(sh.line_w)} solid {sh.line};" if sh.line else ""
        return f'<div class="r" data-name="{escape(sh.name)}" style="{box(sh)};background:{sh.fill};border-radius:50%;{border}"></div>'
    if isinstance(sh, Line):
        w = max(sh.weight, 0.5)
        if sh.h == 0:
            geo = f"left:{px(sh.x)};top:{px(sh.y - w / 2)};width:{px(sh.w)};height:{px(w)}"
        else:
            geo = f"left:{px(sh.x - w / 2)};top:{px(sh.y)};width:{px(w)};height:{px(sh.h)}"
        return f'<div class="r" data-name="{escape(sh.name)}" style="{geo};background:{sh.color}"></div>'
    if isinstance(sh, Image):
        path, _ = prepared(sh, cache)
        mime = mimetypes.guess_type(path)[0] or "image/jpeg"
        data = base64.b64encode(Path(path).read_bytes()).decode()
        rad = "50%" if sh.shape == "circle" else px(sh.radius)
        fx, fy = sh.focus
        return (f'<div class="i" data-name="{escape(sh.name)}" style="{box(sh)};border-radius:{rad}">'
                f'<img alt="{escape(sh.alt)}" src="data:{mime};base64,{data}" '
                f'style="object-position:{fx * 100:.0f}% {fy * 100:.0f}%"></div>')
    if isinstance(sh, Chart):
        return f'<div class="c" data-name="{escape(sh.name)}" style="{box(sh)}">{svg(sh, S)}</div>'
    if isinstance(sh, Table):
        cols = "".join(f'<col style="width:{px(w)}">' for w in sh.col_w)
        rows = []
        for i, r in enumerate(sh.rows):
            st = sh.head if i == 0 else sh.cell
            cells = []
            for j, v in enumerate(r):
                bg = f"background:{sh.highlight_fill};" if sh.highlight_col == j else ""
                line = st.color if i == 0 else sh.line
                cells.append(f'<td style="{bg}text-align:{sh.align[j]};border-bottom:1.5px solid {line};'
                             f"font-family:'{st.family}';font-weight:{st.weight};font-size:{px(st.size)};"
                             f'color:{st.color}">{escape(v)}</td>')
            rows.append(f'<tr style="height:{px(sh.row_h)}">{"".join(cells)}</tr>')
        return (f'<table class="tb" data-name="{escape(sh.name)}" style="left:{px(sh.x)};top:{px(sh.y)};'
                f'width:{px(sh.w)}"><colgroup>{cols}</colgroup>{"".join(rows)}</table>')
    raise TypeError(type(sh))


CSS = """
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:#0c0c0d;overflow:hidden}
.deck{position:fixed;inset:0}
.frame{position:absolute;left:0;top:0;width:__FW__px;height:__FH__px;transform-origin:0 0;visibility:hidden}
.frame.on{visibility:visible}
.slide{position:absolute;inset:0;overflow:hidden}
.slide>*{position:absolute;margin:0}
.t{display:flex;flex-direction:column;overflow-wrap:break-word;font-kerning:normal;
   text-rendering:optimizeLegibility;-webkit-font-smoothing:antialiased}
.t p{margin:0;position:relative;top:var(--bl,0)}
.t.b p{padding-left:36px}
.t .fit{display:inline-block}
.t.b p::before{content:"\\2022";position:absolute;left:0;color:var(--bu)}
.i{overflow:hidden}.i img{width:100%;height:100%;object-fit:cover;display:block}
.c svg{display:block;overflow:visible}
.tb{border-collapse:collapse;table-layout:fixed}.tb td{padding:0 16px;vertical-align:middle}
.notes{display:none}
.frame [data-step]{transition:opacity var(--fade) linear,transform var(--move) var(--ease-arrive)}
.frame [data-step].hid{opacity:0;transform:translateY(var(--rise))}
.frame [data-step][data-fx=fade].hid{transform:none}
.frame [data-step][data-fx=zoom].hid{transform:scale(var(--zoom))}
.frame.snap [data-step]{transition:none}
.c[data-step]{transition:none}
.frame [data-step]:not(.hid){transition-delay:var(--lag,0ms)}
.t .w{display:inline-block}
.frame [data-fx=words] .w{transition:opacity var(--fade) linear,transform var(--move) var(--ease-arrive);
  transition-delay:calc(var(--lag,0ms) + var(--i) * var(--wgap))}
.frame [data-step][data-fx=words].hid{opacity:1;transform:none}
.frame [data-fx=words].hid .w{opacity:0;transform:translateY(var(--wrise));transition-delay:0ms}
.frame.snap [data-fx=words] .w{transition:none}
@keyframes sp-up{from{clip-path:inset(100% 0 0 0) stroke-box}to{clip-path:inset(0) stroke-box}}
@keyframes sp-right{from{clip-path:inset(0 100% 0 0) stroke-box}to{clip-path:inset(0) stroke-box}}
@keyframes sp-fade{from{opacity:0}to{opacity:1}}
/* stroke-box: an axis line alone in its group has no fill box to wipe across. backwards: a group waits clipped
   for its turn, and nothing stays clipped once it has built. */
.c.grow .bg,.c.grow .k{animation:var(--wipe) var(--build) cubic-bezier(.3333,.6667,.6667,1) backwards}
.c.grow .k{animation-delay:calc(var(--d) * 1ms)}
::view-transition-group(*),::view-transition-old(*),::view-transition-new(*){
  animation-duration:var(--morph);animation-timing-function:cubic-bezier(.4,0,.2,1)}
@media (prefers-reduced-motion:reduce){.frame [data-step].hid{transform:none}.c.grow .bg,.c.grow .k{animation:none}
  .frame [data-step]:not(.hid){transition-delay:0ms}
  .frame [data-fx=words].hid .w{transform:none}.frame [data-fx=words] .w{transition-delay:0ms}}
body.sheet{overflow:auto;background:#d9d9d6;height:auto}
body.sheet .deck{position:static;display:grid;grid-template-columns:repeat(var(--cols,3),__CW__px);gap:28px 24px;padding:28px}
body.sheet .cell{position:relative;width:__CW__px;height:__CH__px;box-shadow:0 1px 3px rgba(0,0,0,.18)}
body.sheet .cell::after{content:attr(data-n);position:absolute;left:0;top:-22px;font:600 14px system-ui;color:#333}
body.sheet .frame{visibility:visible;transform:scale(.33333)}
@media print{
  @page{size:__PW__in __PH__in;margin:0}
  html,body{overflow:visible;height:auto;background:none}
  .deck{position:static}.cell{position:relative;width:__PW__in;height:__PH__in;overflow:hidden;break-after:page}
  .frame{visibility:visible;transform:scale(.66667)!important;left:0!important;top:0!important}
  .frame [data-step].hid,.frame [data-step].hid .w{opacity:1;transform:none}
}
"""

VIEWER = """
(() => {
  const cells = [...document.querySelectorAll('.cell')], frames = cells.map(c => c.firstElementChild);
  let i = -1;
  const mode = location.hash.slice(1);
  if (mode === 'sheet' || mode === 'qa') document.body.classList.add('sheet');
  function fit() {
    if (document.body.classList.contains('sheet')) return;
    const s = Math.min(innerWidth / FW, innerHeight / FH);
    const x = (innerWidth - FW * s) / 2, y = (innerHeight - FH * s) / 2;
    frames.forEach(f => { f.style.transform = `translate(${x}px,${y}px) scale(${s})`; });
  }
  // Motion. parts[k]: slide k's build groups in order; shown: how many of the current slide's groups are in.
  const secs = frames.map(f => f.firstElementChild), motion = secs.map(s => s.dataset.motion || 'none');
  // per slide: its transition's duration, when its groups start (auto, and a click slide's first lead groups)
  const morph = secs.map(s => +s.dataset.morph || MORPH), lead = secs.map(s => +s.dataset.lead || 0);
  const at = secs.map(s => (s.dataset.at || '').split(',').filter(Boolean).map(Number));
  const parts = frames.map(f => {
    const by = {};
    f.querySelectorAll('[data-step]').forEach(e => (by[e.dataset.step] = by[e.dataset.step] || []).push(e));
    return Object.keys(by).sort((a, b) => a - b).map(k => by[k]);
  });
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let shown = 0, timers = [];
  function build(k, n, animate) {
    const f = frames[k];
    if (!animate) f.classList.add('snap');
    parts[k].forEach((g, j) => g.forEach(e => {
      const was = e.classList.contains('hid'), hide = j >= n;
      e.classList.toggle('hid', hide);
      // a chart builds like PowerPoint's: axes first, then each category (or series) in turn
      // (only when it changes state: a later group must not cut a running build short)
      if (e.classList.contains('c') && was !== hide) {
        e.classList.remove('grow');
        if (animate && !hide) { void e.offsetWidth; e.classList.add('grow'); }
      }
    }));
    if (!animate) { void f.offsetWidth; f.classList.remove('snap'); }
  }
  // Only the slide on screen carries view-transition names: they must be unique among rendered elements, and the
  // hidden slides are still rendered (visibility, not display).
  function names(k, on) {
    frames[k].querySelectorAll('[data-key]').forEach(e => { e.style.viewTransitionName = on ? e.dataset.key : ''; });
  }
  let arrival = 0;
  function play(k, token, upto) {
    if (still.matches) { shown = Math.max(shown, upto); build(k, shown, true); return; }   // reduced motion: together
    for (let j = 0; j < upto; j++) timers.push(setTimeout(() => {
      if (token !== arrival) return;
      shown = Math.max(shown, j + 1); build(k, shown, true);
    }, at[k][j] ?? 0));
  }
  function go(n) {
    n = Math.max(0, Math.min(frames.length - 1, n));
    if (n === i) return;
    const from = i, back = n < from;
    // the transition between two slides is the later slide's, as in PowerPoint, whichever way you go
    const m = motion[back ? from : n], ms = morph[back ? from : n];
    timers.forEach(clearTimeout); timers = [];
    // The state moves now, the picture when the transition swaps it: a second press mid-transition acts on the slide
    // it is going to (starting a new transition cuts the running one short, as a click does in PowerPoint).
    const token = ++arrival;
    i = n;
    shown = back || motion[n] === 'none' || motion[n] === 'morph' ? parts[n].length : 0;
    history.replaceState(null, '', '#' + (n + 1));
    const swap = () => {
      if (from >= 0) { frames[from].classList.remove('on'); names(from, false); }
      build(n, shown, false);
      frames[n].classList.add('on'); names(n, true);
    };
    let done = false;
    const upto = motion[n] === 'auto' ? parts[n].length : motion[n] === 'click' ? lead[n] : 0;
    const after = () => { if (!done && token === arrival && !back && upto) { done = true; play(n, token, upto); } };
    if (from >= 0 && m !== 'none' && document.startViewTransition && !still.matches) {
      document.documentElement.style.setProperty('--morph', ms + 'ms');
      document.documentElement.dataset.vt = back ? from + 1 + 'b' : n + 1;   // which transition, which way
      const vt = document.startViewTransition(swap);
      // the builds start while the morph settles, so a slide is in place sooner (PowerPoint waits for the morph)
      vt.ready.then(() => timers.push(setTimeout(after, ms * OVERLAP)), after);
      vt.finished.then(after, after);
      timers.push(setTimeout(after, ms + 200));   // if the browser never finishes it (a background tab)
    } else { swap(); after(); }
  }
  function next() {
    if (shown < parts[i].length) {
      // click: the next group; auto still playing: everything now
      timers.forEach(clearTimeout); timers = [];
      shown = motion[i] === 'click' ? Math.max(shown + 1, lead[i]) : parts[i].length;
      build(i, shown, true);
    } else go(i + 1);
  }
  function prev() {
    if (motion[i] === 'click' && shown > lead[i]) build(i, --shown, true);
    else go(i - 1);
  }
  if (!document.body.classList.contains('sheet')) {
    addEventListener('resize', fit);
    addEventListener('keydown', e => {
      if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(e.key)) next();
      else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(e.key)) prev();
      else if (e.key === 'Home') go(0);
      else if (e.key === 'End') go(frames.length - 1);
      else if (e.key === 'f') document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
      else return;
      e.preventDefault();
    });
    addEventListener('click', e => (e.clientX < innerWidth / 3 ? prev : next)());
    let sx = null;
    addEventListener('touchstart', e => { sx = e.touches[0].clientX; }, {passive: true});
    addEventListener('touchend', e => { if (sx === null) return; const d = e.changedTouches[0].clientX - sx;
      if (Math.abs(d) > 40) (d < 0 ? next : prev)(); sx = null; });
    fit(); go((parseInt(mode, 10) || 1) - 1);
    // #5! opens slide 5 with every build in, the way PowerPoint exports it (the checker's full-size shots)
    if (mode.endsWith('!')) { timers.forEach(clearTimeout); timers = []; shown = parts[i].length; build(i, shown, false); }
  }
  if (mode === 'qa') document.fonts.ready.then(() => {
    // Measured in the browser with the real fonts: any text taller or wider than the box the engine gave it.
    const res = {slides: [], fonts: {}};
    for (const [fam, w] of FACES) res.fonts[`${fam} ${w}`] = document.fonts.check(`${w} 16px "${fam}"`);
    cells.forEach((c, k) => {
      const over = [];
      c.querySelectorAll('.t').forEach(t => {
        // Line boxes, not scrollHeight: Chrome adds the font's full ascent and descent to scrollHeight, which is
        // taller than a tight display line height even when every line sits inside the box.
        const ps = t.children, first = ps[0], last = ps[ps.length - 1];
        const dh = last.offsetTop + last.offsetHeight - first.offsetTop - t.clientHeight;
        let dw = 0;
        for (const p of ps) dw = Math.max(dw, p.scrollWidth - p.clientWidth);
        if (dh > 2 || dw > 2) over.push({name: t.dataset.name, extra_h_pt: dh / 2, extra_w_pt: dw / 2});
      });
      res.slides.push({n: k + 1, overflow: over});
    });
    const s = document.createElement('script'); s.type = 'application/json'; s.id = 'qa-result';
    s.textContent = JSON.stringify(res); document.body.append(s);
  });
})();
"""


def fonts_url(theme: Theme) -> tuple[str, list[str]]:
    f = theme.fonts
    want: dict[str, set] = {}
    want.setdefault(f["head"], set()).add(f["head_w"])
    for fam in (f["body"], f["label"]):
        want.setdefault(fam, set()).update({400, 700})
    if f"{f['head']}|400" in FONTS and f["head"] != f["body"]:  # quotes use the head face at 400
        want[f["head"]].add(400)
    q = "&".join(f"family={quote(fam)}:wght@{';'.join(str(w) for w in sorted(ws))}" for fam, ws in want.items())
    return f"https://fonts.googleapis.com/css2?{q}&display=swap", sorted(want)


def ease_css() -> str:
    """motion.EASE_ARRIVE as CSS linear(): the same twelve points PowerPoint's keyframes use, so both files move
    the same way. Browsers without linear() (before Chrome 113, Firefox 112, Safari 17.2) get the curve itself."""
    return "linear(" + ",".join(f"{p:.4f} {tm / 1000:g}%" for tm, p in EASE_ARRIVE) + ")"


def scaled_keys(slides: list[Slide]) -> frozenset:
    """Keys of text whose type size changes by more than 10% between two slides it morphs across (a stat growing
    into a hero number, an agenda row into a section title). Only text set on one line: its name goes on its ink,
    and the browser scales the two snapshots of that line to the moving box's width."""
    keys = {k for a, b in zip(slides, slides[1:]) for k in resized(a, b)}
    multi = {sh.key for sl in slides for sh in sl.shapes if sh.key in keys
             and (not isinstance(sh, Text) or "\n" in sh.text or round(sh.h / sh.style.lh) != 1)}
    return frozenset(keys - multi)


def motion_css(slides: list[Slide]) -> str:
    """Timings shared with the .pptx, and how each morphing pair is drawn mid-move. Text keeps its own size and
    crossfades while its box glides (the default stretches both texts to the moving box, so a title whose box is
    narrower on the next slide would squash). A line of text that changes size is scaled with its box instead: both
    snapshots take the box's width (the glyphs grow with the type size, so they line up), moved up or down by half
    the difference of their line heights so the baselines meet, and of the two the larger one, which stays sharp,
    carries the move: the small one is crossfaded out in the first 30% of a growing move and in over the last 30% of
    a shrinking one. When the colour changes too (a row lifting onto a section's slab) they blend over the whole move,
    as PowerPoint's Morph blends the colour, so the text never sits in the old colour on the new background. A photo
    is cropped to the moving box, like PowerPoint's Morph."""
    css = (f":root{{--fade:{FADE_MS}ms;--move:{MOVE_MS}ms;--build:{BUILD_MS}ms;--morph:{MORPH_MS[0]}ms;"
           f"--rise:{RISE_PT * S:.0f}px;--zoom:{ZOOM_FROM};--ease-arrive:{ease_css()}}}"
           "@supports not (transition-timing-function:linear(0,1)){:root{--ease-arrive:cubic-bezier(.22,1,.36,1)}}")
    keys = {sh.key for sl in slides for sh in sl.shapes if sh.key}
    scale = scaled_keys(slides)
    text = sorted(k for k in keys if not k.startswith("img-") and k not in scale)
    pics = sorted(k for k in keys if k.startswith("img-"))
    if text:
        css += (",".join(f"::view-transition-old({k}),::view-transition-new({k})" for k in text)
                + "{inline-size:auto;block-size:auto}")
    if scale:
        css += "@keyframes sp-vt-out{to{opacity:0}}@keyframes sp-vt-in{from{opacity:0}}"
        for n in range(1, len(slides)):
            a, b = slides[n - 1], slides[n]
            shapes = {sh.key: (o, sh) for o, sh in pairs_of(a, b)}
            for k, grow in sorted(resized(a, b).items()):
                if k not in scale:
                    continue
                o, sh = shapes[k]
                # forward, the old snapshot is a's line; going back, it is b's
                for vt, early, old, new in ((f"{n + 1}", grow > 0, o, sh), (f"{n + 1}b", grow < 0, sh, o)):
                    when = "calc(var(--morph) * .3) linear" + ("" if early else " calc(var(--morph) * .7)")
                    if old.style.color.lower() != new.style.color.lower():
                        when = "var(--morph) linear"    # a colour change (onto a slab and off it) blends all the way
                    dy = (new.style.line - old.style.line) / (2 * old.style.line) * 100
                    css += (f':root[data-vt="{vt}"]::view-transition-old({k}){{animation:sp-vt-out {when} both;'
                            f'mix-blend-mode:plus-lighter;translate:0 {dy:.2f}%}}'
                            f':root[data-vt="{vt}"]::view-transition-new({k}){{animation:sp-vt-in {when} both;'
                            f'mix-blend-mode:plus-lighter}}')
    if pics:
        css += (",".join(f"::view-transition-old({k}),::view-transition-new({k})" for k in pics)
                + "{inline-size:100%;block-size:100%;object-fit:cover;overflow:clip}")
    return css


def slide_attrs(slides: list[Slide], n: int) -> str:
    """The section's motion: its transition's duration, when its build groups start, how many play by themselves
    on a click slide."""
    sl = slides[n]
    out = f' data-motion="{sl.motion}"'
    if n and sl.motion != "none":
        out += f' data-morph="{morph_ms(slides[n - 1], sl)}"'
    if any(sh.step for sh in sl.shapes):
        out += f' data-at="{",".join(map(str, starts(sl)))}"'
        if lead(sl):
            out += f' data-lead="{lead(sl)}"'
    return out


def page_css(W: float, H: float) -> str:
    """The page CSS for a canvas of W x H pt: 2 px per pt on screen, a third of that on the contact sheet, and the
    page's own size in print (1 pt = 1/72 in), so a deck prints at 13.333 x 7.5 in and an A3 poster at A3."""
    fw, fh = round(W * S), round(H * S)
    return (CSS.replace("__FW__", str(fw)).replace("__FH__", str(fh)).replace("__CW__", f"{fw / 3:.0f}")
            .replace("__CH__", f"{fh / 3:.0f}").replace("__PW__", f"{W / 72:.4f}").replace("__PH__", f"{H / 72:.4f}"))


def render(slides: list[Slide], theme: Theme, out: Path, cache: Path, title: str = "", lang: str = "en",
           size: tuple[float, float] = (960.0, 540.0)) -> Path:
    url, _ = fonts_url(theme)
    # the faces the slides use, for the font check: a browser loads a weight only when the page uses it
    faces = sorted({(sh.style.family, sh.style.weight) for sl in slides for sh in sl.shapes if isinstance(sh, Text)}
                   | {(sh.font, 400) for sl in slides for sh in sl.shapes if isinstance(sh, Chart)})
    cells, scaled = [], scaled_keys(slides)
    for n, sl in enumerate(slides, 1):
        inner = "".join(shape_html(sh, cache, sl, scaled) for sh in sl.shapes)
        notes = f'<aside class="notes">{escape(sl.notes)}</aside>' if sl.notes else ""
        cells.append(f'<div class="cell" data-n="{n}"><div class="frame"><section class="slide" '
                     f'aria-label="Slide {n}" data-layout="{sl.layout}"{slide_attrs(slides, n - 1)} '
                     f'style="background:{sl.bg}">{inner}</section>'
                     f'</div>{notes}</div>')
    html = (f'<!doctype html><html lang="{escape(lang)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>'
            f'<link rel="preconnect" href="https://fonts.googleapis.com">'
            f'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link rel="stylesheet" href="{escape(url)}"><style>{page_css(*size)}{motion_css(slides)}</style></head><body>'
            f'<main class="deck">{"".join(cells)}</main>'
            f'<script>const FACES = {json.dumps(faces)}, MORPH = {MORPH_MS[0]}, OVERLAP = {OVERLAP}, '
            f'FW = {round(size[0] * S)}, FH = {round(size[1] * S)};'
            f'{VIEWER}</script></body></html>')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
