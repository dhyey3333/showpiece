"""Palettes, sizes and colour maths. A palette has one accent; everything else is a tinted neutral, so the accent
means "look here" wherever it appears. Contrast is checked by tests/test_theme.py, not by eye."""
from __future__ import annotations

from dataclasses import dataclass, field

from .fonts import BODY_TRACK, PAIRINGS, REMOVED_PAIRINGS, tracking

# bg = page, surface = cards and panels, ink = main text, muted = secondary text, line = hairlines,
# accent = the one colour, on_accent = text on an accent fill. slab (optional) = the fill of a whole accent slide
# (accent cover, section, closing) when it is not the accent. Each palette is one system with one accent hue: no
# second colour, no cream or beige, no pastel (chalk's trace of warmth stays a grey). Contrast is checked for
# every pair by tests/test_theme.py.
PALETTES = {
    # light
    "paper":     dict(bg="#F3F4F6", surface="#FFFFFF", ink="#111215", muted="#5A5D65", line="#E0E2E6",
                      accent="#1F4BEB", on_accent="#FFFFFF"),
    "newsprint": dict(bg="#FFFFFF", surface="#F4F4F4", ink="#111111", muted="#585858", line="#E2E2E2",
                      accent="#D91A1A", on_accent="#FFFFFF"),
    "mono":      dict(bg="#FFFFFF", surface="#F2F2F2", ink="#0A0A0A", muted="#5E5E5E", line="#DCDCDC",
                      accent="#0A0A0A", on_accent="#FFFFFF"),
    "ice":       dict(bg="#EDF1F5", surface="#FFFFFF", ink="#0B1220", muted="#4C586A", line="#D5DCE5",
                      accent="#007A3D", on_accent="#FFFFFF"),
    # chalk: a grey with a trace of warmth, never cream or beige (S33)
    "chalk":     dict(bg="#EEEDE8", surface="#FAFAF7", ink="#1C1B18", muted="#58564F", line="#DCDAD3",
                      accent="#1F5C3A", on_accent="#FFFFFF"),
    # dark
    "ink":       dict(bg="#0E0F11", surface="#18191C", ink="#F2F2F0", muted="#9C9EA4", line="#2A2C30",
                      accent="#3D8BFF", on_accent="#0E0F11"),
    "graphite":  dict(bg="#161616", surface="#212121", ink="#F4F4F2", muted="#A4A4A0", line="#303030",
                      accent="#C8F135", on_accent="#161616"),
    "navy":      dict(bg="#0A1630", surface="#12203F", ink="#F2F5FA", muted="#9BA8C0", line="#22325A",
                      accent="#FF7A1A", on_accent="#0A1630"),
    "signal":    dict(bg="#0A0A0A", surface="#161616", ink="#F5F5F5", muted="#A0A0A0", line="#2A2A2A",
                      accent="#FF3B30", on_accent="#0A0A0A"),
    # night: grey type with white emphasis, the keynote way; the accent slide is white
    "night":     dict(bg="#000000", surface="#141414", ink="#C7C7CC", muted="#8E8E93", line="#2C2C2E",
                      accent="#FFFFFF", on_accent="#000000"),
    # a colour field: the page itself is the colour
    "cobalt":    dict(bg="#1A3FE0", surface="#1534C4", ink="#FFFFFF", muted="#C3CEFA", line="#3E5DE8",
                      accent="#FFE14A", on_accent="#0A0A0A"),
}

# When to reach for each palette (`showpiece themes` prints these).
USE = {
    "paper": "the default: light grey page, white cards, near-black, one cobalt blue; anything that must look careful",
    "newsprint": "white, black and signal red: editorial, reports, culture, anything that should feel printed",
    "mono": "black and white only, emphasis by size and weight: architecture, law, luxury, type-led work",
    "ice": "cool grey page, near-black, one green: product, data, health, climate",
    "chalk": "faint warm grey page, near-black, one deep forest green: travel, outdoors, food, places and local services",
    "ink": "near-black with one azure (the accent slide is azure with black type): software, engineering",
    "graphite": "charcoal with acid lime: launches, events, developer tools (keep the lime to one thing a slide)",
    "navy": "deep navy with one orange: finance, consulting, public sector on a screen",
    "signal": "true black with signal red: launches, sport, nightlife",
    "night": "black, grey type, white for what matters: keynotes, product launches, a dark room",
    "cobalt": "the page is cobalt blue, white type, one yellow: campaigns, launches, a deck that must be remembered",
}

# Palettes and pairings that were dropped (S18), so a spec that names one is told what happened.
REMOVED_PALETTES = ("stone", "sand", "sage", "blush", "wine", "forest")

# Deck canvas in points (16:9, 13.333 x 7.5 in). 1 pt = 12700 EMU in PowerPoint and 2 px in the HTML.
DECK = dict(w=960.0, h=540.0, mx=64.0, mt=56.0, mb=48.0, cols=12, gutter=20.0)

# Type sizes in points with line heights (as a multiple). Body text is never set below 16 pt on a slide.
SIZES = {
    "display": (68, 1.02), "title": (38, 1.1), "h3": (24, 1.2), "lead": (24, 1.32), "body": (19, 1.4),
    "small": (16, 1.4), "label": (15, 1.3), "number": (132, 0.95), "stat": (64, 1.0), "quote": (36, 1.22),
}
MIN_SIZE = {"body": 16, "label": 12}


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    """t of the way from colour a to colour b."""
    ra, rb = hex_rgb(a), hex_rgb(b)
    return rgb_hex([x + (y - x) * t for x, y in zip(ra, rb)])


def luminance(h: str) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in hex_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def is_dark(h: str) -> bool:
    return luminance(h) < 0.2


@dataclass
class Theme:
    palette: str = "paper"
    type: str = "modern"
    accent: str | None = None          # a brand colour replaces the palette's accent
    colors: dict = field(default_factory=dict)
    fonts: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.palette not in PALETTES:
            gone = " (it was removed)" if self.palette in REMOVED_PALETTES else ""
            raise ValueError(f"unknown palette '{self.palette}'{gone}; choose one of: {', '.join(PALETTES)}")
        if self.type not in PAIRINGS:
            gone = " (it was removed)" if self.type in REMOVED_PAIRINGS else ""
            raise ValueError(f"unknown type pairing '{self.type}'{gone}; choose one of: {', '.join(PAIRINGS)}")
        c = dict(PALETTES[self.palette])
        if self.accent:
            c["accent"] = self.accent.upper()
            # Text on the accent: whichever of white or the palette's darkest colour reads better.
            dark = c["bg"] if is_dark(c["bg"]) else c["ink"]
            c["on_accent"] = "#FFFFFF" if contrast("#FFFFFF", c["accent"]) >= contrast(dark, c["accent"]) else dark
        # A whole accent slide: the palette's slab colour, else the accent. A brand accent is always its own slab.
        if self.accent or "slab" not in c:
            c["slab"], c["on_slab"] = c["accent"], c["on_accent"]
        else:
            dark = c["bg"] if is_dark(c["bg"]) else c["ink"]
            c["on_slab"] = "#FFFFFF" if contrast("#FFFFFF", c["slab"]) >= contrast(dark, c["slab"]) else dark
        # The accent as text: the palette's accent, darkened or lightened until it reads (4.5:1) on the page and
        # on a card.
        c["accent_text"] = readable(readable(c["accent"], c["surface"]), c["bg"])
        c["dark"] = is_dark(c["bg"])
        self.colors = c
        self.fonts = dict(PAIRINGS[self.type])

    def track(self, size: float, head: bool = True) -> float:
        """Letter spacing (em) for a heading at this size in the pairing's headline face, or (head=False) in its
        text face set large: about 0 at 24 pt, down to the pairing's tightest at 96 pt and above."""
        return tracking(self.fonts["track"] if head else BODY_TRACK, size)

    def grey_step(self) -> float:
        """How far from ink toward the page the chart grey sits: the lightest step from 65% down to 45% that still
        keeps 3:1 against the page (WCAG 1.4.11), so the grey is plainly there and plainly quieter than the accent.
        Dark pages land at 60-65%, light ones at 50-55%, the cobalt field at 45%."""
        c = self.colors
        steps = (0.65, 0.6, 0.55, 0.5, 0.45)
        return next((t for t in steps if contrast(mix(c["ink"], c["bg"], t), c["bg"]) >= 3), steps[-1])

    def grey(self) -> str:
        """The one neutral for chart marks that are not the highlight."""
        return mix(self.colors["ink"], self.colors["bg"], self.grey_step())

    def series(self, n: int, highlight: int | None = None) -> list[str]:
        """Chart colours for n series (or the bars or slices of one series).

        - One: the accent.
        - A highlight: the accent for it and one flat grey for all the rest. A grey graded by rank says the order
          twice, and its darkest step outweighed the accent (the proposal's donut).
        - No highlight and more than one: distinct neutrals from near-ink (15% toward the page) to the flat
          grey, and no accent, so a chart never marks a series the spec did not mark. A highlight out of range
          counts as none."""
        c = self.colors
        if n <= 1:
            return [c["accent"]]
        if highlight is None or not 0 <= highlight < n:
            lo, hi = 0.15, self.grey_step()
            return [mix(c["ink"], c["bg"], lo + (hi - lo) * i / (n - 1)) for i in range(n)]
        out = [self.grey()] * n
        out[highlight] = c["accent"]
        return out


def readable(color: str, bg: str, target: float = 4.5) -> str:
    """Nudge a colour toward black or white until it reaches the target contrast on bg."""
    if contrast(color, bg) >= target:
        return color
    toward = "#000000" if not is_dark(bg) else "#FFFFFF"
    for i in range(1, 21):
        c = mix(color, toward, i / 20)
        if contrast(c, bg) >= target:
            return c
    return toward
