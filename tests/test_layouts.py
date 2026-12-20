import copy

import pytest

from conftest import FIX
from showpiece import check
from showpiece.fonts import PAIRINGS
from showpiece.layouts import LAYOUTS, build_slides
from showpiece.scene import Ellipse, Rect, Text
from showpiece.theme import PALETTES

LIGHT, DARK = "paper", "graphite"


def build(spec, tmp_path):
    return build_slides(spec, FIX, tmp_path / "cache")


def test_the_test_deck_uses_every_layout(deck_spec):
    assert {s["layout"] for s in deck_spec["slides"]} == set(LAYOUTS)


@pytest.mark.parametrize("type_", PAIRINGS)
@pytest.mark.parametrize("palette", [LIGHT, DARK])
def test_every_layout_builds_clean_in_every_pairing(deck_spec, tmp_path, palette, type_):
    spec = dict(deck_spec, theme={"palette": palette, "type": type_})
    slides, theme, problems = build(spec, tmp_path)
    assert problems == []
    found = [f for f in check.static(slides) if f["level"] == "FAIL"]
    assert found == [], found


@pytest.mark.parametrize("palette", PALETTES)
def test_every_palette_passes_the_contrast_check(deck_spec, tmp_path, palette):
    slides, _, problems = build(dict(deck_spec, theme={"palette": palette, "type": "modern"}), tmp_path)
    assert problems == []
    assert [f for f in check.static(slides) if f["level"] == "FAIL"] == []


def test_problems_are_all_reported_at_once(tmp_path):
    spec = {"slides": [
        {"layout": "carousel"},
        {"layout": "stats", "stats": [{"value": "1"}] * 7},
        {"layout": "cover"},
        {"layout": "chart", "title": "x", "categories": ["a", "b"], "series": 5},
        {"layout": "cover", "title": "A title far too long for a cover slide even at the smallest size the "
                                     "cover allows, because it keeps going and going and going and going on"},
    ]}
    _, _, problems = build(spec, tmp_path)
    text = "\n".join(problems)
    assert len(problems) == 5
    assert "unknown layout 'carousel'" in text and "statement" in text, "lists the layouts to choose from"
    assert "takes 2 to 4 stats; it has 7" in text and "Split it" in text
    assert "slide 3 (cover) needs: title" in text
    assert "slide 4 (chart)" in text
    assert "ut it to about" in text, "a text that can't fit says how many words to cut"


def test_texts_in_a_row_of_cards_start_at_the_same_height(deck_spec, tmp_path):
    # the column compositions (the deck may choose a list or rows for some of these slides)
    cols = {"cards": "columns", "process": "steps", "points": "columns"}
    deck_spec = dict(deck_spec, slides=[dict(s, variant=cols[s["layout"]]) if s["layout"] in cols else s
                                        for s in deck_spec["slides"]])
    slides, _, _ = build(deck_spec, tmp_path)
    for lay, part in (("cards", "card"), ("process", "step"), ("points", "point"), ("timeline", "event")):
        sl = next(s for s in slides if s.layout == lay)
        tops = {round(s.y, 1) for s in sl.shapes if isinstance(s, Text) and s.name.startswith(part)
                and s.name.endswith(".text")}
        assert len(tops) == 1, f"{lay}: texts start at {tops}"


def test_nothing_leaves_the_slide_and_footers_dodge_photos(deck_spec, tmp_path):
    slides, _, _ = build(deck_spec, tmp_path)
    for sl in slides:
        for s in sl.shapes:
            x0, y0, x1, y1 = s.box
            assert x0 >= -0.5 and y0 >= -0.5 and x1 <= 960.5 and y1 <= 540.5, (sl.layout, s.name)
    split = next(s for s in slides if s.layout == "split")
    photo = next(s for s in split.shapes if s.name == "image")
    page = next(s for s in split.shapes if s.name == "page")
    assert page.x + page.w <= photo.x


def test_the_spec_is_not_changed(deck_spec, tmp_path):
    before = copy.deepcopy(deck_spec)
    build(deck_spec, tmp_path)
    assert deck_spec == before


def one_deck(slides, tmp_path, **deck):
    spec = {"theme": {"palette": "paper", "type": "modern"}, **deck, "slides": slides}
    out, theme, problems = build(spec, tmp_path)
    assert problems == [], problems
    return out, theme


def named(sl, name):
    return next(s for s in sl.shapes if s.name == name)


POINTS = [{"title": "Fast", "text": "Ships in two days."}, {"title": "Cheap", "text": "Nine dollars a box."},
          {"title": "Fresh", "text": "Roasted the day before."}]


def test_a_spec_can_name_a_composition_and_a_wrong_one_is_a_spec_problem(tmp_path):
    slides, _ = one_deck([{"layout": "points", "title": "Why", "points": POINTS, "variant": "columns"}], tmp_path)
    assert slides[0].variant == "columns"
    _, _, problems = build({"slides": [{"layout": "number", "value": "9", "label": "x", "variant": "huge"}]}, tmp_path)
    assert problems == ["slide 1 (number): variant 'huge' is not one of: hero, center, side"]


def test_two_slides_of_one_layout_in_a_row_are_composed_differently(tmp_path):
    num = {"layout": "number", "value": "+18%", "label": "revenue growth"}
    pts = {"layout": "points", "title": "Why it worked", "points": POINTS}
    slides, _ = one_deck([num, num, pts, pts], tmp_path)
    assert slides[0].variant != slides[1].variant
    assert slides[2].variant != slides[3].variant


def test_body_text_is_one_size_across_the_deck(tmp_path):
    # S4 grew short content per slide, so body text drifted from slide to slide; now the deck has one scale
    short = {"layout": "points", "title": "Two things", "variant": "columns",
             "points": [{"title": "Fast", "text": "Ships in two days."}, {"title": "Cheap", "text": "Nine dollars."}]}
    long_ = {"layout": "points", "title": "Six things", "variant": "grid",
             "points": [{"title": f"Point {i}", "text": "A longer note that takes a few lines to say and then a "
                                                              "little more besides so that it fills."}
                        for i in range(6)]}
    alone, _ = one_deck([short], tmp_path)
    both, _ = one_deck([short, long_], tmp_path)
    size = lambda sl: named(sl, "point0.text").style.size  # noqa: E731
    assert size(both[0]) == size(both[1]) >= 16
    assert size(alone[0]) > size(both[0]), "a deck of short slides still gets larger text than a dense one"


def test_a_lone_figure_fills_the_slide_and_its_label_clears_it(tmp_path):
    slides, theme = one_deck([{"layout": "number", "kicker": "Revenue", "value": "+18%",
                               "label": "revenue growth vs Q2, to $1.24M", "note": "Subscriptions did most of it."}],
                             tmp_path)
    sl = slides[0]
    num, lab = named(sl, "number"), named(sl, "label")
    assert sl.variant == "hero" and num.style.size >= 250, "keynote scale, not 132 pt in a corner"
    assert lab.y >= num.y + num.h and lab.y + lab.h <= 492.5
    assert named(sl, "kicker").style.color == theme.colors["muted"]
    assert not [s for s in sl.shapes if s.name in ("page", "footer")], "a figure on its own has no chrome"
    side, _ = one_deck([{"layout": "number", "title": "Lost a year", "value": "$31,000", "label": "lost by a clinic",
                         "variant": "side"}], tmp_path)
    n2, l2 = named(side[0], "number"), named(side[0], "label")
    from showpiece.layouts import cap_top
    assert abs(cap_top(n2) - cap_top(l2)) < 0.5, "the label beside a figure lines up on its capitals"


def test_chrome_is_optional_and_display_slides_have_none(tmp_path):
    content = {"layout": "points", "title": "Why", "points": POINTS}
    display = [{"layout": "cover", "title": "Q3"}, {"layout": "section", "title": "Landing", "number": "01"},
               {"layout": "statement", "text": "One thing."}, {"layout": "quote", "text": "Lovely.", "name": "A"},
               {"layout": "closing", "title": "Thanks"}]
    slides, _ = one_deck(display + [content], tmp_path, footer="Northwind")
    assert all(not [s for s in sl.shapes if s.name in ("page", "footer")] for sl in slides[:-1])
    foot = named(slides[-1], "footer")
    assert foot.style.weight == 400 and named(slides[-1], "page").style.weight == 400, "metadata is not bold"
    bare, _ = one_deck([content], tmp_path, footer="", page_numbers=False)
    assert not [s for s in bare[0].shapes if s.name in ("page", "footer")]


def test_a_quote_hangs_its_opening_mark_in_the_margin(tmp_path):
    slides, _ = one_deck([{"layout": "quote", "text": "The trial box sold me.", "name": "Priya N."}], tmp_path)
    q, mark = named(slides[0], "quote"), named(slides[0], "mark")
    assert q.style.size >= 48, "a quote slide sets the quote at display size"
    assert mark.text == "\u201c" and mark.style.size == q.style.size and mark.style.family == q.style.family
    assert mark.x + mark.w > q.x > mark.x and q.text.endswith("\u201d")


def test_a_team_without_photos_leads_with_names_not_initials(tmp_path):
    people = [{"name": "Ana Ruiz", "role": "CEO"}, {"name": "Tom Becker", "role": "CTO"}]
    slides, _ = one_deck([{"layout": "team", "title": "Founders", "people": people}], tmp_path)
    sl = slides[0]
    assert sl.variant == "names"
    assert not [s for s in sl.shapes if isinstance(s, Ellipse)], "no discs"
    assert named(sl, "person0.name").style.size >= 24


def test_text_over_a_photo_gets_the_lightest_scrim_that_reads(tmp_path):
    from PIL import Image as PILImage
    for name, rgb in (("dark.jpg", (30, 30, 34)), ("light.jpg", (235, 232, 226))):
        PILImage.new("RGB", (960, 540), rgb).save(tmp_path / name)
    spec = {"slides": [{"layout": "image", "image": "dark.jpg", "title": "Harbour Street opens", "variant": "overlay"},
                       {"layout": "image", "image": "light.jpg", "title": "Harbour Street opens",
                        "variant": "overlay"}]}
    slides, _, problems = build_slides(spec, tmp_path, tmp_path / "cache")
    assert problems == []
    dark, light = ([s for s in sl.shapes if isinstance(s, Rect) and s.name == "scrim"] for sl in slides)
    assert dark == [], "a dark photo needs no scrim"
    assert light and 0.3 < light[0].opacity < 0.9
    assert [f for f in check.static(slides) if f["level"] == "FAIL"] == []


def test_every_new_field_is_documented():
    from showpiece.layouts import COMMON, FIELDS, VARIANTS
    for lay, vs in VARIANTS.items():
        if lay in LAYOUTS and len(vs) > 1:
            assert all(v in FIELDS[lay] for v in vs), lay
    assert "page_numbers" in COMMON and "variant" in COMMON

# Every layout in every composition it has, with its fields filled. The deck picks one composition per slide, so
# without this a composition can go untested: the inset picture with a caption crashed this way.
from showpiece.layouts import VARIANTS as _VARIANTS
import json as _json
from conftest import FIX as _FIX

_ALL = _json.loads((_FIX / "all-layouts.json").read_text(encoding="utf-8"))["slides"]
_COMPOSITIONS = [(i, v) for i, sl in enumerate(_ALL) for v in _VARIANTS.get(sl["layout"], ())]


def _in_composition(slide, v):
    s = copy.deepcopy(slide)
    s["variant"] = v
    if s["layout"] == "cover" and v in ("split", "full"):
        s["image"] = {"src": "cafe-light.jpg", "alt": "A cafe counter in daylight"}
    if s["layout"] == "quote" and v != "image":
        s.pop("image", None)
    if s["layout"] == "team" and v == "portraits":
        for k, p in enumerate(s["people"]):
            p.setdefault("image", f"person-{k % 2 + 1}.jpg")
    if s["layout"] == "stats" and v == "grid":
        s["stats"].append({"value": "31", "label": "wholesale accounts", "note": "up from 22"})
    return s


@pytest.mark.parametrize("i,v", _COMPOSITIONS, ids=[f"{_ALL[i]['layout']}-{v}" for i, v in _COMPOSITIONS])
@pytest.mark.parametrize("palette", [LIGHT, DARK])
def test_every_layout_builds_in_every_composition(deck_spec, tmp_path, i, v, palette):
    spec = dict(deck_spec, theme={"palette": palette, "type": "editorial"},
                slides=[_in_composition(deck_spec["slides"][i], v)])
    slides, _, problems = build(spec, tmp_path)
    assert problems == []
    assert slides[0].variant == v
    found = [f for f in check.static(slides) if f["level"] == "FAIL"]
    assert found == [], found
