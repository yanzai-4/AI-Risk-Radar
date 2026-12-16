"""Drawing helpers for the AI Risk Radar deck: text, boxes, arrows, pictures, code, tables."""

from __future__ import annotations

import re

from lxml import etree
from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

SANS = "Host Grotesk"
MONO = "JetBrains Mono"

INK = "1F3038"
MUTED = "5D6B72"
FAINT = "8A979E"
TEAL = "0D7480"
TEAL_SOFT = "86C5CC"
TEAL_PALE = "E2EEF0"
BORDER = "D5DDE1"
WHITE = "FFFFFF"
PAPER = "F7F9FA"
DARK = "07171F"
DARK_2 = "0D202A"
DARK_LINE = "22343D"
ON_DARK = "EEF2F8"
ON_DARK_MUTED = "9BA7BB"
MINT = "3FD0C0"
AMBER = "B25E09"
AMBER_PALE = "F6ECE0"

CODE = {
    "plain": "E6EDF5",
    "kw": "7EA6FF",
    "name": "8FDC7A",
    "str": "F3C64F",
    "doc": "8A979E",
    "com": "3FD0C0",
    "dec": "3FD0C0",
    "num": "FF8A80",
}

ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
ANCHOR = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}

_TOKEN = re.compile(
    r'(?P<doc>""".*?""")'
    r"|(?P<com>#.*$)"
    r'|(?P<str>"[^"]*"|\'[^\']*\')'
    r"|(?P<dec>@[\w.]+)"
    r"|(?P<name>(?<=\bdef )\w+|(?<=\bclass )\w+)"
    r"|(?P<kw>\b(?:class|def|return|if|else|for|in|not|with|raise|try|except|import|from|lambda"
    r"|assert|None|True|False|self)\b)"
    r"|(?P<num>\b\d[\d_]*\b)"
)


def rgb(value: str) -> RGBColor:
    """Return a python-pptx color from a hex string."""
    return RGBColor.from_string(value)


def P(*runs, **opts) -> dict:  # noqa: N802
    """Build one paragraph from runs (str or (text, opts)) plus paragraph options."""
    return {"runs": runs, **opts}


def R(text: str, **opts) -> tuple[str, dict]:  # noqa: N802
    """Build one run with its own font options."""
    return (text, opts)


def fill_text(
    tf,
    paras,
    *,
    size=14,
    color=INK,
    bold=False,
    font=SANS,
    align="l",
    anchor="t",
    line=1.15,
    after=0,
    spc=None,
    wrap=True,
    margin=0.0,
) -> None:
    """Write paragraphs into a text frame."""
    tf.word_wrap = wrap
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = ANCHOR[anchor]
    if isinstance(paras, (str, dict)):
        paras = [paras]
    for i, item in enumerate(paras):
        d = item if isinstance(item, dict) else {"runs": (item,)}
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = ALIGN[d.get("align", align)]
        para.line_spacing = d.get("line", line)
        para.space_after = Pt(d.get("after", after))
        para.space_before = Pt(d.get("before", 0))
        for r in d["runs"]:
            t, o = (r, {}) if isinstance(r, str) else r
            run = para.add_run()
            run.text = t
            f = run.font
            f.name = o.get("font", d.get("font", font))
            f.size = Pt(o.get("size", d.get("size", size)))
            f.bold = o.get("bold", d.get("bold", bold))
            f.italic = o.get("italic", d.get("italic", False))
            f.color.rgb = rgb(o.get("color", d.get("color", color)))
            s = o.get("spc", d.get("spc", spc))
            if s:
                run._r.get_or_add_rPr().set("spc", str(s))


def text(slide, x, y, w, h, paras, **opts):
    """Add a text box at inch coordinates."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    fill_text(tb.text_frame, paras, **opts)
    return tb


def _style(shape, fill, line, lw, dash) -> None:
    """Apply fill, outline and no shadow to a shape."""
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(fill)
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = rgb(line)
        shape.line.width = Pt(lw)
        if dash:
            shape.line.dash_style = MSO_LINE.DASH
    shape.shadow.inherit = False


def box(
    slide,
    x,
    y,
    w,
    h,
    *,
    fill=WHITE,
    line=BORDER,
    lw=1.0,
    radius=0.1,
    dash=False,
    paras=None,
    **topts,
):
    """Add a rectangle (rounded when radius > 0), optionally with centered text inside."""
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    _style(s, fill, line, lw, dash)
    if paras is not None:
        topts.setdefault("anchor", "m")
        topts.setdefault("align", "c")
        fill_text(s.text_frame, paras, **topts)
    return s


def pill(
    slide,
    x,
    y,
    w,
    h,
    label,
    *,
    fill=TEAL_PALE,
    line=None,
    color=TEAL,
    size=10.5,
    font=MONO,
    bold=False,
):
    """Add a fully rounded label."""
    return box(
        slide,
        x,
        y,
        w,
        h,
        fill=fill,
        line=line,
        radius=h / 2,
        paras=label,
        size=size,
        color=color,
        font=font,
        bold=bold,
    )


def dot(
    slide, x, y, d, *, fill=TEAL, line=None, lw=1.0, label=None, color=WHITE, size=12, font=SANS
):
    """Add a circle, optionally with a centered label (a numbered badge)."""
    s = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    _style(s, fill, line, lw, False)
    if label is not None:
        fill_text(
            s.text_frame, label, size=size, color=color, bold=True, font=font, align="c", anchor="m"
        )
    return s


def arrow(slide, x1, y1, x2, y2, *, color=MUTED, lw=1.25, head=True, dash=False):
    """Add a straight connector, with an arrow head at the end by default."""
    c = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(lw)
    if dash:
        c.line.dash_style = MSO_LINE.DASH
    if head:
        ln = c.line._get_or_add_ln()
        tail = etree.SubElement(ln, qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
    c.shadow.inherit = False
    return c


def hline(slide, x, y, w, *, color=BORDER, lw=0.75):
    """Add a thin horizontal rule."""
    return arrow(slide, x, y, x + w, y, color=color, lw=lw, head=False)


def pic(slide, path, x, y, w, h, *, radius=0.1, line=None, lw=1.0, ax=0.5, ay=0.5):
    """Add a picture that covers its box (cropped, never stretched), with rounded corners."""
    with Image.open(path) as im:
        iw, ih = im.size
    p = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    box_ar, img_ar = w / h, iw / ih
    if img_ar > box_ar:
        cut = 1 - box_ar / img_ar
        p.crop_left, p.crop_right = cut * ax, cut * (1 - ax)
    else:
        cut = 1 - img_ar / box_ar
        p.crop_top, p.crop_bottom = cut * ay, cut * (1 - ay)
    if radius:
        geom = p._element.spPr.find(qn("a:prstGeom"))
        geom.set("prst", "roundRect")
        av = geom.find(qn("a:avLst"))
        if av is None:
            av = etree.SubElement(geom, qn("a:avLst"))
        gd = etree.SubElement(av, qn("a:gd"))
        gd.set("name", "adj")
        gd.set("fmla", f"val {int(min(0.5, radius / min(w, h)) * 100000)}")
    if line:
        p.line.color.rgb = rgb(line)
        p.line.width = Pt(lw)
    return p


def pic_fit(slide, path, x, y, w, h, *, trim=(0.0, 0.0, 0.0, 0.0)):
    """Add a whole picture scaled to fit its box, centered; trim cuts (left, top, right, bottom)."""
    with Image.open(path) as im:
        iw, ih = im.size
    left, top, right, bottom = trim
    ar = iw * (1 - left - right) / (ih * (1 - top - bottom))
    pw, ph = (w, w / ar) if ar > w / h else (h * ar, h)
    p = slide.shapes.add_picture(
        str(path), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph)
    )
    p.crop_left, p.crop_top, p.crop_right, p.crop_bottom = left, top, right, bottom
    return p


def set_background(slide, path) -> None:
    """Use an image as the slide background."""
    _, rid = slide.part.get_or_add_image_part(str(path))
    c_sld = slide._element.cSld
    bg = etree.Element(qn("p:bg"))
    bg_pr = etree.SubElement(bg, qn("p:bgPr"))
    blip_fill = etree.SubElement(bg_pr, qn("a:blipFill"))
    blip_fill.set("dpi", "0")
    blip_fill.set("rotWithShape", "1")
    blip = etree.SubElement(blip_fill, qn("a:blip"))
    blip.set(qn("r:embed"), rid)
    stretch = etree.SubElement(blip_fill, qn("a:stretch"))
    etree.SubElement(stretch, qn("a:fillRect"))
    etree.SubElement(bg_pr, qn("a:effectLst"))
    c_sld.insert(0, bg)


def highlight(line_text: str) -> dict:
    """Return one code line as a paragraph of colored runs."""
    runs, pos = [], 0
    for m in _TOKEN.finditer(line_text):
        if m.start() > pos:
            runs.append(R(line_text[pos : m.start()], color=CODE["plain"]))
        kind = m.lastgroup
        runs.append(R(m.group(), color=CODE[kind], italic=kind == "doc"))
        pos = m.end()
    if pos < len(line_text):
        runs.append(R(line_text[pos:], color=CODE["plain"]))
    return P(*(runs or [R(" ", color=CODE["plain"])]))


CODE_SIZE = 10
CODE_PITCH = 1.45  # line pitch as a multiple of the font size
CODE_HEAD = 0.62
CODE_PAD = 0.28
CODE_FOOT = 0.26
CODE_SPARE = 4  # characters kept free on the widest line


def code_height(n_lines: int, size: float = CODE_SIZE) -> float:
    """Return the height in inches of a code block with n lines."""
    return CODE_HEAD + n_lines * size * CODE_PITCH / 72 + CODE_FOOT


def code(slide, x, y, w, h, filename, source: str, *, size=CODE_SIZE):
    """Add a dark code block as one group: header, then one fixed-position text box per line."""
    lines = source.strip("\n").split("\n")
    widest = max(len(line) for line in lines)
    room = int((w - 2 * CODE_PAD) / (size * 0.6 / 72)) - CODE_SPARE
    if widest > room:
        raise ValueError(f"{filename}: code line of {widest} chars exceeds {room}")
    need = code_height(len(lines), size)
    if need > h + 0.01:
        raise ValueError(f"{filename}: {len(lines)} code lines need {need:.2f} in")
    group = slide.shapes.add_group_shape()
    box(group, x, y, w, h, fill=DARK, line=None, radius=0.14)
    text(
        group,
        x + CODE_PAD,
        y + 0.2,
        w - 2 * CODE_PAD,
        0.22,
        filename,
        size=9,
        color=ON_DARK_MUTED,
        font=MONO,
    )
    hline(group, x + CODE_PAD, y + 0.5, w - 2 * CODE_PAD, color=DARK_LINE)
    pitch = size * CODE_PITCH / 72
    for i, line in enumerate(lines):
        if line.strip():
            text(
                group,
                x + CODE_PAD,
                y + CODE_HEAD + i * pitch,
                w - 2 * CODE_PAD,
                pitch,
                highlight(line),
                size=size,
                font=MONO,
                line=1.0,
                anchor="m",
                wrap=False,
            )
    return group


def table(slide, x, y, widths, rows, *, row_h=0.29, size=10.5, bold_last=False, dim_rows=()):
    """Add a small grid table; the first row is the header."""
    cy = y
    for r, row in enumerate(rows):
        cx = x
        for c, (cell, w) in enumerate(zip(row, widths, strict=True)):
            head = r == 0
            strong = head or (bold_last and c == len(row) - 1)
            box(
                slide,
                cx,
                cy,
                w,
                row_h,
                fill=TEAL_PALE if head else WHITE,
                line=BORDER,
                lw=0.75,
                radius=0,
                paras=cell,
                size=size,
                bold=strong,
                align="l",
                margin=0.09,
                color=TEAL if head else (FAINT if r in dim_rows else INK),
            )
            cx += w
        cy += row_h
