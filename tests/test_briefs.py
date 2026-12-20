"""Decks built from buyer-style briefs (dev/briefs), and what reviewing them found."""
import json
import re
import zipfile

import pytest

from conftest import FIX
from showpiece import check, render_html, render_pptx
from showpiece.layouts import build_slides
from showpiece.scene import Chart, Ellipse, Image, Rect, Table, Text
from showpiece.svgchart import named_in, nice_ticks, tick_fmt
from showpiece.text import NBSP, keep_groups, wrap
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


def test_words_over_the_subject_a_spec_marks_are_flagged(tmp_path):
    """A photo's focus marks its subject (a runner, a face): words or a rule over it are legible and still wrong."""
    im = Image(0, 0, 960, 540, px=(1000, 1000), focus=(0.5, 0.9))         # a square photo cropped to the slide
    assert check.focus_point(im) == pytest.approx((480, 444))
    base = {"layout": "image", "variant": "overlay", "title": "Walkers stayed longer this summer",
            "caption": "Bookings at all fourteen huts", "image": {"src": "roastery-dark.jpg", "focus": [0.5, 0.85]}}
    msgs = lambda sl: [f["msg"] for f in check.static([sl]) if "covers the subject" in f["msg"]]  # noqa: E731
    sl, _ = one(dict(base, text_at="bottom"), tmp_path)
    assert msgs(sl), "the words sit on the subject"
    sl, _ = one(dict(base, text_at="top"), tmp_path)
    assert msgs(sl) == []
    sl, _ = one(dict(base, text_at="bottom", image="roastery-dark.jpg"), tmp_path)
    assert msgs(sl) == [], "without a focus the engine doesn't know where the subject is"


def test_a_full_photo_cover_puts_its_date_line_on_the_right_margin(tmp_path):
    for v in ("full", "plain"):
        sl, _ = one({"layout": "cover", "variant": v, "image": "roastery-dark.jpg", "kicker": "Season review",
                     "title": "A summer on the ridge", "meta": "For the members · October 2027"}, tmp_path)
        meta = shape(sl, "meta")
        assert abs(meta.x + meta.w - (960 - 64)) < 1.5, v


def test_a_title_names_a_month_or_day_by_its_whole_or_short_name(tmp_path):
    assert named_in("August filled nine beds in ten", ["Jun", "Jul", "Aug", "Sep"]) == [2]
    assert named_in("Sales peaked in Aug", ["July", "August"]) == [1]
    assert named_in("Saturdays are the busiest", ["Fri", "Sat", "Sun"]) == [1]
    assert named_in("May was quiet", ["Apr", "May"]) == [1]
    assert named_in("Marching on", ["Mar", "Apr"]) == [], "a whole word only"
    sl, _ = one({"layout": "chart", "kind": "column", "title": "August filled nine beds in ten",
                 "categories": ["Jun", "Jul", "Aug", "Sep"], "series": [61, 84, 92, 70]}, tmp_path)
    assert next(sh for sh in sl.shapes if isinstance(sh, Chart)).highlight == 2


def test_mono_type_is_not_counted_as_the_accent(tmp_path):
    """In mono the accent is the ink, so a slide of black type is not five things in the accent colour."""
    spec = {"theme": {"palette": "mono", "type": "editorial"}, "slides": [
        {"layout": "stats", "title": "Our busiest summer", "stats": [{"value": "38,400", "label": "nights"},
                                                                     {"value": "3.1", "label": "nights a stay"}]},
        {"layout": "points", "title": "Next summer", "points": ["Book by hut", "Two more huts on solar"]}]}
    slides, theme, problems = build_slides(spec, FIX, tmp_path / "cache")
    assert problems == []
    assert [f["msg"] for f in check.static(slides) if "accent colour" in f["msg"]] == []
    spec["theme"]["palette"] = "paper"                       # the rule still holds where the accent is a colour
    slides, _, _ = build_slides(spec, FIX, tmp_path / "cache")
    assert all(sl.accents for sl in slides)


def test_a_heading_keeps_a_figure_on_the_line_with_the_word_it_counts(tmp_path):
    assert keep_groups("stayed 3.1 nights, 600 runners, 92% of beds", numbers=True) == \
        f"stayed 3.1{NBSP}nights, 600{NBSP}runners, 92%{NBSP}of beds"
    assert keep_groups("stayed 3.1 nights") == "stayed 3.1 nights", "body text breaks where it likes"
    assert keep_groups("up from 2.4", numbers=True) == "up from 2.4"
    sl, _ = one({"layout": "image", "variant": "overlay", "image": "roastery-dark.jpg",
                 "title": "Walkers stayed longer: 3.1 nights a stay, up from 2.4"}, tmp_path)
    t = shape(sl, "title")
    assert not any(re.search(r"\d$", ln.strip()) for ln in wrap(t.text, t.style, t.w)[:-1])


def test_a_wide_screenshot_takes_eight_columns_when_the_words_fit_in_four(tmp_path):
    body = "Booked, waiting and checked in, with the busiest hour marked."
    base = {"layout": "product", "title": "The whole day on one screen", "body": body, "image": "app-screen.png"}
    sl, _ = one(base, tmp_path)
    dev, title = shape(sl, "device"), shape(sl, "title")
    assert dev.w > 520 and title.x + title.w < dev.x, "the screen gets two thirds of the slide, the words beside it"
    sl, _ = one(dict(base, side="left"), tmp_path)
    assert shape(sl, "device").w > 520 and shape(sl, "title").x > shape(sl, "device").x + shape(sl, "device").w
    sl, _ = one(dict(base, body=" ".join([body] * 4)), tmp_path)
    assert shape(sl, "device").w < 440, "words that need more room share the slide half and half, as before"


def test_axis_labels_keep_only_the_decimals_their_steps_need(tmp_path):
    assert tick_fmt("${v:,.1f}k", nice_ticks(0, 19)) == "${v:,.0f}k"          # $0k, $5k ... not $0.0k
    assert tick_fmt("{v:,.1f}%", nice_ticks(0, 9.8)) == "{v:,.1f}%"            # 2.5% needs its decimal
    assert tick_fmt("{v:,.0f}", nice_ticks(0, 0.52)) == "{v:,.1f}"             # 0, 0.2, 0.4: not 0, 0, 0, 1
    assert tick_fmt("{v:,.2f}", nice_ticks(0, 0.9)) == "{v:,.2f}"              # steps of 0.25
    assert tick_fmt("{v:,.0f}", [21.456], grow=False) == "{v:,.0f}"            # one value keeps the data's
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
