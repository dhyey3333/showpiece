"""Posters: every layout at print and phone sizes, the scaling between them, and the files they are saved as."""
import json
import re
import zipfile

import pytest
from PIL import Image as PILImage, ImageDraw

from conftest import ROOT
from showpiece import check, poster as P, render_html, render_pptx
from showpiece.scene import Image, Slide, Text
from showpiece.text import NBSP, keep_groups, wrap
from showpiece.theme import Theme

POSTERS = ROOT / "dev" / "posters"
NAMES = ["headline", "photo", "split", "number", "list", "quote", "product", "facts"]


def spec_of(name: str) -> dict:
    return json.loads((POSTERS / f"{name}.json").read_text(encoding="utf-8"))


def build(spec: dict, tmp_path) -> list[P.Poster]:
    posters, _, problems = P.build_posters(spec, POSTERS, tmp_path / "cache")
    assert problems == []
    return posters


def fails(p: P.Poster) -> list[str]:
    return [f["msg"] for f in check.static([p.slide], p.W, p.H, P.rules(p)) if f["level"] == "FAIL"]


def texts(sl: Slide) -> dict[str, Text]:
    return {sh.name: sh for sh in sl.shapes if isinstance(sh, Text)}


@pytest.mark.parametrize("name", NAMES)
def test_every_poster_builds_without_a_fail_at_print_and_phone_sizes(name, tmp_path):
    spec = spec_of(name)
    spec["sizes"] = ["a4", "a3", "a2", "instagram", "story"]
    posters = build(spec, tmp_path)
    assert [p.size for p in posters] == spec["sizes"]
    for p in posters:
        assert fails(p) == [], p.size


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("palette", ["paper", "ink"])
def test_every_layout_holds_on_a_light_and_a_dark_page(name, palette, tmp_path):
    spec = spec_of(name)
    spec["theme"]["palette"] = palette
    for p in build(spec, tmp_path):
        assert fails(p) == [], p.size


def test_a3_and_a2_are_the_a4_poster_scaled_with_the_same_line_breaks(tmp_path):
    spec = spec_of("list")
    spec["sizes"] = ["a4", "a3", "a2"]
    a4, a3, a2 = build(spec, tmp_path)
    assert (round(a3.W, 1), round(a3.H, 1)) == (841.9, 1190.6)          # A3 in pt
    assert (a2.W, a2.H) == (a4.W * 2, a4.H * 2)
    for big in (a3, a2):
        k = big.scale
        for (n, small), t in zip(texts(a4.slide).items(), texts(big.slide).values()):
            assert t.style.size == pytest.approx(small.style.size * k), n
            assert (t.x, t.y, t.w) == pytest.approx((small.x * k, small.y * k, small.w * k)), n
            assert wrap(t.text, t.style, t.w) == wrap(small.text, small.style, small.w), n
    assert a4.slide.shapes[0].style is not None


def test_story_text_stays_out_of_the_parts_the_app_covers(tmp_path):
    for name in NAMES:
        spec = spec_of(name)
        spec["sizes"] = ["story"]
        (p,) = build(spec, tmp_path)
        for t in texts(p.slide).values():
            _, y0, _, y1 = check.inked(t)
            assert y0 >= 125 and y1 <= 960 - 160, (name, t.name)
    # and the checker says so when something is put there
    sl = Slide(kind="poster")
    ctx = P.PCtx(Theme(), POSTERS, tmp_path / "cache", {"radius": "soft"}, "story")
    ctx.text(sl, "title", "Too high", ctx.x0, 60, ctx.measure, "display", what="t", lines=1)
    msgs = [f["msg"] for f in check.static([sl], 540, 960, P.rules(P.Poster("story", "", sl, 540, 960, 1, "story")))]
    assert any("story's name, buttons and reply bar" in m for m in msgs)


def test_a_phone_version_can_say_less_than_the_print_one(tmp_path):
    spec = spec_of("headline")
    spec["sizes"] = ["a3", "instagram", "story"]
    spec["overrides"] = {"social": {"subtitle": "Short"}, "story": {"cta": None}}
    a3, post, story = build(spec, tmp_path)
    assert texts(a3.slide)["subtitle"].text != "Short"
    assert texts(post.slide)["subtitle"].text == texts(story.slide)["subtitle"].text == "Short"
    assert "cta" in texts(post.slide) and "cta" not in texts(story.slide)
    spec["overrides"] = {"phone": {"title": "x"}}
    _, _, problems = P.build_posters(spec, POSTERS, tmp_path / "cache")
    assert problems and "unknown size 'phone'" in problems[0]


def test_a_title_too_long_for_the_page_says_how_many_words_fit(tmp_path):
    spec = spec_of("headline")
    spec["size"] = "instagram"
    spec.pop("sizes")
    spec["poster"]["title"] = " ".join(["Wonderful"] * 30)
    _, _, problems = P.build_posters(spec, POSTERS, tmp_path / "cache")
    assert len(problems) == 1 and "too long for this poster" in problems[0] and "Cut it to about" in problems[0]


def test_the_figure_on_a_number_poster_is_the_one_thing_seen_from_afar(tmp_path):
    for p in build(spec_of("number"), tmp_path):
        sizes = sorted((t.style.size for t in texts(p.slide).values()), reverse=True)
        assert texts(p.slide)["value"].style.size == sizes[0]
        assert sizes[0] >= 1.8 * sizes[1], p.size


def test_big_type_that_draws_into_the_line_above_is_a_fail(tmp_path):
    th = Theme(palette="ink", type="poster")                 # Anton: capitals rise 0.1 em over a tight box
    ctx = P.PCtx(th, POSTERS, tmp_path / "cache", {"radius": "soft"}, "print")
    sl = Slide(kind="poster", layout="headline")
    k = ctx.text(sl, "kicker", "Late jazz", ctx.x0, 100, ctx.measure, "label", what="k", lines=1)
    t = ctx.text(sl, "title", "JAZZ", ctx.x0, k.y + k.h + 2, ctx.measure, "display", what="t", lines=1, size=160)
    p = P.Poster("a4", "", sl, ctx.W, ctx.H, 1.0, "print")
    assert any("reach into" in m for m in fails(p))
    t.y += P.over(t)
    assert not any("reach into" in m for m in fails(p))


def test_a_number_keeps_its_unit_on_the_same_line():
    assert keep_groups("Fridays, 9 pm to late") == f"Fridays, 9{NBSP}pm to late"
    assert keep_groups("250 g, 12 % off, 3 km") == f"250{NBSP}g, 12{NBSP}% off, 3{NBSP}km"
    assert keep_groups("Room 9 people") == "Room 9 people"        # a word, not a unit


def test_on_a_phone_three_details_are_rows_with_the_label_beside_its_text(tmp_path):
    spec = spec_of("headline")
    spec["sizes"] = ["a3", "instagram"]
    spec["poster"]["details"] = [{"label": "When", "text": "Fri 9 pm"}, {"label": "Where", "text": "The Vaults"},
                                 {"label": "Price", "text": "£8 on the door"}]
    a3, post = build(spec, tmp_path)
    t = texts(a3.slide)
    assert len({round(t[f"detail{i}.text"].y) for i in range(3)}) == 1            # print: three across
    t = texts(post.slide)
    assert len({round(t[f"detail{i}.text"].x) for i in range(3)}) == 1            # phone: three rows
    for i in range(3):
        lab, val = t[f"detail{i}.label"], t[f"detail{i}.text"]
        assert lab.x + lab.w < val.x and abs((lab.y + lab.style.lh * 0.8) - (val.y + val.style.lh * 0.8)) < 6


def test_a_cut_out_product_is_shown_whole_and_a_photo_runs_to_the_edges(tmp_path):
    cut = tmp_path / "bottle.png"
    im = PILImage.new("RGBA", (400, 800), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((40, 40, 360, 760), fill=(180, 90, 40, 255))
    im.save(cut)
    spec = spec_of("product")
    spec["poster"]["image"] = str(cut)
    for p in build(spec, tmp_path):
        img = next(sh for sh in p.slide.shapes if isinstance(sh, Image))
        assert img.w / img.h == pytest.approx(0.5, abs=0.01), p.size               # not cropped
        assert fails(p) == []
    spec["poster"]["image"] = "tall-lights.jpg"                                      # a photo, not a cut-out
    for p in build(spec, tmp_path):
        img = next(sh for sh in p.slide.shapes if isinstance(sh, Image))
        assert img.radius == 0 and img.x == 0 and img.y == 0, p.size                # square corners, bled off
        assert img.w == pytest.approx(p.W) or img.h == pytest.approx(p.H), p.size   # across the top or down a side
        assert img.w / img.h < 2.0, p.size                                         # never a letterbox strip
        assert fails(p) == []


def test_a_tall_product_goes_beside_the_words_on_a_post_and_above_them_in_print(tmp_path):
    spec = spec_of("product")                                                       # the lamp: a tall cut-out
    spec["sizes"] = ["a3", "instagram"]
    a3, post = build(spec, tmp_path)
    img, title = (next(sh for sh in a3.slide.shapes if isinstance(sh, Image)), texts(a3.slide)["title"])
    assert img.y + img.h <= title.y                                                 # print: the lamp over its name
    img, title = (next(sh for sh in post.slide.shapes if isinstance(sh, Image)), texts(post.slide)["title"])
    assert img.x + img.w <= title.x                                                 # post: the lamp beside it
    assert img.h > post.H * 0.5                                                     # and large


def test_no_headline_strands_a_word_on_a_line_of_its_own(tmp_path):
    spec = {"sizes": ["a4", "a3", "instagram", "story"], "theme": {"palette": "paper", "type": "swiss"},
            "poster": {"layout": "split", "image": "tall-lights.jpg",
                       "title": "Learn to bake a proper sourdough loaf", "kicker": "Saturday mornings"}}
    for p in build(spec, tmp_path):
        t = texts(p.slide)["title"]
        assert not P.stray(t.text, t.style, t.w), (p.size, wrap(t.text, t.style, t.w))
        assert fails(p) == []
    st = Theme(type="swiss")
    ctx = P.PCtx(st, POSTERS, tmp_path / "cache", {"radius": "soft"}, "print")
    style = ctx.style("display", size=96)
    lines = wrap("Learn to bake a proper sourdough loaf", style, 523)
    assert P._lone(lines, style)                                                    # the case this guards against
    assert not P._lone(["LATE", "JAZZ", "FRIDAYS"], style)                          # one word a line is a stack


def test_a_stacked_title_is_bold_then_regular_where_the_pairing_has_both(tmp_path):
    spec = spec_of("split")                                                         # swiss, "Form 27\nType, ..."
    for p in build(spec, tmp_path):
        t = texts(p.slide)
        lines = [t["title"]] + [t[f"title.{i}"] for i in range(2, 5) if f"title.{i}" in t]
        assert len(lines) == len(spec["poster"]["title"].split("\n")) or p.page != "print"
        assert [ln.style.weight for ln in lines] == [700, 400, 400][:len(lines)], p.size
        assert len({ln.style.size for ln in lines}) == 1                            # one size
        for a, b in zip(lines, lines[1:]):
            assert check.inked(a)[3] <= check.inked(b)[1] + 0.01                    # no line draws into the next
        assert fails(p) == []
    spec["theme"]["type"] = "poster"                                                # Anton has one weight
    for p in build(spec, tmp_path):
        t = texts(p.slide)
        assert {t["title"].style.weight, t["title.2"].style.weight} == {400}


def test_a_treated_photo_is_in_the_palettes_colours_and_its_scrim_is_not_black(tmp_path):
    spec = spec_of("photo")                                                         # ink, duotone
    spec["sizes"] = ["instagram"]
    (p,) = build(spec, tmp_path)
    c = Theme(palette="ink").colors
    img = next(sh for sh in p.slide.shapes if isinstance(sh, Image))
    with PILImage.open(img.src) as im:
        small = im.convert("RGB").resize((24, 24))
        px = [small.getpixel((x, y)) for y in range(24) for x in range(24)]
    dark, light = P.hex_rgb(c["bg"]), P.hex_rgb(c["accent"])
    for q in px:                                                                    # every pixel between the inks
        t = max(0.0, min(1.0, (sum(q) - sum(dark)) / max(1, sum(light) - sum(dark))))
        want = [d + (lt - d) * t for d, lt in zip(dark, light)]
        assert max(abs(a - b) for a, b in zip(q, want)) < 24
    scrims = [sh for sh in p.slide.shapes if sh.name.startswith("scrim")]
    assert scrims and all(sh.fill not in ("#000000", "#111111") for sh in scrims)
    assert scrims[0].fill == P.tones(c, "duotone")[0]
    assert P.legible(p.slide) and fails(p) == []
    spec["poster"]["treatment"] = "sepia"
    _, _, problems = P.build_posters(spec, POSTERS, tmp_path / "cache")
    assert problems and "not one of: none, duotone, tint" in problems[0]


def test_the_untreated_scrim_leans_to_a_cool_accent_and_stays_neutral_for_a_warm_one():
    ink, navy = Theme(palette="ink").colors, Theme(palette="navy").colors
    assert P.scrim_color(ink, "none") != ink["bg"]                                  # blue accent: a deep blue
    assert P.scrim_color(navy, "none") == navy["bg"]                                # orange accent: not brown


def test_facts_set_the_figures_as_the_focal_type_on_one_grid_line(tmp_path):
    for p in build(spec_of("facts"), tmp_path):
        t = texts(p.slide)
        vals = [t[f"stat{i}.value"] for i in range(3)]
        assert len({v.style.size for v in vals}) == 1 and len({v.x for v in vals}) == 1, p.size
        others = [x.style.size for n, x in t.items() if not n.startswith("stat") or n.endswith("label")]
        assert vals[0].style.size >= 1.8 * max(others), p.size                    # the figures are the focal point
        assert t["title"].style.size < vals[0].style.size / 1.8
        assert all(t[f"stat{i}.label"].style.size < t["title"].style.size for i in range(3))
        assert fails(p) == [] and not check.static([p.slide], p.W, p.H, P.rules(p)), p.size


@pytest.mark.parametrize("name", ["number", "quote", "facts", "list"])
def test_type_led_posters_fill_the_page_down_to_their_details(name, tmp_path):
    spec = spec_of(name)
    spec["sizes"] = ["a3", "instagram", "story"]
    for p in build(spec, tmp_path):
        foot = min(sh.y for sh in p.slide.shapes if sh.name == "rule.foot" or sh.name == "source")
        body = [sh for sh in p.slide.shapes if isinstance(sh, Text) and sh.y + sh.h <= foot]
        gap = foot - max(check.inked(t)[3] for t in body)
        assert gap < 0.1 * p.H, (p.size, gap / p.H)                               # no band of empty page


def test_every_fixture_passes_with_no_warning_at_every_size(tmp_path):
    for name in NAMES:
        spec = spec_of(name)
        spec["sizes"] = ["a4", "a3", "a2", "instagram", "story"]
        for p in build(spec, tmp_path):
            assert check.static([p.slide], p.W, p.H, P.rules(p)) == [], (name, p.size)


def test_the_photo_scrim_darkens_only_as_much_as_the_words_need(tmp_path):
    for p in build(spec_of("photo"), tmp_path):
        assert P.legible(p.slide), p.size
        for sh in p.slide.shapes:
            assert sh.y >= -0.01 and sh.y + sh.h <= p.H + 0.01, (p.size, sh.name)


def test_pptx_and_html_are_made_at_the_poster_size(tmp_path):
    spec = spec_of("headline")
    spec["sizes"] = ["a3", "story"]
    posters, theme, _ = P.build_posters(spec, POSTERS, tmp_path / "cache")
    from pptx import Presentation
    for p in posters:
        pptx = render_pptx.render([p.slide], theme, tmp_path / f"{p.size}.pptx", tmp_path / "cache", "t", (p.W, p.H))
        prs = Presentation(pptx)
        assert (prs.slide_width.pt, prs.slide_height.pt) == pytest.approx((p.W, p.H), abs=0.1)
        assert len(prs.slides) == 1
        html = render_html.render([p.slide], theme, tmp_path / f"{p.size}.html", tmp_path / "cache", "t", "en",
                                  (p.W, p.H)).read_text(encoding="utf-8")
        assert f"@page{{size:{p.W / 72:.4f}in {p.H / 72:.4f}in;margin:0}}" in html
        assert f"FW = {round(p.W * 2)}, FH = {round(p.H * 2)}" in html


@pytest.mark.skipif(not check.find_chrome(), reason="needs Chrome, Edge or Chromium")
def test_the_pdf_is_one_page_at_the_poster_size_and_the_png_is_1080_px_wide(tmp_path):
    spec = spec_of("headline")
    spec["size"] = "instagram"
    spec.pop("sizes")
    (p,), theme, _ = P.build_posters(spec, POSTERS, tmp_path / "cache")
    html = render_html.render([p.slide], theme, tmp_path / "p.html", tmp_path / "cache", "t", "en", (p.W, p.H))
    pdf, png = tmp_path / "p.pdf", tmp_path / "p.png"
    assert P.export(check.find_chrome(), html, p, pdf, png) == []
    with PILImage.open(png) as im:
        assert im.size == (1080, 1350)
    raw = pdf.read_bytes()
    assert len(re.findall(rb"/Type\s*/Page[^s]", raw)) == 1
    box = [float(v) for v in re.search(rb"/MediaBox\s*\[([^\]]+)\]", raw).group(1).split()]
    assert box[2] - box[0] == pytest.approx(540, abs=1) and box[3] - box[1] == pytest.approx(675, abs=1)
    assert b"/FontFile2" in raw or b"/FontFile3" in raw                           # the fonts travel with it


def test_big_type_never_ends_a_line_on_a_one_letter_word():
    assert P.ties("A model is a building") == f"A{NBSP}model is a{NBSP}building"
    assert P.ties("Halden & Co, I think") == f"Halden &{NBSP}Co, I{NBSP}think"
    assert P.ties("Late jazz") == "Late jazz" and P.ties("**a** b") == "**a** b"


def test_scrim_edges_land_on_whole_pixels_at_every_size(tmp_path):
    spec = spec_of("photo")
    spec["sizes"] = ["a4", "a3", "a2", "instagram", "story"]
    for p in build(spec, tmp_path):
        for sh in p.slide.shapes:
            if sh.name.startswith("scrim"):
                assert (sh.y * 2) == pytest.approx(round(sh.y * 2)), (p.size, sh.name)
                assert ((sh.y + sh.h) * 2) == pytest.approx(round((sh.y + sh.h) * 2)), (p.size, sh.name)
