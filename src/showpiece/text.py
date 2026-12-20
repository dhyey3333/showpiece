"""Measure, wrap and fit text with the advance-width tables in metrics.py, so layouts know how tall every block is
before PowerPoint or a browser draws it. Widths match both programs within 2% (tested); wrapping uses 97% of the
box so a line that only just fits in one never spills in the other."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .baseline import shift
from .metrics import CHARS, FONTS

SLACK = 0.97
_IDX = {c: i for i, c in enumerate(CHARS)}
MARK = re.compile(r"\*\*(.+?)\*\*")  # **words** are set in the accent colour


class FitError(ValueError):
    """Text that cannot fit its place at any allowed size. The message says what to cut."""


@dataclass
class Style:
    family: str
    weight: int
    size: float          # pt
    line: float          # line height as a multiple of size
    color: str
    align: str = "left"
    track: float = 0.0   # letter spacing as a fraction of size
    upper: bool = False

    @property
    def lh(self) -> float:
        return self.size * self.line


def plain(s: str) -> str:
    return MARK.sub(r"\1", s)


NBSP = "\u00a0"


def char_w(ch: str, table: list[int]) -> float:
    i = _IDX.get(" " if ch == NBSP else ch)
    if i is not None:
        return table[i]
    o = ord(ch)
    if 0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF or 0xFF00 <= o <= 0xFFEF:
        return 1000.0                       # CJK and full-width forms are one em
    return table[_IDX["n"]]                 # anything else: about an "n"


def width(s: str, st: Style) -> float:
    face = FONTS[f"{st.family}|{st.weight}"]["w"]
    s = s.upper() if st.upper else s
    return sum(char_w(c, face) for c in s) / 1000 * st.size + max(0, len(s) - 1) * st.track * st.size


def wrap(s: str, st: Style, maxw: float) -> list[str]:
    """Greedy word wrap, per paragraph ("\\n" starts a new one). A word wider than the box stays on its own line;
    fit() reports it."""
    lines: list[str] = []
    limit = maxw * SLACK
    for para in plain(s).split("\n"):
        words, cur = [w for w in re.split(r"[ \t]+", para) if w], ""   # a no-break space joins two words
        if not words:
            lines.append("")
            continue
        for w in words:
            trial = f"{cur} {w}" if cur else w
            if cur and width(trial, st) > limit:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
    return lines


def balanced(s: str, st: Style, maxw: float) -> float:
    """The narrowest width that keeps a one-paragraph text on as many lines as `maxw` gives it, so a wrapped
    heading reads as even lines instead of a long line and a lone last word (CSS calls it text-wrap: balance)."""
    if "\n" in s:
        return maxw
    n = len(wrap(s, st, maxw))
    if n < 2:
        return maxw
    # never narrower than the longest word: wrap() keeps a too-wide word on a line of its own, so the line count
    # alone would let the box shrink below it
    lo = max(maxw / n, max(width(w, st) for w in plain(s).split()) / SLACK)
    hi = maxw
    for _ in range(14):
        mid = (lo + hi) / 2
        if len(wrap(s, st, mid)) > n:
            lo = mid
        else:
            hi = mid
    return min(maxw, hi + 1.0)


GROUP = re.compile(r"\(([^()\n]{1,13})\)")


UNIT = re.compile(r"(\d)[ \t]+(am|pm|a\.m\.|p\.m\.|h|hr|hrs|min|mins|s|ms|km|m|cm|mm|kg|g|mg|ml|l|GB|MB|TB|"
                  r"kWh|kW|W|°C|°F|%)(?![\w])")
NUMWORD = re.compile(r"(?<![\w.,])(\d[\d,.]*%?)[ \t]+(?=[^\W\d_])")   # "3.1 nights", "600 runners", "92% of"


def keep_groups(s: str, numbers: bool = False) -> str:
    """Pieces that must not break across lines get no-break spaces. A short bracketed group: "(1 − p)" split as
    "(1 −" / "p)" reads as two broken pieces of a formula (up to three words, 15 characters with the brackets).
    A number and its unit: "9" at the end of one line and "pm" at the start of the next. With `numbers` (a
    heading), a figure and the word it counts too: "3.1" ending one line and "nights" starting the next reads as
    a stray number."""
    def join(m):
        inner = m.group(1)
        return f"({inner.replace(' ', NBSP)})" if len(inner.split()) <= 3 else m.group(0)
    s = UNIT.sub(lambda m: f"{m.group(1)}{NBSP}{m.group(2)}", GROUP.sub(join, s))
    return NUMWORD.sub(lambda m: m.group(1) + NBSP, s) if numbers else s


_APOS = re.compile(r"(?<=[A-Za-z0-9\u00C0-\u024F])'(?=[A-Za-z\u00C0-\u024F])")   # don't, O'Brien, rock'n'roll
_YEAR = re.compile(r"(?<![\w'])'(?=\d\d(?:s\b|\b))")                               # '90s, class of '24
_OPEN = re.compile(r"(^|[\s(\[{\u2014\u2013/])([\"'])")


def smart(s: str) -> str:
    """Typographer's quotes and marks for straight ones typed on a keyboard: don't -> don’t, "a" -> “a”, ... -> …,
    a spaced hyphen -> a spaced en dash. A straight quote at 200 pt on a poster is the first thing a designer sees."""
    if not any(c in s for c in "'\"") and "..." not in s and " - " not in s and " -- " not in s:
        return s
    s = s.replace("...", "\u2026").replace(" -- ", " \u2013 ").replace(" - ", " \u2013 ")
    s = _YEAR.sub("\u2019", _APOS.sub("\u2019", s))
    s = _OPEN.sub(lambda m: m.group(1) + ("\u201c" if m.group(2) == '"' else "\u2018"), s)
    return s.replace('"', "\u201d").replace("'", "\u2019")      # what is left closes a quote


# Spec keys whose values are names the engine looks up, not words a reader sees: left as typed. Keys that point at
# a label typed elsewhere (a tab, a nav item, a highlighted category) are converted like that label, so they match.
_IDENT = {"src", "image", "layout", "variant", "palette", "type", "radius", "motion", "kind", "icon", "control",
          "lang", "accent", "side", "text_at", "meta_side", "format", "devices", "size", "sizes", "focus",
          "href", "url", "logo"}
_RAW = re.compile(r"://|@|\.(?:jpe?g|png|webp|gif|svg)$", re.I)


def smart_spec(v, key: str | None = None, top: bool = True):
    """smart() on every string a reader sees, anywhere in a spec. The deck's file name (top-level "name"),
    identifiers, file names, web and email addresses stay as typed. Applied once when a spec is built, so the
    layouts measure the same characters that the files show."""
    if isinstance(v, dict):
        return {k: (x if (top and k == "name") or k in _IDENT else smart_spec(x, k, False)) for k, x in v.items()}
    if isinstance(v, list):
        return [smart_spec(x, key, False) for x in v]
    if isinstance(v, str) and not _RAW.search(v):
        return smart(v)
    return v


RUNT_CHARS = 4   # a last line this short reads as stranded even with two words in it ("÷ n.")


def stranded(lines: list[str]) -> int:
    """How many words a paragraph's last line strands, or 0 if it's fine: one word alone, or a few characters."""
    if len(lines) < 2:
        return 0
    words = lines[-1].split()          # str.split() also splits at no-break spaces, so a joined pair counts as two
    return len(words) if len(words) == 1 or len("".join(words)) <= RUNT_CHARS else 0


def runts(s: str, st: Style, maxw: float) -> int:
    """Paragraphs of four words or more that end on a stranded last line."""
    return sum(len(para.split()) >= 4 and stranded(wrap(para, st, maxw)) > 0 for para in plain(s).split("\n"))


def widont(s: str, st: Style, maxw: float) -> str:
    """Join a stranded last line to the word before it with no-break spaces, so that word comes down too.
    Typographers treat a one-word last line, or one of a few characters, as a flaw. Only the last two lines change,
    and only when the line count stays the same. The widths here run a little wide (no kerning or ligatures), so a
    renderer may fit a word more per line than wrap() does: the paragraph is judged at the model's width, at the
    box's exact width and 3% past it, and joined if its last line is stranded at any of them. PowerPoint and
    browsers both keep a no-break space together."""
    reach = [maxw, maxw / SLACK, maxw / SLACK * 1.03]          # wrap() limits of maxw*SLACK, maxw, maxw*1.03
    out = []
    for para in s.split("\n"):
        if len(plain(para).split()) >= 4:
            before = [wrap(para, st, r) for r in reach]
            k = max(stranded(ls) for ls in before)
            if k:
                body, tail = para.rstrip(), para[len(para.rstrip()):]
                for _ in range(k):                              # the k stranded words and the one before them
                    i = body.rfind(" ")
                    if i < 0:
                        break
                    body = body[:i] + NBSP + body[i + 1:]
                joined = body + tail
                if all(len(wrap(joined, st, r)) == len(ls)
                       and all(width(ln, st) <= r * SLACK for ln in wrap(joined, st, r))
                       for r, ls in zip(reach, before)):
                    para = joined
        out.append(para)
    return "\n".join(out)


def ink(st: Style, lines: int = 1) -> tuple[float, float]:
    """How far the letters reach above the top and below the bottom of their box, in pt (0 when they stay inside).
    At a tight line height big type draws above its box: Anton at line height 1.0 puts its capitals 0.1 em over
    the top, 23 pt on a 230 pt headline, so whatever sits above it needs that much more room. Both renderers put
    the baseline in the same place (baseline.py), so one number serves both files."""
    face = f"{st.family}|{st.weight}"
    f = FONTS[face]
    asc, desc = f["asc"] / 1000, f["desc"] / 1000
    base = (st.line - asc - desc) / 2 + asc + shift(face, st.line)      # first baseline, em below the box top
    above = max(0.0, (f["cap"] if st.upper else f["top"]) / 1000 - base) * st.size
    last = (max(lines, 1) - 1) * st.line + base
    below = max(0.0, last + (0 if st.upper else f["bot"] / 1000) - max(lines, 1) * st.line) * st.size
    return above, below


def height(s: str, st: Style, maxw: float, para_gap: float = 0.0) -> float:
    lines = wrap(s, st, maxw)
    paras = plain(s).count("\n")
    return len(lines) * st.lh + paras * para_gap


def longest_word_fits(s: str, st: Style, maxw: float) -> bool:
    return all(width(w, st) <= maxw * SLACK for w in plain(s).split())


def fit(s: str, st: Style, maxw: float, max_lines: int, min_size: float, what: str) -> Style:
    """The largest size (stepping down 2 pt at a time to min_size) at which s wraps to at most max_lines lines."""
    size = st.size
    while size >= min_size - 1e-6:
        trial = Style(**{**st.__dict__, "size": size})
        if len(wrap(s, trial, maxw)) <= max_lines and longest_word_fits(s, trial, maxw):
            return trial
        size -= 2
    words = len(plain(s).split())
    lines = len(wrap(s, Style(**{**st.__dict__, "size": min_size}), maxw))
    raise FitError(f"{what} is too long ({words} words): it needs {lines} lines at {min_size:g} pt and has room "
                   f"for {max_lines}. Cut it to about {max(1, int(words * max_lines / max(lines, 1)))} words.")
