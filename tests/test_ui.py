"""UI screens: every layout builds, the parts follow the rules, bad specs say what is wrong, and the browser check
finds the problems it is there to find."""
import copy
import json
import re
import xml.etree.ElementTree as ET

import pytest
from PIL import Image

from conftest import ROOT
from showpiece import check, cli, ui as U, ui_style as S
from showpiece.icons import ICONS, guess, icon
from showpiece.theme import PALETTES, Theme

UI = ROOT / "dev" / "ui"
CHROME = check.find_chrome()
needs_chrome = pytest.mark.skipif(not CHROME, reason="needs Chrome, Edge or Chromium")


def spec() -> dict:
    return json.loads((UI / "tallybird.json").read_text(encoding="utf-8"))


def build(sp: dict) -> list[U.Screen]:
    screens, _, problems = U.build_screens(sp, UI)
    assert problems == []
    return screens


def problems_of(sp: dict) -> list[str]:
    return U.build_screens(sp, UI)[2]


def one(sp: dict, layout: str) -> dict:
    """The spec with only the screens of one layout (and the one a landing page previews)."""
    sp = copy.deepcopy(sp)
    keep = [s for s in sp["ui"]["screens"] if s["layout"] == layout or (layout == "landing" and s["name"] == "overview")]
    sp["ui"]["screens"] = keep
    return sp


# --- without a browser ----------------------------------------------------------------------------------------------

def test_the_fixture_has_every_layout_and_each_builds():
    screens = build(spec())
    assert {s.layout for s in screens} == set(U.SCREENS)
    for s in screens:
        assert s.html.startswith("<!doctype html>") and '<meta name="viewport"' in s.html
        assert "fonts.googleapis.com" in s.html


@pytest.mark.parametrize("palette", list(PALETTES))
def test_every_palette_gives_readable_text_for_every_ui_pair(palette):
    assert S.check_contrast(Theme(palette=palette)) == []


def test_the_same_spec_gives_the_same_files():
    a = [s.html for s in build(spec())]
    b = [s.html for s in build(spec())]
    assert a == b


@pytest.mark.parametrize("text,want", [("Paid", "good"), ("Unpaid", "bad"), ("Overdue", "bad"), ("Due soon", "warn"),
                                       ("Partially paid", "warn"), ("Cancelled", "bad"), ("In progress", "warn"),
                                       ("Completed", "good"), ("Renewed", ""), ("Archived", "")])
def test_a_status_takes_its_colour_from_its_words(text, want):
    assert U.tone(text) == want


def test_a_table_is_also_a_list_for_phones_with_the_status_and_amount_on_the_right():
    sp = one(spec(), "table")
    html = build(sp)[0].html
    assert '<table class="tbl">' in html and '<ul class="mlist">' in html
    first = re.search(r'<ul class="mlist"><li>(.*?)</li>', html).group(1)
    assert "Halden &amp; Co" in first and "£4,800.00" in first and 'class="badge bad"' in first
    assert "INV-0142" in first                        # the rest of the row becomes one quiet line
    # numbers are right-aligned in the table, the status column is found by its name
    assert '<th scope="col" class=n>Amount</th>' in html


def test_the_phone_tab_bar_keeps_four_sections_and_more():
    sp = one(spec(), "dashboard")
    sp["ui"]["app"]["nav"] = ["Overview", "Invoices", "Clients", "Payments", "Reports", "Projects", "Team"]
    html = build(sp)[0].html
    tabs = re.search(r'<nav class="mtab"[^>]*>(.*?)</nav>', html).group(1)
    assert re.findall(r"<span>(.*?)</span>", tabs) == ["Overview", "Invoices", "Clients", "Payments", "More"]
    assert "--tabs:5" in html


def test_a_chart_drops_x_labels_to_fit_but_always_keeps_the_last():
    c = U.UCtx(Theme(), UI, {}, {}, S.colors(Theme()), S.fonts(Theme()))
    ch = spec()["ui"]["screens"][0]["chart"]
    phone = U.chart_svg(c, ch, U.PHONE_W - 32, 200)
    desk = U.chart_svg(c, ch, 700, 260)
    months = ch["categories"]
    shown = lambda svg: [m for m in months if f">{m}</text>" in svg]  # noqa: E731
    assert shown(desk) == months
    assert shown(phone)[-1] == "Nov" and len(shown(phone)) < len(months)
    assert ">£0</text>" in desk and ">£60k</text>" in desk     # zero drops its unit


def test_a_chart_of_values_under_one_labels_its_steps_with_their_decimals():
    c = U.UCtx(Theme(), UI, {}, {}, S.colors(Theme()), S.fonts(Theme()))
    ch = {"kind": "column", "categories": ["Apr", "May", "Jun"], "series": [{"name": "MWh", "values": [0.31, 0.52, 0.4]}]}
    svg = U.chart_svg(c, ch, 700, 260)
    labels = re.findall(r'text-anchor="end"[^>]*>([^<]*)</text>', svg)
    assert labels == ["0", "0.2", "0.4", "0.6"], labels


def test_a_chart_says_what_it_can_draw():
    c = U.UCtx(Theme(), UI, {}, {}, S.colors(Theme()), S.fonts(Theme()))
    ch = {"kind": "pie", "categories": ["a", "b"], "series": [{"values": [1, 2]}]}
    with pytest.raises(U.SpecError, match="line .* or column"):
        U.chart_svg(c, ch, 600, 200)
    ch = {"categories": ["a", "b"], "series": [{"name": n, "values": [1, 2]} for n in "xyz"]}
    with pytest.raises(U.SpecError, match="1 or 2 series"):
        U.chart_svg(c, ch, 600, 200)


@pytest.mark.parametrize("break_it,says", [
    (lambda sp: sp["ui"]["screens"][0].update(layout="kanban"), "unknown layout 'kanban'; choose one of: dashboard"),
    (lambda sp: sp["ui"]["screens"][3]["sections"][0]["fields"][0].pop("label"), "every form field needs a label"),
    (lambda sp: sp["ui"]["screens"][1]["table"]["rows"][0].pop(), "row 1 has 5 cells for 6 columns"),
    (lambda sp: sp["ui"]["screens"][9].update(preview="reports"), "preview 'reports' is not a screen built before it"),
    (lambda sp: sp["ui"]["app"].pop("nav"), "an app's screens need its navigation"),
    (lambda sp: sp["ui"]["screens"][5].update(icon="unicorn"), "unknown icon 'unicorn'"),
    (lambda sp: sp["ui"]["screens"][0].update(actions=["A", "B", "C", "D"]), "up to 3 actions"),
    (lambda sp: sp["theme"].update(radius="blobby"), "choose one of: sharp, soft, round"),
])
def test_a_bad_spec_says_what_is_wrong_and_where(break_it, says):
    sp = spec()
    break_it(sp)
    probs = problems_of(sp)
    assert len(probs) == 1 and says in probs[0], probs


def test_every_icon_is_well_formed_svg_and_nav_labels_find_one():
    for name in ICONS:
        root = ET.fromstring(icon(name))
        assert root.get("viewBox") == "0 0 24 24" and root.get("aria-hidden") == "true"
    assert guess("Invoices") in ICONS and guess("Settings") == "settings" and guess("Zebra crossings") == "layers"
    for label in ["Overview", "Invoices", "Clients", "Payments", "Reports", "Settings", "Team", "Messages", "Orders"]:
        assert guess(label) != "layers", label


def test_initials_for_avatars_without_a_picture():
    assert U.initials("Halden & Co") == "HC" and U.initials("Priya Shah") == "PS" and U.initials("leeds js") == "LJ"


def test_the_cli_lists_the_layouts_and_fails_a_bad_spec_without_writing(tmp_path, capsys):
    assert cli.main(["screens"]) == 0
    out = capsys.readouterr().out
    assert all(k in out for k in U.SCREENS) and "receipt" in out
    sp = spec()
    sp["ui"]["screens"][0]["layout"] = "kanban"
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(sp), encoding="utf-8")
    assert cli.main(["build", str(f), "--out", str(tmp_path / "out"), "--no-browser"]) == cli.SPEC_PROBLEM
    assert "unknown layout" in capsys.readouterr().out and not (tmp_path / "out").exists()


def test_without_a_browser_the_html_is_written_and_the_skip_is_said(tmp_path, capsys):
    sp = one(spec(), "pricing")
    f = UI / "_t_pricing.json"
    try:
        f.write_text(json.dumps(sp), encoding="utf-8")
        assert cli.main(["build", str(f), "--out", str(tmp_path), "--no-browser"]) == 0
    finally:
        f.unlink()
    out = capsys.readouterr().out
    assert (tmp_path / "tallybird-pricing.html").exists() and "--no-browser" in out


# --- the template tells stay gone -----------------------------------------------------------------------------------

def screens_of(sp: dict) -> dict:
    return {s.layout: s.html for s in build(sp)}


@pytest.mark.parametrize("fixture", ["tallybird", "tallydark"])
def test_none_of_the_template_tells_come_back(fixture):
    sp = json.loads((UI / f"{fixture}.json").read_text(encoding="utf-8"))
    h = screens_of(sp)
    every = "".join(h.values())
    # the logo is the name set in type with a drawn mark, never a letter in a coloured square
    assert 'class="mark"' not in every
    assert re.search(r'class="brand"><svg class="mk"[^>]*>.*?</svg><b>Tallybird</b>', h["dashboard"])
    # the figures are one strip, not a row of identical cards; the line chart has no area fill or gradient
    assert 'class="kpis"' in h["dashboard"] and "card stat" not in h["dashboard"]
    assert "gradient" not in every.lower() and "url(#" not in h["dashboard"]
    # the product shot has no fake browser bar or phone bezel; the features' icons sit bare
    assert "<i></i><i></i><i></i>" not in h["landing"] and "pframe" not in h["landing"]
    assert 'class="ic"' not in re.search(r'<section class="feats".*?</section>', h["landing"]).group(0)
    # the closing call is on the page, not a coloured banner; sign-in has no testimonial
    assert "btn-inv" not in h["landing"] and "<blockquote" not in h["signin"]
    # pricing marks the recommended plan once: a word by its name and the one primary button in the plans
    plans = re.search(r'<div class="plans".*?</main>', h["pricing"]).group(0)
    assert plans.count("btn-p") == 1 and plans.count('class="rec"') == 1 and "badge" not in plans
    # an empty state has one button; the second way in is a link, other ways a quiet list, not cards
    empty = h["empty"]
    assert empty.count('class="btn ') == 1 and "card idea" not in empty


def test_an_empty_state_can_show_the_columns_it_will_fill():
    sp = one(spec(), "empty")
    sp["ui"]["screens"][0].update(columns=["Client", "Email", "Owed"], ideas=[])
    html = build(sp)[0].html
    assert re.findall(r'<th scope="col">(.*?)</th>', html) == ["Client", "Email", "Owed"]
    assert '<a href="#" class="lnk">Import from CSV</a>' in html and 'class="ways"' not in html


def test_the_mark_is_chosen_named_or_left_out():
    sp = one(spec(), "dashboard")
    sp["ui"]["app"].pop("mark", None)
    a, b = build(sp)[0].html, build(sp)[0].html
    assert a == b and '<svg class="mk"' in a                # no choice: the same shape from the name every time
    sp["ui"]["app"]["mark"] = "none"
    assert '<div class="brand"><b>Tallybird</b></div>' in build(sp)[0].html
    sp["ui"]["app"]["mark"] = "swoosh"
    probs = problems_of(sp)
    assert len(probs) == 1 and "ui.app.mark: 'swoosh'; choose one of: split" in probs[0]


def test_the_accent_is_kept_for_the_primary_action_and_where_you_are():
    """The accent paints the primary button, the current place in the navigation and the keyboard focus ring.
    Status colours paint only the status dots and the words of a change; everything else is ink and hairlines."""
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", S.CSS)
    accent = {sel.strip() for sel, body in rules if re.search(r"var\(--accent(-text)?\)", body)}
    assert accent == {":focus-visible", ".btn-p", ".btn-p:hover", ".nav a[aria-current=page] .i",
                      ".mtab a[aria-current=page]"}, accent
    status = {sel.strip() for sel, body in rules if re.search(r"var\(--(good|warn|bad)(-text|-soft)?\)", body)}
    assert status <= {".badge.good::before", ".badge.warn::before", ".badge.bad::before", ".good-t", ".bad-t",
                      ".btn-d", ".fld.bad .inp", ".fld .err", ".card.danger", ".danger .set-h h2"}, status


# --- in a browser ---------------------------------------------------------------------------------------------------

def measure(sc: U.Screen, device: str, js: str, tmp_path) -> dict:
    """Run `js` (an expression giving JSON-able data) on a screen drawn at a device's width."""
    w, h = U.DEVICES[device]
    probe = ("<script>(async()=>{const f=document.getElementById('s');"
             "for(let k=0;k<400&&!(window.loaded&&f.contentDocument.body&&f.contentDocument.body.childElementCount);k++)"
             "await new Promise(r=>setTimeout(r,50));const d=f.contentDocument;await d.fonts.ready;"
             f"const out=(()=>{{{js}}})();const s=document.createElement('script');s.type='application/json';"
             "s.id='m';s.textContent=JSON.stringify(out);document.body.append(s)})()</script>")
    page = tmp_path / f"{sc.name}-{device}-m.html"
    page.write_text(U.frame_page(sc.html, w, h, False).replace("</body>", probe + "</body>"), encoding="utf-8")
    dom = check._chrome(CHROME, ["--virtual-time-budget=20000", f"--window-size={max(w, 600)},{h + 160}",
                                 "--dump-dom", page.resolve().as_uri()]).stdout
    return json.loads(re.search(r'<script type="application/json" id="m">(.*?)</script>', dom, re.S).group(1))


@needs_chrome
def test_every_plans_button_and_feature_list_start_at_the_same_height(tmp_path):
    # the plans' blurbs differ in length (and Solo has fewer features): the parts still line up across the row
    sp = one(spec(), "pricing")
    sp["ui"]["screens"][0]["plans"][2]["text"] = "For larger teams with several brands, currencies and approvals."
    sc = build(sp)[0]
    got = measure(sc, "desktop", "const top=q=>[...d.querySelectorAll(q)].map(e=>e.getBoundingClientRect().top);"
                                 "return {btn:top('.plan .btn'),feat:top('.plan .feat'),price:top('.plan .price')}",
                  tmp_path)
    for part, tops in got.items():
        assert len(tops) == 3 and max(tops) - min(tops) <= 1, (part, tops)

@needs_chrome
@pytest.mark.parametrize("device", list(U.DEVICES))
def test_every_screen_passes_the_browser_check_at_desktop_and_phone(device, tmp_path):
    for sc in build(spec()):
        res = U.look(CHROME, sc, device, tmp_path, None)
        assert "error" not in res, sc.name
        assert [i["msg"] for i in res["items"] if i["level"] == "FAIL"] == [], sc.name
        assert res["width"] == U.DEVICES[device][0]
        assert all(ok for _, _, ok in res["faces"]), res["faces"]       # the fonts really loaded


@needs_chrome
def test_a_dark_theme_with_square_corners_also_passes_on_a_phone(tmp_path):
    sp = spec()
    sp["theme"] = {"palette": "ink", "type": "technical", "radius": "sharp"}
    for sc in build(sp):
        if sc.layout in ("dashboard", "form", "signin", "pricing"):
            res = U.look(CHROME, sc, "phone", tmp_path, None)
            assert [i["msg"] for i in res["items"] if i["level"] == "FAIL"] == [], sc.name


@needs_chrome
def test_the_browser_check_finds_what_it_is_for(tmp_path):
    sc = build(one(spec(), "empty"))[0]
    bad = ('<div style="position:absolute;top:0;left:0;width:1600px;height:2px"></div>'
           '<p style="font-size:10px">tiny words</p>'
           '<p style="color:#bbbbbb;background:#ffffff">pale words</p>'
           '<input class="inp" type="text">'
           '<button type="button"></button>'
           '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">'
           '<a href="#" style="font-size:14px">tiny link</a>'
           '<div style="width:80px;overflow:hidden;white-space:nowrap">a sentence much too long for its box</div>')
    sc = U.Screen(sc.name, sc.layout, sc.html.replace('<main class="page" id="main">',
                                                      '<main class="page" id="main">' + bad), sc.title, [])
    msgs = " | ".join(i["msg"] for i in U.look(CHROME, sc, "phone", tmp_path, None)["items"] if i["level"] == "FAIL")
    for want in ("scrolls sideways", '"tiny words" is 10px', '"pale words" has', "has no label", "has no name",
                 "no alt text", '"tiny link" is', "cut off by its box"):
        assert want in msgs, (want, msgs)


@needs_chrome
def test_the_phone_picture_shows_the_tab_bar_and_the_long_page_is_saved_whole(tmp_path):
    sc = next(s for s in build(one(spec(), "table")) if s.layout == "table")
    png = tmp_path / "t-phone.png"
    res = U.look(CHROME, sc, "phone", tmp_path, png)
    with Image.open(png) as im:
        assert im.size == (780, 1688)
        # the tab bar's active item is drawn in the accent at the bottom of the first screen
        acc = tuple(int(S.colors(Theme())["accent_text"][i:i + 2], 16) for i in (1, 3, 5))
        bottom = im.convert("RGB").crop((0, 1688 - 128, 780, 1688))
        px = bottom.get_flattened_data() if hasattr(bottom, "get_flattened_data") else bottom.getdata()
        near = sum(1 for p in px if sum(abs(a - b) for a, b in zip(p, acc)) < 60)
        assert near > 50
    full = png.with_name("t-phone-full.png")
    assert full.exists() and res["height"] > 844
    with Image.open(full) as im:
        assert im.size == (780, res["height"] * 2)


def test_booking_words_get_their_status_colour():
    from showpiece.ui import tone
    assert tone("Booked") == tone("Confirmed") == "good"
    assert tone("Waitlist") == tone("Queued") == "warn"
    assert tone("Overbooked") != "good", "words match at their start"



def test_a_column_chart_highlights_the_category_it_names():
    c = U.UCtx(Theme(), UI, {}, {}, S.colors(Theme()), S.fonts(Theme()))
    ch = {"kind": "column", "categories": ["9", "13", "17", "21"], "series": [{"name": "Today", "values": [3, 4, 11, 4]}]}
    accent = S.colors(Theme())["accent"]
    def lit(svg):       # the indexes of the columns drawn in the accent
        bars = re.findall(r'<path d="M[^"]*Z" fill="([^"]+)"', svg)
        return [i for i, f in enumerate(bars) if f == accent]
    assert lit(U.chart_svg(c, ch, 600, 200)) == [3], "the latest by default"
    assert lit(U.chart_svg(c, {**ch, "highlight": "17"}, 600, 200)) == [2]
    with pytest.raises(U.SpecError, match="not one of its categories"):
        U.chart_svg(c, {**ch, "highlight": "18"}, 600, 200)


def test_only_a_signed_change_is_coloured_as_a_rise_or_fall():
    assert 'class="good-t">+6<' in U.stat({"label": "Booked", "value": "42", "change": "+6"})
    assert 'class="bad-t">+3<' in U.stat({"label": "Waitlist", "value": "9", "change": "+3", "invert": True})
    assert 'class="bad-t">−£3,120<' in U.stat({"label": "Paid", "value": "£1", "change": "−£3,120"})
    assert 'class="flat-t">of 42<' in U.stat({"label": "Checked in", "value": "17", "change": "of 42"})
