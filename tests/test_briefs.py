"""Decks built from buyer-style briefs (dev/briefs), and what reviewing them found."""
import json
import re
import zipfile

import pytest

from conftest import FIX
from showpiece import check, render_html, render_pptx
from showpiece.layouts import build_slides
from showpiece.scene import Chart, Ellipse, Rect, Table, Text
from showpiece.svgchart import nice_ticks, tick_fmt
from showpiece.theme import SIZES, Theme

BRIEFS = ["brief-pitch", "brief-lecture", "brief-proposal"]


def one(slide: dict, tmp_path, palette="paper", type_="modern"):
    spec = {"theme": {"palette": palette, "type": type_}, "slides": [slide]}
    slides, theme, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    return slides[0], theme


def shape(sl, name):
    return next(sh for sh in sl.shapes if sh.name == name)


@pytest.mark.parametrize("brief", BRIEFS)
def test_every_brief_deck_builds_without_a_fail(brief, tmp_path):
    spec = json.loads((FIX / f"{brief}.json").read_text(encoding="utf-8"))
    slides, _, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    assert [f for f in check.static(slides) if f["level"] == "FAIL"] == []


def test_a_short_cover_title_is_set_like_a_poster_and_a_long_one_is_held_back(tmp_path):
    # Covers are set as large as the page allows (a product name alone at poster size); a long title may fill
    # three lines but grows far less (it was held at the display size before the compositions work).
    base = SIZES["display"][0]
    short, _ = one({"layout": "cover", "title": "Slotwise", "subtitle": "Fewer empty appointments"}, tmp_path)
    assert shape(short, "title").style.size >= base * 2
    long_, _ = one({"layout": "cover", "title": "A website that takes orders for Hollis Bakeries"}, tmp_path)
    t = shape(long_, "title")
    assert t.style.size <= base * 1.45 and round(t.h / t.style.lh) <= 3


def test_a_whole_accent_slide_on_a_dark_deck_is_the_same_one_blue(tmp_path):
    sl, theme = one({"layout": "cover", "title": "Slotwise", "variant": "accent"}, tmp_path, palette="ink")
    assert sl.bg == theme.colors["slab"] == theme.colors["accent"], "ink has one blue: its slide fill is the accent"
    assert shape(sl, "title").style.color == theme.colors["bg"], "with near-black type on it"


def test_axis_labels_keep_only_the_decimals_their_steps_need(tmp_path):
    assert tick_fmt("${v:,.1f}k", nice_ticks(0, 19)) == "${v:,.0f}k"          # $0k, $5k ... not $0.0k
    assert tick_fmt("{v:,.1f}%", nice_ticks(0, 9.8)) == "{v:,.1f}%"            # 2.5% needs its decimal
    spec = json.loads((FIX / "brief-pitch.json").read_text(encoding="utf-8"))
    spec["slides"] = [s for s in spec["slides"] if s.get("kind") == "line"]
    slides, theme, _ = build_slides(spec, FIX, tmp_path / "cache")
    html = render_html.render(slides, theme, tmp_path / "p.html", tmp_path / "cache").read_text(encoding="utf-8")
    assert ">$20k<" in html and ">$0.0k<" not in html
    assert ">$19.0k<" not in html, "the data keeps its own format"
    pptx = render_pptx.render(slides, theme, tmp_path / "p.pptx", tmp_path / "cache")
    with zipfile.ZipFile(pptx) as z:
        x = next(z.read(n).decode() for n in z.namelist() if n.startswith("ppt/charts/chart"))
    val_ax = re.search(r"<c:valAx>.*?</c:valAx>", x, re.S).group(0)
    # the axis shows zero as "0", like the SVG ("$0k" reads as an amount)
    assert 'formatCode="&quot;$&quot;#,##0&quot;k&quot;;-&quot;$&quot;#,##0&quot;k&quot;;0"' in val_ax
    assert ">0<" in html


def test_table_columns_are_sized_from_their_text(tmp_path):
    spec = json.loads((FIX / "brief-proposal.json").read_text(encoding="utf-8"))
    rows = next(s for s in spec["slides"] if s["layout"] == "table")["rows"]
    assert len(rows) == 7
    sl, _ = one({"layout": "table", "title": "What each package includes", "rows": rows}, tmp_path)
    tb = next(sh for sh in sl.shapes if isinstance(sh, Table))
    assert tb.cell.size >= 19, "a 7-row table was held at 16 pt by a narrow column's header"
    assert abs(sum(tb.col_w) - tb.w) < 0.5


def test_cards_can_mark_the_one_to_recommend(tmp_path):
    cards = [{"value": "$18,000", "title": "Essentials"}, {"value": "$34,000", "title": "Ordering"},
             {"value": "$52,000", "title": "Ordering + app"}]
    sl, theme = one({"layout": "cards", "title": "Three ways to start", "cards": cards, "highlight": 1}, tmp_path)
    c = theme.colors
    assert [sh.name for sh in sl.shapes if isinstance(sh, Rect) and sh.name.endswith(".bar")] == ["card1.bar"]
    assert [shape(sl, f"card{i}.value").style.color for i in range(3)] == [c["ink"], c["accent_text"], c["ink"]]
    plain, _ = one({"layout": "cards", "title": "Three ways to start", "cards": cards}, tmp_path)
    # with nothing to recommend, nothing takes the accent (it used to paint every value)
    assert all(shape(plain, f"card{i}.value").style.color == c["ink"] for i in range(3))
    assert not [sh for sh in plain.shapes if isinstance(sh, Rect)], "no boxes: cards are typographic columns"
    _, _, problems = build_slides({"slides": [{"layout": "cards", "cards": cards, "highlight": 3}]}, FIX,
                                  tmp_path / "c2")
    assert problems == ["slide 1 (cards): highlight is the number of a card counted from 0 (0 to 2)"]


def test_donut_labels_are_as_large_as_the_slice_count_allows(tmp_path):
    def legend_size(k):
        sl, _ = one({"layout": "chart", "title": "Where it goes", "kind": "donut",
                     "categories": [f"Part {i}" for i in range(k)], "series": [10] * k}, tmp_path)
        assert isinstance(shape(sl, "legend0.key"), Ellipse) and isinstance(shape(sl, "chart"), Chart)
        return shape(sl, "legend0.name").style.size
    assert legend_size(3) == 24 and legend_size(4) == 24 and legend_size(6) == 21
    _, _, problems = build_slides({"slides": [{"layout": "chart", "title": "Too many", "kind": "donut",
                                               "categories": [f"P{i}" for i in range(8)], "series": [1] * 8}]},
                                  FIX, tmp_path / "c2")
    assert problems == ["slide 1 (chart): a donut reads up to 6 slices, this one has 8; put the smallest together "
                        "as 'Other'"]
