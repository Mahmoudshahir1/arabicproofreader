"""Reads a .docx into a light-weight 'page model' that the Document view can draw (like Word's Print Layout,
without pagination): paragraphs with run formatting, alignment, right-to-left direction and indents, tables
(including merged cells and right-to-left tables), headers, footers and footnotes.

Every paragraph keeps the same index as in word_reader/word_exporter, so suggestions line up with the view.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from docx_text import W_P, W_R, W_T, iter_paragraphs, text_map

W_TBL = qn("w:tbl")
W_TR = qn("w:tr")
W_TC = qn("w:tc")
W_SDT = qn("w:sdt")
W_SDTCONTENT = qn("w:sdtContent")
W_PPR = qn("w:pPr")
W_RPR = qn("w:rPr")

HIGHLIGHT = {"yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff",
             "blue": "#0000ff", "red": "#ff0000", "darkBlue": "#00008b", "darkCyan": "#008b8b",
             "darkGreen": "#006400", "darkMagenta": "#8b008b", "darkRed": "#8b0000",
             "darkYellow": "#808000", "darkGray": "#a9a9a9", "lightGray": "#d3d3d3", "black": "#000000"}
HEADING_SIZES = {"Title": 24, "Heading1": 16, "Heading2": 14, "Heading3": 13, "Heading4": 12, "Heading5": 12}


@dataclass(frozen=True)
class Style:
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    size: float = 11.0
    color: Optional[str] = None
    background: Optional[str] = None
    font: Optional[str] = None


@dataclass
class ParaModel:
    index: int
    text: str
    styles: List[Style]
    align: str = "start"            # start | end | center | both   (start = right in RTL paragraphs)
    rtl: Optional[bool] = None      # None = decide from the text
    start_indent: int = 0           # px
    end_indent: int = 0
    first_line: int = 0
    before: int = 0
    after: int = 0
    bullet: bool = False
    page_break_before: bool = False
    page_break_after: bool = False
    kind: str = "p"


@dataclass
class CellModel:
    blocks: list = field(default_factory=list)
    span: int = 1
    vmerge: Optional[str] = None     # "restart" | "continue" | None


@dataclass
class TableModel:
    rows: list = field(default_factory=list)       # list of list[CellModel]
    col_widths: list = field(default_factory=list)  # relative widths
    rtl: bool = False
    kind: str = "table"


@dataclass
class DocModel:
    header: list = field(default_factory=list)
    body: list = field(default_factory=list)
    footer: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    paragraph_count: int = 0


# ----------------------------------------------------------------- helpers
def _val(el, default=None):
    return el.get(qn("w:val")) if el is not None else default


def _on(el):
    """Toggle properties such as w:b: present and not explicitly off."""
    if el is None:
        return False
    return _val(el, "true") not in ("0", "false", "off", "none")


def _twips_px(twips):
    return int(round(int(twips) / 20 * 96 / 72))        # twips -> points -> pixels at 96 dpi


def _num(el, name):
    try:
        return int(el.get(qn(name)))
    except (TypeError, ValueError):
        return 0


def run_style(run, base_size, base_bold, base_italic):
    rpr = run.find(W_RPR)
    if rpr is None:
        return Style(bold=base_bold, italic=base_italic, size=base_size)
    bold = _on(rpr.find(qn("w:b"))) or _on(rpr.find(qn("w:bCs")))
    italic = _on(rpr.find(qn("w:i"))) or _on(rpr.find(qn("w:iCs")))
    if rpr.find(qn("w:b")) is not None and not _on(rpr.find(qn("w:b"))):
        bold = False
    underline = rpr.find(qn("w:u")) is not None and _val(rpr.find(qn("w:u")), "single") != "none"
    strike = _on(rpr.find(qn("w:strike")))
    size = base_size
    for tag in ("w:sz", "w:szCs"):
        el = rpr.find(qn(tag))
        if el is not None and _val(el):
            try:
                size = int(_val(el)) / 2
                break
            except ValueError:
                pass
    color = _val(rpr.find(qn("w:color")))
    color = f"#{color}" if color and color != "auto" and len(color) == 6 else None
    shading = rpr.find(qn("w:shd"))
    background = None
    hl = _val(rpr.find(qn("w:highlight")))
    if hl in HIGHLIGHT:
        background = HIGHLIGHT[hl]
    elif shading is not None and (_val(shading, "") or "").lower() != "auto":
        fill = shading.get(qn("w:fill"))
        if fill and fill != "auto" and len(fill) == 6:
            background = f"#{fill}"
    fonts = rpr.find(qn("w:rFonts"))
    font = None
    if fonts is not None:
        font = fonts.get(qn("w:cs")) or fonts.get(qn("w:ascii")) or fonts.get(qn("w:hAnsi"))
    return Style(bold or base_bold, italic or base_italic, underline, strike, size, color, background, font)


# ------------------------------------------------------------ the builder
class _Builder:
    def __init__(self, document):
        self.document = document
        self.pairs = iter_paragraphs(document)
        self.index = {p: i for i, (_label, p) in enumerate(self.pairs)}
        self._style_cache = {}

    def _style_defaults(self, p):
        """(heading size, bold, italic) from the paragraph style chain."""
        try:
            style = Paragraph(p, self.document).style
        except Exception:
            return None, False, False
        size, bold, italic = None, False, False
        name = (style.style_id if style is not None else "") or ""
        if name in HEADING_SIZES:
            size, bold = HEADING_SIZES[name], True
        cur = style
        depth = 0
        while cur is not None and depth < 8:
            font = getattr(cur, "font", None)
            if font is not None:
                if size is None and font.size is not None:
                    size = font.size.pt
                bold = bold or bool(font.bold)
                italic = italic or bool(font.italic)
            cur = cur.base_style
            depth += 1
        return size, bold, italic

    def paragraph(self, p):
        index = self.index.get(p, -1)
        text, owners = text_map(p)
        d_size, d_bold, d_italic = self._style_defaults(p)
        base_size = d_size or 11.0
        styles = []
        last = Style(bold=d_bold, italic=d_italic, size=base_size)
        page_break_after = False
        for owner in owners:
            if owner is None:
                styles.append(last)
                continue
            node = owner[0]
            run = node.getparent()
            key = id(run)
            st = self._style_cache.get(key)
            if st is None:
                st = run_style(run, base_size, d_bold, d_italic)
                self._style_cache[key] = st
            styles.append(st)
            last = st
        for br in p.iter(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                page_break_after = True
        model = ParaModel(index, text, styles, page_break_after=page_break_after)
        ppr = p.find(W_PPR)
        if ppr is not None:
            rtl = ppr.find(qn("w:bidi")) is not None and _on(ppr.find(qn("w:bidi")))
            model.rtl = True if rtl else None
            jc = _val(ppr.find(qn("w:jc")), "")
            # Word swaps left/right in right-to-left paragraphs, so "left" means "start"
            if jc in ("left", "start"):
                model.align = "start"
            elif jc in ("right", "end"):
                model.align = "end"
            elif jc == "center":
                model.align = "center"
            elif jc in ("both", "distribute", "justify"):
                model.align = "both"
            ind = ppr.find(qn("w:ind"))
            if ind is not None:
                start = ind.get(qn("w:start")) or ind.get(qn("w:left"))
                end = ind.get(qn("w:end")) or ind.get(qn("w:right"))
                model.start_indent = _twips_px(start) if start else 0
                model.end_indent = _twips_px(end) if end else 0
                if ind.get(qn("w:firstLine")):
                    model.first_line = _twips_px(ind.get(qn("w:firstLine")))
                elif ind.get(qn("w:hanging")):
                    model.first_line = -_twips_px(ind.get(qn("w:hanging")))
            sp = ppr.find(qn("w:spacing"))
            if sp is not None:
                model.before = _twips_px(sp.get(qn("w:before"))) if sp.get(qn("w:before")) else 0
                model.after = _twips_px(sp.get(qn("w:after"))) if sp.get(qn("w:after")) else 0
            model.bullet = ppr.find(qn("w:numPr")) is not None
            model.page_break_before = ppr.find(qn("w:pageBreakBefore")) is not None
        return model

    def table(self, tbl):
        model = TableModel()
        tblpr = tbl.find(qn("w:tblPr"))
        model.rtl = tblpr is not None and tblpr.find(qn("w:bidiVisual")) is not None
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            model.col_widths = [max(_num(c, "w:w"), 1) for c in grid.findall(qn("w:gridCol"))]
        for tr in tbl.findall(W_TR):
            row = []
            for tc in tr.findall(W_TC):
                cell = CellModel()
                tcpr = tc.find(qn("w:tcPr"))
                if tcpr is not None:
                    span = tcpr.find(qn("w:gridSpan"))
                    cell.span = max(_num(span, "w:val"), 1) if span is not None else 1
                    vm = tcpr.find(qn("w:vMerge"))
                    if vm is not None:
                        cell.vmerge = "restart" if _val(vm) == "restart" else "continue"
                cell.blocks = self.blocks(tc)
                row.append(cell)
            model.rows.append(row)
        if not model.col_widths and model.rows:
            model.col_widths = [1] * max(sum(c.span for c in r) for r in model.rows)
        return model

    def blocks(self, container):
        out = []
        for child in container:
            tag = child.tag
            if tag == W_P:
                out.append(self.paragraph(child))
            elif tag == W_TBL:
                out.append(self.table(child))
            elif tag == W_SDT:
                content = child.find(W_SDTCONTENT)
                if content is not None:
                    out.extend(self.blocks(content))
        return out


def build_model(document):
    """DocModel for a python-docx Document."""
    b = _Builder(document)
    model = DocModel(paragraph_count=len(b.pairs))
    model.body = b.blocks(document.element.body)
    seen = set()
    for section in document.sections:
        for target, items in ((model.header, (section.header, section.first_page_header, section.even_page_header)),
                              (model.footer, (section.footer, section.first_page_footer, section.even_page_footer))):
            for part in items:
                if part.is_linked_to_previous:
                    continue
                element = part._element
                if id(element) in seen:
                    continue
                seen.add(id(element))
                target.extend(b.blocks(element))
    for label, p in b.pairs:
        if label in ("Footnote", "Endnote"):
            pm = b.paragraph(p)
            if pm.text.strip():
                model.notes.append(pm)
    return model


def paragraph_models(model):
    """Every ParaModel in the model (used by tests and the renderer)."""
    out = []

    def walk(blocks):
        for blk in blocks:
            if isinstance(blk, TableModel):
                for row in blk.rows:
                    for cell in row:
                        walk(cell.blocks)
            else:
                out.append(blk)

    for part in (model.header, model.body, model.footer, model.notes):
        walk(part)
    return out
