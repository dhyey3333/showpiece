import colorsys

import pytest

from showpiece.fonts import FAMILIES, PAIRINGS, REMOVED_PAIRINGS, tracking
from showpiece.metrics import FONTS
from showpiece.theme import PALETTES, REMOVED_PALETTES, USE, Theme, contrast, is_dark

TEXT = ("ink", "muted", "accent_text")


def hue(h: str) -> float:
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


@pytest.mark.parametrize("name", PALETTES)
def test_every_palette_reads(name):
    c = Theme(palette=name).colors
    assert contrast(c["ink"], c["bg"]) >= 7, "main text must pass AAA on the page"
    assert contrast(c["ink"], c["surface"]) >= 7, "main text must pass AAA on cards"
    for role in TEXT:
        for on in ("bg", "surface"):
            assert contrast(c[role], c[on]) >= 4.5, f"{role} on {on} must pass AA"
    assert contrast(c["on_accent"], c["accent"]) >= 4.5, "text on an accent fill must pass AA"
    assert contrast(c["on_slab"], c["slab"]) >= 4.5, "text on a whole accent slide must pass AA"
    assert contrast(c["accent"], c["bg"]) >= 3, "the accent must stand out from the page"


@pytest.mark.parametrize("name", PALETTES)
def test_every_palette_has_one_accent_hue(name):
    """No second colour: the slab is the accent (or a neutral), and the accent as text is the accent, or the same
    hue darkened or lightened toward black or white."""
    c = Theme(palette=name).colors
    assert c["slab"] in (c["accent"], c["ink"], c["bg"]), "a slab of another colour is a second accent"
    assert abs(hue(c["accent_text"]) - hue(c["accent"])) < 4, "the accent as text is the same hue"
    assert name in USE, "every palette says when to use it"


def test_the_palette_set():
    assert 9 <= len(PALETTES) <= 12
    assert not set(REMOVED_PALETTES) & set(PALETTES)
    dark = [n for n, p in PALETTES.items() if is_dark(p["bg"])]
    assert 3 <= len(dark) <= len(PALETTES) - 3, "light and dark both have real choices"
    assert len({p["accent"] for p in PALETTES.values()}) == len(PALETTES), "no two palettes are recolours"


@pytest.mark.parametrize("name", [n for n, p in PALETTES.items() if not is_dark(p["bg"])])
def test_a_light_page_is_a_grey_not_cream_or_beige(name):
    """S18 dropped stone and sand: the buyer called them coffee colour. Chalk's warmth is a trace (6 of 255
    between its channels); the stone that read as a cafe menu was about 24."""
    for role in ("bg", "surface"):
        rgb = [int(PALETTES[name][role][i:i + 2], 16) for i in (1, 3, 5)]
        assert max(rgb) - min(rgb) <= 8, f"{name} {role} {PALETTES[name][role]} is tinted, not grey"


def test_a_brand_accent_gets_readable_text_on_it():
    for accent in ("#FFD400", "#0A2463", "#00B37E", "#FF5A5F"):
        c = Theme(palette="paper", accent=accent).colors
        assert contrast(c["on_accent"], c["accent"]) >= 4.5 or contrast(c["on_accent"], c["accent"]) == max(
            contrast("#FFFFFF", accent), contrast(c["ink"], accent))
        assert contrast(c["accent_text"], c["bg"]) >= 4.5
        assert contrast(c["accent_text"], c["surface"]) >= 4.5


def test_every_font_the_pairings_use_has_metrics():
    for fam, weights in FAMILIES.items():
        for w in weights:
            assert f"{fam}|{w}" in FONTS, f"run dev/make_metrics.py: {fam} {w} has no metrics"


def test_unknown_names_fail_with_the_choices():
    with pytest.raises(ValueError, match="paper"):
        Theme(palette="nope")
    with pytest.raises(ValueError, match="modern"):
        Theme(type="nope")
    assert set(PAIRINGS) == {"modern", "editorial", "swiss", "technical", "poster", "literary"}


@pytest.mark.parametrize("name", REMOVED_PALETTES)
def test_a_removed_palette_fails_and_lists_the_choices(name):
    with pytest.raises(ValueError) as e:
        Theme(palette=name)
    msg = str(e.value)
    assert f"'{name}' (it was removed)" in msg
    assert all(p in msg for p in PALETTES), "the message lists every palette there is"


@pytest.mark.parametrize("name", REMOVED_PAIRINGS)
def test_a_removed_pairing_fails_and_lists_the_choices(name):
    with pytest.raises(ValueError) as e:
        Theme(type=name)
    msg = str(e.value)
    assert f"'{name}' (it was removed)" in msg
    assert all(p in msg for p in PAIRINGS)


def test_a_spec_naming_a_removed_palette_is_a_spec_problem(tmp_path):
    from conftest import FIX
    from showpiece.layouts import build_slides
    with pytest.raises(ValueError, match="stone' \\(it was removed\\); choose one of: paper"):
        build_slides({"theme": {"palette": "stone"}, "slides": [{"layout": "statement", "text": "x"}]}, FIX,
                     tmp_path)


def test_ink_has_one_blue():
    ink = Theme(palette="ink").colors
    assert ink["slab"] == ink["accent"] and ink["on_slab"] == ink["bg"], "the accent slide is the accent, dark type"
    brand = Theme(palette="ink", accent="#E4572E").colors
    assert brand["slab"] == "#E4572E", "a brand colour is used as is"


@pytest.mark.parametrize("name", PALETTES)
def test_chart_greys_are_flat_and_quieter_than_the_highlight(name):
    t = Theme(palette=name)
    c = t.colors
    for n in (2, 3, 6):
        for hl in range(n):
            cols = t.series(n, hl)
            assert cols[hl] == c["accent"]
            rest = {x for i, x in enumerate(cols) if i != hl}
            assert rest == {t.grey()}, "every other series is the same grey, not graded by rank"
    g = t.grey()
    assert contrast(g, c["bg"]) < contrast(c["accent"], c["bg"]), "the highlight always dominates"
    assert contrast(g, c["bg"]) >= 3, "the grey is still plainly there (WCAG 1.4.11)"
    assert contrast(g, c["accent"]) >= 1.4, "the highlight differs in lightness too (greyscale print, colour blindness)"
    assert 0.45 <= t.grey_step() <= 0.65


@pytest.mark.parametrize("name", PALETTES)
def test_no_highlight_means_no_accent_unless_there_is_one_series(name):
    t = Theme(palette=name)
    acc = t.colors["accent"]
    assert t.series(1) == [acc], "one series may be the accent"
    for n in (2, 3, 4, 6):
        cols = t.series(n)
        assert acc not in cols, "nothing is marked that the spec did not mark"
        assert len(set(cols)) == n, "series without a highlight can still be told apart"
    assert acc not in t.series(3, 7), "a highlight out of range counts as none"


def test_heading_tracking_follows_size():
    for name, p in PAIRINGS.items():
        small, large = p["track"]
        assert tracking(p["track"], 12) == small and tracking(p["track"], 24) == small
        assert tracking(p["track"], 96) == large and tracking(p["track"], 300) == large
        mid = tracking(p["track"], 60)
        assert min(small, large) <= mid <= max(small, large)
        assert abs(mid - (small + large) / 2) < 1e-3, "a straight line from 24 to 96 pt"
        if p["upper"]:
            assert small >= 0 and large >= 0, "capitals are never set tight"
        else:
            assert abs(small) <= 0.005 and -0.035 <= large <= -0.01
    swiss = Theme(type="swiss")
    assert swiss.track(24) == 0 and swiss.track(38) > swiss.track(68) > swiss.track(132) == -0.03


def test_slide_styles_carry_size_aware_tracking(tmp_path):
    from conftest import FIX
    from showpiece.layouts import Ctx
    ctx = Ctx(Theme(type="swiss"), FIX, tmp_path, {})
    assert ctx.style("title").track == Theme(type="swiss").track(38)
    assert ctx.style("display", size=132).track == -0.03
    assert ctx.style("h3").track == 0, "24 pt headings are not tightened"
    assert ctx.style("body").track == 0
    poster = Ctx(Theme(type="poster"), FIX, tmp_path, {})
    assert poster.style("display", size=200).track == 0 and poster.style("title").track > 0


def test_marked_words_still_stand_out_when_the_accent_is_the_ink(tmp_path):
    # mono's accent is its ink: the marked words keep the ink and the rest of the sentence goes muted
    from showpiece.layouts import build_slides
    spec = {"theme": {"palette": "mono"}, "slides": [{"layout": "statement", "text": "Every order ships in **2.3 boxes**."}]}
    slides, theme, problems = build_slides(spec, tmp_path, tmp_path / "cache")
    assert problems == []
    t = next(sh for sh in slides[0].shapes if sh.name == "statement")
    assert t.style.color == theme.colors["muted"] and t.accent.upper() == theme.colors["ink"].upper()
