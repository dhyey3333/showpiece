"""Type pairings. Every family here is on Google Fonts (so the HTML and Google Slides show it) and is served by
PowerPoint as a cloud font (tested 2026-12-18: PowerPoint 2021 downloaded each one when a deck used it), so a .pptx
looks the same on another person's machine without embedding fonts. Only weights 400 and 700 are used: PowerPoint
reaches 700 through its Bold switch, which every program understands."""

# Headline tracking depends on size: type drawn for reading sizes looks loose when it is large, and tight when a
# big-type setting is used small. `track` = (letter spacing at 24 pt and below, at 96 pt and above), in em, with a
# straight line between; tracking() reads it. Caps (Anton) stay at zero or a touch open.
TRACK_SMALL, TRACK_LARGE = 24.0, 96.0

PAIRINGS = {
    # name: head = headlines and big numbers, body = everything else, label = small kickers and figures
    "modern":    {"head": "DM Sans", "head_w": 700, "body": "DM Sans", "label": "DM Sans",
                  "track": (0.0, -0.03), "upper": False, "kind": "sans"},
    "editorial": {"head": "DM Serif Display", "head_w": 400, "body": "DM Sans", "label": "DM Sans",
                  "track": (0.0, -0.02), "upper": False, "kind": "serif"},
    "swiss":     {"head": "Libre Franklin", "head_w": 700, "body": "Libre Franklin", "label": "Libre Franklin",
                  "track": (0.0, -0.03), "upper": False, "kind": "sans"},
    "technical": {"head": "IBM Plex Sans", "head_w": 700, "body": "IBM Plex Sans", "label": "IBM Plex Mono",
                  "track": (0.0, -0.025), "upper": False, "kind": "sans"},
    # poster and literary work in a deck, but are at their best on posters and quote slides: Anton capitals shout
    # at title size, and Garamond 400 titles are light next to bold body text
    "poster":    {"head": "Anton", "head_w": 400, "body": "Work Sans", "label": "Work Sans",
                  "track": (0.01, 0.0), "upper": True, "kind": "sans"},
    "literary":  {"head": "EB Garamond", "head_w": 400, "body": "Work Sans", "label": "Work Sans",
                  "track": (0.0, -0.015), "upper": False, "kind": "serif"},
}

# Pairings that were dropped (S18): Playfair's old-style figures broke every number, Poppins read as a default.
REMOVED_PAIRINGS = ("luxe", "friendly")

BODY_TRACK = (0.0, -0.02)   # a body face set large (an h3 in the text face, a quote without a display face)


def tracking(track: tuple[float, float], size: float) -> float:
    """Letter spacing in em at this size: track[0] up to 24 pt, track[1] from 96 pt, a straight line between."""
    small, large = track
    k = min(1.0, max(0.0, (size - TRACK_SMALL) / (TRACK_LARGE - TRACK_SMALL)))
    return round(small + (large - small) * k, 4)


# UI headings (ui_style.py, 30-64 px) take the pairing's tracking at 48.
for _p in PAIRINGS.values():
    _p["head_track"] = tracking(_p["track"], 48)

# Family -> weights the engine may use (head weight, plus 400 and 700 for body and labels).
FAMILIES: dict[str, list[int]] = {}
for _p in PAIRINGS.values():
    FAMILIES.setdefault(_p["head"], [])
    if _p["head_w"] not in FAMILIES[_p["head"]]:
        FAMILIES[_p["head"]].append(_p["head_w"])
    for _f in (_p["body"], _p["label"]):
        FAMILIES[_f] = sorted(set(FAMILIES.get(_f, [])) | {400, 700})
for _f in FAMILIES:
    FAMILIES[_f].sort()

FALLBACK = {"sans": "system-ui, 'Segoe UI', Arial, sans-serif", "serif": "Georgia, 'Times New Roman', serif"}
