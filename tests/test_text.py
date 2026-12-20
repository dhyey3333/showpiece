import pytest

from showpiece.text import (NBSP, FitError, Style, balanced, fit, keep_groups, plain, runts, stranded, widont,
                            width, wrap)


def st(size=20, family="DM Sans", weight=400):
    return Style(family, weight, size, 1.2, "#000000", "left", 0.0, False)


def test_accent_marks_are_not_text():
    assert plain("People who try the **trial box** stay") == "People who try the trial box stay"


def test_wrap_is_greedy_and_keeps_paragraphs():
    lines = wrap("one two three four five six\nseven", st(), width("one two three", st()) / 0.97 + 1)
    assert lines == ["one two three", "four five six", "seven"]


def test_a_word_wider_than_the_box_gets_its_own_line():
    assert wrap("a Pneumonoultramicroscopic b", st(), 60) == ["a", "Pneumonoultramicroscopic", "b"]


def test_fit_steps_down_then_says_how_much_to_cut():
    s = "A heading that is far too long to sit on one line of a narrow box at any reasonable size"
    assert len(wrap(s, st(40), 300)) > 4, "the test needs a text that does not fit at 40 pt"
    got = fit(s, st(40), 300, 4, 24, "slide 3 title")
    assert got.size < 40 and len(wrap(s, got, 300)) <= 4
    with pytest.raises(FitError, match=r"slide 3 title.*[Cc]ut it to about \d+ words"):
        fit(s, st(40), 300, 1, 36, "slide 3 title")


def test_fit_never_goes_under_the_floor():
    with pytest.raises(FitError):
        fit("word " * 40, st(20), 200, 2, 20, "body")


def test_balance_evens_out_a_heading_without_adding_lines():
    s = "Subscriptions overtook café sales in August"
    big = st(38, weight=700)
    full = 600
    n = len(wrap(s, big, full))
    w = balanced(s, big, full)
    assert w < full
    assert len(wrap(s, big, w)) == n
    a, b = wrap(s, big, w)
    assert abs(width(a, big) - width(b, big)) < width(a, big) * 0.5, "lines should come out roughly even"


def test_balance_never_cuts_through_a_word():
    s = "Afternoon menu"
    t = st(26, weight=700)
    w = balanced(s, t, width(s, t) / 0.97 - 5)  # just too narrow for one line
    assert all(width(word, t) <= w * 0.97 + 0.01 for word in s.split())


def test_balance_leaves_one_line_and_paragraphs_alone():
    assert balanced("Short", st(), 500) == 500
    assert balanced("one\ntwo three", st(), 50) == 50


def test_widont_pulls_a_word_down_without_adding_a_line():
    s = "It also frees the back room of the café for seating."
    t = st(19)
    w = next(w for w in range(200, 600) if len(wrap(s, t, w)) == 2 and runts(s, t, w))
    fixed = widont(s, t, w)
    assert fixed.endswith(f"for{NBSP}seating.")
    assert len(wrap(fixed, t, w)) == 2 and runts(fixed, t, w) == 0


def test_a_last_line_of_a_few_characters_is_stranded_too():
    s = "Square root of p × (1 − p) ÷ n."
    t = st(19)
    w = next(w for w in range(120, 600) if wrap(s, t, w)[-1] == "÷ n.")
    assert stranded(wrap(s, t, w)) == 2 and runts(s, t, w) == 1
    fixed = widont(s, t, w)
    assert fixed.endswith(f"p){NBSP}÷{NBSP}n.")
    assert len(wrap(fixed, t, w)) == len(wrap(s, t, w)) and runts(fixed, t, w) == 0
    assert stranded(["Two full words here", "of it."]) == 0, "five characters is a short line, not a stranded one"


def test_a_no_break_space_is_as_wide_as_a_space_and_never_a_break():
    t = st(20)
    assert width(f"a{NBSP}b", t) == width("a b", t)
    assert wrap(f"aaaa{NBSP}bbbb", t, 10) == [f"aaaa{NBSP}bbbb"]


def test_widont_leaves_short_text_and_clean_endings_alone():
    t = st(20)
    assert widont("Afternoon menu", t, 60) == "Afternoon menu"
    assert widont("One two three four", t, 2000) == "One two three four"


def test_a_short_bracketed_group_never_breaks():
    assert keep_groups("Square root of p × (1 − p) ÷ n.") == f"Square root of p × (1{NBSP}−{NBSP}p) ÷ n."
    assert keep_groups("(a long aside of many words)") == "(a long aside of many words)"
    s = keep_groups("Square root of p × (1 − p) ÷ n.")
    t = st(19)
    for w in range(100, 400, 3):
        assert not any(ln.endswith("(1") or ln.endswith("−") for ln in wrap(s, t, w)), w


def test_straight_quotes_become_typographers_quotes():
    from showpiece.text import smart
    assert smart("don't") == "don\u2019t"
    assert smart('"Hello," she said') == "\u201cHello,\u201d she said"
    assert smart("the 'best' one") == "the \u2018best\u2019 one"
    assert smart("the '90s") == "the \u201990s"
    assert smart("Wait...") == "Wait\u2026"
    assert smart("Jan - Mar") == "Jan \u2013 Mar"
    assert smart("-41% no-shows") == "-41% no-shows"      # a leading minus and a hyphenated word stay


def test_smart_spec_leaves_file_names_identifiers_and_addresses_alone():
    from showpiece.text import smart_spec
    spec = {"name": "bob's-deck", "theme": {"palette": "paper"},
            "slides": [{"layout": "cover", "title": "It's here", "image": "bob's.jpg"},
                       {"layout": "closing", "title": "Thanks", "contact": ["o'neil@shop.example", "Ask O'Neil"]}]}
    out = smart_spec(spec)
    assert out["name"] == "bob's-deck"                    # the file name
    assert out["slides"][0]["image"] == "bob's.jpg" and out["slides"][0]["layout"] == "cover"
    assert out["slides"][0]["title"] == "It\u2019s here"
    assert out["slides"][1]["contact"] == ["o'neil@shop.example", "Ask O\u2019Neil"]
    assert spec["slides"][0]["title"] == "It's here"      # the caller's spec is not changed
