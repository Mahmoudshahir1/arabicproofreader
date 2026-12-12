"""Document view: shows the .docx roughly as Word's Print Layout would, with your suggestions highlighted.

  Original            the document as it is, suggestions highlighted (yellow pending, green accepted)
  After accepted      the document as it would be after your accepted changes
Click a highlighted word to select its suggestion in the main window; selecting a suggestion there scrolls here.
Arabic is joined and ordered by arabic_display, so right-to-left paragraphs look like they do in Word.

Pages: the document is first cut into A4-sized pages by estimating line heights; only the pages near the
scroll position are really drawn (a 150-page report would otherwise exceed what Tk can display).
Not a full layout engine: no images and no exact line spacing, so page breaks differ from Word's.
"""
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import arabic_display as ad
from docx_view import Style, TableModel

PAGE_PX = 794                      # A4 width at 96 dpi
PAGE_H_PX = 1123                   # A4 height
MARGIN_PX = 76
GAP_PX = 18
STATUS_BG = {"pending": "#fff2a8", "accepted": "#c3ecc3", "rejected": "#e4e4e4"}


class _Fonts:
    def __init__(self, master, base_family):
        self.master = master
        self.base = base_family
        self.cache = {}
        self.families = set(tkfont.families(master))

    def family_for(self, style):
        if style.font and style.font in self.families:
            return style.font
        return self.base

    def get(self, style, zoom):
        px = max(6, int(round(style.size * 96 / 72 * zoom)))
        key = (self.family_for(style), px, style.bold, style.italic, style.underline, style.strike)
        font = self.cache.get(key)
        if font is None:
            font = tkfont.Font(root=self.master, family=key[0], size=-px, weight="bold" if style.bold else "normal",
                               slant="italic" if style.italic else "roman", underline=style.underline,
                               overstrike=style.strike)
            self.cache[key] = font
        return font, key


class _Page:
    __slots__ = ("blocks", "y", "h", "frame", "item", "rect", "sids")

    def __init__(self):
        self.blocks = []
        self.y = 0
        self.h = 0
        self.frame = None
        self.item = None
        self.rect = None
        self.sids = set()


class DocumentView(tk.Toplevel):
    def __init__(self, master, model, suggestions_provider, on_select, font_family="Tahoma", title="Document view",
                 localize=None, ui=None):
        super().__init__(master)
        self.title(title)
        self.geometry("980x780+40+40")
        self.minsize(700, 500)
        self.model = model
        self.get_suggestions = suggestions_provider
        self.on_select = on_select
        self.fonts = _Fonts(self, font_family)
        self.mode = tk.StringVar(value="original")
        self.highlight = tk.BooleanVar(value=True)
        self.zoom = 1.0
        self.locations = {}          # suggestion id -> (widget, tag)  (only for pages that are drawn)
        self._tags = set()
        self._job = None
        self._cancel = 0
        self._by_para = {}
        self._para_page = {}
        self._pages = []
        self._ready = False
        self._pending_focus = None
        self._visible_job = None
        self._ls_cache = {}
        self._mcache = {}
        self._page_w = int(PAGE_PX)
        self._total_h = 1
        self.ui = ui or (lambda s: s)
        self._build()
        if localize:
            localize(self)
        self.refresh()

    # ------------------------------------------------------------------- UI
    def _build(self):
        bar = ttk.Frame(self, padding=(8, 6))
        bar.pack(fill="x")
        ttk.Label(bar, text="Show:").pack(side="left")
        ttk.Radiobutton(bar, text="Original", variable=self.mode, value="original",
                        command=self.refresh).pack(side="left", padx=(6, 2))
        ttk.Radiobutton(bar, text="After accepted changes", variable=self.mode, value="after",
                        command=self.refresh).pack(side="left", padx=2)
        ttk.Checkbutton(bar, text="Highlight suggestions", variable=self.highlight,
                        command=self.refresh).pack(side="left", padx=14)
        ttk.Button(bar, text="+", width=3, command=lambda: self._zoom(1.15)).pack(side="right")
        self.zoom_label = ttk.Label(bar, text="100%", width=6, anchor="center")
        self.zoom_label._dynamic = True
        self.zoom_label.pack(side="right")
        ttk.Button(bar, text="−", width=3, command=lambda: self._zoom(1 / 1.15)).pack(side="right")
        ttk.Label(bar, text="Zoom:").pack(side="right", padx=(0, 4))
        legend = ttk.Frame(self, padding=(8, 0, 8, 4))
        legend.pack(fill="x")
        for text, color in (("Pending", STATUS_BG["pending"]), ("Accepted", STATUS_BG["accepted"]),
                            ("Rejected", STATUS_BG["rejected"])):
            tk.Label(legend, text=f" {text} ", bg=color, font=("TkDefaultFont", 9)).pack(side="left", padx=(0, 6))
        self.progress = ttk.Label(legend, text="")
        self.progress._dynamic = True
        self.progress.pack(side="right")

        outer = tk.Frame(self, bg="#7f8c97")
        outer.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(outer, bg="#7f8c97", highlightthickness=0)
        self._scroll = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self._scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))
        self.bind("<Control-plus>", lambda _e: self._zoom(1.15))
        self.bind("<Control-minus>", lambda _e: self._zoom(1 / 1.15))
        self.bind("<Prior>", lambda _e: self.canvas.yview_scroll(-1, "pages"))
        self.bind("<Next>", lambda _e: self.canvas.yview_scroll(1, "pages"))

    def _wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 40), "units")
        return "break"

    def _on_scroll(self, first, last):
        self._scroll.set(first, last)
        self._schedule_visible()

    def _on_resize(self, _event=None):
        x = self.canvas.winfo_width() / 2
        for p in self._pages:
            if p.rect is not None:
                self.canvas.coords(p.rect, x - self._page_w / 2, p.y, x + self._page_w / 2, p.y + p.h)
            if p.item is not None:
                self.canvas.coords(p.item, x, p.y)
        self._schedule_visible()

    def _zoom(self, factor):
        self.zoom = max(0.5, min(2.5, self.zoom * factor))
        self.zoom_label.config(text=f"{int(round(self.zoom * 100))}%")
        self.refresh()

    # ------------------------------------------------- pagination (estimate)
    def refresh(self, _event=None):
        """Re-cut the document into pages (estimate only) and draw the pages in view."""
        self._cancel += 1
        token = self._cancel
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        self._clear_pages()
        self._tags = set()
        self.locations = {}
        self._by_para = {}
        self._para_page = {}
        self._ready = False
        for s in self.get_suggestions():
            self._by_para.setdefault(s.paragraph_index, []).append(s)
        self._page_w = int(PAGE_PX * self.zoom)
        self._margin = int(MARGIN_PX * self.zoom)
        self._text_w = self._page_w - 2 * self._margin
        self._limit = int((PAGE_H_PX - 2 * MARGIN_PX) * self.zoom)
        queue = []
        for label, blocks in (("Header", self.model.header), (None, self.model.body),
                              ("Footer", self.model.footer), ("Notes", self.model.notes)):
            if blocks and label:
                queue.append(("label", label))
            queue.extend(("block", b) for b in blocks)
        self._queue = queue
        self._pos = 0
        self._cur = _Page()
        self._cur_h = 0
        self._pages = [self._cur]
        self._job = self.after(1, lambda: self._estimate_step(token))

    def _clear_pages(self):
        for p in self._pages:
            if p.frame is not None:
                p.frame.destroy()
        self.canvas.delete("all")
        self._pages = []

    def _estimate_step(self, token):
        if token != self._cancel:
            return
        end = min(self._pos + 80, len(self._queue))
        for kind, item in self._queue[self._pos:end]:
            if kind == "label":
                h = int(24 * self.zoom)
            else:
                h = self._estimate_block(item, self._text_w)
            self._cur.blocks.append((kind, item))
            self._cur_h += h
            if self._cur_h >= self._limit:
                self._cur.h = max(int(PAGE_H_PX * self.zoom), self._cur_h + 2 * self._margin)
                self._cur = _Page()
                self._cur_h = 0
                self._pages.append(self._cur)
        self._pos = end
        if self._pos < len(self._queue):
            self.progress.config(text=self.ui(f"Drawing… {int(100 * self._pos / len(self._queue))}%"))
            self._job = self.after(1, lambda: self._estimate_step(token))
        else:
            self.progress.config(text="")
            self._cur.h = max(int(PAGE_H_PX * self.zoom), self._cur_h + 2 * self._margin)
            if not self._cur.blocks and len(self._pages) > 1:
                self._pages.pop()
            self._job = None
            self._lay_out()

    def _estimate_block(self, block, width):
        if isinstance(block, TableModel):
            cols = max(len(block.col_widths), 1)
            total = float(sum(block.col_widths) or 1)
            widths = [max(40, int(width * w / total)) for w in block.col_widths] or [width]
            total_h = 6
            for row in block.rows:
                row_h, col = 0, 0
                for cell in row:
                    span = max(1, min(cell.span, cols - col))
                    px = sum(widths[col:col + span]) or width
                    if cell.vmerge != "continue":
                        row_h = max(row_h, sum(self._estimate_block(b, max(40, px - 12)) for b in cell.blocks) + 12)
                    col += span
                total_h += row_h
            return total_h
        self._para_page.setdefault(block.index, len(self._pages) - 1)
        geo = self._geometry(block, width)
        return len(geo["lines"]) * geo["line_h"] + geo["before"] + geo["after"]

    def _lay_out(self):
        y = 20
        for p in self._pages:
            p.y = y
            y += p.h + GAP_PX
        self._total_h = max(y, 1)
        self._ready = True
        self.canvas.configure(scrollregion=(0, 0, 1, self._total_h))
        x = self.canvas.winfo_width() / 2
        for p in self._pages:
            p.rect = self.canvas.create_rectangle(x - self._page_w / 2, p.y, x + self._page_w / 2, p.y + p.h,
                                                  fill="white", outline="#555")
        self._schedule_visible()
        if self._pending_focus is not None:
            sid, self._pending_focus = self._pending_focus, None
            self.after(50, lambda: self.focus_suggestion(sid))

    # -------------------------------------------------------- drawing pages
    def _schedule_visible(self):
        if not self._ready:
            return
        if self._visible_job:
            self.after_cancel(self._visible_job)
        self._visible_job = self.after(30, self._update_visible)

    def _update_visible(self):
        self._visible_job = None
        if not self._ready:
            return
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        buffer = PAGE_H_PX * self.zoom
        drawn = 0
        for i, p in enumerate(self._pages):
            near = p.y + p.h >= top - buffer and p.y <= bottom + buffer
            if near and p.frame is None:
                self._draw_page(i)
                drawn += 1
                if drawn >= 3:                      # keep the window responsive; the next pass continues
                    self._schedule_visible()
                    break
            elif p.frame is not None and not (p.y + p.h >= top - 3 * buffer and p.y <= bottom + 3 * buffer):
                self._drop_page(p)

    def _drop_page(self, page):
        for sid in page.sids:
            self.locations.pop(sid, None)
        page.sids = set()
        if page.item is not None:
            self.canvas.delete(page.item)
            page.item = None
        if page.frame is not None:
            page.frame.destroy()
            page.frame = None

    def _draw_page(self, index):
        page = self._pages[index]
        frame = tk.Frame(self.canvas, bg="white", width=self._page_w, height=page.h)
        frame.pack_propagate(False)
        text = self._new_text(frame, self._page_w, 8, padx=self._margin)
        text.pack(fill="both", expand=True)
        text.configure(state="normal")
        before = set(self.locations)
        for kind, item in page.blocks:
            if kind == "label":
                self._caption(text, item)
            else:
                self._block(text, item, self._text_w)
        text.configure(state="disabled")
        page.frame = frame
        page.sids = set(self.locations) - before
        x = self.canvas.winfo_width() / 2
        page.item = self.canvas.create_window(x, page.y, window=frame, anchor="n", width=self._page_w,
                                              height=page.h)

    def _caption(self, text, label):
        self._tag(text, "caption", foreground="#7a7a7a", font=(self.fonts.base, max(7, int(8 * self.zoom)), "italic"),
                  spacing1=int(10 * self.zoom), spacing3=int(2 * self.zoom))
        text.insert("end", f"— {self.ui(label)} —\n", "caption")

    def _new_text(self, parent, width_px, pad, padx=None):
        text = tk.Text(parent, wrap="none", width=1, height=1, relief="flat", borderwidth=0, bg="white",
                       highlightthickness=0, cursor="arrow", padx=pad if padx is None else padx, pady=pad,
                       spacing1=0, spacing3=0, takefocus=0)
        cw = tkfont.Font(root=text, font=text.cget("font")).measure("0") or 8
        padx_px = pad if padx is None else padx
        text.configure(width=max(1, (width_px - 2 * padx_px) // cw))
        text.bind("<MouseWheel>", self._wheel)
        text.bind("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
        text.bind("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))
        return text

    @staticmethod
    def _fit_height(widget):
        """Make a Text widget exactly as tall as its content (used inside table cells)."""
        try:
            line = tkfont.Font(root=widget, font=widget.cget("font")).metrics("linespace") or 16
            pad = 2 * int(str(widget.cget("pady")))
            previous, stable = -1, 0
            for _ in range(400):
                widget.update_idletasks()
                ypx = widget.count("1.0", "end", "ypixels")
                ypx = ypx[0] if isinstance(ypx, tuple) else (ypx or 0)
                stable = stable + 1 if ypx == previous else 0
                previous = ypx
                if stable >= 3:
                    break
            widget.configure(height=max(1, int((previous + pad) / line) + 1))
        except tk.TclError:
            pass

    def _tag(self, widget, name, **cfg):
        key = (str(widget), name)
        if key not in self._tags:
            widget.tag_configure(name, **cfg)
            self._tags.add(key)
        return name

    # ---- blocks
    def _block(self, widget, block, width):
        if isinstance(block, TableModel):
            self._table(widget, block, width)
        else:
            self._paragraph(widget, block, width)

    def _compose(self, pm):
        text, styles = pm.text, pm.styles
        sugs = sorted(self._by_para.get(pm.index, []), key=lambda s: s.start)
        mode, highlight = self.mode.get(), self.highlight.get()
        spans = []
        if mode == "original":
            if highlight:
                spans = [(s.start, s.end, s.status.lower(), s.id) for s in sugs]
            return text, styles, spans
        out, out_styles, pos, n = [], [], 0, 0
        default = styles[0] if styles else Style()
        for s in sugs:
            chunk = text[pos:s.start]
            out.append(chunk)
            out_styles += styles[pos:s.start]
            n += len(chunk)
            if s.status == "Accepted":
                rep = s.replacement
                st = styles[s.start] if s.start < len(styles) else default
                out.append(rep)
                out_styles += [st] * len(rep)
                if highlight:
                    spans.append((n, n + len(rep), "accepted", s.id))
                n += len(rep)
            else:
                orig = text[s.start:s.end]
                out.append(orig)
                out_styles += styles[s.start:s.end]
                if highlight and s.status == "Pending":
                    spans.append((n, n + len(orig), "pending", s.id))
                n += len(orig)
            pos = s.end
        out.append(text[pos:])
        out_styles += styles[pos:]
        return "".join(out), out_styles, spans

    def _geometry(self, pm, width):
        """Everything needed to draw (or just measure) one paragraph."""
        text, styles, spans = self._compose(pm)
        if pm.bullet and text and not text[:1].isdigit():
            text, styles = "• " + text, [styles[0] if styles else Style()] * 2 + styles
            spans = [(a + 2, b + 2, t, i) for a, b, t, i in spans]
        rtl = pm.rtl if pm.rtl is not None else _first_strong_rtl(text)
        base = "R" if rtl else "L"
        align = pm.align
        if align == "center":
            justify = "center"
        elif align == "both":
            justify = "right" if rtl else "left"
        elif align in ("start", "end"):
            justify = "right" if (align == "start") == rtl else "left"
        else:
            justify = "right" if rtl else "left"
        start_px = int(pm.start_indent * self.zoom)
        end_px = int(pm.end_indent * self.zoom)
        avail = max(60, width - start_px - end_px)
        lm, rm = (end_px, start_px) if rtl else (start_px, end_px)
        first_lm = lm + (int(pm.first_line * self.zoom) if not rtl else 0)
        cache = {}

        def style_font(i):
            st = styles[i] if i < len(styles) else Style()
            if st not in cache:
                cache[st] = self.fonts.get(st, self.zoom)
            return cache[st]

        lines = self._wrap(text, styles, avail, base, style_font) or [("", 0)]
        used = set(styles) or {Style()}
        biggest = max(self._linespace(st) for st in used)
        return {"text": text, "styles": styles, "spans": spans, "base": base, "justify": justify, "lm": lm, "rm": rm,
                "first_lm": first_lm, "lines": lines, "before": int(pm.before * self.zoom),
                "after": int(pm.after * self.zoom), "line_h": biggest}

    def _paragraph(self, widget, pm, width):
        geo = self._geometry(pm, width)
        lines, styles, spans = geo["lines"], geo["styles"], geo["spans"]
        base, justify, lm, rm = geo["base"], geo["justify"], geo["lm"], geo["rm"]
        if pm.page_break_before:
            self._rule(widget)
        for li, (line, off) in enumerate(lines):
            last = li == len(lines) - 1
            base_lm = geo["first_lm"] if li == 0 else lm
            sp1 = geo["before"] if li == 0 else 0
            sp3 = geo["after"] if last else 0
            if not line:
                widget.insert("end", "\n", self._ptag(widget, base_lm, sp1, sp3))
                continue
            vis, mapping = ad.visual_with_map(line, base) if ad.ENABLED else (line, [(i,) for i in range(len(line))])
            groups = self._groups(vis, mapping, off, styles, spans)
            line_px = 0
            for (st, _t, _s), ch in groups:
                font, fkey = self.fonts.get(st, self.zoom)
                k = (fkey, "v" + "".join(ch))
                w = self._mcache.get(k)
                if w is None:
                    w = self._mcache[k] = font.measure("".join(ch))
                line_px += w
            if justify == "right":
                margin = max(base_lm, width - rm - line_px)
            elif justify == "center":
                margin = int(lm + max(0, (width - lm - rm - line_px) / 2))
            else:
                margin = base_lm
            self._emit_groups(widget, groups, self._ptag(widget, int(margin), sp1, sp3))
        if pm.page_break_after:
            self._rule(widget)

    def _linespace(self, style):
        font, key = self.fonts.get(style, self.zoom)
        if key not in self._ls_cache:
            self._ls_cache[key] = font.metrics("linespace")
        return self._ls_cache[key]

    def _ptag(self, widget, margin, sp1, sp3):
        name = f"pm{margin // 2 * 2}_{sp1}_{sp3}"
        key = (str(widget), name)
        if key not in self._tags:
            widget.tag_configure(name, justify="left", lmargin1=margin, lmargin2=margin, spacing1=sp1, spacing3=sp3)
            try:
                widget.tag_configure(name, lmargincolor="white")
            except tk.TclError:
                pass
            self._tags.add(key)
        return name

    def _width(self, fontkey, font, piece):
        """Pixel width of a piece of text in a font; every distinct piece is measured only once."""
        k = (fontkey, piece)
        w = self._mcache.get(k)
        if w is None:
            w = self._mcache[k] = font.measure(ad.visual(piece) if ad.ENABLED else piece)
        return w

    def _wrap(self, text, styles, width, base, style_font):
        lines = []
        last = max(len(styles) - 1, 0)
        for para_start, para in _split_lines(text):
            words = [(m.start(), m.group(0)) for m in re.finditer(r"\S+", para)]
            if not words:
                lines.append(("", para_start))
                continue

            def piece(a, b):
                font, key = style_font(min(para_start + a, last))
                return self._width(key, font, para[a:b])

            cur_start = words[0][0]
            cur_end = cur_start + len(words[0][1])
            cur_w = piece(cur_start, cur_end)
            for pos, word in words[1:]:
                add = piece(cur_end, pos) + piece(pos, pos + len(word))
                if cur_w + add <= width:
                    cur_end = pos + len(word)
                    cur_w += add
                else:
                    lines.append((para[cur_start:cur_end], para_start + cur_start))
                    cur_start, cur_end = pos, pos + len(word)
                    cur_w = piece(cur_start, cur_end)
            lines.append((para[cur_start:cur_end], para_start + cur_start))
        return lines

    @staticmethod
    def _groups(vis, mapping, off, styles, spans):
        def hl_at(logical):
            for a, b, tag, sid in spans:
                if a <= logical < b:
                    return tag, sid
            return None, None

        groups, default = [], Style()
        for ch, src in zip(vis, mapping):
            logical = off + min(src)
            st = styles[min(logical, len(styles) - 1)] if styles else default
            tag, sid = hl_at(logical)
            ident = (st, tag, sid)
            if groups and groups[-1][0] == ident:
                groups[-1][1].append(ch)
            else:
                groups.append([ident, [ch]])
        return groups

    def _emit_groups(self, widget, groups, ptag):
        for (st, tag, sid), chars in groups:
            font, fkey = self.fonts.get(st, self.zoom)
            fname = "f%x_%s_%s" % (hash(fkey) & 0xffffffff, st.color or "", st.background or "")
            cfg = dict(font=font)
            if st.color:
                cfg["foreground"] = st.color
            if st.background:
                cfg["background"] = st.background
            self._tag(widget, fname, **cfg)
            tags = [ptag, fname]
            if tag:
                hname = "h_" + tag
                self._tag(widget, hname, background=STATUS_BG[tag])
                widget.tag_raise(hname)
                tags.append(hname)
                sname = f"sug{sid}"
                if (str(widget), sname) not in self._tags:
                    widget.tag_configure(sname)
                    widget.tag_bind(sname, "<Button-1>", lambda _e, i=sid: self.on_select(i))
                    widget.tag_bind(sname, "<Enter>", lambda _e, w=widget: w.configure(cursor="hand2"))
                    widget.tag_bind(sname, "<Leave>", lambda _e, w=widget: w.configure(cursor="arrow"))
                    self._tags.add((str(widget), sname))
                tags.append(sname)
                self.locations.setdefault(sid, (widget, sname))
            widget.insert("end", "".join(chars), tuple(tags))
        widget.insert("end", "\n", ptag)

    def _rule(self, widget):
        self._tag(widget, "rule", background="#cfd6dc", spacing1=6, spacing3=6, font=(self.fonts.base, 2))
        widget.insert("end", " " * 400 + "\n", "rule")

    # ---- tables
    def _table(self, widget, table, width):
        frame = tk.Frame(widget, bg="#333")
        cols = max(len(table.col_widths), 1)
        total = float(sum(table.col_widths) or 1)
        widths = [max(40, int(width * w / total)) for w in table.col_widths] or [width]
        placement = {c: i for i, c in enumerate(reversed(range(cols)) if table.rtl else range(cols))}
        for c, px in enumerate(widths):
            frame.grid_columnconfigure(placement[c], minsize=px)
        for r, row in enumerate(table.rows):
            col = 0
            for cell in row:
                span = max(1, min(cell.span, cols - col))
                if cell.vmerge == "continue":
                    col += span
                    continue
                rowspan = 1
                if cell.vmerge == "restart":
                    nxt = r + 1
                    while nxt < len(table.rows) and self._continues(table.rows[nxt], col):
                        rowspan += 1
                        nxt += 1
                cell_px = sum(widths[col:col + span])
                grid_cols = [placement[c] for c in range(col, col + span)]
                self._cell(frame, r, min(grid_cols), len(grid_cols), rowspan, cell, cell_px)
                col += span
        widget.window_create("end", window=frame, padx=0, pady=2)
        widget.insert("end", "\n")

    @staticmethod
    def _continues(row, col):
        pos = 0
        for other in row:
            if pos == col and other.vmerge == "continue":
                return True
            pos += other.span
        return False

    def _cell(self, frame, row, col, colspan, rowspan, cell, px):
        text = self._new_text(frame, px, 4)
        text.configure(highlightthickness=1, highlightbackground="#444")
        text.grid(row=row, column=col, columnspan=colspan, rowspan=rowspan, sticky="nsew")
        text.configure(state="normal")
        for block in cell.blocks:
            self._block(text, block, max(40, px - 12))
        text.configure(state="disabled")
        self._fit_height(text)

    # ---------------------------------------------------------------- focus
    def focus_suggestion(self, sid):
        """Scroll to the suggestion and flash it."""
        if not self._ready:
            self._pending_focus = sid
            return
        suggestion = next((s for s in self._by_para_flat() if s.id == sid), None)
        if suggestion is None:
            return
        index = self._para_page.get(suggestion.paragraph_index)
        if index is None or index >= len(self._pages):
            return
        page = self._pages[index]
        if page.frame is None:
            self.canvas.yview_moveto(max(0.0, (page.y - 20) / self._total_h))
            self.update_idletasks()
            self._update_visible()
        loc = self.locations.get(sid)
        if not loc:
            self.canvas.yview_moveto(max(0.0, (page.y - 20) / self._total_h))
            return
        widget, tag = loc
        ranges = widget.tag_ranges(tag)
        if not ranges:
            return
        self.update_idletasks()
        try:
            bbox = widget.bbox(ranges[0])
            y_in = bbox[1] if bbox else 0
            abs_y = widget.winfo_rooty() + y_in - page.frame.winfo_rooty() + page.y
            self.canvas.yview_moveto(max(0.0, (abs_y - self.canvas.winfo_height() / 3) / self._total_h))
        except tk.TclError:
            pass
        widget.tag_configure("flash", background="#ff9f43")
        widget.tag_raise("flash")
        widget.tag_add("flash", ranges[0], ranges[1])
        self.after(900, lambda: self._unflash(widget))

    def _by_para_flat(self):
        for items in self._by_para.values():
            yield from items

    @staticmethod
    def _unflash(widget):
        try:
            widget.tag_remove("flash", "1.0", "end")
        except tk.TclError:
            pass


def _first_strong_rtl(text):
    for ch in text:
        if ad.is_rtl_letter(ch):
            return True
        if ch.isalpha():
            return False
    return False


def _split_lines(text):
    pos = 0
    for part in text.split("\n"):
        yield pos, part
        pos += len(part) + 1
