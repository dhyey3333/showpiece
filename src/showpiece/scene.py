"""What a layout produces: a flat list of shapes in points on the canvas. The PowerPoint and HTML renderers draw the
same list, which is why the two files match, and the checker reads it to find overlaps, tiny text and poor contrast.
`name` is stable per role ("title", "card2.text"); motion.py reads it to decide what moves and when."""
from __future__ import annotations

from dataclasses import dataclass, field

from .text import Style


@dataclass
class Shape:
    x: float
    y: float
    w: float
    h: float
    name: str = ""
    step: int = 0                   # 0: there when the slide appears; n: appears with build step n (motion.py)
    key: str = ""                   # shapes with the same key on two slides in a row morph into each other

    @property
    def box(self) -> tuple[float, float, float, float]:
        return self.x, self.y, self.x + self.w, self.y + self.h


@dataclass
class Text(Shape):
    text: str = ""                  # "\n" separates paragraphs; **words** take the accent colour
    style: Style | None = None
    valign: str = "top"             # top | middle | bottom
    para_gap: float = 0.0           # extra space between paragraphs, pt
    bullets: bool = False
    role: str = "body"              # title | body | label | number | quote: what the checker holds it to
    accent: str = ""                # colour for **marked** words


@dataclass
class Rect(Shape):
    fill: str = "#000000"
    radius: float = 0.0
    line: str | None = None         # hairline colour
    line_w: float = 0.75
    opacity: float = 1.0
    gradient: tuple | None = None   # (from_hex, from_alpha, to_hex, to_alpha, angle_deg): only for image scrims


@dataclass
class Ellipse(Shape):
    fill: str = "#000000"
    line: str | None = None
    line_w: float = 0.75


@dataclass
class Line(Shape):
    color: str = "#000000"
    weight: float = 1.0             # pt; the line runs from (x, y) to (x + w, y + h)


@dataclass
class Image(Shape):
    src: str = ""                   # local file (downloaded URLs are cached to a file first)
    radius: float = 0.0
    shape: str = "rect"             # rect | circle
    focus: tuple = (0.5, 0.5)       # the point of the photo kept in view when it is cropped
    alt: str = ""
    px: tuple = (0, 0)              # the file's pixel size, filled in by the loader
    prep: tuple | None = None       # prepare the file for this box size (pt) instead of its own: a photo shared by
                                    # two slides must be one file for PowerPoint's Morph to move it


@dataclass
class Chart(Shape):
    kind: str = "column"            # column | bar | line | donut
    categories: list = field(default_factory=list)
    series: list = field(default_factory=list)      # [{"name": str, "values": [numbers]}]
    colors: list = field(default_factory=list)      # one per series, or one per category for one series
    point_colors: list | None = None
    fmt: str = "{v:g}"
    ink: str = "#000000"
    muted: str = "#666666"
    grid: str = "#DDDDDD"
    font: str = "DM Sans"
    label_size: float = 13.0
    legend: bool = False
    highlight: int | None = None    # the series (several series) or category (one series) the title is about
    labels: str = "all"             # value labels on bars: all | highlight | none (then the value axis shows)
    end_room: float = 0.0           # pt kept right of a line chart's plot for the labels at the line ends
    bg: str = "#FFFFFF"             # the page under the chart: gaps between donut slices, halos round dots
    base: str = ""                  # the baseline's colour (bars stand on it); "" = muted
    note_at: tuple | None = None    # (series, category) of the point an annotate note points at: it gets a dot


@dataclass
class Table(Shape):
    rows: list = field(default_factory=list)        # first row is the header
    col_w: list = field(default_factory=list)       # pt per column
    row_h: float = 30.0
    head: Style | None = None
    cell: Style | None = None
    line: str = "#DDDDDD"
    head_fill: str | None = None
    highlight_col: int | None = None
    highlight_fill: str = "#FFFFFF"
    align: list = field(default_factory=list)       # per column: left | right | center


@dataclass
class Slide:
    shapes: list = field(default_factory=list)
    bg: str = "#FFFFFF"
    notes: str = ""
    layout: str = ""
    kind: str = "deck"
    motion: str = "none"            # none | morph | auto | click: the transition into this slide and its builds

    def add(self, *shapes):
        self.shapes.extend(shapes)
        return shapes[0] if len(shapes) == 1 else shapes
