"""The look of UI screens: the deck themes turned into CSS custom properties, and one stylesheet for every screen.

Screens are real, responsive HTML and CSS (grid and flex, no absolute positions), so a developer can build on them:
a desktop layout from 1200 px, a narrow rail from 760 px, and a phone layout below that (a top bar, a tab bar,
tables as lists). Text sizes follow common product UIs: 14 px body on desktop, 15 px on a phone, 16 px in phone
inputs (smaller makes iOS zoom the page), nothing under 12 px."""
from __future__ import annotations

from urllib.parse import quote

from .fonts import FALLBACK, PAIRINGS
from .theme import Theme, contrast, mix, readable

# Weights a UI needs beyond regular: "med" for labels and nav, "semi" for titles and figures. Lato has no 500 or 600.
UI_WEIGHTS = {"Lato": (400, 700)}
DEFAULT_WEIGHTS = (500, 600)

# Status colours, toned to sit in the palettes (light page, dark page).
TONES = {"good": ("#1E7F4A", "#53C48A"), "warn": ("#A86410", "#E6B04E"), "bad": ("#C03A2B", "#F0806B")}

RADII = {"sharp": (4, 4, 6, 4), "soft": (6, 10, 12, 6), "round": (8, 14, 18, 999)}   # control, card, panel, button


def weights(family: str) -> tuple[int, int]:
    return UI_WEIGHTS.get(family, DEFAULT_WEIGHTS)


def colors(theme: Theme) -> dict:
    """Every colour a screen uses, with text colours nudged until they read (4.5:1) on what they sit on."""
    c = theme.colors
    dark, surf, bg = c["dark"], c["surface"], c["bg"]
    k = dict(bg=bg, surface=surf, ink=c["ink"], line=c["line"], accent=c["accent"], on_accent=c["on_accent"],
             slab=c["slab"], on_slab=c["on_slab"])
    k["muted"] = readable(readable(c["muted"], surf), bg)
    k["accent_text"] = readable(readable(c["accent"], surf), bg)
    # input borders reach 3:1 (WCAG 1.4.11: a field's edge must be visible), hairlines stay quiet
    k["line_strong"] = readable(mix(c["line"], c["muted"], 0.5), surf, 3.0)
    k["sunk"] = mix(surf, c["ink"], 0.035 if not dark else 0.05)
    k["sunk2"] = mix(surf, c["ink"], 0.07 if not dark else 0.1)
    k["hover"] = mix(bg, c["ink"], 0.045 if not dark else 0.06)
    k["active"] = mix(bg, c["ink"], 0.08 if not dark else 0.11)
    k["accent_soft"] = mix(c["accent"], surf, 0.88 if not dark else 0.8)
    k["accent_on_soft"] = readable(c["accent"], k["accent_soft"])
    k["track"] = mix(c["line"], surf, 0.3)
    k["bar"] = mix(c["ink"], surf, 0.72 if not dark else 0.62)
    k["grid"] = c["line"]
    for name, (light, darkc) in TONES.items():
        base = darkc if dark else light
        soft = mix(base, surf, 0.86 if not dark else 0.8)
        k[f"{name}_soft"], k[name], k[f"{name}_text"] = soft, readable(base, soft), readable(base, surf)
    k["neutral_soft"] = k["sunk2"]
    k["neutral"] = readable(k["muted"], k["sunk2"])
    k["slab_muted"] = readable(mix(c["on_slab"], c["slab"], 0.28), c["slab"])
    k["shadow"] = "none" if dark else "0 1px 2px rgba(16,16,16,.04),0 1px 1px rgba(16,16,16,.03)"
    k["dark"] = dark
    return k


def fonts(theme: Theme) -> dict:
    p = PAIRINGS[theme.type]
    head, body, fig = p["head"], p["body"], p["label"]
    med, semi = weights(body)
    # a display face keeps its own weight; a page title in the body face is set semibold, not bold
    h1 = p["head_w"] if head != body else semi
    return dict(head=head, body=body, fig=fig, med=med, semi=semi, h1=h1, track=p["head_track"],
                upper=p["upper"], kind=p["kind"], fig_semi=weights(fig)[1])


def fonts_url(f: dict) -> str:
    want: dict[str, set] = {}
    want.setdefault(f["head"], set()).add(f["h1"])
    want.setdefault(f["body"], set()).update({400, f["med"], f["semi"]})
    want.setdefault(f["fig"], set()).update({400, weights(f["fig"])[0], f["fig_semi"]})
    q = "&".join(f"family={quote(fam)}:wght@{';'.join(str(w) for w in sorted(ws))}" for fam, ws in want.items())
    return f"https://fonts.googleapis.com/css2?{q}&display=swap"


def root_css(theme: Theme, radius: str = "soft") -> str:
    k, f = colors(theme), fonts(theme)
    rc, rm, rl, rb = RADII.get(radius, RADII["soft"])
    v = {
        "bg": k["bg"], "surface": k["surface"], "ink": k["ink"], "muted": k["muted"], "line": k["line"],
        "line-strong": k["line_strong"], "accent": k["accent"], "on-accent": k["on_accent"],
        "accent-text": k["accent_text"], "accent-soft": k["accent_soft"], "accent-on-soft": k["accent_on_soft"],
        "slab": k["slab"], "on-slab": k["on_slab"], "slab-muted": k["slab_muted"], "sunk": k["sunk"],
        "sunk2": k["sunk2"], "hover-bg": k["hover"], "active-bg": k["active"], "track": k["track"], "bar": k["bar"],
        "shadow": k["shadow"],
        "head": f"'{f['head']}',{FALLBACK['serif'] if f['kind'] == 'serif' else FALLBACK['sans']}",
        "body": f"'{f['body']}',{FALLBACK['sans']}", "fig": f"'{f['fig']}',{FALLBACK['sans']}",
        "w-med": f["med"], "w-semi": f["semi"], "w-h1": f["h1"], "w-fig": f["fig_semi"],
        "track-h": f"{f['track']}em", "upper": "uppercase" if f["upper"] else "none",
        "r-s": f"{rc}px", "r-m": f"{rm}px", "r-l": f"{rl}px", "r-btn": f"{rb}px",
        # a switch is on in the text colour, not the accent; its knob flips to stay visible on a dark page
        "thumb-off": k["ink"] if k["dark"] else "#FFFFFF", "thumb-on": k["bg"] if k["dark"] else "#FFFFFF",
        # the one lifted thing (the landing page's product picture): a scale of soft shadows, or a rim in the dark
        "lift": ("0 1px 0 rgba(255,255,255,.04) inset,0 24px 64px rgba(0,0,0,.45)" if k["dark"] else
                 "0 1px 1px rgba(16,16,16,.04),0 2px 4px rgba(16,16,16,.04),0 8px 16px rgba(16,16,16,.05),"
                 "0 24px 48px rgba(16,16,16,.07)"),
    }
    for t in ("good", "warn", "bad", "neutral"):
        v[t], v[f"{t}-soft"] = k[t], k[f"{t}_soft"]
        if t != "neutral":
            # a change in the figures strip sits on the page, not a card: readable on both
            v[f"{t}-text"] = readable(readable(k[f"{t}_text"], k["bg"]), k["surface"])
    scheme = "dark" if k["dark"] else "light"
    return ":root{color-scheme:" + scheme + ";" + ";".join(f"--{a}:{b}" for a, b in v.items()) + "}"


CSS = r"""
:root{--side:240px;--pad:32px;--mpad:40px;--fs-cap:12px;--fs-sm:13px;--fs-body:14px;--fs-md:15px;--fs-lg:18px;
--fs-h1:24px;--fs-stat:28px;--fs-display:64px;--fs-display2:48px;--ease:cubic-bezier(.2,.8,.2,1);
--line-mid:color-mix(in srgb,var(--line) 45%,var(--line-strong));--track-d:calc(var(--track-h) * 1.6)}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 var(--fs-body)/1.5 var(--body);
-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale;font-kerning:normal}
h1,h2,h3,p,dl,dd{margin:0}
a{color:inherit;text-decoration:none}
button,input,select,textarea{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.i{flex:none;display:block}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.n,.v,.price,.rank .val,.id,.ct,.totals dd,.kv dd,.mlist .z .main{font-variant-numeric:tabular-nums}
.id{font-family:var(--fig)}

/* the wordmark: the app's name in the headline face, with its mark in the text colour */
.brand{display:flex;align-items:center;gap:9px;height:32px;padding:0 8px;min-width:0;color:var(--ink);
font:var(--w-h1) 16px/1 var(--head);letter-spacing:calc(var(--track-h) * .5)}
.brand b{font-weight:inherit;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mk{flex:none;display:block;width:20px;height:20px}
.mk.logo{width:24px;height:24px;border-radius:var(--r-s);object-fit:cover}

/* app shell */
.app{display:grid;grid-template-columns:var(--side) minmax(0,1fr);min-height:100vh}
.side{position:sticky;top:0;height:100vh;display:flex;flex-direction:column;gap:16px;padding:12px;
border-right:1px solid var(--line);background:var(--bg)}
.nav{display:flex;flex-direction:column;gap:1px}
.nav a{display:flex;align-items:center;gap:10px;height:32px;padding:0 8px;border-radius:var(--r-s);color:var(--muted);
font-weight:var(--w-med);transition:background-color .15s,color .15s}
.nav a:hover{background:var(--hover-bg);color:var(--ink)}
.nav a[aria-current=page]{background:var(--active-bg);color:var(--ink)}
.nav a[aria-current=page] .i{color:var(--accent-text)}
.nav .lbl{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nav .ct{margin-left:auto;font-size:var(--fs-cap);color:var(--muted)}
.nav.low{margin-top:auto}
.me{display:flex;align-items:center;gap:10px;padding:12px 8px 2px;border-top:1px solid var(--line)}
.me>div{min-width:0}
.me>div>b,.me>div>span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.me>div>b{font-weight:var(--w-med);font-size:var(--fs-sm)}
.me>div>span{font-size:var(--fs-cap);color:var(--muted)}
.nav:not(.low)+.me{margin-top:auto}
.top{display:flex;align-items:center;gap:2px;height:56px;padding:0 var(--pad);border-bottom:1px solid var(--line)}
.top .sp{flex:1}
.search{position:relative;width:320px;max-width:100%}
.search .i{position:absolute;left:10px;top:50%;transform:translateY(-50%);color:var(--muted);pointer-events:none}
.search .inp{height:32px;padding-left:34px;padding-right:36px}
.search kbd{position:absolute;right:7px;top:50%;transform:translateY(-50%);min-width:20px;height:20px;padding:0 5px;
display:grid;place-items:center;border:1px solid var(--line);border-radius:4px;font:500 12px/1 var(--fig);
color:var(--muted);pointer-events:none}
.ib{width:32px;height:32px;display:grid;place-items:center;border-radius:var(--r-s);border:0;background:none;
color:var(--muted);cursor:pointer;transition:background-color .15s,color .15s}
.ib:hover{background:var(--hover-bg);color:var(--ink)}
.page{padding:28px var(--pad) 64px;max-width:calc(1200px + 2 * var(--pad))}
.mtop,.mtab{display:none}

/* page header */
.ph{display:flex;align-items:flex-end;justify-content:space-between;gap:16px 24px;flex-wrap:wrap;margin-bottom:24px}
.ph>div:first-child{min-width:0;max-width:72ch}
.ph h1{font:var(--w-h1) var(--fs-h1)/1.2 var(--head);letter-spacing:var(--track-h);text-transform:var(--upper);
text-wrap:balance}
.ph p{margin-top:4px;color:var(--muted);text-wrap:pretty}
.ph .t{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.acts{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.crumb{display:flex;align-items:center;gap:4px;color:var(--muted);font-size:var(--fs-sm);margin-bottom:8px}
.crumb a{display:inline-flex;align-items:center;gap:2px}
.crumb a:hover{color:var(--ink)}

/* buttons, links and fields */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:32px;padding:0 12px;
border-radius:var(--r-btn);border:1px solid transparent;font-size:var(--fs-body);font-weight:var(--w-med);line-height:1;
white-space:nowrap;cursor:pointer;transition:background-color .15s,border-color .15s,color .15s,transform .1s var(--ease)}
.btn:active{transform:scale(.98)}
.btn .i{margin-left:-2px}
.btn.go .i{margin:0 -2px 0 0}
.btn-p{background:var(--accent);color:var(--on-accent)}
.btn-p:hover{background:color-mix(in srgb,var(--accent) 90%,var(--ink))}
.btn-s{background:var(--surface);color:var(--ink);border-color:var(--line-mid)}
.btn-s:hover{background:var(--hover-bg)}
.btn-q{background:none;color:var(--ink)}
.btn-q:hover{background:var(--hover-bg)}
.btn-d{background:var(--surface);color:var(--bad-text);border-color:var(--line-mid)}
.btn-w{width:100%}
.btn-l{height:40px;padding:0 16px;font-size:var(--fs-md)}
.lnk{color:var(--ink);font-weight:var(--w-med);text-decoration:underline;text-decoration-color:var(--line-strong);
text-decoration-thickness:1px;text-underline-offset:3px}
.lnk:hover{text-decoration-color:currentColor}
.more{display:inline-flex;align-items:center;gap:2px;color:var(--muted);font-size:var(--fs-sm);font-weight:var(--w-med)}
.more:hover{color:var(--ink)}
.inp{display:block;width:100%;height:36px;padding:0 12px;border:1px solid var(--line-strong);border-radius:var(--r-s);
background:var(--surface);transition:border-color .15s,box-shadow .15s}
.inp::placeholder{color:var(--muted);opacity:1}
.inp:focus{outline:none;border-color:var(--ink);box-shadow:0 0 0 3px color-mix(in srgb,var(--ink) 12%,transparent)}
textarea.inp{height:auto;min-height:88px;padding:8px 12px;resize:vertical;line-height:1.5}
.sel{position:relative}
.sel select{appearance:none;-webkit-appearance:none;padding-right:36px}
.set-sel{min-width:200px;max-width:min(360px,100%)}
.set-sel select{width:100%}
.sel .i{position:absolute;right:10px;top:50%;transform:translateY(-50%);color:var(--muted);pointer-events:none}
.fld .lb{display:block;font-weight:var(--w-med);font-size:var(--fs-sm);margin-bottom:6px}
.fld .hint{margin-top:6px;font-size:var(--fs-sm);color:var(--muted)}
.fld.bad .inp{border-color:var(--bad-text)}
.fld .err{margin-top:6px;font-size:var(--fs-sm);color:var(--bad-text);display:flex;gap:6px;align-items:center}
.fld .lbrow{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:6px}
.fld .lbrow .lb{margin:0}
.fld .lbrow .lnk{font-size:var(--fs-sm);color:var(--muted);text-decoration:none}
.fld .lbrow .lnk:hover{color:var(--ink)}
.sw{flex:none;position:relative;width:34px;height:20px;border:0;padding:0;background:none;cursor:pointer}
.sw::before{content:"";position:absolute;left:0;right:0;top:50%;height:20px;transform:translateY(-50%);
border-radius:999px;background:var(--line-strong);transition:background-color .15s}
.sw::after{content:"";position:absolute;top:50%;left:2px;width:16px;height:16px;margin-top:-8px;border-radius:50%;
background:var(--thumb-off);box-shadow:0 1px 2px rgba(0,0,0,.2);transition:transform .15s var(--ease),background-color .15s}
.sw[aria-checked=true]::before{background:var(--ink)}
.sw[aria-checked=true]::after{transform:translateX(14px);background:var(--thumb-on)}
.seg{display:inline-flex;flex-wrap:wrap;gap:2px;padding:2px;border-radius:calc(var(--r-s) + 2px);background:var(--sunk2)}
.seg button{height:28px;padding:0 12px;border:0;border-radius:var(--r-s);background:none;color:var(--muted);
font-weight:var(--w-med);cursor:pointer;white-space:nowrap}
.seg button[aria-pressed=true]{background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--line),0 1px 2px rgba(0,0,0,.06)}
.chk{display:flex;align-items:center;gap:10px;color:var(--muted)}
.chk input{width:16px;height:16px;margin:0;accent-color:var(--ink)}

/* cards: a hairline, no shadow */
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-m);min-width:0;overflow:hidden}
.card-h{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 20px 0;min-height:46px}
.card-h h2{font:var(--w-semi) var(--fs-body)/1.4 var(--body)}
.card-h p{color:var(--muted);font-size:var(--fs-sm)}
.card-h+.tbl-wrap{margin-top:8px}
.card-b{padding:16px 20px 20px}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:var(--fs-sm);color:var(--muted)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{display:inline-block;width:14px;height:2px;border-radius:1px}
.legend i.dash{height:0;border-top:2px dashed var(--bar);background:none!important;border-radius:0}
.g2{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px;margin-top:16px}
.g1{margin-top:16px}

/* key figures: one strip divided by hairlines */
.kpis{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));margin:4px 0 28px}
.kpi{padding:2px 24px;border-left:1px solid var(--line);min-width:0}
.kpi:first-child{padding-left:0;border-left:0}
.kpi .l{font-size:var(--fs-sm);color:var(--muted)}
.kpi .v{display:block;margin-top:6px;font:var(--w-semi) var(--fs-stat)/1.15 var(--body);letter-spacing:-.02em;
white-space:nowrap}
.kpi .c{margin-top:6px;display:flex;align-items:baseline;flex-wrap:wrap;gap:2px 6px;font-size:var(--fs-sm);color:var(--muted)}
.kpi .c b{font-weight:var(--w-med)}
.good-t{color:var(--good-text)}.bad-t{color:var(--bad-text)}.flat-t{color:var(--muted)}

/* charts */
.chart svg{display:block;width:100%;height:auto;overflow:visible;font-family:var(--fig)}
.chart .on-phone{display:none}

/* ranked list: neutral bars, the one that matters in ink */
.rank{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:14px}
.rank li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 12px;align-items:baseline}
.rank .k{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rank .val{font-weight:var(--w-med)}
.rank .bar{grid-column:1/-1;height:4px;border-radius:2px;background:var(--sunk2)}
.rank .bar i{display:block;height:100%;border-radius:inherit;background:var(--bar)}
.rank li.hl .bar i{background:var(--ink)}

/* tables, and the lists they become on a phone */
.tbl-wrap{overflow-x:auto}
.tbl{width:100%;border-collapse:collapse}
.tbl th{text-align:left;font-weight:var(--w-med);font-size:var(--fs-cap);color:var(--muted);height:36px;padding:0 16px;
border-bottom:1px solid var(--line);white-space:nowrap}
.tbl td{height:48px;padding:8px 16px;border-bottom:1px solid var(--line);vertical-align:middle}
.tbl th:first-child,.tbl td:first-child{padding-left:20px}
.tbl th:last-child,.tbl td:last-child{padding-right:20px}
.tbl tbody tr:last-child td{border-bottom:0}
.tbl tbody tr{transition:background-color .15s}
.tbl tbody tr:hover{background:var(--hover-bg)}
.tbl .n{text-align:right;white-space:nowrap}
.tbl .nw{white-space:nowrap}
.tbl .main,.who .main{font-weight:var(--w-med)}
.tbl .sub,.who .sub{display:block;color:var(--muted);font-size:var(--fs-sm)}     /* a role under its name, in a card too */
.who{display:flex;align-items:center;gap:10px;min-width:0}
.who>span{min-width:0}
.mlist{display:none;list-style:none;margin:0;padding:0}
.mlist li{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 16px;border-top:1px solid var(--line)}
.mlist li:first-child{border-top:0}
.mlist .a{min-width:0;display:flex;align-items:center;gap:12px}
.mlist .a b{display:block;font-weight:var(--w-med)}
.mlist .a span span{display:block;color:var(--muted);font-size:var(--fs-sm)}
.mlist .z{display:flex;flex-direction:column;align-items:flex-end;gap:6px;flex:none;text-align:right}
.mlist .z .main{font-weight:var(--w-med)}
.tools{display:flex;gap:8px;align-items:center;padding:10px 12px;border-bottom:1px solid var(--line)}
.tools .search{width:280px}
.tools .sp{flex:1}
.pager{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 12px 10px 20px;
border-top:1px solid var(--line);font-size:var(--fs-sm);color:var(--muted)}
.pager .acts .btn{height:28px}
/* a status: a dot in its colour and the word in ink, in a hairline chip */
.badge{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 8px;border:1px solid var(--line);
border-radius:var(--r-btn);background:var(--surface);color:var(--ink);font-size:var(--fs-cap);font-weight:var(--w-med);
line-height:1;white-space:nowrap}
.badge::before{content:"";flex:none;width:6px;height:6px;border-radius:50%;background:var(--muted)}
.badge.good::before{background:var(--good-text)}
.badge.warn::before{background:var(--warn-text)}
.badge.bad::before{background:var(--bad-text)}
.badge.num{padding:0 7px;border-color:transparent;background:var(--sunk2);color:var(--neutral)}
.badge.num::before{display:none}
.av{width:32px;height:32px;border-radius:50%;flex:none;display:grid;place-items:center;background:var(--sunk2);
color:var(--neutral);font-size:12px;font-weight:var(--w-semi);overflow:hidden}
.av img{width:100%;height:100%;object-fit:cover;display:block}
.av.s{width:28px;height:28px}

/* tabs */
.tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);overflow-x:auto;scrollbar-width:none}
.tabs a{display:flex;align-items:center;gap:6px;height:40px;padding:0 10px;margin-bottom:-1px;
border-bottom:2px solid transparent;color:var(--muted);font-weight:var(--w-med);white-space:nowrap;
transition:color .15s,border-color .15s}
.tabs a:hover{color:var(--ink)}
.tabs a[aria-selected=true]{color:var(--ink);border-bottom-color:var(--ink)}
.tabs .ct{font-size:var(--fs-cap);color:var(--muted)}
.card .tabs{padding:0 10px}

/* detail */
.g-detail{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px}
.g-detail>div{display:flex;flex-direction:column;gap:16px;min-width:0}
.kv{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 24px}
.kv dt{font-size:var(--fs-sm);color:var(--muted)}
.kv dd{margin-top:2px;white-space:pre-line;overflow-wrap:anywhere}
.totals{margin-left:auto;width:min(100%,320px);display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 24px;
padding:16px 20px 20px}
.totals dt{color:var(--muted)}
.totals dd{text-align:right}
.totals .last{padding-top:12px;border-top:1px solid var(--line);font-weight:var(--w-semi);color:var(--ink)}
.tl{list-style:none;margin:0;padding:0}
.tl li{position:relative;display:grid;grid-template-columns:16px minmax(0,1fr);gap:10px;padding-bottom:16px}
.tl li:last-child{padding-bottom:0}
.tl li::before{content:"";width:7px;height:7px;margin:7px 0 0 4.5px;border-radius:50%;background:var(--surface);
border:1.5px solid var(--line-strong)}
.tl li:first-child::before{border-color:var(--ink);background:var(--ink)}
.tl li:not(:last-child)::after{content:"";position:absolute;left:8px;top:20px;bottom:0;width:1px;background:var(--line)}
.tl span{display:block;font-size:var(--fs-sm);color:var(--muted);margin-top:1px}

/* forms and settings */
.fs{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:16px 48px;padding:28px 24px;border-top:1px solid var(--line)}
.fs:first-child{border-top:0}
.fs h2,.set-h h2{font:var(--w-semi) var(--fs-body)/1.4 var(--body)}
.fs>div:first-child p,.set-h p{color:var(--muted);margin-top:4px;font-size:var(--fs-sm);text-wrap:pretty}
.fs>div:first-child p{max-width:36ch}
.fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px 16px;align-content:start}
.fields>.fld{grid-column:1/-1}
.fields>.fld.half{grid-column:auto}
.trow{display:flex;justify-content:space-between;align-items:center;gap:24px}
.trow b{display:block;font-weight:var(--w-med)}
.trow span{display:block;color:var(--muted);font-size:var(--fs-sm);margin-top:1px}
.form-foot{display:flex;justify-content:flex-end;gap:8px;padding:14px 24px;border-top:1px solid var(--line);background:var(--sunk)}
.stack{display:flex;flex-direction:column;gap:16px}
.set-h{padding:18px 20px 14px}
.row{display:flex;justify-content:space-between;align-items:center;gap:24px;padding:14px 20px;border-top:1px solid var(--line)}
.row>div:first-child{min-width:0}
.row b{display:block;font-weight:var(--w-med)}
.row span{display:block;color:var(--muted);font-size:var(--fs-sm);margin-top:1px}
.row .val{color:var(--ink);font-weight:var(--w-med);text-align:right}
.card.danger{border-color:color-mix(in srgb,var(--bad-text) 35%,var(--line))}
.danger .set-h h2{color:var(--bad-text)}

/* empty state: the columns to come, one line on why, one action; other ways in as a quiet list */
.empty .tbl-wrap{pointer-events:none}
.empty-b{padding:40px 20px 44px;max-width:620px}
.empty-b .ic{display:block;color:var(--muted);margin-bottom:14px}
.empty-b h2{font:var(--w-semi) var(--fs-lg)/1.3 var(--body);letter-spacing:-.01em;text-wrap:balance}
.empty-b p{margin-top:6px;color:var(--muted);max-width:56ch;text-wrap:pretty}
.empty-b .acts{margin-top:20px;gap:8px 20px}
.ways{border-top:1px solid var(--line);padding:0 8px 8px}
.ways h3{font-size:var(--fs-cap);font-weight:var(--w-med);color:var(--muted);padding:14px 12px 6px}
.ways ul{list-style:none;margin:0;padding:0}
.ways a{display:grid;grid-template-columns:18px minmax(0,1fr) 16px;gap:12px;align-items:center;padding:10px 12px;
border-radius:var(--r-s);transition:background-color .15s}
.ways a:hover{background:var(--hover-bg)}
.ways a>.i{color:var(--muted)}
.ways b{display:block;font-weight:var(--w-med)}
.ways a>span>span{display:block;color:var(--muted);font-size:var(--fs-sm)}

/* setup steps */
.prog{padding:18px 20px}
.prog .r{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.prog b{font-weight:var(--w-semi)}
.prog span{color:var(--muted);font-size:var(--fs-sm)}
.meter{height:4px;border-radius:2px;background:var(--sunk2);margin-top:12px;overflow:hidden}
.meter i{display:block;height:100%;border-radius:inherit;background:var(--ink)}
.steps{list-style:none;margin:0;padding:0}
.steps li{display:grid;grid-template-columns:24px minmax(0,1fr) auto;gap:14px;align-items:start;padding:18px 20px;
border-top:1px solid var(--line)}
.steps li:first-child{border-top:0}
.st{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;border:1px solid var(--line-strong);
color:var(--muted);font-size:12px;font-weight:var(--w-semi);font-variant-numeric:tabular-nums}
.steps li.done .st{background:var(--sunk2);border-color:transparent;color:var(--ink)}
.steps li.now .st{border:1.5px solid var(--ink);color:var(--ink)}
.steps h3{font:var(--w-semi) var(--fs-body)/1.4 var(--body);margin-top:2px}
.steps li.done h3{color:var(--muted);font-weight:var(--w-med)}
.steps p{margin-top:2px;color:var(--muted);font-size:var(--fs-sm);text-wrap:pretty}
.steps .done-t{display:inline-flex;align-items:center;gap:4px;color:var(--muted);font-size:var(--fs-sm);margin-top:3px}

/* marketing pages: sign-in, pricing, landing */
.site{max-width:1200px;margin:0 auto;padding:0 var(--mpad)}
.snav{display:flex;align-items:center;gap:32px;height:64px}
.snav .brand{padding:0;font-size:17px}
.snav .links{display:flex;gap:24px;color:var(--muted);font-weight:var(--w-med)}
.snav .links a:hover{color:var(--ink)}
.snav .sp{flex:1}
.snav .end{display:flex;align-items:center;gap:4px}
.snav .ib{display:none}
.kick{font-size:var(--fs-body);font-weight:var(--w-med);color:var(--muted);margin-bottom:16px}
.disp{font:var(--w-h1) var(--fs-display)/1.02 var(--head);letter-spacing:var(--track-d);text-transform:var(--upper);
text-wrap:balance}
.lead{font-size:var(--fs-lg);line-height:1.5;color:var(--muted);text-wrap:pretty;max-width:54ch}
.hero{padding-top:64px}
.hero .disp{max-width:15ch}
.hero .lead{margin-top:20px}
.hero .cta{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:32px}
.hero .note{margin-top:14px;font-size:var(--fs-sm);color:var(--muted)}
.shot{margin-top:56px}
.frame{border:1px solid var(--line);border-radius:var(--r-l);overflow:hidden;background:var(--surface);box-shadow:var(--lift)}
.view{position:relative;overflow:hidden;aspect-ratio:1440/900}
.view iframe{position:absolute;top:0;left:0;border:0;transform-origin:0 0;pointer-events:none}
.shot .frame.m{display:none}
.frame.m .view{aspect-ratio:390/844}
.howto{margin-top:112px}
.howto h2,.team h2,.faq h2{font:var(--w-h1) 36px/1.1 var(--head);letter-spacing:var(--track-d);text-transform:var(--upper);
max-width:20ch;text-wrap:balance;margin-bottom:40px}
.howto ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:24px 40px}
.howto li{padding-top:20px;border-top:1px solid var(--line)}
.howto .no{display:block;font:var(--w-h1) var(--fs-display2)/1 var(--head);letter-spacing:var(--track-d);
font-variant-numeric:tabular-nums;color:var(--ink);margin-bottom:20px}
.howto h3{font:var(--w-semi) var(--fs-md)/1.4 var(--body)}
.howto p{margin-top:6px;color:var(--muted);text-wrap:pretty}
.team{margin-top:112px}
.team ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:40px 32px}
.team .pic{aspect-ratio:4/5;margin-bottom:16px}
.av.xl{width:64px;height:64px;font-size:20px;margin-bottom:16px}
.team h3{font:var(--w-semi) var(--fs-md)/1.4 var(--body)}
.team .role{color:var(--muted)}
.team .bio{margin-top:8px;color:var(--muted);text-wrap:pretty;max-width:34ch}
.feats{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:24px 40px;margin-top:96px}
.feats>div{padding-top:20px;border-top:1px solid var(--line)}
.feats .i{color:var(--ink);margin-bottom:16px}
.feats h3{font:var(--w-semi) var(--fs-md)/1.4 var(--body)}
.feats p{margin-top:6px;color:var(--muted);text-wrap:pretty}
.hero.has-pic{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr);gap:56px;align-items:center;padding-top:48px}
.hero.has-pic .disp{max-width:13ch}
.pic{margin:0;border-radius:var(--r-l);overflow:hidden;background:var(--surface)}
.pic img{display:block;width:100%;height:100%;object-fit:cover}
.hero .pic{aspect-ratio:4/5}
.pic.has-card{position:relative}
.pcard{position:absolute;bottom:20px;max-width:min(300px,calc(100% - 40px));padding:14px 16px 15px;
border-radius:var(--r-m);background:var(--surface);color:var(--ink);box-shadow:var(--lift)}
.pcard.r{right:20px}.pcard.l{left:20px}.pcard.t{top:20px;bottom:auto}
.pcard .lbl{margin-bottom:4px;font-size:var(--fs-sm);color:var(--muted)}
.pcard p:last-child{font-weight:var(--w-semi);line-height:1.4;text-wrap:pretty}
.story{margin-top:112px;display:grid;gap:96px}
.story .chap{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:64px;align-items:center}
.story .chap:nth-child(even) .pic{order:2}
.story .pic{aspect-ratio:4/3}
.story h2{font:var(--w-h1) 36px/1.1 var(--head);letter-spacing:var(--track-d);text-transform:var(--upper);max-width:16ch;
text-wrap:balance}
.story .txt p:not(.kick){margin-top:16px;color:var(--muted);font-size:var(--fs-md);line-height:1.6;max-width:44ch;
text-wrap:pretty}
.proof{margin-top:112px;padding-top:56px;border-top:1px solid var(--line);display:grid;gap:64px}
.figs{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:32px 40px}
.figs .v{font:var(--w-h1) var(--fs-display2)/1 var(--head);letter-spacing:var(--track-d);font-variant-numeric:tabular-nums}
.figs .l{margin-top:12px;color:var(--muted);max-width:26ch;text-wrap:pretty}
.say{margin:0;max-width:34ch}
.say blockquote{margin:0;font:var(--w-h1) 32px/1.25 var(--head);letter-spacing:var(--track-d);text-wrap:balance}
.say figcaption{display:flex;align-items:center;gap:12px;margin-top:24px;color:var(--muted)}
.say figcaption b{color:var(--ink);font-weight:var(--w-semi)}
.proof.both{grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:48px 80px;align-items:start}
.proof.both .say{max-width:none}
.proof.both blockquote{font-size:40px;line-height:1.18}
.proof.both .figs{grid-template-columns:auto minmax(0,1fr);gap:0 28px}
.proof.both .figs>div{display:grid;grid-column:1/-1;grid-template-columns:subgrid;align-items:baseline;padding:18px 0;border-top:1px solid var(--line)}
.proof.both .figs>div:first-child{border-top:0;padding-top:4px}
.proof.both .figs .v{font-size:40px}
.proof.both .figs .l{margin-top:0}
.rv{transition:none}      /* without .motion (pictures, the check) a fade already running stops at its end */
html.motion .rv{opacity:0;transform:translateY(18px);transition:opacity .8s var(--ease),transform .8s var(--ease);
transition-delay:calc(var(--d,0) * 80ms)}
html.motion .rv.in{opacity:1;transform:none}
/* An app page's blocks enter once, in reading order: 8 px up and in, 280 ms each, 40 ms apart. Data does not
   move: figures and bars arrive with their block. Without .motion (pictures, the check, less motion) nothing does. */
@keyframes en{from{opacity:0;transform:translateY(8px)}}
html.motion .en{animation:en .28s var(--ease) backwards}
html.motion .e1{animation-delay:40ms}html.motion .e2{animation-delay:80ms}html.motion .e3{animation-delay:120ms}html.motion .e4{animation-delay:160ms}html.motion .e5{animation-delay:200ms}html.motion .e6{animation-delay:240ms}html.motion .e7{animation-delay:280ms}html.motion .e8{animation-delay:320ms}
.close{margin-top:112px;padding-top:56px;border-top:1px solid var(--line);display:flex;justify-content:space-between;
align-items:flex-end;gap:24px 48px;flex-wrap:wrap}
.close h2{font:var(--w-h1) 40px/1.08 var(--head);letter-spacing:var(--track-d);text-transform:var(--upper);max-width:20ch;
text-wrap:balance}
.close p{margin-top:12px;color:var(--muted);max-width:52ch}
.close .cta{display:flex;gap:8px;flex-wrap:wrap}
.foot{margin-top:96px;padding:24px 0 40px;border-top:1px solid var(--line);display:flex;justify-content:space-between;
align-items:center;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:var(--fs-sm)}
.foot .fl{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
.foot .brand{padding:0;height:auto;font-size:15px}
.foot nav{display:flex;gap:20px;flex-wrap:wrap}
.foot nav a:hover{color:var(--ink)}
.phead{display:flex;justify-content:space-between;align-items:flex-end;gap:24px 48px;flex-wrap:wrap;margin:72px 0 40px}
.phead>div{max-width:680px}
.phead .disp{font-size:var(--fs-display2)}
.phead .lead{margin-top:16px}
/* plans: columns of one block; each plan's four parts sit on the block's shared rows (subgrid) */
.plans{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));grid-template-rows:repeat(4,auto);
border:1px solid var(--line);border-radius:var(--r-m);background:var(--surface);overflow:hidden}
.plan{grid-row:span 4;display:grid;grid-template-rows:subgrid;row-gap:24px;padding:28px 28px 32px;
border-left:1px solid var(--line);min-width:0}
.plan:first-child{border-left:0}
.plan .nm{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.plan h2{font:var(--w-semi) var(--fs-md)/1.3 var(--body)}
.plan .rec{font-size:var(--fs-sm);font-weight:var(--w-med);line-height:1;color:var(--ink)}
.plan .pt{margin-top:6px;color:var(--muted);text-wrap:pretty}
.plan .pr{display:flex;align-items:baseline;gap:6px;flex-wrap:wrap}
.plan .price{font:var(--w-h1) 40px/1 var(--head);letter-spacing:var(--track-d)}
.plan .per{color:var(--muted)}
.feat{list-style:none;margin:0;padding:20px 0 0;border-top:1px solid var(--line);display:flex;flex-direction:column;
gap:10px;align-self:start}
.feat li{display:flex;gap:10px;align-items:flex-start}
.feat .i{color:var(--muted);margin-top:2px}
.mnote{color:var(--muted);font-size:var(--fs-sm);margin-top:20px}
.pm,.py{display:contents}
.plans .py,.plans.yr .pm{display:none}
.plans.yr .py{display:contents}
.faq{margin-top:96px;padding-top:56px;border-top:1px solid var(--line);display:grid;
grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:24px 64px}
.faq dl{margin:0;display:grid}
.faq dl>div{padding:20px 0;border-top:1px solid var(--line)}
.faq dl>div:first-child{border-top:0;padding-top:0}
.faq dt{font-weight:var(--w-semi)}
.faq dd{margin:6px 0 0;color:var(--muted);max-width:60ch;text-wrap:pretty}
/* sign-in: one calm column; with a panel, a plain field of the product's words beside it */
.auth{min-height:100vh;display:grid;grid-template-columns:minmax(0,1fr)}
.auth.split{grid-template-columns:minmax(0,5fr) minmax(0,6fr)}
.auth-panel{display:flex;flex-direction:column;justify-content:space-between;gap:48px;padding:28px 48px 56px;
background:var(--surface);border-right:1px solid var(--line)}
.auth-panel .brand{padding:0}
.auth-panel h2{font:var(--w-h1) 44px/1.06 var(--head);letter-spacing:var(--track-d);text-transform:var(--upper);
max-width:13ch;text-wrap:balance}
.auth-panel .pt{margin-top:16px;color:var(--muted);max-width:40ch;font-size:var(--fs-md);text-wrap:pretty}
.auth-col{display:flex;flex-direction:column;min-height:100vh;padding:28px var(--mpad) 28px}
.auth-top{display:flex;align-items:center;height:32px}
.auth-top .brand{padding:0}
.auth.split .auth-top{display:none}
.auth-main{flex:1;display:flex;align-items:center;justify-content:center;padding:40px 0}
.auth-box{width:100%;max-width:360px}
.auth-box h1{font:var(--w-h1) var(--fs-h1)/1.2 var(--head);letter-spacing:var(--track-h);text-transform:var(--upper)}
.auth-box>p{margin-top:6px;color:var(--muted)}
.auth-box form{margin-top:24px;display:flex;flex-direction:column;gap:16px}
.auth-box .btn{height:36px}
.prov{display:grid;gap:8px;margin-top:24px}
.or{display:flex;align-items:center;gap:12px;color:var(--muted);font-size:var(--fs-sm);margin-top:20px}
.or::before,.or::after{content:"";flex:1;height:1px;background:var(--line)}
.or+form{margin-top:20px}
.auth-box .alt{margin-top:24px;color:var(--muted)}
.auth-foot nav{display:flex;gap:20px;justify-content:center;flex-wrap:wrap;color:var(--muted);font-size:var(--fs-sm)}
.auth-foot nav a:hover{color:var(--ink)}

/* narrow desktop: an icon rail */
@media (min-width:760px) and (max-width:1199px){
:root{--side:64px;--pad:28px;--mpad:28px;--fs-display:52px}
.side{align-items:center;padding:12px 10px}
.side .lbl,.nav .ct,.side .brand b,.me>div{display:none}
.me{padding:12px 0 2px;justify-content:center}
.nav a{justify-content:center;padding:0;width:40px}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
.kpi{padding:14px 20px}
.kpi:nth-child(odd){padding-left:0;border-left:0}
.kpi:nth-child(-n+2){padding-top:2px}
.kpi:nth-child(n+3){border-top:1px solid var(--line)}
.g2,.g-detail{grid-template-columns:minmax(0,1fr)}
}

/* phone */
@media (max-width:759px){
:root{--pad:16px;--mpad:20px;--fs-body:15px;--fs-md:16px;--fs-lg:17px;--fs-h1:22px;--fs-stat:22px;--fs-display:40px;
--fs-display2:34px}
.app{display:block}
.side,.top{display:none}
.mtop{display:flex;position:sticky;top:0;z-index:5;align-items:center;height:56px;padding:0 6px 0 16px;
background:var(--bg);border-bottom:1px solid var(--line)}
.mtop .brand{padding:0;flex:1}
.mtab{display:grid;position:fixed;left:0;right:0;bottom:0;z-index:5;grid-template-columns:repeat(var(--tabs),minmax(0,1fr));
height:64px;padding-bottom:env(safe-area-inset-bottom);background:var(--surface);border-top:1px solid var(--line)}
.mtab a{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-width:0;padding:0 2px;
font-size:12px;color:var(--muted);font-weight:var(--w-med)}
.mtab a span{max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mtab a[aria-current=page]{color:var(--accent-text)}
.ib{width:44px;height:44px}
.page{padding:20px 16px 96px}
.ph{flex-direction:column;align-items:stretch;margin-bottom:20px}
.ph .acts{width:100%}
.ph .acts .btn{flex:1 1 0;min-width:0}
.btn{height:44px}
.btn-l{height:48px}
.inp,.search .inp{height:44px;font-size:16px}
.sw{width:52px;height:44px}
.sw::before{height:28px}
.sw::after{width:24px;height:24px;margin-top:-12px}
.sw[aria-checked=true]::after{transform:translateX(24px)}
.tabs a{height:44px}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr));margin:0 0 20px}
.kpi{padding:14px 12px 14px 16px}
.kpi:nth-child(odd){padding-left:0;border-left:0}
.kpi:nth-child(-n+2){padding-top:0}
.kpi:nth-child(n+3){border-top:1px solid var(--line)}
.g2,.g-detail{grid-template-columns:minmax(0,1fr)}
.card-h{padding:14px 16px 0}
.card-b{padding:14px 16px 16px}
.chart .on-desk{display:none}
.chart .on-phone{display:block}
.tbl-wrap{display:none}
.mlist{display:block}
.tools{padding:12px}
.tools .search{width:auto;flex:1}
.tools .sp{display:none}
.pager{padding:8px 8px 8px 16px}
.pager .acts .btn{height:44px}
.kv{grid-template-columns:minmax(0,1fr)}
.fs{grid-template-columns:minmax(0,1fr);padding:20px 16px}
.fields{grid-template-columns:minmax(0,1fr)}
.fields>.fld.half{grid-column:1/-1}
.form-foot{padding:16px}
.form-foot .btn{flex:1}
.row{padding:14px 16px}
.set-h{padding:16px 16px 12px}
.row.ctl-button,.row.ctl-select{flex-direction:column;align-items:stretch;gap:10px}
.row.ctl-button .btn{width:100%}
.row.ctl-select .sel{width:100%}
.empty-b{padding:28px 16px 32px}
.empty-b .acts{flex-direction:column;align-items:stretch}
.empty-b .acts .lnk{display:inline-flex;align-items:center;justify-content:center;min-height:44px}
.ways{padding:0 4px 4px}
.ways h3{padding:14px 12px 4px}
.ways a{min-height:56px}
.steps li{grid-template-columns:24px minmax(0,1fr);padding:16px}
.steps li>.btn,.steps li>.done-t{grid-column:2;justify-self:start}
.snav{height:60px;gap:8px}
.snav .links,.snav .end{display:none}
.snav .ib{display:grid;margin-right:-10px}
.snav .brand{min-height:44px}
.phead{margin:32px 0 28px}
.phead .seg{display:flex;width:fit-content}
.plans{grid-template-columns:minmax(0,1fr);grid-template-rows:none}
.plan{grid-row:auto;grid-template-rows:none;row-gap:18px;padding:22px 20px 24px;border-left:0;border-top:1px solid var(--line)}
.plan:first-child{border-top:0}
.hero{padding-top:36px}
.hero .cta .btn{flex:1 1 auto}
.shot{margin-top:44px}
.shot .frame.d{display:none}
.shot .frame.m{display:block;width:min(300px,82%);margin:0 auto}
.howto{margin-top:64px}
.howto h2,.team h2,.faq h2{font-size:28px;margin-bottom:28px}
.howto ol{grid-template-columns:minmax(0,1fr);gap:0}
.howto li{display:grid;grid-template-columns:44px minmax(0,1fr);padding:18px 0}
.howto .no{font-size:28px;margin:0}
.team{margin-top:64px}
.team ul{grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 16px}
.faq{margin-top:56px;padding-top:40px;grid-template-columns:minmax(0,1fr);gap:0}
.feats{grid-template-columns:minmax(0,1fr);gap:28px;margin-top:56px}
.hero.has-pic{grid-template-columns:minmax(0,1fr);gap:32px;padding-top:36px}
.hero .pic{aspect-ratio:4/3}
.hero .pic.has-card{aspect-ratio:auto;display:flex;flex-direction:column;border:1px solid var(--line)}
.pic.has-card img{aspect-ratio:4/3;height:auto}
.pcard{position:static;max-width:none;border-radius:0;box-shadow:none;padding:14px 16px 16px}
.story{margin-top:64px;gap:56px}
.story .chap{grid-template-columns:minmax(0,1fr);gap:24px}
.story .chap:nth-child(even) .pic{order:0}
.story h2{font-size:28px}
.proof{margin-top:64px;padding-top:40px;gap:40px}
.figs{grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 20px}
.figs .v{font-size:36px}
.figs .wide{grid-column:1/-1}
.proof.both .figs .wide{display:block}
.proof.both .figs .wide .l{margin-top:8px}
.say blockquote{font-size:24px}
.proof.both{grid-template-columns:minmax(0,1fr);gap:32px}
.proof.both blockquote{font-size:28px}
.proof.both .figs .v{font-size:32px}
.close{margin-top:64px;padding-top:40px}
.close h2{font-size:30px}
.close .cta{width:100%}
.close .btn{flex:1}
.foot{margin-top:56px}
.foot nav a,.auth-foot nav a{min-height:44px;min-width:44px;display:inline-flex;align-items:center;justify-content:center}
.auth.split{grid-template-columns:minmax(0,1fr)}
.auth-panel{order:2;gap:0;padding:28px var(--mpad) 32px;border-right:0;border-top:1px solid var(--line)}
.auth-panel .brand{display:none}
.auth-panel h2{font-size:26px}
.auth.split .auth-col{min-height:0}
.auth.split .auth-top{display:flex}
.auth-col{padding:8px var(--mpad) 16px}
.auth-top{height:56px}
.auth-top .brand{min-height:44px}
.auth-main{align-items:flex-start;padding:28px 0 32px}
.auth-box h1{font-size:24px}
.auth-box .btn{height:44px}
.fld .lbrow .lnk{display:inline-flex;align-items:center;min-height:44px;margin:-12px 0}
.card-h .more,.crumb a{display:inline-flex;align-items:center;min-height:44px}
.crumb{margin:-10px 0 0}
.seg button{height:44px}
.chk{min-height:44px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""


def check_contrast(theme: Theme) -> list[str]:
    """Pairs a screen draws text with, for the theme tests."""
    k = colors(theme)
    pairs = [("ink", "surface"), ("ink", "bg"), ("muted", "surface"), ("muted", "bg"), ("accent_text", "surface"),
             ("on_accent", "accent"), ("good", "good_soft"), ("warn", "warn_soft"), ("bad", "bad_soft"),
             ("good_text", "surface"), ("bad_text", "surface"), ("neutral", "neutral_soft"),
             ("accent_on_soft", "accent_soft"), ("on_slab", "slab"), ("slab_muted", "slab")]
    return [f"{a} on {b}: {contrast(k[a], k[b]):.2f}" for a, b in pairs if contrast(k[a], k[b]) < 4.5]
