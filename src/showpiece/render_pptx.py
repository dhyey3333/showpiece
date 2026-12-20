"""Draw slides as a native, editable .pptx: real text boxes, shapes, charts and tables, no pictures of text.
python-pptx covers most of it; the rest (bullets, gradients, rounded pictures, the theme's fonts and colours,
removing the default theme's shadow from every shape) is a few lines of the file format itself."""
from __future__ import annotations

import copy
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE, XL_TICK_MARK
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from .images import prepared
from .motion import (BUILD_MS, EASE_ARRIVE, FADE_MS, MOVE_MS, ZOOM_FROM, chart_build, chart_delays, effect_of,
                     follow, groups, lag, lead, morph_ms, rise_of, starts, word_pct, word_rise)
from .scene import Chart, Ellipse, Image, Line, Rect, Slide, Table, Text
from .svgchart import BASE_W, GRID_W, HALO_W, NOTE_DOT, emphasised, geometry, label_style, labelled
from .text import MARK
from .theme import Theme

EMU = 12700  # per point
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}


def e(v: float) -> Emu:
    return Emu(int(round(v * EMU)))


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h.lstrip("#").upper())


def strip_style(shape):
    """Shapes from python-pptx carry the default theme's style (a shadow, a blue outline): remove it."""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def set_theme(prs, theme: Theme):
    """Write the pairing's fonts and the palette into the file's theme, so a shape or text box the user adds later
    in PowerPoint already looks like the deck."""
    part = prs.slide_master.part.part_related_by(RT.THEME)
    root = etree.fromstring(part.blob)
    ns = {"a": A}
    f, c = theme.fonts, theme.colors
    for tag, fam in (("majorFont", f["head"]), ("minorFont", f["body"])):
        latin = root.find(f".//a:fontScheme/a:{tag}/a:latin", ns)
        latin.set("typeface", fam)
    # PowerPoint draws new text in dk1 on lt1. On a dark deck those must be the light ink on the dark page, or a
    # text box the user adds would be dark on dark: the slot names are only names.
    slots = {"dk1": c["ink"], "lt1": c["bg"], "dk2": c["muted"], "lt2": c["surface"], "accent1": c["accent"],
             "accent2": theme.series(3)[1], "accent3": theme.series(3)[2], "hlink": c["accent_text"]}
    scheme = root.find(".//a:clrScheme", ns)
    scheme.set("name", "Showpiece")
    for slot, hexv in slots.items():
        el = scheme.find(f"a:{slot}", ns)
        for child in list(el):
            el.remove(child)
        etree.SubElement(el, f"{{{A}}}srgbClr", val=hexv.lstrip("#"))
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def add_text(slide, t: Text):
    st = t.style
    tb = slide.shapes.add_textbox(e(t.x), e(t.y), e(t.w), e(t.h))
    tb.name = t.name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ANCHOR[t.valign]
    for i, para in enumerate(t.text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ALIGN[st.align]
        p.line_spacing = Pt(st.lh)              # exact line height in points, the same number the HTML uses
        if i and t.para_gap:
            p.space_before = Pt(t.para_gap)
        if t.bullets:
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(18 * EMU))
            pPr.set("indent", str(-18 * EMU))
            clr = etree.SubElement(pPr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr"), val=t.accent.lstrip("#"))
            etree.SubElement(pPr, qn("a:buFont"), typeface=st.family)
            etree.SubElement(pPr, qn("a:buChar"), char="\u2022")
        pos = 0
        for m in list(MARK.finditer(para)) + [None]:
            end = m.start() if m else len(para)
            segs = [(para[pos:end], st.color)]
            if m:
                segs.append((m.group(1), t.accent))
                pos = m.end()
            for s, col in segs:
                if not s:
                    continue
                r = p.add_run()
                r.text = s
                font = r.font
                font.name = st.family
                font.size = Pt(st.size)
                font.bold = st.weight >= 700
                font.color.rgb = rgb(col)
                rPr = r._r.get_or_add_rPr()
                rPr.set("kern", "100")  # kern pairs from 1 pt up, as browsers do; PowerPoint's default is off
                if st.track:
                    rPr.set("spc", str(int(round(st.track * st.size * 100))))
                if st.upper:
                    rPr.set("cap", "all")


def fill_xml(shape, r: Rect):
    spPr = shape._element.spPr
    for tag in ("a:solidFill", "a:gradFill", "a:noFill"):
        for el in spPr.findall(qn(tag)):
            spPr.remove(el)
    if r.gradient:
        c1, a1, c2, a2, ang = r.gradient
        g = etree.Element(qn("a:gradFill"), rotWithShape="1")
        gs = etree.SubElement(g, qn("a:gsLst"))
        for pos, col, al in ((0, c1, a1), (100000, c2, a2)):
            stop = etree.SubElement(gs, qn("a:gs"), pos=str(pos))
            clr = etree.SubElement(stop, qn("a:srgbClr"), val=col.lstrip("#"))
            etree.SubElement(clr, qn("a:alpha"), val=str(int(al * 100000)))
        etree.SubElement(g, qn("a:lin"), ang=str(int(ang * 60000)), scaled="0")
    else:
        g = etree.Element(qn("a:solidFill"))
        clr = etree.SubElement(g, qn("a:srgbClr"), val=r.fill.lstrip("#"))
        if r.opacity < 1:
            etree.SubElement(clr, qn("a:alpha"), val=str(int(r.opacity * 100000)))
    # fill goes right after the geometry element
    geom = spPr.find(qn("a:prstGeom"))
    geom.addnext(g)


def add_rect(slide, r: Rect):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if r.radius else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(kind, e(r.x), e(r.y), e(r.w), e(r.h))
    sh.name = r.name
    strip_style(sh)
    if r.radius:
        sh.adjustments[0] = min(0.5, r.radius / max(1e-6, min(r.w, r.h)))
    fill_xml(sh, r)
    if r.line:
        sh.line.color.rgb = rgb(r.line)
        sh.line.width = Pt(r.line_w)
    else:
        sh.line.fill.background()
    sh.text_frame.text = ""


def add_ellipse(slide, o: Ellipse):
    sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, e(o.x), e(o.y), e(o.w), e(o.h))
    sh.name = o.name
    strip_style(sh)
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(o.fill)
    if o.line:
        sh.line.color.rgb = rgb(o.line)
        sh.line.width = Pt(o.line_w)
    else:
        sh.line.fill.background()


def add_line(slide, ln: Line):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, e(ln.x), e(ln.y), e(ln.x + ln.w), e(ln.y + ln.h))
    c.name = ln.name
    strip_style(c)
    c.line.color.rgb = rgb(ln.color)
    c.line.width = Pt(ln.weight)


def add_image(slide, im: Image, cache: Path):
    path, (pw, ph) = prepared(im, cache)
    pic = slide.shapes.add_picture(path, e(im.x), e(im.y), e(im.w), e(im.h))
    pic.name = im.name
    if im.alt:
        pic._element.nvPicPr.cNvPr.set("descr", im.alt)
    # crop to fill the box (like CSS object-fit: cover), keeping the focus point in view
    ri, rb = pw / ph, im.w / im.h
    fx, fy = im.focus
    if ri > rb:
        keep = rb / ri
        left = min(max(fx - keep / 2, 0), 1 - keep)
        pic.crop_left, pic.crop_right = left, 1 - keep - left
    elif ri < rb:
        keep = ri / rb
        top = min(max(fy - keep / 2, 0), 1 - keep)
        pic.crop_top, pic.crop_bottom = top, 1 - keep - top
    geom = pic._element.spPr.find(qn("a:prstGeom"))
    if im.shape == "circle":
        geom.set("prst", "ellipse")
    elif im.radius:
        geom.set("prst", "roundRect")
        av = geom.find(qn("a:avLst"))
        etree.SubElement(av, qn("a:gd"), name="adj", fmla=f"val {int(im.radius / min(im.w, im.h) * 100000)}")


def num_fmt(fmt: str, zero: bool = False) -> str:
    """'{prefix}{v:,.Nf}{suffix}' -> an Excel number format such as '"$"#,##0.0"%"'. A negative value gets its
    minus in front of the prefix, as svgchart.fmt() writes it. zero: an axis format that shows zero as "0"."""
    pre, rest = fmt.split("{v:", 1)
    spec, suf = rest.split("}", 1)
    d = int(spec.split(".")[1].rstrip("f")) if "." in spec else 0
    core = "#,##0" + ("." + "0" * d if d else "")
    pos = (f'"{pre}"' if pre else "") + core + (f'"{suf}"' if suf else "")
    return f"{pos};-{pos};0" if zero else pos


def manual_plot(chart, g: dict, x0: float, y0: float, x1: float, y1: float):
    """Pin the plot area (the bars and axes, without their labels) to the box the SVG uses."""
    pa = chart._chartSpace.find(".//" + qn("c:plotArea"))
    lay = pa.find(qn("c:layout"))
    if lay is None:
        lay = etree.Element(qn("c:layout"))
        pa.insert(0, lay)
    for ch_ in list(lay):
        lay.remove(ch_)
    ml = etree.SubElement(lay, qn("c:manualLayout"))
    for tag, val in (("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"), ("x", x0 / g["W"]),
                     ("y", y0 / g["H"]), ("w", (x1 - x0) / g["W"]), ("h", (y1 - y0) / g["H"])):
        etree.SubElement(ml, qn(f"c:{tag}")).set("val", f"{val:.5f}" if isinstance(val, float) else val)


NS_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"


def tx_pr(size: float, color: str, font: str, bold: bool = False, flat: bool = False) -> str:
    """A chart text's look. flat: never rotated (PowerPoint turns crowded category labels by 45 degrees)."""
    body = '<a:bodyPr rot="0" vert="horz"/>' if flat else "<a:bodyPr/>"
    return (f'<c:txPr xmlns:c="{NS_C}" xmlns:a="{A}">{body}<a:lstStyle/><a:p><a:pPr>'
            f'<a:defRPr sz="{round(size * 100)}" b="{1 if bold else 0}"><a:solidFill><a:srgbClr '
            f'val="{color.lstrip("#")}"/></a:solidFill><a:latin typeface="{font}"/></a:defRPr></a:pPr>'
            f'<a:endParaRPr lang="en-US"/></a:p></c:txPr>')


SHOW = ('<c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/>'
        '<c:showPercent val="0"/><c:showBubbleSize val="0"/>')


def value_labels(ser, ch: Chart, si: int, nf: str):
    """The series' value labels, point by point, as the SVG draws them (svgchart.labelled, label_style): every
    bar's, or only the highlighted bar's, the highlighted one bold."""
    n = len(ch.categories)
    shown = [ci for ci in range(n) if labelled(ch, si, ci)]
    if not shown:
        return
    pos = '<c:dLblPos val="outEnd"/>'
    plain_col, plain_w = label_style(ch, si, next((ci for ci in shown if not emphasised(ch, si, ci)), shown[0]))
    parts = []
    for ci in range(n):
        if ci not in shown:
            parts.append(f'<c:dLbl><c:idx val="{ci}"/><c:delete val="1"/></c:dLbl>')
        elif label_style(ch, si, ci) != (plain_col, plain_w):
            col, wt = label_style(ch, si, ci)
            parts.append(f'<c:dLbl><c:idx val="{ci}"/><c:numFmt formatCode="{escape_attr(nf)}" sourceLinked="0"/>'
                         f'<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
                         f'{tx_pr(ch.label_size, col, ch.font, wt >= 700)}{pos}{SHOW}</c:dLbl>')
    xml = (f'<c:dLbls xmlns:c="{NS_C}" xmlns:a="{A}">{"".join(parts)}'
           f'<c:numFmt formatCode="{escape_attr(nf)}" sourceLinked="0"/>'
           f'<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
           f'{tx_pr(ch.label_size, plain_col, ch.font, plain_w >= 700)}{pos}{SHOW}</c:dLbls>')
    el = etree.fromstring(xml)
    # in c:ser the labels come after the data points' formats and before the categories
    ser.find(qn("c:cat")).addprevious(el)


def escape_attr(s: str) -> str:
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def axis_look(ax, ch: Chart, size: float, color: str, flat: bool = False):
    """Replace an axis's text look (python-pptx can't stop the rotation)."""
    old = ax._element.find(qn("c:txPr"))
    if old is not None:
        ax._element.remove(old)
    el = etree.fromstring(tx_pr(size, color, ch.font, flat=flat))
    # c:txPr comes after c:spPr (or c:numFmt / c:tickLblPos) and before c:crossAx
    ax._element.find(qn("c:crossAx")).addprevious(el)


def set_child(ax, tag: str, val: str, before: tuple[str, ...]):
    """Set an axis child element, inserting it before the first of `before` that exists (schema order)."""
    el = ax._element.find(qn(tag))
    if el is None:
        el = etree.Element(qn(tag))
        nxt = next((ax._element.find(qn(b)) for b in before if ax._element.find(qn(b)) is not None), None)
        if nxt is not None:
            nxt.addprevious(el)
        else:
            ax._element.append(el)
    el.set("val", val)


def add_chart(slide, ch: Chart):
    g = geometry(ch)
    data = CategoryChartData()
    data.categories = ch.categories
    nf = num_fmt(ch.fmt)
    for se in ch.series:
        data.add_series(se.get("name", ""), se["values"], number_format=nf)
    kind = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
            "line": XL_CHART_TYPE.LINE_MARKERS, "donut": XL_CHART_TYPE.DOUGHNUT}[ch.kind]
    gf = slide.shapes.add_chart(kind, e(ch.x), e(ch.y), e(ch.w), e(ch.h), data)
    gf.name = ch.name
    chart = gf.chart
    chart.has_title = False
    chart.has_legend = False      # the layout draws the legend, the same in both files
    chart.font.name = ch.font
    chart.font.size = Pt(ch.label_size)
    chart.font.color.rgb = rgb(ch.muted)
    plot = chart.plots[0]
    if ch.kind == "donut":
        r = g["r"]
        manual_plot(chart, g, g["cx"] - r, g["cy"] - r, g["cx"] + r, g["cy"] + r)
    else:
        manual_plot(chart, g, g["x0"], g["y0"], g["x1"], g["y1"])
    if ch.kind in ("column", "bar"):
        plot.gap_width = round(g["gap"] * 100)
        plot.overlap = -round(g["inner"] * 100)
        if ch.kind == "bar":  # bars read top to bottom in the order given
            chart.category_axis.reverse_order = True
    plot.has_data_labels = False  # labels are set per series and point below
    last = len(ch.categories) - 1
    for i, se in enumerate(plot.series):
        col = ch.colors[i % len(ch.colors)]
        if ch.kind == "line":
            se.format.line.color.rgb = rgb(col)
            se.format.line.width = Pt(g["lw"][i])
            se.smooth = False
            se.marker.style = XL_MARKER_STYLE.NONE        # dots only at the ends
            dots = [(0, g["dots"][i][0], False), (last, g["dots"][i][1], g["halo"][i])]
            if g["noted"] and g["noted"][0] == i:
                dots.append((g["noted"][1], NOTE_DOT, True))
            for j, size, halo in sorted(dots):            # data points in index order, as PowerPoint writes them
                mk = se.points[j].marker
                mk.style = XL_MARKER_STYLE.CIRCLE
                mk.size = size
                mk.format.fill.solid()
                mk.format.fill.fore_color.rgb = rgb(col)
                if halo:
                    mk.format.line.color.rgb = rgb(ch.bg)
                    mk.format.line.width = Pt(HALO_W)
                else:
                    mk.format.line.fill.background()
            continue
        se.format.fill.solid()
        se.format.fill.fore_color.rgb = rgb(col)
        se.format.line.fill.background()
        if ch.point_colors:
            for j, pc in enumerate(ch.point_colors):
                pt = se.points[j]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = rgb(pc)
                if ch.kind == "donut":   # the gaps between slices: page-coloured borders, as the SVG draws them
                    pt.format.line.color.rgb = rgb(ch.bg)
                    pt.format.line.width = Pt(HALO_W)
        if ch.kind == "donut":
            se.format.line.color.rgb = rgb(ch.bg)
            se.format.line.width = Pt(HALO_W)
        else:
            value_labels(se._element, ch, i, nf)
    if ch.kind == "donut":
        dn = chart._chartSpace.find(".//" + qn("c:doughnutChart"))
        hole = dn.find(qn("c:holeSize"))
        if hole is None:
            hole = etree.SubElement(dn, qn("c:holeSize"))
        hole.set("val", str(round(g["hole"] * 100)))
        return
    va, ca = chart.value_axis, chart.category_axis
    va.minimum_scale, va.maximum_scale = g["lo"], g["hi"]
    ca.major_tick_mark = va.major_tick_mark = XL_TICK_MARK.NONE
    # the category axis crosses the value axis at zero: it is the baseline the bars stand on
    ca.format.line.color.rgb = rgb(ch.base or ch.muted)
    ca.format.line.width = Pt(BASE_W)
    axis_look(ca, ch, ch.label_size, ch.ink, flat=True)
    set_child(ca, "c:tickLblPos", "low", ("c:spPr", "c:txPr", "c:crossAx"))
    if g["skip"] > 1:
        set_child(ca, "c:tickLblSkip", str(g["skip"]), ("c:tickMarkSkip", "c:noMultiLvlLbl", "c:extLst"))
    if g["scale"]:
        va.major_unit = g["ticks"][1] - g["ticks"][0]
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = rgb(ch.grid)
        va.major_gridlines.format.line.width = Pt(GRID_W)
        va.format.line.fill.background()
        va.tick_labels.number_format = num_fmt(g["tick_fmt"], zero=True)
        va.tick_labels.number_format_is_linked = False
        axis_look(va, ch, ch.label_size, ch.muted)
    else:  # every bar carries its value: a scale would say it twice
        va.visible = False
        va.has_major_gridlines = False


def add_table(slide, tb: Table):
    nr, nc = len(tb.rows), len(tb.rows[0])
    gf = slide.shapes.add_table(nr, nc, e(tb.x), e(tb.y), e(tb.w), e(tb.row_h * nr))
    gf.name = tb.name
    t = gf.table
    tblPr = t._tbl.tblPr
    for attr in ("firstRow", "bandRow", "firstCol", "lastRow", "lastCol", "bandCol"):
        tblPr.set(attr, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # PowerPoint's "No Style, No Grid"
    for j, w in enumerate(tb.col_w):
        t.columns[j].width = e(w)
    for i in range(nr):
        t.rows[i].height = e(tb.row_h)
        for j in range(nc):
            cell = t.cell(i, j)
            st = tb.head if i == 0 else tb.cell
            cell.margin_left = cell.margin_right = Pt(8)
            cell.margin_top = cell.margin_bottom = Pt(2)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            if tb.highlight_col == j:
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(tb.highlight_fill)
            else:
                cell.fill.background()
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = ALIGN[tb.align[j]]
            r = p.add_run()
            r.text = tb.rows[i][j]
            r.font.name, r.font.size = st.family, Pt(st.size)
            r.font.bold = st.weight >= 700 or (j == 0 and i > 0 and False)
            r.font.color.rgb = rgb(st.color)
            tcPr = cell._tc.get_or_add_tcPr()
            for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
                ln = etree.SubElement(tcPr, qn(side), w=str(int(0.75 * EMU)) if side == "a:lnB" else "0")
                if side == "a:lnB":
                    sf = etree.SubElement(ln, qn("a:solidFill"))
                    etree.SubElement(sf, qn("a:srgbClr"), val=(tb.head.color if i == 0 else tb.line).lstrip("#"))
                else:
                    etree.SubElement(ln, qn("a:noFill"))
            # borders must precede the cell fill in tcPr
            fills = [x for x in tcPr if x.tag in (qn("a:solidFill"), qn("a:noFill"))]
            for f in fills:
                tcPr.remove(f)
                tcPr.append(f)


NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
NS_P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
NS_P159 = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"


def add_transition(slide, ms: int):
    """Morph, with a fade for viewers that don't have it (Google Slides, Keynote, Office before 2019). Shapes named
    "!!key" on both slides are paired; the rest crossfade. ms: motion.morph_ms(), longer for a longer move; spd is
    the nearest of PowerPoint's three old speeds, for readers that ignore p14:dur."""
    spd = "fast" if ms < 650 else "med" if ms < 900 else "slow"
    el = etree.fromstring(f"""<mc:AlternateContent xmlns:mc="{NS_MC}" xmlns:p="{NS_P}" xmlns:p14="{NS_P14}">
<mc:Choice xmlns:p159="{NS_P159}" Requires="p159"><p:transition spd="{spd}" p14:dur="{ms}">\
<p159:morph option="byObject"/></p:transition></mc:Choice>
<mc:Fallback><p:transition spd="{spd}"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>""")
    slide._element.find(qn("p:clrMapOvr")).addnext(el)   # order in p:sld: cSld, clrMapOvr, transition, timing


def anim(nid, tgt: str, attr: str, vals: list[tuple[int, str]]) -> str:
    """One property animated through keyframes (tm in thousandths of a percent of MOVE_MS, value), straight lines
    between them."""
    tav = "".join(f'<p:tav tm="{tm}"><p:val><p:strVal val="{v}"/></p:val></p:tav>' for tm, v in vals)
    return (f'<p:anim calcmode="lin" valueType="num"><p:cBhvr><p:cTn id="{nid()}" dur="{MOVE_MS}" fill="hold"/>{tgt}'
            f'<p:attrNameLst><p:attrName>{attr}</p:attrName></p:attrNameLst></p:cBhvr><p:tavLst>{tav}</p:tavLst></p:anim>')


def eased(attr: str, start: float, scale: bool = False) -> list[tuple[int, str]]:
    """motion.EASE_ARRIVE as PowerPoint keyframes: from attr + start (or attr * start) to attr itself."""
    out = []
    for tm, p in EASE_ARRIVE:
        if p >= 1:
            out.append((tm, f"#{attr}"))
        elif scale:
            out.append((tm, f"#{attr}*{start + (1 - start) * p:.5f}"))
        else:
            out.append((tm, f"#{attr}+{start * (1 - p):.5f}"))
    return out


# effect -> (PowerPoint preset, subtype): Fade, Float In, Float In by word, Faded Zoom from the object's centre
PRESETS = {"fade": (10, 0), "rise": (42, 0), "words": (42, 0), "zoom": (53, 16)}


def entrance(nid, spid: int, node: str, delay: int, fx: str, rise: float = 0.0, pct: int = 0) -> str:
    """PowerPoint's own entrances, so they stay editable in its animation pane. All fade in over FADE_MS, linear;
    "rise" (Float In) moves up `rise` (a share of the slide height) and "zoom" (Faded Zoom) grows from ZOOM_FROM,
    both over MOVE_MS on the keyframed ease-out; "words" is a Float In that iterates by word, `pct` apart (thousandths
    of a percent of the effect); "fade" (Fade) only fades."""
    tgt = f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>'
    preset, sub = PRESETS[fx]
    eff, vis = nid(), nid()
    it = f'<p:iterate type="wd"><p:tmPct val="{pct}"/></p:iterate>' if fx == "words" else ""
    head = f"""<p:par><p:cTn id="{eff}" presetID="{preset}" presetClass="entr" presetSubtype="{sub}" \
fill="hold" nodeType="{node}"><p:stCondLst><p:cond delay="{delay}"/></p:stCondLst>{it}<p:childTnLst>
<p:set><p:cBhvr><p:cTn id="{vis}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>{tgt}\
<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>
"""
    if fx == "zoom":
        body = anim(nid, tgt, "ppt_w", eased("ppt_w", ZOOM_FROM, True)) + anim(nid, tgt, "ppt_h", eased("ppt_h", ZOOM_FROM, True))
    elif fx in ("rise", "words"):
        body = (anim(nid, tgt, "ppt_x", [(0, "#ppt_x"), (100000, "#ppt_x")])
                + anim(nid, tgt, "ppt_y", eased("ppt_y", rise)))
    else:
        body = ""
    fade = f'<p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="{nid()}" dur="{FADE_MS}"/>{tgt}</p:cBhvr></p:animEffect>'
    return head + body + fade + "\n</p:childTnLst></p:cTn></p:par>"


# how: (preset, subtype, filter). Both name the side the wipe starts from: the subtype is what the Effect Options
# menu shows (4 From Bottom, 8 From Left), the filter is what PowerPoint draws. Checked in its video export:
# wipe(right) reveals a bar from its far end, so a bar growing out of its axis is wipe(left).
CHART_FX = {"up": (22, 4, "wipe(down)"), "right": (22, 8, "wipe(left)"), "fade": (10, 0, "fade")}


def chart_entrance(nid, spid: int, ch: Chart, node: str, delay: int) -> str:
    """PowerPoint's own chart build ("by category" or "by series"): the axes and gridlines first, then each
    category's bars (or each series' line) at motion.chart_delays(). One effect per step, all in one build group,
    so the animation pane shows it as a single chart animation the user can change."""
    bld, how, n = chart_build(ch)
    preset, sub, filt = CHART_FX[how]
    steps = [] if how == "fade" else [(0, '<a:chart seriesIdx="-3" categoryIdx="-3" bldStep="gridLegend"/>')]
    for i, d in enumerate(chart_delays(n)):
        steps.append((d, f'<a:chart seriesIdx="-4" categoryIdx="{i}" bldStep="category"/>' if bld == "category"
                      else f'<a:chart seriesIdx="{i}" categoryIdx="-4" bldStep="series"/>'))
    out = []
    for j, (d, el) in enumerate(steps):
        tgt = f'<p:tgtEl><p:spTgt spid="{spid}"><p:graphicEl>{el}</p:graphicEl></p:spTgt></p:tgtEl>'
        eff, vis, an = nid(), nid(), nid()
        out.append(f"""<p:par><p:cTn id="{eff}" presetID="{preset}" presetClass="entr" presetSubtype="{sub}" \
fill="hold" grpId="0" nodeType="{node if j == 0 else 'withEffect'}"><p:stCondLst><p:cond delay="{delay + d}"/>\
</p:stCondLst><p:childTnLst>
<p:set><p:cBhvr><p:cTn id="{vis}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>{tgt}\
<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>
<p:animEffect transition="in" filter="{filt}"><p:cBhvr><p:cTn id="{an}" dur="{BUILD_MS}" decel="100000"/>{tgt}\
</p:cBhvr></p:animEffect></p:childTnLst></p:cTn></p:par>""")
    return "".join(out)


def add_builds(slide, sl: Slide, spids: list[int], height: float = 540.0):
    """click: one click per group (a headline that rises by word, and its subtitle, play by themselves first).
    auto: the groups start by themselves at motion.starts(), once the transition has finished (PowerPoint's "With
    Previous" with a delay). Inside a group each part starts motion.follow() after the first."""
    ids = iter(range(3, 100_000))
    nid = lambda: next(ids)  # noqa: E731
    gs = groups(sl)
    clicks = []

    def par(conds: str, body) -> str:
        outer, inner = nid(), nid()
        return (f'<p:par><p:cTn id="{outer}" fill="hold"><p:stCondLst>{conds}</p:stCondLst><p:childTnLst>'
                f'<p:par><p:cTn id="{inner}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
                f'<p:childTnLst>{body()}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')

    fx = [effect_of(sl.layout, sh) for sh in sl.shapes]

    def one(k: int, node: str, delay: int) -> str:
        sh = sl.shapes[k]
        if isinstance(sh, Chart):
            return chart_entrance(nid, spids[k], sh, node, delay)
        rise = (word_rise(sh) if fx[k] == "words" else rise_of(sl, sh)) / height
        return entrance(nid, spids[k], node, delay + lag(sl, sh) + follow(sl, sh), fx[k], rise,
                        word_pct(sh) if fx[k] == "words" else 0)

    at = starts(sl)
    begin = '<p:cond delay="indefinite"/><p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond>'
    first = len(gs) if sl.motion != "click" else lead(sl)
    if first:
        clicks.append(par(begin, lambda: "".join(one(k, "withEffect", at[gi]) for gi in range(first) for k in gs[gi])))
    for g in gs[first:]:
        clicks.append(par('<p:cond delay="indefinite"/>', lambda g=g: "".join(
            one(k, "clickEffect" if j == 0 else "withEffect", 0) for j, k in enumerate(g))))
    # Charts that build by category need a build entry naming how, or PowerPoint can't resolve the targets.
    charts = [(spids[k], sl.shapes[k]) for g in gs for k in g if isinstance(sl.shapes[k], Chart)]
    bld = "".join(f'<p:bldGraphic spid="{sp}" grpId="0"><p:bldSub><a:bldChart bld="{chart_build(ch)[0]}" '
                  f'animBg="{0 if chart_build(ch)[1] == "fade" else 1}"/></p:bldSub></p:bldGraphic>'
                  for sp, ch in charts)
    el = etree.fromstring(f"""<p:timing xmlns:p="{NS_P}" xmlns:a="{A}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" \
nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq">\
<p:childTnLst>{"".join(clicks)}</p:childTnLst></p:cTn>
<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>
<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>
</p:seq></p:childTnLst></p:cTn></p:par></p:tnLst>{f"<p:bldLst>{bld}</p:bldLst>" if bld else ""}</p:timing>""")
    sld = slide._element
    anchor = sld.find(f"{{{NS_MC}}}AlternateContent")
    (anchor if anchor is not None else sld.find(qn("p:clrMapOvr"))).addnext(el)


def render(slides: list[Slide], theme: Theme, out: Path, cache: Path, title: str = "",
           size: tuple[float, float] = (960.0, 540.0)) -> Path:
    prs = Presentation()
    prs.slide_width, prs.slide_height = e(size[0]), e(size[1])
    set_theme(prs, theme)
    blank = prs.slide_layouts[6]
    for n, sl in enumerate(slides, 1):
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(sl.bg)
        spids = []
        for sh in sl.shapes:
            if isinstance(sh, Text):
                add_text(s, sh)
            elif isinstance(sh, Rect):
                add_rect(s, sh)
            elif isinstance(sh, Ellipse):
                add_ellipse(s, sh)
            elif isinstance(sh, Line):
                add_line(s, sh)
            elif isinstance(sh, Image):
                add_image(s, sh, cache)
            elif isinstance(sh, Chart):
                add_chart(s, sh)
            elif isinstance(sh, Table):
                add_table(s, sh)
            made = s.shapes[-1]
            if sh.key:
                made.name = "!!" + sh.key   # Morph pairs shapes across slides by a "!!" name
            spids.append(made.shape_id)
        if sl.motion != "none" and n > 1:
            add_transition(s, morph_ms(slides[n - 2], sl))
        if any(sh.step for sh in sl.shapes):
            add_builds(s, sl, spids, size[1])
        if sl.notes:
            s.notes_slide.notes_text_frame.text = sl.notes
    prs.core_properties.title = title
    prs.core_properties.author = ""
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out
