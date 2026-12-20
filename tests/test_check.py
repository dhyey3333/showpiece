import pytest
from PIL import Image as PILImage

from showpiece import check, render_html
from showpiece.scene import Image, Rect, Slide, Text
from showpiece.text import Style
from showpiece.theme import Theme


def text(name, x, y, w, h, size=20, color="#111111", role="body", s="Some words here"):
    return Text(x, y, w, h, name=name, text=s, style=Style("DM Sans", 400, size, 1.4, color, "left", 0, False),
                role=role, accent="#2F5BEA")


def fails(slides):
    return [f["msg"] for f in check.static(slides) if f["level"] == "FAIL"]


def test_a_clean_slide_passes():
    sl = Slide(bg="#F5F3EE", shapes=[text("a", 64, 64, 400, 30), text("b", 64, 120, 400, 30)])
    assert fails([sl]) == []


def test_overlapping_text_fails():
    sl = Slide(bg="#FFFFFF", shapes=[text("a", 64, 64, 400, 60), text("b", 64, 100, 400, 60)])
    assert any("'a' overlaps text 'b'" in m for m in fails([sl]))


def test_text_at_the_edge_and_shapes_off_the_slide_fail():
    sl = Slide(bg="#FFFFFF", shapes=[text("a", 4, 64, 300, 30), Rect(900, 500, 100, 100, name="box")])
    got = fails([sl])
    assert any("runs into the slide edge" in m for m in got)
    assert any("'box' sticks out" in m for m in got)


def test_small_body_text_fails():
    sl = Slide(bg="#FFFFFF", shapes=[text("a", 64, 64, 300, 30, size=13)])
    assert any("13 pt" in m for m in fails([sl]))


def test_low_contrast_fails_on_a_panel():
    sl = Slide(bg="#FFFFFF", shapes=[Rect(40, 40, 500, 200, name="panel", fill="#2F5BEA"),
                                     text("a", 64, 64, 300, 30, color="#1C1B19")])
    assert any("contrast" in m and "panel" in m for m in fails([sl]))


@pytest.fixture
def white_photo(tmp_path):
    p = tmp_path / "white.jpg"
    PILImage.new("RGB", (960, 540), (245, 245, 240)).save(p)
    return str(p)


def test_white_text_on_a_light_photo_fails_until_a_scrim_darkens_it(white_photo):
    photo = Image(0, 0, 960, 540, name="image", src=white_photo, px=(960, 540))
    title = text("title", 64, 420, 600, 50, size=40, color="#FFFFFF", role="title")
    assert any("photo" in m for m in fails([Slide(shapes=[photo, title])]))
    scrim = Rect(0, 200, 960, 340, name="scrim", fill="#000000", gradient=("#000000", 0.0, "#000000", 0.75, 90))
    assert fails([Slide(shapes=[photo, scrim, title])]) == []


def test_too_many_words_and_flat_rhythm_warn():
    wordy = Slide(bg="#FFFFFF", layout="text", shapes=[text("a", 64, 64, 800, 300, s="word " * 70)])
    warns = [f["msg"] for f in check.static([wordy, wordy, wordy]) if f["level"] == "WARN"]
    assert any("70 words" in m for m in warns)
    assert any("all use 'text'" in m for m in warns)
    assert any("four text slides" not in m for m in warns)


needs_chrome = pytest.mark.skipif(check.find_chrome() is None, reason="needs Chrome, Edge or Chromium")


@needs_chrome
def test_the_browser_pass_catches_text_that_overflows_its_box(tmp_path):
    ok = text("fits", 64, 64, 600, 30)
    over = text("spills", 64, 200, 200, 30, s="This sentence is much too long for a box this narrow and short")
    th = Theme("paper", "modern")
    html = render_html.render([Slide(bg="#F5F3EE", shapes=[ok, over])], th, tmp_path / "t.html", tmp_path)
    res = check.browser(html, 1, tmp_path)
    if "error" in res["qa"]:
        pytest.skip(res["qa"]["error"])
    names = [o["name"] for o in res["qa"]["slides"][0]["overflow"]]
    assert names == ["spills"]
    assert res["sheet"] and (tmp_path / "contact-sheet.png").exists()


def test_a_wrong_showpiece_chrome_path_falls_back_instead_of_crashing(monkeypatch, capsys):
    from showpiece import check
    monkeypatch.setenv("SHOWPIECE_CHROME", "C:/no/such/browser.exe")
    found = check.find_chrome()
    assert found != "C:/no/such/browser.exe"
    assert "does not exist" in capsys.readouterr().out


def test_more_than_one_thing_in_the_accent_warns():
    acc = "#2F5BEA"
    a = text("stat0.value", 64, 64, 200, 60, color=acc, role="title")
    b = text("stat1.value", 300, 64, 200, 60, color=acc, role="title")
    rule = Rect(64, 50, 200, 2, name="stat0.rule", fill=acc)
    one = Slide(bg="#FFFFFF", layout="stats", shapes=[rule, a, text("stat1.value", 300, 64, 200, 60, role="title")])
    two = Slide(bg="#FFFFFF", layout="stats", shapes=[rule, a, b])
    for sl in (one, two):
        sl.accents = {acc}
    warns = [f for f in check.static([one, two]) if f["level"] == "WARN" and "accent" in f["msg"]]
    assert [f["slide"] for f in warns] == [2], "a rule and a value of one stat are one thing"
    assert "stat0, stat1" in warns[0]["msg"]


def test_the_fixture_decks_keep_to_one_accent_a_slide(tmp_path):
    import json
    from conftest import FIX
    from showpiece.layouts import build_slides
    for name in ("all-layouts", "brief-pitch", "brief-proposal", "brief-lecture"):
        spec = json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))
        slides, _, problems = build_slides(spec, FIX, tmp_path / name)
        assert problems == []
        assert [f["msg"] for f in check.static(slides) if "accent" in f["msg"]] == [], name
