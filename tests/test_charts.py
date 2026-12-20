"""Charts that make one point: the highlight follows the title, lines
are labelled at their ends, the axis says 0, bars are bars, a donut has its figure in the middle, and a note can
point at the proof.
Both files draw it from one geometry, and PowerPoint gets a chart it can open and edit."""
import re
import zipfile

import pytest
from lxml import etree
from pptx import Presentation

from conftest import FIX
from showpiece import check, render_html, render_pptx
from showpiece.layouts import build_slides
from showpiece.scene import Chart, Line, Text
from showpiece.svgchart import GAP, HOLE, MAX_BAR, geometry, marks, named_in, spread
from showpiece.theme import Theme

C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
LINE = {"layout": "chart", "kind": "line", "categories": ["Apr", "May", "Jun", "Jul", "Aug", "Sep"],
        "series": [{"name": "Subscriptions", "values": [120, 138, 151, 170, 196, 214]},
                   {"name": "Café", "values": [180, 176, 182, 179, 185, 181]}], "prefix": "$", "suffix": "k"}
COLUMN = {"layout": "chart", "kind": "column", "categories": ["Jul", "Aug", "Sep"],
          "series": [{"name": "Main Street", "values": [181, 186, 190]}, {"name": "Pop-up", "values": [22, 41, 58]}],
          "prefix": "$", "suffix": "k"}


def build(tmp_path, *slides, palette="paper"):
    spec = {"theme": {"palette": palette}, "slides": list(slides)}
    out, theme, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    return out, theme


def problems_of(tmp_path, slide):
    return build_slides({"slides": [slide]}, FIX, tmp_path / "cache")[2]


def chart_of(sl) -> Chart:
    return next(sh for sh in sl.shapes if isinstance(sh, Chart))


def shape(sl, name):
    return next(sh for sh in sl.shapes if sh.name == name)


def colours(ch: Chart) -> list[str]:
    return ch.point_colors if ch.point_colors and len(ch.series) == 1 else ch.colors


def warns(slides) -> list[str]:
    return [f["msg"] for f in check.static(slides) if f["level"] == "WARN"]


# --- the highlight follows the title -------------------------------------------------------------------------------

def test_names_in_a_title_are_whole_words_in_the_order_given():
    assert named_in("The Pop-up café beat Main Street", ["Main Street", "Pop-up"]) == [1, 0]
    assert named_in("Subscriptions overtook café sales", ["Café", "Subscriptions"]) == [1, 0]
    assert named_in("Phones still ring", ["Phone", "Walk-in"]) == [0], "a plural counts"
    assert named_in("Café online doubled", ["Café", "Café online"]) == [1], "not the shorter name inside it"
    assert named_in("Sales rose in August", ["Aug", "Sep"]) == [], "a whole word, not the start of one"


def test_a_title_naming_one_series_highlights_it(tmp_path):
    (sl,), theme = build(tmp_path, dict(COLUMN, title="The pop-up grew fastest"))
    ch = chart_of(sl)
    assert ch.highlight == 1
    assert colours(ch)[1] == theme.colors["accent"] and colours(ch)[0] != theme.colors["accent"]
    assert not any(w.startswith("chart without highlight") for w in warns([sl]))


def test_a_title_naming_one_category_highlights_that_bar(tmp_path):
    (sl,), theme = build(tmp_path, {"layout": "chart", "kind": "bar", "title": "Kenya AA is the slowest seller",
                                    "categories": ["Ethiopia Guji", "Kenya AA", "Decaf"], "series": [1840, 640, 900]})
    ch = chart_of(sl)
    assert ch.highlight == 1 and ch.point_colors.count(theme.colors["accent"]) == 1
    assert ch.point_colors[1] == theme.colors["accent"]


@pytest.mark.parametrize("title,names", [("Both cafés grew, the new one faster", None),
                                         ("Pop-up and Main Street both grew", ["Pop-up", "Main Street"])])
def test_without_a_highlight_nothing_takes_the_accent_and_the_check_says_so(tmp_path, title, names):
    (sl,), theme = build(tmp_path, dict(COLUMN, title=title))
    ch = chart_of(sl)
    assert ch.highlight is None
    assert theme.colors["accent"] not in colours(ch), "the accent must not land on an arbitrary series"
    assert len(set(colours(ch))) == 2, "the series still read apart"
    w = [m for m in warns([sl]) if m.startswith("chart without highlight")]
    assert len(w) == 1 and "say which series the title is about" in w[0]
    if names:
        assert all(repr(nm) in w[0] for nm in names), "the warning says which names the title gives"


def test_a_single_bar_series_with_no_highlight_is_all_neutral(tmp_path):
    (sl,), theme = build(tmp_path, {"layout": "chart", "kind": "column", "title": "Bags sold by month",
                                    "categories": ["Jul", "Aug", "Sep"], "series": [3, 4, 5]})
    ch = chart_of(sl)
    assert theme.colors["accent"] not in colours(ch)
    assert any("say which bar the title is about" in m for m in warns([sl]))


def test_a_single_line_needs_no_highlight(tmp_path):
    (sl,), theme = build(tmp_path, dict(LINE, title="Subscriptions grew", series=[LINE["series"][0]]))
    assert chart_of(sl).colors == [theme.colors["accent"]]
    assert not any(m.startswith("chart without highlight") for m in warns([sl]))


def test_a_highlight_that_names_nothing_is_a_spec_problem(tmp_path):
    p = problems_of(tmp_path, dict(COLUMN, title="x", highlight="Popup"))
    assert p == ["slide 1 (chart): highlight 'Popup' is not one of the series names: Main Street, Pop-up"]
    p = problems_of(tmp_path, dict(COLUMN, title="x", highlight=5))
    assert p and "count them from 0 (0 to 1)" in p[0]


# --- lines: labelled at their ends, dots only at the ends ----------------------------------------------------------

def test_lines_are_named_at_their_ends_not_in_a_legend(tmp_path):
    (sl,), theme = build(tmp_path, dict(LINE, title="Subscriptions overtook café sales", highlight="Subscriptions"))
    ch = chart_of(sl)
    assert not [sh for sh in sl.shapes if sh.name.endswith(".key")], "no legend row"
    m = marks(ch)
    # the highlighted line is drawn last (on top) and heavier
    assert [se["name"] for se in ch.series] == ["Café", "Subscriptions"] and ch.highlight == 1
    g = m["g"]
    assert g["lw"][1] > g["lw"][0]
    for si, se in enumerate(ch.series):
        lab = shape(sl, f"legend{si}")
        assert lab.text == se["name"]
        x_end, y_end = m["pts"][si][-1]
        assert lab.x > ch.x + x_end, "right of the line's last point"
        assert abs((lab.y + lab.h / 2) - (ch.y + y_end)) < lab.h, "level with it"
        assert lab.x + lab.w <= ch.x + ch.w + 0.5, "inside the room the chart keeps for it"
    assert shape(sl, "legend1").style.color == theme.colors["accent_text"] and shape(sl, "legend1").style.weight == 700


def test_line_end_labels_move_apart_instead_of_colliding(tmp_path):
    same = dict(LINE, title="Two lines end together",
                series=[{"name": "North", "values": [1, 2, 3, 4, 5, 10]},
                        {"name": "South", "values": [5, 4, 3, 2, 1, 10]},
                        {"name": "West", "values": [2, 2, 2, 2, 2, 9.6]}])
    (sl,), _ = build(tmp_path, same)
    labs = sorted((sh for sh in sl.shapes if re.fullmatch(r"legend\d", sh.name)), key=lambda t: t.y)
    assert len(labs) == 3
    assert all(b.y - a.y >= a.h - 0.01 for a, b in zip(labs, labs[1:]))
    assert not [f for f in check.static([sl]) if f["level"] == "FAIL"]
    assert spread([10, 10, 10], 5, 0, 100) == [5, 10, 15], "a crowd spreads round its centre"
    assert spread([0, 0], 5, 0, 100) == [0, 5], "and stays inside its bounds"


def test_a_single_line_ends_on_its_last_value(tmp_path):
    (sl,), _ = build(tmp_path, {"layout": "chart", "kind": "line", "title": "Revenue grew 21% a month",
                                "categories": ["Oct", "Nov", "Dec"],
                                "series": [{"name": "MRR", "values": [12.7, 15.6, 19.0]}],
                                "prefix": "$", "suffix": "k", "decimals": 1})
    assert shape(sl, "legend0").text == "$19k", "the value, with only the decimals it needs"


def test_line_dots_only_at_the_ends_in_both_files(tmp_path):
    slides, theme = build(tmp_path, dict(LINE, title="Subscriptions overtook café sales"))
    pptx = render_pptx.render(slides, theme, tmp_path / "l.pptx", tmp_path / "cache")
    html = render_html.render(slides, theme, tmp_path / "l.html", tmp_path / "cache").read_text(encoding="utf-8")
    with zipfile.ZipFile(pptx) as z:
        x = etree.fromstring(z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart"))))
    for ser in x.iter(C + "ser"):
        assert ser.find(f"{C}marker/{C}symbol").get("val") == "none"
        assert [int(d.find(C + "idx").get("val")) for d in ser.iter(C + "dPt")] == [0, 5]
    svg = re.search(r'<svg class="chart".*?</svg>', html, re.S).group(0)
    assert svg.count("<circle") == 4, "two dots per line"


# --- axes: 0, light grid, a baseline, labels that never touch ------------------------------------------------------

def test_the_axis_says_0_and_the_grid_is_light(tmp_path):
    slides, theme = build(tmp_path, dict(LINE, title="Subscriptions overtook café sales"))
    html = render_html.render(slides, theme, tmp_path / "a.html", tmp_path / "cache").read_text(encoding="utf-8")
    svg = re.search(r'<svg class="chart".*?</svg>', html, re.S).group(0)
    assert ">0</text>" in svg and "$0k" not in svg
    widths = re.findall(r'stroke="' + theme.colors["line"] + r'" stroke-width="([\d.]+)"', svg)
    assert widths and all(float(w) <= 1.0 for w in widths), "gridlines are hairlines"
    assert len(widths) == 3, "no gridline at zero: the baseline is there"


def test_crowded_category_labels_are_thinned_the_same_way_in_both_files(tmp_path):
    cats = [f"Week {i} of the year" for i in range(1, 8)]
    slide = {"layout": "chart", "kind": "column", "title": "Week 7 of the year was the best", "categories": cats,
             "series": list(range(10, 80, 10))}
    slides, theme = build(tmp_path, slide)
    ch = chart_of(slides[0])
    g = geometry(ch)
    assert g["skip"] > 1
    assert (len(cats) - 1) % g["skip"] == 0, "the last label stays when a step allows it"
    html = render_html.render(slides, theme, tmp_path / "t.html", tmp_path / "cache").read_text(encoding="utf-8")
    svg = re.search(r'<svg class="chart".*?</svg>', html, re.S).group(0)
    shown = [c for c in cats if f">{c}</text>" in svg]
    assert shown == cats[::g["skip"]]
    pptx = render_pptx.render(slides, theme, tmp_path / "t.pptx", tmp_path / "cache")
    with zipfile.ZipFile(pptx) as z:
        x = z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart"))).decode()
    assert f'<c:tickLblSkip val="{g["skip"]}"/>' in x
    assert '<a:bodyPr rot="0" vert="horz"/>' in x, "PowerPoint mustn't turn them 45 degrees either"


# --- bars ---------------------------------------------------------------------------------------------------------

def test_bars_are_wide_with_a_narrow_gap_and_never_slabs(tmp_path):
    five = {"layout": "chart", "kind": "bar", "title": "Ethiopia Guji sells fastest",
            "categories": ["Ethiopia Guji", "Colombia Huila", "House blend", "Kenya AA", "Decaf"],
            "series": [1840, 910, 860, 640, 310], "suffix": " bags"}
    (sl,), _ = build(tmp_path, five)
    g = geometry(chart_of(sl))
    assert abs(g["gap"] * g["bar"] / g["band"] - GAP) < 0.01, "the gap is about a third of the band"
    assert g["bar"] <= MAX_BAR["bar"] * 15 + 0.5
    (sl3,), _ = build(tmp_path, dict(five, categories=five["categories"][:3], series=five["series"][:3]))
    ch = chart_of(sl3)
    assert geometry(ch)["bar"] <= MAX_BAR["bar"] * 15 + 0.5, "three bars stay bars"
    assert abs(geometry(ch)["used_h"] - ch.h) < 0.01, "the chart box shrinks to the bars"


def test_many_bars_label_only_the_highlight_and_show_a_scale(tmp_path):
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    slide = {"layout": "chart", "kind": "column", "title": "Pop-up passed $50k in October", "categories": months,
             "series": [{"name": "Main Street", "values": list(range(100, 220, 10))},
                        {"name": "Pop-up", "values": list(range(5, 65, 5))}], "prefix": "$", "suffix": "k"}
    slides, theme = build(tmp_path, slide)
    ch = chart_of(slides[0])
    assert ch.labels == "highlight" and ch.highlight == 1
    m = marks(ch)
    assert {lb["si"] for lb in m["labels"]} == {1} and len(m["labels"]) == 12
    pptx = render_pptx.render(slides, theme, tmp_path / "b.pptx", tmp_path / "cache")
    with zipfile.ZipFile(pptx) as z:
        x = etree.fromstring(z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart"))))
    sers = list(x.iter(C + "ser"))
    assert sers[0].find(C + "dLbls") is None, "the other series carries no labels"
    assert sers[1].find(C + "dLbls") is not None
    val = x.find(f".//{C}valAx")
    assert val.find(C + "delete").get("val") == "0" and val.find(C + "majorGridlines") is not None


def test_the_highlighted_bar_label_is_bold_in_both_files(tmp_path):
    slides, theme = build(tmp_path, dict(COLUMN, title="x", highlight="Pop-up"))
    html = render_html.render(slides, theme, tmp_path / "h.html", tmp_path / "cache").read_text(encoding="utf-8")
    assert re.search(r'font-weight="700">\$22k<', html) and re.search(r'fill="[^"]+">\$181k<', html)
    pptx = render_pptx.render(slides, theme, tmp_path / "h.pptx", tmp_path / "cache")
    with zipfile.ZipFile(pptx) as z:
        x = z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart"))).decode()
    assert x.count('b="1"') == 1 and 'sz="1500" b="1"' in x


# --- donut --------------------------------------------------------------------------------------------------------

DONUT = {"layout": "chart", "kind": "donut", "title": "A third of orders still come in by phone",
         "categories": ["Walk-in", "Phone", "Email"], "series": [61, 32, 7], "suffix": "%"}


def test_a_donut_carries_its_figure_in_the_middle_and_its_rows_close_by(tmp_path):
    (sl,), theme = build(tmp_path, DONUT)
    ch = chart_of(sl)
    assert ch.highlight == 1, "found in the title"
    fig, name = shape(sl, "legend1.centre"), shape(sl, "legend1.centre_name")
    assert fig.text == "32%" and name.text == "Phone" and fig.style.color == theme.colors["accent_text"]
    hole = ch.w * HOLE
    cx, cy = ch.x + ch.w / 2, ch.y + ch.h / 2
    for t in (fig, name):
        assert abs(t.x + t.w / 2 - cx) < 0.5 and t.w <= hole
        assert cy - hole / 2 < t.y and t.y + t.h < cy + hole / 2
    assert name.y >= fig.y + fig.h
    gaps = [shape(sl, f"legend{i}.share").x - (shape(sl, f"legend{i}.name").x) for i in range(3)]
    assert max(gaps) < 200, "each share sits next to its name, not across the slide"
    assert shape(sl, "legend0.key").x - (ch.x + ch.w) < 60
    assert not [f for f in check.static([sl]) if f["level"] == "FAIL"]


def test_a_donut_without_highlight_puts_the_takeaway_in_the_middle(tmp_path):
    (sl,), _ = build(tmp_path, dict(DONUT, title="Where orders come from", takeaway={"value": "1,240",
                                                                                    "text": "orders a month"}))
    ch = chart_of(sl)
    assert ch.highlight is None
    assert shape(sl, "takeaway.value").text == "1,240" and shape(sl, "takeaway.text").text == "orders a month"
    assert not [sh for sh in sl.shapes if sh.name == "takeaway.rule"], "no side column"
    assert ch.x < shape(sl, "takeaway.value").x < ch.x + ch.w


def test_donut_slices_are_parted_by_the_page_colour_in_both_files(tmp_path):
    slides, theme = build(tmp_path, DONUT, palette="ink")
    bg = theme.colors["bg"]
    html = render_html.render(slides, theme, tmp_path / "d.html", tmp_path / "cache").read_text(encoding="utf-8")
    assert html.count(f'stroke="{bg}"') == 3 and "#FFFFFF" not in re.search(r'<svg class="chart".*?</svg>', html,
                                                                             re.S).group(0)
    pptx = render_pptx.render(slides, theme, tmp_path / "d.pptx", tmp_path / "cache")
    with zipfile.ZipFile(pptx) as z:
        x = z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart"))).decode()
    assert "FFFFFF" not in x and x.count(bg.lstrip("#")) >= 3


# --- annotate -----------------------------------------------------------------------------------------------------

def test_a_note_points_at_its_category_without_covering_the_data(tmp_path):
    slide = dict(LINE, title="Subscriptions overtook café sales", highlight="Subscriptions",
                 annotate={"at": "Aug", "text": "Subscriptions pass café sales"})
    slides, theme = build(tmp_path, slide)
    sl = slides[0]
    ch = chart_of(sl)
    note, lead = shape(sl, "legend1.note"), shape(sl, "legend1.lead")
    assert isinstance(note, Text) and isinstance(lead, Line)
    px, py = marks(ch)["pts"][1][4]
    assert abs(lead.x - (ch.x + px)) < 0.01 and lead.w == 0, "a vertical hairline at Aug"
    assert ch.y + py - 12 < lead.y + lead.h < ch.y + py, "ending just short of the point"
    assert note.y + note.h <= lead.y + 4, "the note sits on its leader"
    assert ch.note_at == (1, 4)
    assert not [f for f in check.static(slides) if f["level"] == "FAIL"]
    # in the .pptx: a text box and a line over the chart, where the layout put them
    pptx = render_pptx.render(slides, theme, tmp_path / "n.pptx", tmp_path / "cache")
    shp = {s.name: s for s in Presentation(pptx).slides[0].shapes}
    assert shp["legend1.note"].text_frame.text.replace("\u00a0", " ") == "Subscriptions pass café sales"
    assert abs(shp["legend1.note"].left - round(note.x * 12700)) <= 1
    assert shp["legend1.lead"].shape_type is not None


@pytest.mark.parametrize("kind", ["column", "bar"])
def test_notes_on_bars_stay_clear_of_bars_and_labels(tmp_path, kind):
    slide = dict(COLUMN, kind=kind, title="The pop-up grew fastest",
                 annotate={"at": "Sep", "text": "Up 2.6x since July"})
    (sl,), _ = build(tmp_path, slide)
    ch = chart_of(sl)
    m = marks(ch)
    note = shape(sl, "legend2.note")
    box = (note.x - ch.x, note.y - ch.y, note.w, note.h)
    def hit(a, b):
        return min(a[0] + a[2], b[0] + b[2]) > max(a[0], b[0]) and min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1])
    assert not any(hit(box, r) for row in m["bars"] for r in row)
    assert not any(hit(box, lb["box"]) for lb in m["labels"])
    assert 0 <= box[0] and box[0] + box[2] <= ch.w + 0.5


def test_annotate_problems_are_spec_problems(tmp_path):
    p = problems_of(tmp_path, dict(COLUMN, title="x", annotate={"at": "Oct", "text": "y"}))
    assert p == ["slide 1 (chart): annotate at 'Oct' is not one of the category names: Jul, Aug, Sep"]
    p = problems_of(tmp_path, dict(DONUT, annotate={"at": "Phone", "text": "y"}))
    assert p and "annotate works on column, bar and line charts" in p[0]
    p = problems_of(tmp_path, dict(COLUMN, title="x", annotate="Sep"))
    assert p and "annotate is" in p[0]


# --- both files, one geometry, a file PowerPoint opens ------------------------------------------------------------

ORDER = {
    "lineSer": ["idx", "order", "tx", "spPr", "marker", "dPt", "dLbls", "trendline", "errBars", "cat", "val", "smooth",
                "extLst"],
    "barSer": ["idx", "order", "tx", "spPr", "invertIfNegative", "pictureOptions", "dPt", "dLbls", "trendline",
               "errBars", "cat", "val", "shape", "extLst"],
    "dLbls": ["dLbl", "delete", "numFmt", "spPr", "txPr", "dLblPos", "showLegendKey", "showVal", "showCatName",
              "showSerName", "showPercent", "showBubbleSize", "separator", "showLeaderLines", "leaderLines", "extLst"],
    "dLbl": ["idx", "delete", "layout", "tx", "numFmt", "spPr", "txPr", "dLblPos", "showLegendKey", "showVal",
             "showCatName", "showSerName", "showPercent", "showBubbleSize", "separator", "extLst"],
    "catAx": ["axId", "scaling", "delete", "axPos", "majorGridlines", "minorGridlines", "title", "numFmt",
              "majorTickMark", "minorTickMark", "tickLblPos", "spPr", "txPr", "crossAx", "crosses", "crossesAt", "auto",
              "lblAlgn", "lblOffset", "tickLblSkip", "tickMarkSkip", "noMultiLvlLbl", "extLst"],
    "valAx": ["axId", "scaling", "delete", "axPos", "majorGridlines", "minorGridlines", "title", "numFmt",
              "majorTickMark", "minorTickMark", "tickLblPos", "spPr", "txPr", "crossAx", "crosses", "crossesAt",
              "crossBetween", "majorUnit", "minorUnit", "dispUnits", "extLst"],
}


def in_order(el, kind) -> bool:
    seq = ORDER[kind]
    names = [etree.QName(c).localname for c in el]
    return all(n in seq for n in names) and [seq.index(n) for n in names] == sorted(seq.index(n) for n in names)


def test_every_chart_reads_back_and_its_xml_keeps_the_schema_order(tmp_path):
    import json
    spec = json.loads((FIX / "charts.json").read_text(encoding="utf-8"))
    slides, theme, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    pptx = render_pptx.render(slides, theme, tmp_path / "c.pptx", tmp_path / "cache")
    prs = Presentation(pptx)
    charts = [sh.chart for s in prs.slides for sh in s.shapes if sh.has_chart]
    assert len(charts) == 4
    for ch in charts:
        for se in ch.plots[0].series:
            assert len(list(se.values)) == len(ch.plots[0].categories)
        cs = ch._chartSpace
        for ser in cs.iter(C + "ser"):
            kind = "lineSer" if ser.getparent().tag == C + "lineChart" else "barSer" if \
                ser.getparent().tag == C + "barChart" else None
            if kind:
                assert in_order(ser, kind), [etree.QName(c).localname for c in ser]
            for dl in ser.iter(C + "dLbls"):
                assert in_order(dl, "dLbls")
                assert all(in_order(d, "dLbl") for d in dl.iter(C + "dLbl"))
        for ax in ("catAx", "valAx"):
            for el in cs.iter(C + ax):
                assert in_order(el, ax), [etree.QName(c).localname for c in el]
        assert all(2 <= int(s.get("val")) <= 72 for s in cs.iter(C + "size"))


def test_the_svg_draws_the_bars_where_the_shared_geometry_puts_them(tmp_path):
    slides, theme = build(tmp_path, dict(COLUMN, title="x", highlight="Pop-up"))
    ch = chart_of(slides[0])
    html = render_html.render(slides, theme, tmp_path / "g.html", tmp_path / "cache").read_text(encoding="utf-8")
    rects = [tuple(float(v) / 2 for v in r) for r in
             re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', html)]
    want = sorted((round(x, 0), round(y, 0)) for row in marks(ch)["bars"] for x, y, w, h in row)
    assert sorted((round(x, 0), round(y, 0)) for x, y, *_ in rects) == want


def test_the_theme_contract_is_only_series():
    """The chart asks the theme for nothing but series(n, highlight): with no highlight it asks for one colour more
    than it needs and leaves the accented one out, so it works whatever neutrals the palette gives."""
    t = Theme()
    assert t.colors["accent"] not in t.series(4, 3)[:3]
