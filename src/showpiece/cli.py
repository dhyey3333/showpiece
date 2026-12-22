"""showpiece build SPEC.json   -> builds what the spec describes, checks it and writes a contact sheet to look at:
                                  a deck (<name>.pptx + <name>.html), a poster ("poster": <name>-<size>.pptx, .html,
                                  .pdf, .png for each size) or app screens ("ui": <name>-<screen>.html, PNGs at
                                  desktop and phone width)
showpiece themes               -> the palettes and type pairings
showpiece layouts              -> the slide layouts and their fields
showpiece posters              -> the poster layouts, their fields and the sizes
showpiece screens              -> the UI screen layouts, their fields and the icon names
showpiece doctor               -> checks Python, the packages and the browser

Exit codes: 0 PASS; 1 the check found a FAIL (the files were written: fix and build again); 2 a wrong command line;
3 the spec has problems (nothing was written); 4 doctor found a problem."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, check
from .fonts import PAIRINGS
from .layouts import LAYOUTS, build_slides
from .theme import PALETTES, is_dark

PASS, CHECK_FAILED, SPEC_PROBLEM, DOCTOR_PROBLEM = 0, 1, 3, 4


def _kb(p: Path) -> str:
    return f"{p.stat().st_size / 1024:,.0f} KB"


def build(args) -> int:
    spec_path = Path(args.spec)
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"FAIL: {spec_path} is not valid JSON: {e}")
        return SPEC_PROBLEM
    except FileNotFoundError:
        print(f"FAIL: no spec at {spec_path}")
        return SPEC_PROBLEM
    if isinstance(spec, dict) and "poster" in spec:
        return build_poster(args, spec, spec_path)
    if isinstance(spec, dict) and "ui" in spec:
        return build_ui(args, spec, spec_path)
    name = spec.get("name") or spec_path.stem
    out = Path(args.out) if args.out else spec_path.parent / "out"
    cache = out / ".cache"
    args.formats = args.formats or "pptx,html"
    try:
        slides, theme, problems = build_slides(spec, spec_path.parent, cache)
    except ValueError as e:
        problems, slides = [str(e)], []
    if problems:
        print(f"FAIL: the spec has {len(problems)} problem(s); nothing was written:")
        for p in problems:
            print(f"  - {p}")
        return SPEC_PROBLEM
    from . import render_html, render_pptx  # imported late so `themes` and `layouts` work without python-pptx
    made = []
    title = spec.get("title", name)
    if "pptx" in args.formats:
        made.append(render_pptx.render(slides, theme, out / f"{name}.pptx", cache, title))
    if "html" in args.formats:
        made.append(render_html.render(slides, theme, out / f"{name}.html", cache, title, spec.get("lang", "en")))
    print("built: " + ", ".join(f"{p} ({_kb(p)})" for p in made) + f"; {len(slides)} slides")

    found = check.static(slides)
    result = {"static": found}
    if "html" in args.formats and not args.no_browser:
        shots = [int(x) for x in args.shots.split(",")] if args.shots else []
        for old in out.glob("slide-[0-9][0-9].png"):    # an earlier round's shots would pass for this round's
            old.unlink()
        b = check.browser(out / f"{name}.html", len(slides), out, shots)
        result["browser"] = b
        if b.get("bad_shots"):
            found.append({"level": "WARN", "slide": 0, "msg": f"--shots {','.join(map(str, b['bad_shots']))}: the deck "
                                                              f"has slides 1 to {len(slides)}; no picture was saved"})
        if "skipped" in b:
            found.append({"level": "WARN", "slide": 0, "msg": f"browser check skipped: {b['skipped']}"})
        elif "error" in b.get("qa", {}):
            found.append({"level": "WARN", "slide": 0, "msg": f"browser check: {b['qa']['error']}"})
        else:
            missing = [f for f, ok in b["qa"]["fonts"].items() if not ok]
            if missing:
                found.append({"level": "WARN", "slide": 0, "msg": f"fonts did not load in the browser (offline?): "
                                                                  f"{', '.join(missing)}; overflow was measured with "
                                                                  f"fallback fonts"})
            for s in b["qa"]["slides"]:
                for o in s["overflow"]:
                    found.append({"level": "FAIL", "slide": s["n"],
                                  "msg": f"text '{o['name']}' overflows its box in the browser by "
                                         f"{max(o['extra_h_pt'], o['extra_w_pt']):.0f} pt: shorten it"})
    b = result.get("browser", {})
    look = [b["sheet"], *b.get("shots", [])] if b.get("sheet") else []
    return report(out, "deck", found, look, {"browser": b} if b else {})


def build_poster(args, spec: dict, spec_path: Path) -> int:
    from . import poster as P
    name = spec.get("name") or spec_path.stem
    out = Path(args.out) if args.out else spec_path.parent / "out"
    cache = out / ".cache"
    posters, theme, problems = P.build_posters(spec, spec_path.parent, cache)
    if problems:
        print(f"FAIL: the spec has {len(problems)} problem(s); nothing was written:")
        for p in problems:
            print(f"  - {p}")
        return SPEC_PROBLEM
    from . import render_html, render_pptx
    fmts = set((args.formats or "pptx,html,pdf,png").split(","))
    chrome = None if args.no_browser else check.find_chrome()
    title = spec.get("title") or spec["poster"].get("title") or name
    found, made, shots, seen = [], [], [], {}
    for p in posters:
        stem = f"{name}-{p.size}"
        if "pptx" in fmts:
            made.append(render_pptx.render([p.slide], theme, out / f"{stem}.pptx", cache, title, (p.W, p.H)))
        html = render_html.render([p.slide], theme, out / f"{stem}.html", cache, title, spec.get("lang", "en"),
                                  (p.W, p.H))
        for f in check.static([p.slide], p.W, p.H, P.rules(p)):
            found.append({**f, "slide": 0, "msg": f"{p.size}: {f['msg']}"})
        if chrome:
            qa = check.browser(html, 1, out, sheet=False).get("qa", {})
            seen[p.size] = ({"error": qa["error"]} if "error" in qa else
                            {"fonts": qa["fonts"], "overflow": qa["slides"][0]["overflow"]})
            if "error" in qa:
                found.append({"level": "WARN", "slide": 0, "msg": f"{p.size}: browser check: {qa['error']}"})
            else:
                missing = [f for f, ok in qa["fonts"].items() if not ok]
                if missing:
                    found.append({"level": "WARN", "slide": 0, "msg": f"{p.size}: fonts did not load in the browser "
                                                                      f"(offline?): {', '.join(missing)}"})
                for o in qa["slides"][0]["overflow"]:
                    found.append({"level": "FAIL", "slide": 0,
                                  "msg": f"{p.size}: text '{o['name']}' overflows its box in the browser by "
                                         f"{max(o['extra_h_pt'], o['extra_w_pt']):.0f} pt: shorten it"})
            pdf, png = out / f"{stem}.pdf", out / f"{stem}.png"
            for bad in P.export(chrome, html, p, pdf if "pdf" in fmts else None, png if "png" in fmts else None):
                found.append({"level": "FAIL", "slide": 0, "msg": bad})
            made += [f for f, k in ((pdf, "pdf"), (png, "png")) if k in fmts and f.exists()]
            if png.exists():
                shots.append((f"{p.size}: {p.label}", png))
        elif fmts & {"pdf", "png"}:
            found.append({"level": "WARN", "slide": 0, "msg": "no Chrome, Edge or Chromium: no PDF or PNG was made, "
                                                              "and text overflow was not measured"})
        if "html" in fmts:
            made.append(html)
        else:
            html.unlink()
    print("built: " + ", ".join(f"{p} ({_kb(p)})" for p in made))
    sheet = P.contact_sheet(shots, out / "contact-sheet.png") if shots else None
    return report(out, "poster", found, [sheet] if sheet else [], {"browser": seen} if seen else {})


def report(out: Path, kind: str, found: list[dict], look: list, extra: dict | None = None) -> int:
    """The same ending for decks, posters and screens: check.json (result first, then every finding), the findings
    printed FAIL first, the pictures to look at, and the exit code."""
    fails = [f for f in found if f["level"] == "FAIL"]
    warns = [f for f in found if f["level"] == "WARN"]
    result = "FAIL" if fails else "PASS"
    out.mkdir(parents=True, exist_ok=True)
    (out / "check.json").write_text(json.dumps({"result": result, "kind": kind, "fails": len(fails),
                                                "warns": len(warns), "findings": found, **(extra or {})}, indent=2,
                                               default=str), encoding="utf-8")
    print(f"check: {len(fails)} FAIL, {len(warns)} WARN")
    for f in sorted(found, key=lambda f: (f["level"] != "FAIL", f.get("slide", 0))):
        where = f"slide {f['slide']}: " if f.get("slide") else ""
        print(f"  {f['level']} {where}{f['msg']}")
    if look:
        print("look at: " + " and ".join(str(p) for p in look))
    print(f"RESULT: {result}")
    return CHECK_FAILED if fails else PASS


def posters(_args) -> int:
    from .poster import DETAILS, FIELDS, PAGES
    print("poster layouts (poster.layout):")
    for k, v in FIELDS.items():
        print(f"  {k:9} {v}")
    print(f"\n  every poster: {DETAILS}")
    print("\nsizes (\"size\": one, or \"sizes\": several; default a3):")
    for k, (_, _, label) in PAGES.items():
        print(f"  {k:9} {label}")
    print("\noverrides: fields that change for some sizes, e.g. a shorter subtitle on a phone:\n"
          "  \"overrides\": {\"social\": {\"subtitle\": \"...\"}, \"story\": {\"cta\": null}}\n"
          "  keys: print, social or a size; null removes a field")
    return 0


def build_ui(args, spec: dict, spec_path: Path) -> int:
    from . import ui as UI
    name = spec.get("name") or spec_path.stem
    out = Path(args.out) if args.out else spec_path.parent / "out"
    screens, theme, problems = UI.build_screens(spec, spec_path.parent)
    if problems:
        print(f"FAIL: the spec has {len(problems)} problem(s); nothing was written:")
        for p in problems:
            print(f"  - {p}")
        return SPEC_PROBLEM
    fmts = set((args.formats or "html,png").split(","))
    devices = spec.get("devices") or list(UI.DEVICES)
    bad = [d for d in devices if d not in UI.DEVICES]
    if bad:
        print(f"FAIL: unknown device {', '.join(bad)}; choose from: {', '.join(UI.DEVICES)}")
        return SPEC_PROBLEM
    chrome = None if args.no_browser else check.find_chrome()
    out.mkdir(parents=True, exist_ok=True)
    work = out / ".work"
    found, made, rows = [], [], []
    for sc in screens:
        html = out / f"{name}-{sc.name}.html"
        html.write_text(sc.html, encoding="utf-8")
        if "html" in fmts:
            made.append(html)
        pngs = {}
        for d in devices if chrome else []:
            png = out / f"{name}-{sc.name}-{d}.png" if "png" in fmts else None
            res = UI.look(chrome, sc, d, work, png)
            if "error" in res:
                # the browser check is the screen's only check: no report is a failure, not a pass
                found.append({"level": "FAIL", "msg": f"{sc.name} ({d}): could not check it: {res['error']}"})
                continue
            for it in res["items"]:
                found.append({**it, "msg": f"{sc.name} ({d}): {it['msg']}"})
            missing = sorted({f"{f} {w}" for f, w, ok in res["faces"] if not ok})
            if missing:
                found.append({"level": "WARN", "msg": f"{sc.name} ({d}): fonts did not load (offline?): "
                                                      f"{', '.join(missing)}"})
            made += res.get("pngs", [])
            if png and png.exists():
                pngs[d] = png
        rows.append((sc.name, pngs.get("desktop"), pngs.get("phone")))
        if "html" not in fmts:
            html.unlink()
    if args.no_browser:
        found.append({"level": "WARN", "msg": "browser check skipped (--no-browser): no PNGs were made and nothing "
                                              "was checked"})
    elif not chrome:
        found.append({"level": "WARN", "msg": "no Chrome, Edge or Chromium: no PNGs were made and nothing was "
                                              "checked in a browser"})
    print("built: " + ", ".join(f"{p.name} ({_kb(p)})" for p in made) + f"; {len(screens)} screens")
    sheet = UI.contact_sheet(rows, out / "contact-sheet.png") if any(r[1] or r[2] for r in rows) else None
    return report(out, "screens", found, [sheet] if sheet else [])


def screens(_args) -> int:
    from .icons import ICONS
    from .ui import APP_FIELDS, FIELDS
    print("screen layouts (ui.screens[].layout); * = required:")
    for k, v in FIELDS.items():
        print(f"  {k:10} {v}")
    print(f"\n  {APP_FIELDS}")
    print("  every app screen: nav (the nav label it sits under; default its title)")
    print("\ndevices (top of the spec, default both): desktop (1440 px), phone (390 px)")
    print("\nicons: " + ", ".join(ICONS))
    return 0


def themes(_args) -> int:
    print("palettes (theme.palette):")
    for k, v in PALETTES.items():
        print(f"  {k:10} {'dark ' if is_dark(v['bg']) else 'light'}  "
              f"bg {v['bg']}  ink {v['ink']}  accent {v['accent']}")
    print("type pairings (theme.type):")
    for k, v in PAIRINGS.items():
        print(f"  {k:10} headlines {v['head']}{' (caps)' if v['upper'] else ''}, text {v['body']}")
    print("theme.accent: a brand colour (#RRGGBB) replaces the palette's accent; theme.radius: sharp | soft | round")
    return 0


def layouts(_args) -> int:
    from .layouts import COMMON, FIELDS
    for k in LAYOUTS:
        print(f"  {k:10} {FIELDS.get(k, '')}")
    print(f"\n  {COMMON}")
    print("  deck motion (top of the spec): none (default) | morph: keyed shapes glide between slides | "
          "auto: morph, then content arrives by itself | click: morph, then content arrives one group per click")
    return 0


def doctor(_args) -> int:
    """Everything a build needs, checked in one go, with what to do about each problem."""
    problems, notes = [], [f"showpiece {__version__}"]
    v = sys.version_info
    if v < (3, 10):
        problems.append(f"Python {v.major}.{v.minor}: Showpiece needs 3.10 or newer")
    else:
        notes.append(f"Python {v.major}.{v.minor}.{v.micro}")
    for mod, pkg in (("pptx", "python-pptx"), ("PIL", "Pillow")):
        try:
            m = __import__(mod)
            notes.append(f"{pkg} {getattr(m, '__version__', '?')}")
        except ImportError:
            problems.append(f"{pkg} is not installed: python -m pip install \"python-pptx>=1.0,<2\" \"Pillow>=10\" "
                            f"(ask the user first)")
    chrome = check.find_chrome()
    if chrome:
        notes.append(f"browser {chrome}")
    else:
        notes.append("WARN no Chrome, Edge or Chromium: decks and screens build but nothing is measured, and posters "
                     "get no PDF or PNG. Set SHOWPIECE_CHROME to the browser's path if it is installed somewhere "
                     "unusual.")
    for n in notes:
        print(("  " if n.startswith("WARN") else "  ok ") + n)
    for p in problems:
        print(f"  FAIL {p}")
    print("RESULT: " + ("FAIL" if problems else "PASS"))
    return DOCTOR_PROBLEM if problems else PASS


EXAMPLES = """examples (or python -m showpiece ...):
  showpiece build deck.json                   build, check, write out/contact-sheet.png
  showpiece build deck.json --shots 2,5       also save slides 2 and 5 at full size
  showpiece build poster.json --formats pdf,png
  showpiece themes                            palettes and type pairings to choose from
  showpiece doctor                            is everything installed?

exit codes: 0 PASS, 1 the check found a FAIL, 2 a wrong command line, 3 the spec has problems (nothing written),
4 doctor found a problem"""


def utf8_output() -> None:
    """Print any script. Windows prints to a pipe or a file (an agent reading the build) in its ANSI code page, which
    has no Devanagari, no Japanese and no arrows, so a finding that quoted such text crashed the build. Pipes and
    files get UTF-8; a console keeps its own encoding (Windows' takes any character), and nothing ever raises."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv=None) -> int:
    utf8_output()
    ap = argparse.ArgumentParser(prog="showpiece", description="Designed decks, posters and app screens from a JSON "
                                 "spec, checked in a real browser.", epilog=EXAMPLES,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build and check a deck, a poster or app screens from a JSON spec",
                       epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    b.add_argument("spec")
    b.add_argument("--out", help="output folder (default: out/ next to the spec)")
    b.add_argument("--formats", help="deck: pptx,html (default both); poster: pptx,html,pdf,png (default all); "
                                     "screens: html,png (default both)")
    b.add_argument("--shots", help="also save these slides full size, e.g. 2,5")
    b.add_argument("--no-browser", action="store_true", help="skip the browser check")
    b.set_defaults(fn=build)
    sub.add_parser("themes").set_defaults(fn=themes)
    sub.add_parser("layouts").set_defaults(fn=layouts)
    sub.add_parser("posters").set_defaults(fn=posters)
    sub.add_parser("screens").set_defaults(fn=screens)
    sub.add_parser("doctor", help="check Python, the packages and the browser").set_defaults(
        fn=doctor)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
