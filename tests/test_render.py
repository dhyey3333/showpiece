import re
import zipfile

import pytest
from pptx import Presentation
from pptx.util import Pt

from conftest import FIX
from showpiece import render_html, render_pptx
from showpiece.baseline import SHIFT, shift
from showpiece.layouts import build_slides
from showpiece.scene import Chart
from showpiece.svgchart import geometry, nice_ticks


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import json
    spec = json.loads((FIX / "all-layouts.json").read_text(encoding="utf-8"))
    spec["slides"][0]["notes"] = "Say the number first."
    out = tmp_path_factory.mktemp("deck")
    slides, theme, problems = build_slides(spec, FIX, out / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, out / "d.pptx", out / "cache", "Test deck")
    html = render_html.render(slides, theme, out / "d.html", out / "cache", "Test deck")
    return slides, theme, pptx, html


def test_pptx_opens_with_the_right_size_and_every_slide(built):
    slides, _, pptx, _ = built
    prs = Presentation(pptx)
    assert (prs.slide_width, prs.slide_height) == (Pt(960), Pt(540))
    assert len(prs.slides) == len(slides)
    assert prs.slides[0].notes_slide.notes_text_frame.text == "Say the number first."


def test_pptx_text_is_real_editable_text(built):
    _, _, pptx, _ = built
    prs = Presentation(pptx)
    texts = [sh.text_frame.text for sh in prs.slides[0].shapes if sh.has_text_frame]
    assert "Q3: our best quarter since we opened" in texts


def test_pptx_shapes_carry_no_default_theme_shadow_or_outline(built):
    _, _, pptx, _ = built
    with zipfile.ZipFile(pptx) as z:
        for name in z.namelist():
            if re.match(r"ppt/slides/slide\d+\.xml$", name):
                assert "<p:style>" not in z.read(name).decode(), name


def test_pptx_runs_kern_like_a_browser(built):
    _, _, pptx, _ = built
    with zipfile.ZipFile(pptx) as z:
        x = z.read("ppt/slides/slide1.xml").decode()
    assert 'kern="100"' in x


def test_pptx_charts_are_pinned_to_the_shared_geometry(built):
    slides, _, pptx, _ = built
    with zipfile.ZipFile(pptx) as z:
        charts = [z.read(n).decode() for n in z.namelist() if re.match(r"ppt/charts/chart\d+\.xml$", n)]
    assert len(charts) == sum(isinstance(s, Chart) for sl in slides for s in sl.shapes)
    for c in charts:
        assert '<c:layoutTarget val="inner"/>' in c
        assert "<c:legend>" not in c, "legends are drawn by the layout, the same in both files"
    line = next(c for c in charts if "<c:lineChart>" in c)
    # the SVG's axis: 0 to 300 in steps of 100 (the test deck's values run 120-214, in $k)
    assert re.search(r'<c:max val="300(\.0)?"/>', line) and re.search(r'<c:majorUnit val="100(\.0)?"/>', line)


def test_html_is_one_file_with_every_slide_and_no_outside_pictures(built):
    slides, _, _, html = built
    t = html.read_text(encoding="utf-8")
    assert t.count('<section class="slide"') == len(slides)
    srcs = re.findall(r'<img[^>]+src="([^"]+)"', t)
    assert srcs and all(s.startswith("data:image/") for s in srcs)
    assert len(re.findall(r'<link rel="stylesheet"', t)) == 1 and "fonts.googleapis.com/css2" in t
    assert "const FACES = " in t and '"DM Sans", 700' in t


def test_html_text_is_moved_to_where_powerpoint_draws_it(built):
    _, _, _, html = built
    t = html.read_text(encoding="utf-8")
    assert "top:var(--bl,0)" in t
    assert re.search(r"--bl:-\d", t), "large tight headings sit higher in PowerPoint than CSS puts them"


def test_baseline_shift_interpolates_and_clamps():
    pts = SHIFT["DM Sans|700"]
    lo, hi = pts[0], pts[-1]
    assert shift("DM Sans|700", lo[0] - 0.3) == lo[1]
    assert shift("DM Sans|700", hi[0] + 0.3) == hi[1]
    a, b = pts[0], pts[1]
    mid = shift("DM Sans|700", (a[0] + b[0]) / 2)
    assert min(a[1], b[1]) <= mid <= max(a[1], b[1])
    assert shift("Unknown Face|400", 1.2) == 0.0


def test_nice_ticks_cover_the_data_in_round_steps():
    assert nice_ticks(0, 214) == [0, 100, 200, 300]
    t = nice_ticks(-12, 47)
    assert t[0] <= -12 and t[-1] >= 47
    steps = {round(b - a, 6) for a, b in zip(t, t[1:])}
    assert len(steps) == 1


def bar_chart(kind="bar", ns=1):
    series = [{"name": f"s{i}", "values": [1840, 910, 860]} for i in range(ns)]
    return Chart(0, 0, 600, 300, name="c", kind=kind, categories=["Ethiopia Guji", "Kenya AA", "Decaf"],
                 series=series, colors=["#000000"], point_colors=None, fmt="{v:,.0f} bags", ink="#000000",
                 muted="#555555", grid="#DDDDDD", font="DM Sans", label_size=15, legend=False)


@pytest.mark.parametrize("ns", [1, 2, 3])
def test_bar_clusters_fill_their_band_exactly(ns):
    g = geometry(bar_chart("column", ns))
    b = g["bar"]
    assert abs(ns * b + (ns - 1) * g["inner"] * b + g["gap"] * b - g["band"]) < 1e-6


def test_bar_chart_leaves_room_for_labels_on_both_sides():
    g = geometry(bar_chart())
    assert g["x0"] > 15 * 5, "room for the category names on the left"
    assert 600 - g["x1"] > 15 * 4, "room for '1,840 bags' past the longest bar"
