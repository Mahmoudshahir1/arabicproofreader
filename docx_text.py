"""Low-level helpers: list every paragraph of a DOCX and edit its text in place.

Offsets used by suggestions refer to the *logical text* of a paragraph: all <w:t>
elements in order, with tabs and line breaks represented by \\t and \\n.
Only <w:t> content is ever modified, so images, fields, fonts and run formatting
are untouched.

Scanned: body (including tables, nested tables, text boxes), headers, footers,
footnotes and endnotes.
"""
import copy
import itertools
from datetime import datetime, timezone

from lxml import etree
from docx.oxml.ns import qn

W_P = qn("w:p")
W_R = qn("w:r")
W_T = qn("w:t")
W_TAB = qn("w:tab")
W_BR = qn("w:br")
W_CR = qn("w:cr")
W_NBH = qn("w:noBreakHyphen")
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
W_RPR = qn("w:rPr")
W_INS = qn("w:ins")
W_DEL = qn("w:del")
W_DELTEXT = qn("w:delText")
W_ID = qn("w:id")
W_AUTHOR = qn("w:author")
W_DATE = qn("w:date")
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


# ---------------------------------------------------------------- text model
def text_map(p):
    """Return (text, owners). owners[i] = (w:t element, index) or None for virtual chars."""
    chars, owners = [], []

    def walk(el):
        for child in el:
            tag = child.tag
            if tag == W_P:          # nested paragraph (text box): handled on its own
                continue
            if tag == W_T:
                for i, ch in enumerate(child.text or ""):
                    chars.append(ch)
                    owners.append((child, i))
            elif el.tag == W_R and tag == W_TAB:
                chars.append("\t")
                owners.append(None)
            elif el.tag == W_R and tag in (W_BR, W_CR):
                chars.append("\n")
                owners.append(None)
            elif tag == W_NBH:
                chars.append("-")
                owners.append(None)
            else:
                walk(child)

    walk(p)
    return "".join(chars), owners


def text_of(p):
    return text_map(p)[0]


# ------------------------------------------------------- paragraph discovery
_NOTE_PARTS = (("/word/footnotes.xml", "Footnote"), ("/word/endnotes.xml", "Endnote"))
_NOTE_CACHE = {}


def _note_parts(document):
    pkg = document.part.package
    entry = _NOTE_CACHE.get(id(pkg))
    if entry and entry["pkg"] is pkg:
        return entry["parts"]
    parts = {}
    for part in pkg.iter_parts():
        name = str(part.partname)
        for partname, _label in _NOTE_PARTS:
            if name != partname:
                continue
            element = getattr(part, "element", None)
            if element is not None:
                parts[partname] = (part, element, False)
            else:
                try:
                    parts[partname] = (part, etree.fromstring(part.blob), True)
                except etree.XMLSyntaxError:
                    pass
    if len(_NOTE_CACHE) > 4:
        _NOTE_CACHE.clear()
    _NOTE_CACHE[id(pkg)] = {"pkg": pkg, "parts": parts}
    return parts


def _roots(document):
    roots = [("Body", document.element.body)]
    seen = set()
    for section in document.sections:
        for label, hf in (("Header", section.header), ("Header", section.first_page_header),
                          ("Header", section.even_page_header), ("Footer", section.footer),
                          ("Footer", section.first_page_footer), ("Footer", section.even_page_footer)):
            if hf.is_linked_to_previous:
                continue
            element = hf._element
            if id(element) in seen:
                continue
            seen.add(id(element))
            roots.append((label, element))
    parts = _note_parts(document)
    for partname, label in _NOTE_PARTS:
        if partname in parts:
            roots.append((label, parts[partname][1]))
    return roots


def iter_paragraphs(document):
    """List of (location label, w:p element) in a stable order."""
    out = []
    for label, root in _roots(document):
        for p in root.iter(W_P):
            if any(a.tag == MC_FALLBACK for a in p.iterancestors()):
                continue          # duplicate copy of a text box
            out.append((label, p))
    return out


def flush_parts(document):
    """Write back footnote/endnote parts that python-docx keeps as raw bytes."""
    for part, root, raw in _note_parts(document).values():
        if raw:
            part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


# ------------------------------------------------------------------- editing
def minimal_edit(original, replacement):
    """Trim the common prefix/suffix so that only the changed characters are touched."""
    n = min(len(original), len(replacement))
    i = 0
    while i < n and original[i] == replacement[i]:
        i += 1
    j = 0
    while j < n - i and original[-1 - j] == replacement[-1 - j]:
        j += 1
    return i, len(original) - j, replacement[i:len(replacement) - j]


def replace_range(p, start, end, replacement):
    """Replace text[start:end] with `replacement` (pure insertion when start == end)."""
    text, owners = text_map(p)
    if start < 0 or end > len(text) or start > end:
        raise ValueError("Suggestion range no longer matches the paragraph.")

    if start == end:                                   # insertion
        if start > 0 and owners[start - 1] is not None:
            node, idx = owners[start - 1]
            idx += 1
        elif start < len(text) and owners[start] is not None:
            node, idx = owners[start]
        else:
            raise ValueError("Cannot insert next to a tab or line break.")
        old = node.text or ""
        node.text = old[:idx] + replacement + old[idx:]
        node.set(XML_SPACE, "preserve")
        return

    cover = owners[start:end]
    if any(o is None for o in cover):
        raise ValueError("The range crosses a tab or line break.")
    first_node, first_idx = cover[0]
    deletions, order = {}, []
    for node, idx in cover:
        if node not in deletions:
            deletions[node] = set()
            order.append(node)
        deletions[node].add(idx)
    for node in order:
        old = node.text or ""
        new = []
        for i, ch in enumerate(old):
            if node is first_node and i == first_idx:
                new.append(replacement)
            if i in deletions[node]:
                continue
            new.append(ch)
        node.text = "".join(new)
        node.set(XML_SPACE, "preserve")


# ------------------------------------------------- tracked changes (Word "review" mode)
class RevisionInfo:
    """Author, date and a running id for w:ins / w:del elements."""

    def __init__(self, author="Arabic Proofreader", start_id=900000):
        self.author = author
        self.date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._ids = itertools.count(start_id)

    def mark(self, element):
        element.set(W_ID, str(next(self._ids)))
        element.set(W_AUTHOR, self.author)
        element.set(W_DATE, self.date)
        return element


def _isolate(t):
    """Make the run that holds w:t contain only that w:t (tabs/breaks/other content move to sibling runs)."""
    run = t.getparent()
    if run is None or run.tag != W_R:
        raise ValueError("The text is not inside a normal run.")
    kids = [c for c in run if c.tag != W_RPR]
    pos = kids.index(t)
    for group, before in ((kids[:pos], True), (kids[pos + 1:], False)):
        if not group:
            continue
        clone = copy.deepcopy(run)
        for c in list(clone):
            if c.tag != W_RPR:
                clone.remove(c)
        for c in group:
            run.remove(c)
            clone.append(c)
        if before:
            run.addprevious(clone)
        else:
            run.addnext(clone)
    return run


def _split_run(run, idx):
    """Split a run that holds one w:t at character idx; returns (left_run, right_run)."""
    t = next(c for c in run if c.tag == W_T)
    text = t.text or ""
    if idx <= 0 or idx >= len(text):
        raise ValueError("nothing to split")
    right = copy.deepcopy(run)
    rt = next(c for c in right if c.tag == W_T)
    t.text, rt.text = text[:idx], text[idx:]
    t.set(XML_SPACE, "preserve")
    rt.set(XML_SPACE, "preserve")
    run.addnext(right)
    return run, right


def _delete_segment(node, i0, i1, rev):
    """Mark characters [i0, i1] of w:t `node` as deleted. Returns the new w:del element."""
    run = _isolate(node)
    length = len(node.text or "")
    if i1 + 1 < length:
        run, _right = _split_run(run, i1 + 1)
    if i0 > 0:
        _left, run = _split_run(run, i0)
    del_el = rev.mark(etree.Element(W_DEL))
    run.addprevious(del_el)
    del_el.append(run)
    for t in [c for c in run if c.tag == W_T]:
        dt = etree.Element(W_DELTEXT)
        dt.text = t.text
        dt.set(XML_SPACE, "preserve")
        run.replace(t, dt)
    return del_el


def _inserted_run(template_run, text):
    run = etree.Element(W_R)
    if template_run is not None:
        rpr = template_run.find(W_RPR)
        if rpr is not None:
            run.append(copy.deepcopy(rpr))
    t = etree.SubElement(run, W_T)
    t.text = text
    t.set(XML_SPACE, "preserve")
    return run


def replace_range_tracked(p, start, end, replacement, rev):
    """Like replace_range, but records the change as Word tracked changes (deletion + insertion)."""
    text, owners = text_map(p)
    if start < 0 or end > len(text) or start > end:
        raise ValueError("Suggestion range no longer matches the paragraph.")
    ins_after = None
    template = None
    if start < end:
        cover = owners[start:end]
        if any(o is None for o in cover):
            raise ValueError("The range crosses a tab or line break.")
        groups, order = {}, []
        for node, idx in cover:
            if node not in groups:
                groups[node] = []
                order.append(node)
            groups[node].append(idx)
        template = order[-1].getparent()
        for node in order:                      # all different w:t nodes; segments are independent
            ins_after = _delete_segment(node, min(groups[node]), max(groups[node]), rev)
        if replacement:
            ins = rev.mark(etree.Element(W_INS))
            ins.append(_inserted_run(template, replacement))
            ins_after.addnext(ins)
        return
    # pure insertion
    if start > 0 and owners[start - 1] is not None:
        node, idx = owners[start - 1]
        idx += 1
        before = False
    elif start < len(text) and owners[start] is not None:
        node, idx = owners[start]
        before = True
    else:
        raise ValueError("Cannot insert next to a tab or line break.")
    run = _isolate(node)
    length = len(node.text or "")
    ins = rev.mark(etree.Element(W_INS))
    ins.append(_inserted_run(run, replacement))
    if 0 < idx < length:
        left, _right = _split_run(run, idx)
        left.addnext(ins)
    elif idx >= length:
        run.addnext(ins)
    else:
        run.addprevious(ins)
