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


def told_landing() -> dict:
    """A landing page that tells its story with photos: one beside the headline, two chapters, figures and a quote,
    for a site with no app (it names itself)."""
    return {"theme": {"palette": "mono", "type": "editorial"},
            "ui": {"site": {"name": "Northline Huts", "links": ["Huts", "Routes"], "cta": "Book a bed",
                            "footer": "Northline Huts"},
                   "screens": [{"layout": "landing", "name": "home", "kicker": "Fourteen huts", "title": "Walk hut to hut",
                                "subtitle": "Book a bed in one hut or a whole route.", "cta": "Plan a route",
                                "image": {"src": "person-1.jpg", "alt": "A hut below the peaks", "focus": [0.3, 0.6]},
                                "features": [{"icon": "calendar", "title": "One booking", "text": "A bed in every hut."},
                                             {"icon": "pin", "title": "A day apart", "text": "Five to seven hours."}],
                                "story": [{"kicker": "The routes", "title": "Five routes, two to six days",
                                           "text": "From a weekend on the lakes to six days on the ridge.",
                                           "image": "person-2.jpg"},
                                          {"title": "Thirty kilometres in a day", "text": "The race runs the High Route.",
                                           "image": {"src": "person-1.jpg", "alt": ""}}],
                                "proof": {"stats": [{"value": "38,400", "label": "nights booked last summer"},
                                                    {"value": "3.1", "label": "nights in an average stay"}],
                                          "quote": {"text": "We never carried more than lunch.", "name": "Ana Ferreira",
                                                    "role": "walked the High Route"}},
                                "close": {"title": "Bookings open on 1 March", "cta": "Join the list"}}]}}


def test_a_landing_page_tells_its_story_with_photos_figures_and_a_quote():
    html = build(told_landing())[0].html
    hero = re.search(r'<section class="hero has-pic">.*?</section>', html).group(0)
    # the photo beside the headline keeps its whole frame; CSS crops it to each width, held on its focus
    assert '<figure class="pic rv"' in hero and 'alt="A hut below the peaks"' in hero
    assert "object-position:30% 60%" in hero and "data:image/jpeg;base64," in hero
    story = re.search(r'<section class="story">.*?</section>', html).group(0)
    assert story.count('class="chap rv"') == 2 and story.count("<figure") == 2 and story.count("<h2>") == 2
    assert '<p class="kick">The routes</p>' in story and "object-position:50% 50%" in story
    # figures and a quote: the quote with its curly marks, who said it, and their initials (no photo given)
    proof = re.search(r'<section class="proof both">.*?</section>', html).group(0)
    assert proof.index("<blockquote>") < proof.index('class="figs"')
    assert "<blockquote>\u201cWe never carried more than lunch.\u201d</blockquote>" in proof
    assert "<b>Ana Ferreira</b> walked the High Route" in proof and ">AF</span>" in proof
    # the sections settle in as they arrive, unless the reader asks for less motion
    assert "<script>" + U.REVEAL + "</script>" in html and "prefers-reduced-motion: no-preference" in U.REVEAL
    assert html.index(U.REVEAL) < html.index("<body>")              # set before the page draws: no flash
    assert "html.motion .rv{opacity:0" in html


def test_a_site_without_an_app_names_itself_and_does_not_repeat_its_name():
    html = build(told_landing())[0].html
    assert html.count("<b>Northline Huts</b>") == 2                  # the header and the footer's wordmark
    foot = re.search(r'<footer class="foot">.*?</footer>', html).group(0)
    assert "<span>Northline Huts</span>" not in foot                 # its footer line was the name again
    sp = told_landing()
    del sp["ui"]["site"]["name"]
    assert any("ui.site.name" in p for p in problems_of(sp))         # never the word "App" in its place


def test_only_screens_with_an_entrance_carry_the_motion_script():
    for sc in build(spec()):
        assert (U.REVEAL in sc.html) == (sc.layout not in ("signin", "pricing")), sc.name


def test_an_app_page_enters_block_by_block_in_reading_order():
    by = {sc.name: sc for sc in build(spec())}
    tagged = lambda sc: [(t, c.split()[0], int(c.split()[-1][1:])) for t, c in
                         re.findall(r'<([a-z]+)[^>]*class="([^"]*\ben e\d+)"', sc.html)]
    assert tagged(by["overview"]) == [("header", "ph", 0)] + [("div", "kpi", k) for k in range(1, 5)] + \
        [("section", "card", k) for k in range(5, 8)]
    assert [b for _, b, _ in tagged(by["settings"])] == ["ph", "tabs", "card", "card", "card"]
    assert [b for _, b, _ in tagged(by["invoice"])] == ["ph", "card", "card", "card"], "a detail page's columns hold"
    for sc in by.values():
        side = re.search(r'<aside class="side".*?</aside>', sc.html, re.S)
        assert not side or " en e" not in side.group(0), "the sidebar stays still"
        assert not re.search(r'class="(top|mtop|mtab)[^"]* en e', sc.html), "so do the top and tab bars"
    # past the eighth block, the rest enter with it
    many = [f'<section class="card">{k}</section>' for k in range(12)]
    assert U.entrance("".join(many)).count(" en e8") == 4


def test_a_landing_preview_of_an_app_page_stays_still():
    sp = spec()
    sp["ui"]["screens"][-1]["preview"] = sp["ui"]["screens"][0].get("name") or "overview"
    home = next(sc for sc in build(sp) if sc.layout == "landing")
    src = re.search(r'srcdoc="([^"]*)"', home.html).group(1)
    assert "en e1" in src and "matchMedia" not in src, "the blocks are tagged but nothing turns the motion on"


@pytest.mark.parametrize("change,want", [
    (lambda s: s["story"][0].pop("image"), "story 1 of the landing page needs a title and an image"),
    (lambda s: s["story"].extend([s["story"][0]] * 2), "story takes 1 to 3"),
    (lambda s: s.update(proof={"stats": []}), "proof takes stats"),
    (lambda s: s.update(proof={"note": "x"}), "the landing layout's proof has no field 'note'"),
    (lambda s: s["proof"].update(stats=[{"value": "1"}] * 5), "proof stats takes 1 to 4"),
    (lambda s: s["proof"].update(quote={"name": "Ana"}), "quote needs its text"),
    (lambda s: s.update(image="nowhere.jpg"), "image not found: nowhere.jpg"),
    (lambda s: s.update(image={"alt": "x"}), "give the photo as a file name or {src, alt, focus}"),
    (lambda s: s.update(image={"src": "person-1.jpg", "focus": [50, 50]}), "focus is [x, y], each from 0 to 1"),
    (lambda s: s["story"][1]["image"].update(focus=[0.5]), "story 2 of the landing page: focus is [x, y]"),
])
def test_a_landing_page_says_what_is_wrong_with_its_story_and_proof(change, want):
    sp = told_landing()
    change(sp["ui"]["screens"][0])
    assert any(want in p for p in problems_of(sp)), problems_of(sp)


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


@needs_chrome
def test_a_told_landing_page_passes_and_lays_out_at_both_widths(tmp_path):
    sc = build(told_landing())[0]
    for device in U.DEVICES:
        res = U.look(CHROME, sc, device, tmp_path, None)
        assert [i["msg"] for i in res["items"] if i["level"] == "FAIL"] == [], (device, res["items"])
    js = ("const r=q=>[...d.querySelectorAll(q)].map(e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.right]});"
          "return {motion:d.documentElement.classList.contains('motion'),"
          "hidden:[...d.querySelectorAll('.rv')].filter(e=>d.defaultView.getComputedStyle(e).opacity!=='1').map(e=>e.className+' '+d.defaultView.getComputedStyle(e).opacity),"
          "hero:r('.hero .copy, .hero .pic'),pic:r('.chap .pic'),txt:r('.chap .txt'),"
          "say:r('.proof .say'),figs:r('.proof .figs'),label:r('.figs .l')}")
    desk = measure(sc, "desktop", js, tmp_path)
    # pictures show the settled page: nothing left mid-entrance
    assert desk["motion"] is False and desk["hidden"] == [], desk["hidden"]
    (cl, ct, cr), (pl, pt, pr) = desk["hero"]
    assert pl >= cr                                                  # the photo beside the headline, on the right
    assert desk["pic"][0][2] <= desk["txt"][0][0]                    # chapter 1: photo left, words right
    assert desk["txt"][1][2] <= desk["pic"][1][0]                    # chapter 2: the other way round
    assert desk["say"][0][2] <= desk["figs"][0][0]                   # the quote beside the figures
    assert len({round(x[0]) for x in desk["label"]}) == 1            # the figures' labels share one edge
    phone = measure(sc, "phone", js, tmp_path)
    (cl, ct, cr), (pl, pt, pr) = phone["hero"]
    assert pt > ct and abs(pl - cl) < 1                              # stacked: the photo under the words
    for (pl, pt, _), (tl, tt, _) in zip(phone["pic"], phone["txt"]):
        assert pt < tt                                               # every chapter's photo above its words


@needs_chrome
@pytest.mark.parametrize("device", ["desktop", "phone"])
def test_initials_sit_in_the_middle_of_every_avatar(device, tmp_path):
    # the account block's styles once reached the avatar inside it and pushed its initials into a corner
    sp = spec()
    del sp["ui"]["app"]["user"]["image"]
    sc = next(s for s in build(sp) if s.name == "invoices")
    got = measure(sc, device, "return [...d.querySelectorAll('.av')].filter(a=>!a.querySelector('img')"
                              "&&a.getBoundingClientRect().width).map(a=>{const b=a.getBoundingClientRect(),"
                              "r=d.createRange();r.selectNodeContents(a);const t=r.getBoundingClientRect(),"
                              "cs=d.defaultView.getComputedStyle(a);return {where:a.parentElement.className,"
                              "dx:(t.left+t.width/2)-(b.left+b.width/2),dy:(t.top+t.height/2)-(b.top+b.height/2),"
                              "size:cs.fontSize,display:cs.display}})", tmp_path)
    assert len(got) >= 8
    if device == "desktop":          # a phone shows the tab bar, not the sidebar with the account block
        assert any(a["where"] == "me" for a in got), "the account block's avatar is measured"
    for a in got:
        assert a["display"] == "grid" and a["size"] == "12px", a
        assert abs(a["dx"]) <= 1.5 and abs(a["dy"]) <= 1.5, a


def play(html: str, tmp_path, *flags) -> dict:
    """Open a screen as a reader would (no frame, no check) and record its animations on the first frame and
    1.5 s later."""
    probe = ("<script>requestAnimationFrame(()=>{const first=document.getAnimations().map(a=>({name:a.animationName,"
             "delay:a.effect.getTiming().delay,block:a.effect.target.className.split(' ')[0]}));"
             "setTimeout(()=>{const s=document.createElement('script');s.type='application/json';s.id='m';"
             "s.textContent=JSON.stringify({motion:document.documentElement.classList.contains('motion'),first,"
             "left:document.getAnimations().length,settled:[...document.querySelectorAll('.en')].every(e=>"
             "getComputedStyle(e).opacity==='1'&&getComputedStyle(e).transform==='none')});"
             "document.body.append(s)},1500)})</script>")
    page = tmp_path / "play.html"
    page.write_text(html.replace("</body>", probe + "</body>"), encoding="utf-8")
    dom = check._chrome(CHROME, ["--virtual-time-budget=10000", "--window-size=1440,900", *flags, "--dump-dom",
                                 page.resolve().as_uri()]).stdout
    return json.loads(re.search(r'<script type="application/json" id="m">(.*?)</script>', dom, re.S).group(1))


@needs_chrome
def test_an_app_page_plays_its_entrance_once_and_settles(tmp_path):
    sc = next(s for s in build(spec()) if s.name == "overview")
    got = play(sc.html, tmp_path)
    assert got["motion"]
    assert [(a["block"], a["delay"]) for a in got["first"]] == \
        [("ph", 0)] + [("kpi", 40 * k) for k in range(1, 5)] + [("card", 40 * k) for k in range(5, 8)]
    assert all(a["name"] == "en" for a in got["first"])
    assert got["left"] == 0 and got["settled"], "after half a second nothing is moving and every block is in place"
    still = play(sc.html, tmp_path, "--force-prefers-reduced-motion")
    assert not still["motion"] and still["first"] == [] and still["settled"], "less motion: none at all"
    framed = measure(sc, "desktop", "return {n:d.getAnimations().length,m:d.documentElement.classList.contains("
                                    "'motion')}", tmp_path)
    assert framed == {"n": 0, "m": False}, "the check and the pictures see the page settled"


@needs_chrome
@pytest.mark.parametrize("device", ["desktop", "phone"])
def test_a_persons_role_sits_under_their_name_outside_a_table(device, tmp_path):
    sp = spec()
    inv = next(s for s in sp["ui"]["screens"] if s["layout"] == "detail")
    inv["people"] = [{"name": "Tomas Berg", "role": "Train manager"}, {"name": "Aiko Mori", "role": "Attendant"}]
    sc = next(s for s in build(sp) if s.name == inv["name"])
    got = measure(sc, device, "return [...d.querySelectorAll('.g-detail .who')].map(w=>{const m=w.querySelector('.main')"
                              ".getBoundingClientRect(),s=w.querySelector('.sub').getBoundingClientRect();"
                              "return {gap:s.top-m.bottom,left:Math.abs(s.left-m.left)}})", tmp_path)
    assert len(got) == 2
    assert all(g["gap"] >= -1 and g["left"] <= 1 for g in got), got


# --- what the head-to-head builders ran into ------------------------------------------------------------------------

@pytest.mark.parametrize("layout,change,want", [
    ("pricing", lambda s: s.update(faqs=[]), "the pricing layout has no field 'faqs'; did you mean 'faq'?"),
    ("landing", lambda s: s.update(testimonial="x"), "the landing layout has no field 'testimonial'; it takes:"),
    ("pricing", lambda s: s["plans"][0].update(cost="£9"), "the pricing layout's plans 1 has no field 'cost'"),
    ("detail", lambda s: s.update(activity_tittle="Visits"), "did you mean 'activity_title'?"),
    ("pricing", lambda s: s.update(billing=["Monthly", "Yearly"], billing_on="Annual"),
     "billing_on 'Annual' is not one of billing: Monthly, Yearly"),
    ("pricing", lambda s: (s.pop("billing", None), s["plans"][1].update(yearly="£200")),
     "plans with a yearly price need billing: two labels"),
])
def test_a_field_the_layout_does_not_read_is_a_spec_error_not_words_that_vanish(layout, change, want):
    sp = one(spec(), layout)
    change(next(s for s in sp["ui"]["screens"] if s["layout"] == layout))
    assert any(want in p for p in problems_of(sp)), problems_of(sp)


def test_a_phone_list_keeps_each_rows_second_line():
    t = {"columns": ["Ticket", "Assignee", "Due", "Priority"], "status": 3,
         "rows": [[{"text": "Printer on fire", "sub": "#8812"}, "Sam Lee", {"text": "12 Dec", "sub": "21 days late"},
                   "Urgent"]]}
    sp = one(spec(), "table")
    next(s for s in sp["ui"]["screens"] if s["layout"] == "table")["table"] = t
    li = re.search(r'<ul class="mlist">(.*?)</ul>', build(sp)[0].html, re.S).group(1)
    line = re.search(r"</b><span>(.*?)</span>", li).group(1)
    assert line == "#8812 · 12\u00a0Dec · 21\u00a0days late", line


def test_a_number_keeps_to_the_line_of_its_unit_in_text_but_not_in_code():
    html = U.document(U.UCtx(Theme(), UI, {}, {}, S.colors(Theme()), S.fonts(Theme())), "t",
                      '<p>Notes in 52 seconds, £12 a month</p><script>let a=1 b</script><i title="5 s">5 s</i>', "en")
    assert "52\u00a0seconds" in html and "£12\u00a0a month" in html and "let a=1 b" in html
    assert 'title="5 s"' in html and ">5\u00a0s<" in html


def test_sign_in_fields_written_out_keep_the_forgot_link():
    sp = one(spec(), "signin")
    s = next(s for s in sp["ui"]["screens"] if s["layout"] == "signin")
    s["fields"] = [{"label": "Work email", "type": "email"}, {"label": "Password", "type": "password"}]
    s["forgot"] = "Forgot your password?"
    assert "Forgot your password?" in build(sp)[0].html
    s["forgot"] = ""
    assert "tl-link" not in build(sp)[0].html


def test_pricing_switches_between_monthly_and_yearly_prices_and_answers_questions():
    sp = one(spec(), "pricing")
    s = next(s for s in sp["ui"]["screens"] if s["layout"] == "pricing")
    s.update(billing=["Monthly", "Yearly, two months free"], billing_on="Yearly, two months free",
             faq=[{"q": "What counts as an email?", "a": "Each recipient."}, {"q": "Can I cancel?", "a": "Any time."}])
    s["plans"][1]["yearly"] = "£200"
    html = build(sp)[0].html
    assert 'class="plans yr"' in html and '<span class="py"><span class="price">£200</span>' in html
    assert html.count('aria-pressed="true"') == 1 and "Yearly, two months free</button>" in html
    assert "<dt>Can I cancel?</dt><dd>Any time.</dd>" in html and "classList.toggle('yr'" in html


def test_a_landing_page_can_number_its_steps_and_show_its_team():
    sp = told_landing()
    s = sp["ui"]["screens"][0]
    s.update(steps=[{"title": "Record", "text": "Join the call."}, {"title": "Read", "text": "Notes in a minute."}],
             steps_title="How it works", team_title="Your physios",
             team=[{"name": "Hannah Cole", "role": "Sports injuries"}, {"name": "Marcus Reid", "role": "Back and neck"}])
    s["proof"]["stats"] = [{"value": "Same week", "label": "appointments"}]
    html = build(sp)[0].html
    assert re.search(r'<section class="howto"><h2>How it works</h2><ol style="--n:2">.*<span class="no" '
                     r'aria-hidden="true">2</span>', html)
    assert '<span class="av xl" aria-hidden="true">HC</span><h3>Hannah Cole</h3><p class="role">' in html
    assert 'class="rv wide"' in html
    s["team"][0]["image"] = "person-1.jpg"
    assert any("a photo for everyone or for no one" in p for p in problems_of(sp))


@needs_chrome
def test_on_a_phone_a_landing_preview_shows_the_phone_screen(tmp_path):
    sc = build(one(spec(), "landing"))[-1]
    res = measure(sc, "phone", "const f = [...d.querySelectorAll('.shot iframe')].find(x => x.getBoundingClientRect().width > 2);"
                  "return {w: +f.getAttribute('width'), shown: f.getBoundingClientRect().width}", tmp_path)
    assert res["w"] == 390 and 200 < res["shown"] < 330, res


def test_a_landing_photo_can_carry_a_card_away_from_its_subject():
    sp = told_landing()
    s = sp["ui"]["screens"][0]
    s["card"] = {"label": "Glacier Circuit, 5 days", "text": "From €1,290 with huts, dinners and the guide"}
    html = build(sp)[0].html
    assert re.search(r'<figure class="pic has-card rv" style="--d:2"><img [^>]*><div class="pcard r rv" '
                     r'style="--d:4"><p class="lbl">Glacier Circuit, 5\u00a0days</p><p>From €1,290\u00a0with huts, '
                     r'dinners and the guide</p></div></figure>', html), "the subject is on the left: the card right"
    s["image"]["focus"] = [0.7, 0.8]
    assert 'class="pcard l t rv"' in build(sp)[0].html, "subject low on the right: the card upper left"
    s["card"] = {"text": "From €1,290"}
    assert '<div class="pcard l t rv" style="--d:4"><p>From €1,290</p></div>' in build(sp)[0].html
    for card, msg in (({"label": "x"}, "give \\{text\\}"), ("From €1,290", "give \\{text\\}"),
                      ({"text": "x" * 91}, "90 characters"), ({"text": "x", "price": "€1"}, "card has no field 'price'")):
        s["card"] = card
        got = problems_of(sp)
        assert len(got) == 1 and re.search(msg, got[0]), (card, got)
    s["card"] = {"text": "x"}
    del s["image"]
    got = problems_of(sp)
    assert len(got) == 1 and "sits on its photo: give image" in got[0], got


@needs_chrome
def test_a_landing_card_sits_on_the_photo_and_under_it_on_a_phone(tmp_path):
    sp = told_landing()
    sp["ui"]["screens"][0]["card"] = {"label": "Glacier Circuit, 5 days",
                                      "text": "From €1,290 with huts, dinners, breakfasts and the guide"}
    sc = build(sp)[0]
    js = ("const p = d.querySelector('.hero .pic').getBoundingClientRect(), i = d.querySelector('.hero .pic img')"
          ".getBoundingClientRect(), c = d.querySelector('.pcard').getBoundingClientRect();"
          "return {pl: p.left, pr: p.right, pb: p.bottom, it: i.top, ib: i.bottom, cl: c.left, cr: c.right, "
          "ct: c.top, cb: c.bottom}")
    r = measure(sc, "desktop", js, tmp_path)
    assert r["it"] < r["ct"] < r["cb"] <= r["ib"] - 16 and r["cr"] <= r["pr"] - 16, ("on the photo", r)
    assert abs(r["cr"] - (r["pr"] - 20)) < 1.5 and r["cl"] > r["pl"] + 100, ("held to the right, off the subject", r)
    r = measure(sc, "phone", js, tmp_path)
    assert r["ct"] >= r["ib"] - 0.5 and abs(r["cb"] - r["pb"]) < 2, ("under the photo, in its frame", r)
    for device in U.DEVICES:
        items = U.look(CHROME, sc, device, tmp_path, None)["items"]
        assert [i["msg"] for i in items if i["level"] in ("FAIL", "WARN")] == [], device


@needs_chrome
def test_the_check_catches_a_menu_too_narrow_for_its_value_and_a_settings_menu_fits(tmp_path):
    sp = one(spec(), "settings")
    s = next(s for s in sp["ui"]["screens"] if s["layout"] == "settings")
    s["sections"][0]["rows"].append({"label": "Which meetings to join", "control": "select",
                                     "value": "Meetings with 3 or more people", "options": ["All meetings",
                                     "Meetings with 3 or more people"]})
    sc = build(sp)[0]
    for device in ("desktop", "phone"):
        fails = [i["msg"] for i in U.look(CHROME, sc, device, tmp_path, None)["items"] if i["level"] == "FAIL"]
        assert fails == [], (device, fails)
    narrow = U.Screen(sc.name, sc.layout, sc.html.replace("</style>", ".set-sel{max-width:140px!important}</style>"),
                      sc.title, [])
    fails = [i["msg"] for i in U.look(CHROME, narrow, "desktop", tmp_path, None)["items"] if i["level"] == "FAIL"]
    assert any(f.startswith('"Meetings with 3') and "doesn't fit its menu" in f for f in fails), fails


@needs_chrome
def test_a_tall_face_in_the_wordmark_is_not_called_cut_short(tmp_path):
    # Anton's metrics overhang a 1.3 line box: the box "overflows" upwards while every letter shows
    sp = {"theme": {"palette": "signal", "type": "poster"},
          "ui": {"site": {"name": "Ridge 50", "links": ["Races"], "cta": "Enter"},
                 "screens": [{"layout": "landing", "name": "home", "title": "Fifty kilometres of gritstone",
                              "cta": "Enter the race"}]}}
    sc = build(sp)[0]
    for device in U.DEVICES:
        warns = [i["msg"] for i in U.look(CHROME, sc, device, tmp_path, None)["items"] if "cut short" in i["msg"]]
        assert warns == [], (device, warns)
