"""Applies the Arabic interface to windows: translates texts, shapes them for Tk 8.6 and mirrors the layout
(right-to-left). Also provides message-box / file-dialog wrappers that translate their texts.

Original English texts are remembered on each widget, so switching language back and forth is lossless.
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog as _fd
from tkinter import messagebox as _mb
from tkinter import ttk

import arabic_display as ad

_ui = lambda s: s          # replaced by Localizer.install()


def set_ui(fn):
    global _ui
    _ui = fn


class _Box:
    def showinfo(self, title, message, **kw):
        return _mb.showinfo(_ui(title), _ui(message), **kw)

    def showerror(self, title, message, **kw):
        return _mb.showerror(_ui(title), _ui(message), **kw)

    def showwarning(self, title, message, **kw):
        return _mb.showwarning(_ui(title), _ui(message), **kw)

    def askyesno(self, title, message, **kw):
        return _mb.askyesno(_ui(title), _ui(message), **kw)


class _FileDialogs:
    @staticmethod
    def _fix(kw):
        if "title" in kw:
            kw["title"] = _ui(kw["title"])
        if "filetypes" in kw:
            kw["filetypes"] = [(_ui(name), pattern) for name, pattern in kw["filetypes"]]
        return kw

    def askopenfilename(self, **kw):
        return _fd.askopenfilename(**self._fix(kw))

    def asksaveasfilename(self, **kw):
        return _fd.asksaveasfilename(**self._fix(kw))


messagebox = _Box()
filedialog = _FileDialogs()

_SWAP = {"left": "right", "right": "left", "w": "e", "e": "w", "nw": "ne", "ne": "nw", "sw": "se", "se": "sw"}


def _swap_sticky(sticky):
    return "".join(_SWAP.get(c, c) for c in str(sticky))


class Localizer:
    def __init__(self, translator, shape_menus=lambda: False):
        self.t = translator
        self.shape_menus = shape_menus
        self._rev = None

    # ------------------------------------------------------------- text
    @property
    def arabic(self):
        return self.t.arabic

    def tr(self, text):
        return self.t.tr(text)

    def ui(self, text):
        """Text for a Tk widget: translated and (for Arabic) joined/reordered."""
        if not text:
            return text
        out = self.t.tr(text) if self.t.arabic else text
        if not ad.ENABLED or not ad.has_arabic(out):
            return out
        return ad.visual(out, "R" if out != text else None)     # translated text is right-to-left

    def menu_text(self, text):
        if not self.t.arabic or not text:
            return text
        out = self.t.tr(text)
        return self.ui(text) if self.shape_menus() else out

    def untr(self, shown):
        """Give the English key back for a text produced by ui() (used by comboboxes)."""
        if self._rev is None:
            from i18n import STATIC
            self._rev = {}
            for key in STATIC:
                self._rev[self.ui(key)] = key
                self._rev[self.t.tr(key)] = key
        return self._rev.get(shown, shown)

    def reset_cache(self):
        self._rev = None

    def install(self):
        set_ui(self.ui)

    # ------------------------------------------------------ translating
    def apply(self, widget):
        """Translate `widget` and everything inside it."""
        self._one(widget)
        for child in widget.winfo_children():
            self.apply(child)

    @staticmethod
    def _store(widget):
        if not hasattr(widget, "_en"):
            widget._en = {}
        return widget._en

    def _one(self, w):
        en = self._store(w)
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            orig = en.setdefault("title", w.title())
            w.title(self.ui(orig))
            try:
                menu_name = w.cget("menu")
            except tk.TclError:
                menu_name = ""
            if menu_name:
                self._menu(w.nametowidget(menu_name))
        if isinstance(w, (tk.Text, tk.Canvas, tk.Entry, ttk.Entry, ttk.Combobox, tk.Listbox, tk.Frame)) or \
                getattr(w, "_dynamic", False):
            if isinstance(w, ttk.Treeview):
                pass
            else:
                return
        if isinstance(w, ttk.Treeview):
            heads = en.setdefault("headings", {})
            for col in w["columns"]:
                orig = heads.setdefault(col, w.heading(col)["text"])
                w.heading(col, text=self.ui(orig))
            return
        if isinstance(w, ttk.Notebook):
            tabs = en.setdefault("tabs", {})
            for tab in w.tabs():
                orig = tabs.setdefault(tab, w.tab(tab, "text"))
                w.tab(tab, text=self.ui(orig))
            return
        try:
            keys = w.keys()
            if "text" in keys and not ("textvariable" in keys and str(w.cget("textvariable"))):
                orig = en.setdefault("text", w.cget("text"))
                wrap0 = en.setdefault("wraplength", int(str(w.cget("wraplength")) or 0) if "wraplength" in keys else 0)
                just0 = en.setdefault("justify", str(w.cget("justify")) if "justify" in keys else "left")
                out = self.t.tr(orig) if self.t.arabic else orig
                if wrap0 and self.t.arabic and ad.ENABLED and ad.has_arabic(out) and out != orig:
                    # Tk would wrap the already-reversed text in the wrong order: wrap it ourselves
                    font = tkfont.Font(root=w, font=str(w.cget("font")) or "TkDefaultFont")
                    lines = ad.wrap_logical(out, wrap0, lambda s: font.measure(ad.visual(s, "R")))
                    w.configure(text="\n".join(ad.visual(line, "R") for line, _off in lines), wraplength=0,
                                justify="right")
                else:
                    w.configure(text=self.ui(orig))
                    if "wraplength" in keys:
                        w.configure(wraplength=wrap0)
                    if "justify" in keys:
                        w.configure(justify=just0)
        except tk.TclError:
            pass

    def _menu(self, menu):
        en = self._store(menu)
        last = menu.index("end")
        if last is None:
            return
        for i in range(last + 1):
            kind = menu.type(i)
            if kind in ("separator", "tearoff"):
                continue
            orig = en.setdefault(i, menu.entrycget(i, "label"))
            menu.entryconfigure(i, label=self.menu_text(orig))
            if kind == "cascade":
                self._menu(menu.nametowidget(menu.entrycget(i, "menu")))

    # --------------------------------------------------------- mirroring
    def mirror(self, widget, on):
        """Mirror the layout inside `widget` (pack sides, grid columns, paned windows, table columns)."""
        on = bool(on)
        self._mirror_container(widget, on)
        for child in widget.winfo_children():
            self.mirror(child, on)

    def _mirror_container(self, w, on):
        if getattr(w, "_mir", False) == on:
            return
        children = w.winfo_children()
        grid_children = [c for c in children if c.winfo_manager() == "grid"]
        for c in children:
            if c.winfo_manager() == "pack":
                info = dict(c.pack_info())
                info["in_"] = info.pop("in", w)
                info["side"] = _SWAP.get(str(info.get("side")), info.get("side"))
                info["anchor"] = _SWAP.get(str(info.get("anchor")), info.get("anchor"))
                c.pack_configure(**info)
        if grid_children:
            ncols = w.grid_size()[0]
            confs = {col: w.grid_columnconfigure(col) for col in range(ncols)}
            for c in grid_children:
                info = c.grid_info()
                col, span = int(info["column"]), int(info["columnspan"])
                c.grid_configure(column=ncols - col - span, sticky=_swap_sticky(info.get("sticky", "")))
            for col, conf in confs.items():
                target = ncols - 1 - col
                w.grid_columnconfigure(target, weight=int(conf.get("weight", 0)), minsize=int(conf.get("minsize", 0)))
        if isinstance(w, ttk.Panedwindow):
            panes = [w.nametowidget(p) for p in w.panes()]
            weights = [w.pane(p, "weight") for p in panes]
            for p in panes:
                w.forget(p)
            for p, weight in zip(reversed(panes), reversed(weights)):
                w.add(p, weight=weight)
        if isinstance(w, ttk.Treeview):
            cols = tuple(w["columns"])
            w.configure(displaycolumns=tuple(reversed(cols)) if on else cols)
        for c in children:
            try:
                if "anchor" in c.keys() and not isinstance(c, (tk.Canvas, tk.Text)):
                    a = str(c.cget("anchor"))
                    if a in _SWAP:
                        c.configure(anchor=_SWAP[a])
            except tk.TclError:
                pass
        w._mir = on
