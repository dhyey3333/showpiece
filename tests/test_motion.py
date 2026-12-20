import json
import re
import zipfile

import pytest

from conftest import FIX
from showpiece import check, render_html, render_pptx
from showpiece.layouts import build_slides
from showpiece import motion
from showpiece.motion import (EASE_ARRIVE, chart_build, chart_delays, delays, effect_of, follow, groups, lag, lead,
                              morph_ms, rise_of, starts, step_of)
from showpiece.scene import Chart, Image, Rect, Slide, Table, Text
from showpiece.text import Style


@pytest.fixture(scope="module")
def deck(tmp_path_factory):
    spec = json.loads((FIX / "motion.json").read_text(encoding="utf-8"))
    out = tmp_path_factory.mktemp("motion")
    slides, theme, problems = build_slides(spec, FIX, out / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, out / "m.pptx", out / "cache")
    html = render_html.render(slides, theme, out / "m.html", out / "cache")
    return slides, pptx, html, out


def test_groups_follow_the_layouts_names():
    assert step_of("cards", "card0.panel") == 1 and step_of("cards", "card2.text") == 3
    assert step_of("process", "step1.link") == 3, "the line to the next step draws in with that step"
    assert step_of("chart", "legend3.share") == 1 and step_of("chart", "chart") == 1
    assert step_of("chart", "takeaway.text") == 2
    assert step_of("cards", "title") == 0 and step_of("cards", "footer") == 0


def test_markers_fade_in_place_and_the_rest_rises(deck):
    slides, pptx, *_ = deck
    process = slides[5]
    fx = {sh.name: effect_of("process", sh) for sh in process.shapes if sh.step}
    assert fx["step0.dot"] == fx["step0.n"] == fx["step0.link"] == "fade", "a dot must not leave its line"
    assert fx["step0.title"] == fx["step0.text"] == "rise"
    with zipfile.ZipFile(pptx) as z:
        x = z.read("ppt/slides/slide6.xml").decode()
    assert x.count('presetID="10"') == sum(v == "fade" for v in fx.values())
    assert x.count('presetID="42"') == sum(v == "rise" for v in fx.values())


def test_auto_gaps_shrink_like_a_wave():
    d = delays(5)
    gaps = [b - a for a, b in zip(d, d[1:])]
    assert d[0] == 0 and gaps[0] == 180
    assert all(a > b for a, b in zip(gaps, gaps[1:])) and min(gaps) >= 100


def test_a_long_wave_is_squeezed_to_start_within_600_ms():
    """Eight agenda rows used to take 867 ms to start; a slide should be in place quickly (S18)."""
    for n in range(2, 9):
        d = delays(n)
        gaps = [b - a for a, b in zip(d, d[1:])]
        assert d[0] == 0 and d[-1] <= motion.SPREAD_MS
        assert all(a >= b - 1 for a, b in zip(gaps, gaps[1:])), "still a wave, not a metronome (to the ms)"
    assert delays(8)[-1] == motion.SPREAD_MS


def test_a_bad_motion_value_is_a_spec_problem(tmp_path):
    spec = {"motion": "spin", "slides": [{"layout": "statement", "text": "One line", "motion": "zoom"}]}
    _, _, problems = build_slides(spec, FIX, tmp_path)
    assert "motion 'spin' is not one of: none, morph, auto, click" in problems
    assert "slide 1: motion 'zoom' is not one of: none, morph, auto, click" in problems


def test_no_motion_leaves_the_files_as_they_were(deck_spec, tmp_path):
    slides, theme, _ = build_slides(deck_spec, FIX, tmp_path / "c")
    assert all(sh.step == 0 and sh.key == "" for sl in slides for sh in sl.shapes)
    pptx = render_pptx.render(slides, theme, tmp_path / "d.pptx", tmp_path / "c")
    with zipfile.ZipFile(pptx) as z:
        xml = "".join(z.read(n).decode() for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))
    assert "<p:transition" not in xml and "<p:timing" not in xml


def test_keys_are_unique_and_what_arrives_by_a_morph_is_there_from_the_start(deck):
    slides, *_ = deck
    for n, sl in enumerate(slides):
        keys = [sh.key for sh in sl.shapes if sh.key]
        assert len(keys) == len(set(keys))
        before = {sh.key for sh in slides[n - 1].shapes if sh.key} if n else set()
        assert all(sh.step == 0 for sh in sl.shapes if sh.key in before), "a hidden build can't be a morph target"


def test_a_photo_on_two_slides_in_a_row_is_one_file(deck):
    slides, pptx, *_ = deck
    split, full = slides[3], slides[4]
    a = next(sh for sh in split.shapes if isinstance(sh, Image))
    b = next(sh for sh in full.shapes if isinstance(sh, Image))
    assert a.key == b.key and a.prep == b.prep == (max(a.w, b.w), max(a.h, b.h))
    with zipfile.ZipFile(pptx) as z:
        def media(n):
            rels = z.read(f"ppt/slides/_rels/slide{n}.xml.rels").decode()
            return set(re.findall(r'Target="\.\./media/([^"]+)"', rels))
        assert media(4) == media(5) and len(media(4)) == 1


def test_pptx_morphs_into_every_slide_but_the_first(deck):
    slides, pptx, *_ = deck
    with zipfile.ZipFile(pptx) as z:
        xml = [z.read(f"ppt/slides/slide{n}.xml").decode() for n in range(1, len(slides) + 1)]
    assert "p159:morph" not in xml[0]
    for x in xml[1:]:
        assert '<p159:morph option="byObject"/>' in x and "<p:fade/>" in x, "Morph, with a fade where it's missing"
        assert x.index("mc:AlternateContent") < x.index("<p:timing"), "the transition comes before the builds"
    assert 'name="!!footer"' in xml[2] and 'name="!!page"' in xml[2]
    assert 'name="!!img-' in xml[3] and 'name="!!img-' in xml[4]
    assert 'name="!!title"' not in "".join(xml), "every title differs: none is paired, so none smears into the next"


def test_pptx_builds_match_the_groups(deck):
    slides, pptx, *_ = deck
    with zipfile.ZipFile(pptx) as z:
        for n, sl in enumerate(slides, 1):
            x = z.read(f"ppt/slides/slide{n}.xml").decode()
            gs = groups(sl)
            effects = re.findall(r'presetID="(?:42|10|22|53)"[^>]*nodeType="(\w+)"', x)
            # a chart is one effect per part: its axes (unless it fades in), then each category or series
            parts = lambda sh: (chart_build(sh)[2] + (chart_build(sh)[1] != "fade")) if isinstance(sh, Chart) else 1  # noqa: E731
            assert len(effects) == sum(parts(sl.shapes[k]) for g in gs for k in g), n
            if sl.motion == "click":
                assert effects.count("clickEffect") == len(gs) - lead(sl)
            elif gs:
                assert effects.count("clickEffect") == 0 and 'evt="onBegin"' in x
            ids = [int(i) for i in re.findall(r'<p:cTn id="(\d+)"', x)]
            assert len(ids) == len(set(ids)), f"slide {n}: timing node ids must be unique"


def test_html_marks_builds_and_morph_pairs(deck):
    slides, _, html, _ = deck
    t = html.read_text(encoding="utf-8")
    assert t.count('data-motion="click"') == 2 and t.count('data-motion="auto"') == 7
    assert len(re.findall(r"data-step=", t)) == sum(1 for sl in slides for sh in sl.shapes if sh.step)
    assert "::view-transition-old(footer)" in t and "object-fit:cover" in t


DRIVER = """<script>
(async () => {
  const on = () => document.querySelector('.frame.on');
  const st = () => ({hash: location.hash, hidden: on().querySelectorAll('[data-step].hid').length,
    named: [...document.querySelectorAll('[data-key]')].filter(e => e.style.viewTransitionName)
      .every(e => e.closest('.frame') === on())});
  const key = k => dispatchEvent(new KeyboardEvent('keydown', {key: k}));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async f => { for (let t = 0; t < 100 && !f(); t++) await sleep(50); };
  const log = {};
  await until(() => on() && on().querySelectorAll('.hid').length === 0); log.auto = st();
  key('ArrowRight'); await until(() => location.hash === '#6'); await sleep(1500); log.arrive = st();
  key('ArrowRight'); log.click1 = st();
  key('ArrowRight'); log.click2 = st();
  key('ArrowLeft'); log.back1 = st();
  key('ArrowRight'); key('ArrowRight'); key('ArrowRight'); log.all = st();
  key('ArrowRight'); await until(() => location.hash === '#7'); await sleep(1500); log.next = st();
  key('ArrowLeft'); await until(() => location.hash === '#6'); await sleep(1500); log.return = st();
  key('End'); key('ArrowLeft'); await sleep(1500); log.quick = st();
  const s = document.createElement('script'); s.type = 'application/json'; s.id = 'drive';
  s.textContent = JSON.stringify(log); document.body.append(s);
})();
</script></body>"""


@pytest.mark.skipif(check.find_chrome() is None, reason="needs Chrome, Edge or Chromium")
def test_the_viewer_steps_through_builds_and_back(deck):
    slides, _, html, out = deck
    page = out / "drive.html"
    page.write_text(html.read_text(encoding="utf-8").replace("</body>", DRIVER, 1), encoding="utf-8")
    # Reduced motion swaps slides at once. Under the virtual clock headless Chrome draws no frames, so a View
    # Transition never finishes there; the logic under test is the same either way.
    dom = check._chrome(check.find_chrome(), ["--force-prefers-reduced-motion", "--virtual-time-budget=30000",
                                              "--dump-dom", page.resolve().as_uri() + "#5"]).stdout
    m = re.search(r'<script type="application/json" id="drive">(.*?)</script>', dom, re.S)
    assert m, "the driver did not finish"
    log = json.loads(m.group(1))
    process = groups(slides[5])
    sizes = [len(g) for g in process]
    total = sum(sizes)
    assert log["auto"]["hash"] == "#5" and log["auto"]["hidden"] == 0, "auto builds play by themselves"
    assert log["arrive"] == {"hash": "#6", "hidden": total, "named": True}, "a click slide arrives unbuilt"
    assert log["click1"]["hidden"] == total - sizes[0]
    assert log["click2"]["hidden"] == total - sizes[0] - sizes[1]
    assert log["back1"]["hidden"] == total - sizes[0], "back takes one click back"
    assert log["all"]["hidden"] == 0
    assert log["next"]["hash"] == "#7" and log["next"]["hidden"] == sum(map(len, groups(slides[6])))
    assert log["return"] == {"hash": "#6", "hidden": 0, "named": True}, "going back shows a slide fully built"
    assert log["quick"]["hash"] == f"#{len(slides) - 1}", "a second press acts on the slide being entered"


# --- charts build part by part -------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    """Line, bar and donut on auto, column on click."""
    spec = json.loads((FIX / "charts.json").read_text(encoding="utf-8"))
    out = tmp_path_factory.mktemp("charts")
    slides, theme, problems = build_slides(spec, FIX, out / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, out / "c.pptx", out / "cache")
    html = render_html.render(slides, theme, out / "c.html", out / "cache")
    return slides, pptx, html, out


def chart_of(sl):
    return next(sh for sh in sl.shapes if isinstance(sh, Chart))


def test_chart_steps_get_shorter_and_start_after_the_axes():
    d = chart_delays(6)
    gaps = [b - a for a, b in zip(d, d[1:])]
    assert d[0] == 150 and gaps[0] == 140
    assert all(a >= b for a, b in zip(gaps, gaps[1:])) and min(gaps) >= 70


def test_pptx_charts_build_by_category_or_series_from_the_right_side(charts):
    slides, pptx, *_ = charts
    want = {"line": ("series", "wipe(left)"), "bar": ("category", "wipe(left)"),
            "column": ("category", "wipe(down)"), "donut": ("category", "fade")}
    with zipfile.ZipFile(pptx) as z:
        for n, sl in enumerate(slides[1:], 2):
            ch = chart_of(sl)
            bld, filt = want[ch.kind]
            x = z.read(f"ppt/slides/slide{n}.xml").decode()
            found = re.findall(r'<a:chart seriesIdx="(-?\d+)" categoryIdx="(-?\d+)" bldStep="(\w+)"/>', x)
            # each effect names its part twice: once to make it visible, once to animate it
            assert found[::2] == found[1::2]
            parts = found[::2]
            steps = [s for _, _, s in parts]
            count = len(ch.series) if bld == "series" else len(ch.categories)
            if ch.kind == "donut":
                assert steps == ["category"] * count, "a donut has no axes to draw first"
                assert 'animBg="0"' in x
            else:
                assert steps == ["gridLegend"] + [bld] * count, ch.kind
                assert 'animBg="1"' in x
            assert f'<a:bldChart bld="{bld}"' in x
            # the chart's effects all use one filter, the one that grows it out of its axis
            chart_filters = re.findall(r'filter="([^"]+)"><p:cBhvr><p:cTn id="\d+" dur="500" decel="100000"/>'
                                       r'<p:tgtEl><p:spTgt spid="\d+"><p:graphicEl>', x)
            assert chart_filters == [filt] * len(parts), ch.kind


def test_each_chart_part_starts_on_time(charts):
    slides, pptx, *_ = charts
    with zipfile.ZipFile(pptx) as z:
        x = z.read("ppt/slides/slide3.xml").decode()     # the bar chart, auto, one group
    starts = [int(d) for d in re.findall(r'<p:cond delay="(\d+)"/></p:stCondLst><p:childTnLst>\s*<p:set><p:cBhvr>'
                                         r'<p:cTn id="\d+" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/>'
                                         r'</p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="\d+"><p:graphicEl>', x)]
    assert starts == [0] + chart_delays(len(chart_of(slides[2]).categories))


def test_labels_arrive_with_the_slice_or_line_they_name(charts):
    slides, pptx, html, _ = charts
    line, bar, donut, column = slides[1:]
    d = chart_delays(4)
    assert [lag(donut, sh) for sh in donut.shapes if sh.name.endswith(".share")] == d
    # a line is named at its end (no legend row): the name arrives as its line starts to draw
    assert [lag(line, sh) for sh in line.shapes if re.fullmatch(r"legend\d", sh.name)] == chart_delays(2)
    assert all(lag(column, sh) == 0 for sh in column.shapes), "column legends name series: they come with the axes"
    t = html.read_text(encoding="utf-8")
    for i, ms in enumerate(d):
        assert re.search(rf'data-name="legend{i}\.share"[^>]*style="--lag:{ms}ms;', t)
    with zipfile.ZipFile(pptx) as z:
        x = z.read("ppt/slides/slide4.xml").decode()
    spids = {name: spid for spid, name in re.findall(r'<p:cNvPr id="(\d+)" name="([^"]+)"', x)}
    for i, ms in enumerate(d):
        assert re.search(rf'<p:cond delay="{ms}"/></p:stCondLst><p:childTnLst>\s*<p:set><p:cBhvr><p:cTn id="\d+" '
                         rf'dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl>'
                         rf'<p:spTgt spid="{spids[f"legend{i}.share"]}"/>', x), i


def test_html_charts_carry_their_parts_and_timings(charts):
    slides, _, html, _ = charts
    t = html.read_text(encoding="utf-8")
    svgs = re.findall(r"<svg class=\"chart\".*?</svg>", t, re.S)
    assert len(svgs) == 4
    wipe = {"line": "sp-right", "bar": "sp-right", "column": "sp-up", "donut": "sp-fade"}
    for sl, s in zip(slides[1:], svgs):
        ch = chart_of(sl)
        n = chart_build(ch)[2]
        assert f"--wipe:{wipe[ch.kind]}" in s
        assert [int(v) for v in re.findall(r'<g class="k" style="--d:(\d+)">', s)] == chart_delays(n), ch.kind
        assert ("<g class=\"bg\">" in s) == (ch.kind != "donut")


CHART_DRIVER = """<script>
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const c = () => document.querySelector('.frame.on .c');
  for (let t = 0; t < 100 && !(c() && document.querySelectorAll('.frame.on [data-step].hid').length === 0); t++)
    await sleep(50);
  const log = {grow: c().classList.contains('grow'), hidden: document.querySelectorAll('.frame.on .hid').length};
  const s = document.createElement('script'); s.type = 'application/json'; s.id = 'drive';
  s.textContent = JSON.stringify(log); document.body.append(s);
})();
</script></body>"""


@pytest.mark.skipif(check.find_chrome() is None, reason="needs Chrome, Edge or Chromium")
def test_a_later_group_does_not_cut_a_chart_build_short(tmp_path):
    """The first slide plays its builds with no transition in front, so this runs at normal motion: the line chart
    starts building with its group, and the takeaway's group 180 ms later must leave it building."""
    spec = json.loads((FIX / "charts.json").read_text(encoding="utf-8"))
    spec["slides"] = spec["slides"][1:2]
    slides, theme, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == [] and len(groups(slides[0])) == 2
    html = render_html.render(slides, theme, tmp_path / "one.html", tmp_path / "cache")
    page = tmp_path / "drive.html"
    page.write_text(html.read_text(encoding="utf-8").replace("</body>", CHART_DRIVER, 1), encoding="utf-8")
    dom = check._chrome(check.find_chrome(), ["--virtual-time-budget=10000", "--dump-dom",
                                              page.resolve().as_uri()]).stdout
    m = re.search(r'<script type="application/json" id="drive">(.*?)</script>', dom, re.S)
    assert m, "the driver did not finish"
    assert json.loads(m.group(1)) == {"grow": True, "hidden": 0}


# --- how builds and transitions move (S18) ---------------------------------------------------------------------------

def quint_out(x: float) -> float:
    """cubic-bezier(0.22, 1, 0.36, 1) at time x."""
    def bx(t): return 3 * (1 - t) ** 2 * t * 0.22 + 3 * (1 - t) * t * t * 0.36 + t ** 3
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if bx(mid) < x else (lo, mid)
    t = (lo + hi) / 2
    return 3 * (1 - t) ** 2 * t + 3 * (1 - t) * t * t + t ** 3


def slide_xml(pptx, n: int) -> str:
    with zipfile.ZipFile(pptx) as z:
        return z.read(f"ppt/slides/slide{n}.xml").decode()


def spids(x: str) -> dict:
    return {name: spid for spid, name in re.findall(r'<p:cNvPr id="(\d+)" name="([^"]+)"', x)}


def keyframes(x: str, spid: str, attr: str) -> list[tuple[int, str]]:
    m = re.search(rf'<p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>{attr}</p:attrName></p:attrNameLst>'
                  r'</p:cBhvr><p:tavLst>(.*?)</p:tavLst>', x)
    return [(int(tm), v) for tm, v in re.findall(r'<p:tav tm="(\d+)"><p:val><p:strVal val="([^"]+)"/>', m.group(1))]


def test_builds_arrive_on_one_quint_out_curve_in_both_files(deck):
    slides, pptx, html, _ = deck
    for tm, p in EASE_ARRIVE:
        assert abs(quint_out(tm / 100000) - p) < 1e-3, tm
    # drawn as straight lines between the points, the curve is never more than 0.7% of the distance off
    tms = [tm for tm, _ in EASE_ARRIVE]
    for i in range(1001):
        x = i / 1000
        j = min(sum(tm <= x * 100000 for tm in tms) - 1, len(tms) - 2)
        (t0, p0), (t1, p1) = EASE_ARRIVE[j], EASE_ARRIVE[j + 1]
        assert abs(p0 + (p1 - p0) * (x * 100000 - t0) / (t1 - t0) - quint_out(x)) < 0.007
    # PowerPoint: the twelve points as keyframes, no linear decel ramp; the fade is shorter than the move
    x = slide_xml(pptx, 3)
    ids = spids(x)
    keys = keyframes(x, ids["stat0.value"], "ppt_y")
    assert [tm for tm, _ in keys] == tms and keys[-1][1] == "#ppt_y"
    rise = float(keys[0][1].split("+")[1])
    for (tm, v), (_, p) in zip(keys[:-1], EASE_ARRIVE):
        assert abs(float(v.split("+")[1]) - rise * (1 - p)) < 1e-5
    assert 'decel="' not in x and 'accel="' not in x, "only chart parts keep PowerPoint's decel"
    assert re.findall(r'<p:cTn id="\d+" dur="(\d+)" fill="hold"/><p:tgtEl><p:spTgt spid="%s"/>' % ids["stat0.value"], x) \
        == ["600", "600"]
    assert re.search(r'<p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="\d+" dur="300"/><p:tgtEl>'
                     r'<p:spTgt spid="%s"/>' % ids["stat0.value"], x)
    # the browser: the same points through linear(), the curve itself where linear() is missing
    t = html.read_text(encoding="utf-8")
    pts = re.search(r"--ease-arrive:linear\(([^)]*)\)", t).group(1).split(",")
    assert [(round(float(v.split()[1][:-1]) * 1000), float(v.split()[0])) for v in pts] == list(EASE_ARRIVE)
    assert "@supports not (transition-timing-function:linear(0,1)){:root{--ease-arrive:cubic-bezier(.22,1,.36,1)}}" in t
    assert "--fade:300ms;--move:600ms" in t
    assert ".frame [data-step]{transition:opacity var(--fade) linear,transform var(--move) var(--ease-arrive)}" in t


def test_a_rise_is_sized_to_the_shape(deck):
    slides, pptx, html, _ = deck
    stats, cards = slides[2], slides[6]
    s = {sh.name: sh for sh in stats.shapes}
    c = {sh.name: sh for sh in cards.shapes}
    assert rise_of(stats, s["stat0.value"]) == 16, "display figures rise the most"
    assert rise_of(stats, s["stat0.label"]) == 8 == rise_of(stats, s["stat0.note"]), "body text rises 8 pt"
    assert rise_of(cards, c["card0.text"]) == rise_of(cards, c["card0.panel"]) == 16, "a card's text moves with it"
    assert 8 < rise_of(Slide(), Text(0, 0, 100, 40, text="x", style=Style("DM Sans", 700, 30, 1.1, "#000"))) == 10.5 < 16
    x = slide_xml(pptx, 3)
    ids = spids(x)
    assert keyframes(x, ids["stat0.label"], "ppt_y")[0][1] == f"#ppt_y+{8 / 540:.5f}"
    assert keyframes(x, ids["stat0.value"], "ppt_y")[0][1] == f"#ppt_y+{16 / 540:.5f}"
    t = html.read_text(encoding="utf-8")
    assert re.search(r'data-name="stat0\.label"[^>]*style="[^"]*--rise:16px;', t), "8 pt is 16 px on screen"
    assert not re.search(r'data-name="stat0\.value"[^>]*style="[^"]*--rise:', t), "the default needs no variable"


def test_the_panel_leads_and_its_text_follows(deck):
    slides, pptx, html, _ = deck
    cards = slides[6]
    f = {sh.name: follow(cards, sh) for sh in cards.shapes if sh.step}
    assert f["card0.panel"] == 0 and f["card0.value"] == f["card0.title"] == 50 and f["card0.text"] == 100
    assert all(follow(cards, sh) == 0 for sh in cards.shapes if not sh.step)
    x = slide_xml(pptx, 7)
    ids = spids(x)
    for name, ms in (("card0.panel", 0), ("card0.title", 50), ("card0.text", 100)):  # only the recommended card has a panel (S21)
        assert re.search(rf'<p:cond delay="{ms}"/></p:stCondLst><p:childTnLst>\s*<p:set><p:cBhvr><p:cTn id="\d+" '
                         rf'dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl>'
                         rf'<p:spTgt spid="{ids[name]}"/>', x), name
    t = html.read_text(encoding="utf-8")
    assert re.search(r'data-name="card1\.text"[^>]*style="--lag:100ms;', t)
    assert re.search(r'data-name="card1\.title"[^>]*style="--lag:50ms;', t)


def keyed(x, y, w=200.0, h=50.0, size=38.0, key="k"):
    return Text(x, y, w, h, name="t", key=key, text="t", style=Style("DM Sans", 700, size, 1.1, "#000000"))


def test_a_transition_lasts_longer_for_a_longer_move_or_a_bigger_change():
    a, b = Slide(), Slide()
    assert morph_ms(a, b) == 600, "nothing paired: a quick crossfade"
    a.shapes, b.shapes = [keyed(64, 56)], [keyed(94, 56)]
    assert morph_ms(a, b) == 600, "a title nudged 30 pt"
    a.shapes, b.shapes = [keyed(100, 300, size=50)], [keyed(400, 300, size=150)]
    assert morph_ms(a, b) == 1000, "a stat 300 pt away growing to three times its size"
    a.shapes, b.shapes = [Rect(480, 0, 480, 540, key="k")], [Rect(0, 0, 960, 540, key="k")]
    assert morph_ms(a, b) == 850, "a photo from half the slide to all of it"
    a.shapes, b.shapes = [keyed(0, 0, size=20)], [keyed(960, 0, size=120)]
    assert morph_ms(a, b) == motion.MORPH_MS[1], "never longer than 1100 ms"


def test_each_slide_carries_its_own_transition_time(deck):
    slides, pptx, html, _ = deck
    t = html.read_text(encoding="utf-8")
    secs = re.findall(r'<section class="slide"[^>]*>', t)
    for n in range(2, len(slides) + 1):
        ms = morph_ms(slides[n - 2], slides[n - 1])
        spd = "fast" if ms < 650 else "med" if ms < 900 else "slow"
        assert f'<p:transition spd="{spd}" p14:dur="{ms}">' in slide_xml(pptx, n)
        assert f'data-morph="{ms}"' in secs[n - 1]
        sl = slides[n - 1]
        if groups(sl):
            assert f'data-at="{",".join(map(str, starts(sl)))}"' in secs[n - 1]
    assert "data-morph" not in secs[0], "nothing leads into the first slide"


@pytest.fixture(scope="module")
def every(tmp_path_factory):
    """Every layout, built in auto and in click mode, plus the shipped motion decks."""
    out = tmp_path_factory.mktemp("every")
    decks = {}
    base = json.loads((FIX / "all-layouts.json").read_text(encoding="utf-8"))
    specs = {"all-auto": {**base, "motion": "auto"}, "all-click": {**base, "motion": "click"}}
    for name in ("charts", "brief-pitch", "brief-lecture"):
        specs[name] = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
    for name, spec in specs.items():
        slides, theme, problems = build_slides(spec, FIX, out / "cache")
        assert problems == [], name
        pptx = render_pptx.render(slides, theme, out / f"{name}.pptx", out / "cache")
        html = render_html.render(slides, theme, out / f"{name}.html", out / "cache")
        decks[name] = (slides, pptx, html)
    return decks


def test_a_large_table_zooms_from_96_percent_instead_of_travelling(every):
    slides, pptx, html = every["all-auto"]
    n, sl = next((n, sl) for n, sl in enumerate(slides, 1) if sl.layout == "table")
    tb = next(sh for sh in sl.shapes if isinstance(sh, Table))
    assert effect_of("table", tb) == "zoom"
    x = slide_xml(pptx, n)
    sp = spids(x)["table"]
    assert re.search(rf'presetID="53" presetClass="entr" presetSubtype="16"[^>]*>.*?<p:spTgt spid="{sp}"/>', x, re.S)
    w, h = keyframes(x, sp, "ppt_w"), keyframes(x, sp, "ppt_h")
    assert w[0][1] == "#ppt_w*0.96000" and w[-1][1] == "#ppt_w" and h[0][1] == "#ppt_h*0.96000"
    t = html.read_text(encoding="utf-8")
    assert re.search(r'<table data-step="1" data-fx="zoom" class="tb" data-name="table"', t)
    assert ".frame [data-step][data-fx=zoom].hid{transform:scale(var(--zoom))}" in t and "--zoom:0.96" in t


ALLOWED = {("entr", "1"), ("entr", "10"), ("entr", "12"), ("entr", "22"), ("entr", "42"), ("entr", "53"),
           ("emph", "3"), ("emph", "9")}


def test_nothing_on_the_ban_list(deck, every):
    """The motion tells of generated decks: no effect outside Appear, Fade, Peek In, Wipe (chart parts),
    Float In and Faded Zoom (plus two quiet emphases); no letter-by-letter text, no sound, no reversing, spinning or
    pulsing; transitions are only Morph, Fade or Cut; and in the browser no overshoot, no endless loop, no rotation,
    no zoom from nothing, no ease-in for an arrival."""
    from lxml import etree
    builds = {"motion": deck[:3]} | every
    allowed_tr = {f"{{{render_pptx.NS_P159}}}morph", f"{{{render_pptx.NS_P}}}fade", f"{{{render_pptx.NS_P}}}cut"}
    for name, (slides, pptx, html) in builds.items():
        with zipfile.ZipFile(pptx) as z:
            xs = [z.read(f"ppt/slides/slide{n}.xml") for n in range(1, len(slides) + 1)]
        for n, raw in enumerate(xs, 1):
            x = raw.decode()
            where = f"{name} slide {n}"
            for pid, cls in re.findall(r'presetID="(\d+)" presetClass="(\w+)"', x):
                assert (cls, pid) in ALLOWED, f"{where}: {cls} preset {pid}"
            assert not re.search(r'<p:iterate[^>]*type="lt"', x), f"{where}: letter by letter"
            for banned in ("autoRev", "<p:snd", "<p:animRot", "<p:animScale", "accel=", "byChar", "repeatCount"):
                assert banned not in x, f"{where}: {banned}"
            # PowerPoint's linear decel ramp only on chart parts, which keep their S13 timing
            for m in re.finditer(r'decel="100000"/>(.{0,80})', x):
                assert "<p:graphicEl>" in m.group(1), f"{where}: decel outside a chart build"
            for tr in etree.fromstring(raw).iter(f"{{{render_pptx.NS_P}}}transition"):
                assert {c.tag for c in tr} <= allowed_tr, f"{where}: transition {[c.tag for c in tr]}"
        css = "".join(re.findall(r"<style>(.*?)</style>", html.read_text(encoding="utf-8"), re.S))
        for banned in ("infinite", "rotate", "steps(", "alternate"):
            assert banned not in css, f"{name}: {banned}"
        assert not re.search(r"\bease-in\b", css), f"{name}: ease-in"
        assert not re.search(r"scale\(0?\.?0*\)|scale\(0[,)]", css), f"{name}: zoom from nothing"
        for bez in re.findall(r"cubic-bezier\(([^)]*)\)", css):
            _, y1, _, y2 = (float(v) for v in bez.split(","))
            assert 0 <= y1 <= 1 and 0 <= y2 <= 1, f"{name}: overshoot in cubic-bezier({bez})"
        for lin in re.findall(r"linear\(([^)]*)\)", css):
            ps = [float(v.split()[0]) for v in lin.split(",")]
            assert all(0 <= p <= 1 for p in ps) and ps == sorted(ps), f"{name}: linear() overshoots"


# --- continuity: what survives the slide change (S18) ----------------------------------------------------------------

HANDOFF = {
    "title": "Hand-off", "footer": "Hand-off", "motion": "auto",
    "slides": [
        {"layout": "stats", "title": "Results from the pilot", "highlight": 1,
         "stats": [{"value": "-41%", "label": "no-shows"}, {"value": "$12,700", "label": "recovered per clinic"},
                   {"value": "9 of 12", "label": "clinics renewed"}]},
        {"layout": "number", "value": "$12,700", "label": "recovered by a typical clinic in a year"},
        {"layout": "statement", "kicker": "$12,700", "text": "Every pilot clinic paid for a year in its first month."},
        {"layout": "agenda", "items": ["The problem", "The product", "The plan"]},
        {"layout": "section", "title": "The product", "number": "2"},
        {"layout": "agenda", "items": ["The problem", "The product", "The plan"], "current": 2},
        {"layout": "text", "title": "Results from the pilot", "body": "Twelve clinics, six months."},
        {"layout": "text", "title": "Results from the pilot", "body": "What the clinics said."},
    ],
}


@pytest.fixture(scope="module")
def handoff(tmp_path_factory):
    out = tmp_path_factory.mktemp("handoff")
    slides, theme, problems = build_slides(json.loads(json.dumps(HANDOFF)), FIX, out / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, out / "h.pptx", out / "cache")
    html = render_html.render(slides, theme, out / "h.html", out / "cache")
    return slides, pptx, html


def named(sl, name):
    return next(sh for sh in sl.shapes if sh.name == name)


def test_a_figure_grows_into_the_hero_number_and_shrinks_into_a_kicker(handoff):
    slides, pptx, html = handoff
    stats, number, statement = slides[:3]
    v, n, k = named(stats, "stat1.value"), named(number, "number"), named(statement, "kicker")
    assert v.key == n.key == k.key and v.key.startswith("num-"), "one name along the whole chain"
    assert n.step == 0 and k.step == 0, "what arrives by a morph is there from the start"
    assert v.step == 2, "what it comes from may be a build: every build is in when the slide is left"
    assert not named(stats, "stat0.value").key, "only the figure that is carried over"
    assert morph_ms(stats, number) >= 900, "a long move and a big change of size take longer"
    assert all(f'name="!!{v.key}"' in slide_xml(pptx, i) for i in (1, 2, 3))
    t = html.read_text(encoding="utf-8")
    # the browser scales the figure's snapshot, its name on the ink, the sharper snapshot carrying the move
    assert f'<span class="fit" data-key="{v.key}">$12,700</span>' in t
    # growing: the small old snapshot is gone in the first 30%, its baseline moved to the new one's
    line = (n.style.line - v.style.line) / (2 * v.style.line) * 100
    assert (f':root[data-vt="2"]::view-transition-old({v.key}){{animation:sp-vt-out calc(var(--morph) * .3) linear '
            f'both;mix-blend-mode:plus-lighter;translate:0 {line:.2f}%}}') in t
    # shrinking into the kicker, which is muted while the figure is in the accent (S21): a change of colour blends
    # the two snapshots over the whole move instead of swapping them in the last 30%
    assert k.style.color != n.style.color
    assert f':root[data-vt="3"]::view-transition-new({v.key}){{animation:sp-vt-in var(--morph) linear both;' in t
    assert f':root[data-vt="2b"]::view-transition-new({v.key}){{animation:sp-vt-in calc(var(--morph) * .3) linear calc' in t
    assert f"::view-transition-old({v.key}),::view-transition-new({v.key})" not in t, "scaled to the box's width"


def test_an_agenda_row_opens_its_section_and_closes_back_into_its_row(handoff):
    slides, pptx, html = handoff
    agenda, section, back = slides[3:6]
    row, title = named(agenda, "item1.text"), named(section, "title")
    assert row.key == title.key == named(back, "item1.text").key and row.key.startswith("row-")
    assert not named(section, "number").key, "'02' into '2' would smear: the title alone carries the move"
    assert named(back, "item1.text").step == 0 and named(back, "item1.n").step == 2
    assert named(back, "item1.rule").step == 2, "the rest of the row still builds"
    assert not named(agenda, "title").key, "'Agenda' and the section title differ: they fade through"
    t = html.read_text(encoding="utf-8")
    if round(title.h / title.style.lh) == 1:
        assert f'<span class="fit" data-key="{row.key}">' in t, "one line: scaled with its box"
        assert row.style.color != title.style.color
        assert f':root[data-vt="5"]::view-transition-old({row.key}){{animation:sp-vt-out var(--morph) linear both;' in t, \
            "ink onto the slab's colour: blended over the whole move"
    else:
        assert f"::view-transition-old({row.key}),::view-transition-new({row.key})" in t, "more lines: own size"


def test_titles_pair_only_when_their_words_are_the_same(handoff, every):
    slides, *_ = handoff
    assert named(slides[6], "title").key == named(slides[7], "title").key == "title", "the same title holds still"
    assert not named(slides[5], "title").key, "different words never pair"
    for name, (decks, *_) in every.items():
        for a, b in zip(decks, decks[1:]):
            for o, sh in motion.pairs_of(a, b):
                assert sh.step == 0, f"{name}: {sh.name} arrives by a morph but is a build"
                if isinstance(sh, Text) and not sh.key.startswith(("num-", "row-")) and sh.name != "page":
                    assert motion.same_words(o.text, sh.text), f"{name}: {o.text!r} would smear into {sh.text!r}"


def test_names_shared_across_a_transition_are_exactly_its_pairs(handoff, every):
    for slides in [handoff[0]] + [d[0] for d in every.values()]:
        for a, b in zip(slides, slides[1:]):
            shared = {sh.key for sh in a.shapes if sh.key} & {sh.key for sh in b.shapes if sh.key}
            linked = {a.shapes[i].key for i, *_ in motion.links(a, b)} if b.motion != "none" else set()
            assert shared <= linked | (shared if b.motion == "none" else set())


def test_a_row_number_goes_with_its_row_when_it_reads_the_same(tmp_path):
    spec = {"motion": "morph", "slides": [{"layout": "agenda", "items": ["Market", "Plan"]},
                                          {"layout": "section", "title": "Plan", "number": "02"}]}
    slides, _, problems = build_slides(spec, FIX, tmp_path)
    assert problems == []
    assert named(slides[0], "item1.n").key == named(slides[1], "number").key != ""


WORDS = {
    "motion": "auto", "footer": "Words",
    "slides": [
        {"layout": "cover", "title": "A calmer front desk for every clinic", "subtitle": "Seed round, 2026"},
        {"layout": "section", "title": "Why now", "number": "1"},
        {"layout": "statement", "text": "Every pilot clinic paid for a year in its **first month.**",
         "source": "Pilot data, 2026"},
        {"layout": "closing", "title": "Thank you", "contact": "hello@example.com", "motion": "click"},
    ],
}


@pytest.fixture(scope="module")
def worded(tmp_path_factory):
    out = tmp_path_factory.mktemp("words")
    slides, theme, problems = build_slides(json.loads(json.dumps(WORDS)), FIX, out / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, out / "w.pptx", out / "cache")
    html = render_html.render(slides, theme, out / "w.html", out / "cache")
    return slides, pptx, html


def test_a_headline_rises_word_by_word_and_its_subtitle_follows(worded):
    slides, _, _ = worded
    cover, section, statement, closing = slides
    for sl, name in ((cover, "title"), (section, "title"), (statement, "statement"), (closing, "title")):
        h = named(sl, name)
        assert h.step == 1 and effect_of(sl.layout, h) == "words", sl.layout
    assert named(cover, "subtitle").step == 2
    assert named(statement, "source").step == 2 and named(closing, "contact").step == 2, "the rest after the headline"
    # the next group waits for the last word to start
    title = named(cover, "title")
    assert starts(cover) == [0, delays(2)[1] + round(motion.word_gap(title) * (len(motion.words(title)) - 1))]


def test_a_headline_that_arrives_by_a_morph_does_not_rise(handoff):
    slides, _, _ = handoff
    section = slides[4]
    assert named(section, "title").key and named(section, "title").step == 0
    assert all(effect_of(section.layout, sh) != "words" for sh in section.shapes if sh.step)


def test_words_split_at_spaces_and_a_no_break_space_holds_two_together():
    t = Text(0, 0, 400, 80, name="title", text="Up 41%\u00a0in **one quarter**", accent="#2F5BEA",
             style=Style("DM Sans", 700, 64, 1.0, "#000"))
    assert motion.words(t) == ["Up", "41%\u00a0in", "one", "quarter"]
    html = render_html.text_html(t, words=True)
    spans = re.findall(r'<span class="w" style="--i:(\d+)">(.*?)</span>(?=\s|</p>)', html)
    assert [int(i) for i, _ in spans] == [0, 1, 2, 3]
    assert "41%\u00a0in" in spans[1][1] and "color:" in spans[2][1] and "color:" in spans[3][1], "accent kept per word"


def test_a_long_headline_arrives_as_one_block(tmp_path):
    long = " ".join(["word"] * (motion.MAX_WORDS + 1))
    slides, _, problems = build_slides({"motion": "auto", "slides": [{"layout": "statement", "text": long}]},
                                       FIX, tmp_path)
    assert problems == []
    assert named(slides[0], "statement").step == 0


def test_pptx_headline_iterates_by_word_and_plays_by_itself_on_a_click_slide(worded):
    slides, pptx, _ = worded
    for n, (sl, name) in enumerate(zip(slides, ("title", "title", "statement", "title")), 1):
        x = slide_xml(pptx, n)
        h = named(sl, name)
        assert f'<p:iterate type="wd"><p:tmPct val="{motion.word_pct(h)}"/></p:iterate>' in x
        assert 'type="lt"' not in x
    closing = slide_xml(pptx, 4)
    assert closing.count('nodeType="withEffect"') == 1 and closing.count('nodeType="clickEffect"') == 1, \
        "the headline plays by itself, the contact waits for a click"
    assert lead(slides[3]) == 1


def test_html_headline_words_are_numbered_spans_on_the_same_clock(worded):
    slides, _, html = worded
    t = html.read_text(encoding="utf-8")
    title = named(slides[0], "title")
    m = re.search(r'<div data-step="1" data-fx="words"[^>]*data-name="title"[^>]*style="(--wgap:(\d+)ms;--wrise:(\d+)px;)'
                  r'.*?</div>', t)
    assert m and int(m.group(2)) == round(motion.word_gap(title))
    assert re.findall(r'class="w" style="--i:(\d+)"', m.group(0)) == [str(i) for i in range(len(motion.words(title)))]
    css = t[t.index("<style>"):t.index("</style>")]
    assert ".frame [data-fx=words].hid .w{opacity:0;transform:translateY(var(--wrise))" in css
    assert "calc(var(--lag,0ms) + var(--i) * var(--wgap))" in css
    assert 'data-lead="1"' in t, "the click slide's headline plays by itself"


def test_the_new_layouts_build_in_sensible_groups(tmp_path):
    spec = {"motion": "click", "slides": [
        {"layout": "figure", "value": "£18k", "label": "monthly revenue in November", "note": "From invoices",
         "series": [3, 5, 8, 11, 14, 18], "categories": ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov"]},
        {"layout": "logos", "title": "Running with", "logos": [f"Grocer {i}" for i in range(12)]},
        {"layout": "product", "title": "Grocers see every crate", "image": "app-screen.png", "body": "Where each crate is."}]}
    slides, _, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    fig, logos, prod = slides
    step = lambda sl, name: next(sh.step for sh in sl.shapes if sh.name == name)  # noqa: E731
    assert step(fig, "number") == 0 and step(fig, "label") == step(fig, "note") == 1
    assert {sh.step for sh in fig.shapes if sh.name.startswith("spark.")} == {2}
    assert all(effect_of("figure", sh) == "fade" for sh in fig.shapes if sh.name.startswith("spark."))
    assert {sh.step for sh in logos.shapes if re.match(r"logo\d+$", sh.name)} == {1}, "one click, not twelve"
    assert step(prod, "device") == step(prod, "image") == 0 and step(prod, "body") == 1
