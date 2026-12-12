"""A one-line text box that shows and edits Arabic correctly (joined letters, right-to-left).

Tk 8.6's own Entry draws Arabic letter by letter, left to right. This widget keeps the real (logical) text in
a StringVar and draws the visual form, translating keys, caret and mouse clicks between the two.
Works like an Entry: textvariable, get(), typing, Backspace/Delete, Left/Right, Home/End, Ctrl+A/C/X/V,
mouse click and drag selection.
"""
import tkinter as tk

import arabic_display as ad


class ArabicEntry(tk.Text):
    def __init__(self, master, textvariable, font=None, width=30, **kw):
        super().__init__(master, height=1, width=width, wrap="none", undo=False, font=font, padx=4, pady=3,
                         relief="solid", borderwidth=1, highlightthickness=1, takefocus=True,
                         insertwidth=2, **kw)
        self.var = textvariable
        self.logical = str(self.var.get())
        self.cursor = len(self.logical)
        self.anchor = None            # selection anchor (logical)
        self.sel = None               # (start, end) logical, or None
        self._mapping = []
        self._rtl = []
        self._updating = False
        self.tag_configure("rtl", justify="right")
        self.tag_configure("ltr", justify="left")
        self.tag_configure("selected", background="#3875d7", foreground="white")
        # remove Tk's built-in editing so that only our key handling runs
        self.bindtags((str(self), str(self.winfo_toplevel()), "all"))
        self.bind("<Key>", self._on_key)
        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<Control-a>", self._select_all)
        self.bind("<Control-c>", self._copy)
        self.bind("<Control-x>", self._cut)
        self.bind("<Control-v>", self._paste)
        self.bind("<FocusIn>", lambda _e: self._place_caret())
        self.var.trace_add("write", self._on_var)
        self._render()

    # ------------------------------------------------------------ public
    def get(self, *_args):
        return self.logical

    def refresh(self):
        self._render()

    # ------------------------------------------------------------ drawing
    def _shape(self):
        if ad.ENABLED and ad.has_arabic(self.logical):
            vis, mapping = ad.visual_with_map(self.logical)
        else:
            vis, mapping = self.logical, [(i,) for i in range(len(self.logical))]
        return vis, mapping

    def _base_rtl(self):
        for ch in self.logical:
            if ad.is_rtl_letter(ch):
                return True
            if ch.isalpha():
                return False
        return True

    def _render(self):
        vis, mapping = self._shape()
        self._mapping = mapping
        self._rtl = [ad.is_rtl_letter(c) or (not c.isalnum() and self._base_rtl() and not c.isascii())
                     for c in vis]
        self.configure(state="normal")
        super().delete("1.0", "end")
        super().insert("1.0", vis)
        self.tag_remove("rtl", "1.0", "end")
        self.tag_add("rtl" if self._base_rtl() else "ltr", "1.0", "end")
        self.tag_remove("selected", "1.0", "end")
        if self.sel and self.sel[0] != self.sel[1]:
            a, b = self.sel
            for i, src in enumerate(mapping):
                if any(a <= s < b for s in src):
                    self.tag_add("selected", f"1.{i}", f"1.{i + 1}")
        self._place_caret()

    def _visual_index(self, logical_char):
        for i, src in enumerate(self._mapping):
            if logical_char in src:
                return i
        return None

    def _place_caret(self):
        n = len(self._mapping)
        if n == 0:
            idx = 0
        elif self.cursor <= 0:
            v = self._visual_index(0)
            idx = n if self._base_rtl() else 0
            if v is not None and not self._base_rtl():
                idx = v
        elif self.cursor >= len(self.logical):
            v = self._visual_index(len(self.logical) - 1)
            idx = 0 if self._base_rtl() else n
            if v is not None:
                idx = v if self._rtl[v] else v + 1
        else:
            v = self._visual_index(self.cursor - 1)
            idx = n if v is None else (v if self._rtl[v] else v + 1)
        self.mark_set("insert", f"1.{max(0, min(idx, n))}")
        self.see("insert")

    # ------------------------------------------------------------ editing
    def _commit(self):
        self._updating = True
        try:
            self.var.set(self.logical)
        finally:
            self._updating = False
        self._render()

    def _on_var(self, *_):
        if self._updating:
            return
        new = str(self.var.get())
        if new != self.logical:
            self.logical = new
            self.cursor = len(new)
            self.sel = None
            self._render()

    def _replace_selection(self, text=""):
        if self.sel and self.sel[0] != self.sel[1]:
            a, b = sorted(self.sel)
            self.logical = self.logical[:a] + text + self.logical[b:]
            self.cursor = a + len(text)
            self.sel = None
        else:
            self.logical = self.logical[:self.cursor] + text + self.logical[self.cursor:]
            self.cursor += len(text)
        self.anchor = None

    def _on_key(self, event):
        key, state = event.keysym, event.state
        ctrl = bool(state & 0x4)
        rtl = self._base_rtl()
        if ctrl and key.lower() in ("a", "c", "x", "v"):
            return None                       # handled by the dedicated bindings
        if key in ("Tab", "ISO_Left_Tab", "Escape"):
            return None
        if key == "BackSpace":
            if self.sel and self.sel[0] != self.sel[1]:
                self._replace_selection("")
            elif self.cursor > 0:
                self.logical = self.logical[:self.cursor - 1] + self.logical[self.cursor:]
                self.cursor -= 1
            self._commit()
        elif key == "Delete":
            if self.sel and self.sel[0] != self.sel[1]:
                self._replace_selection("")
            elif self.cursor < len(self.logical):
                self.logical = self.logical[:self.cursor] + self.logical[self.cursor + 1:]
            self._commit()
        elif key in ("Left", "Right"):
            forward = (key == "Left") if rtl else (key == "Right")     # RTL: Left moves toward the text end
            self.cursor = max(0, min(len(self.logical), self.cursor + (1 if forward else -1)))
            self.sel = None
            self._render()
        elif key == "Home":
            self.cursor, self.sel = 0, None
            self._render()
        elif key == "End":
            self.cursor, self.sel = len(self.logical), None
            self._render()
        elif key in ("Return", "KP_Enter"):
            self.event_generate("<<Commit>>")
        elif event.char and event.char.isprintable() and not ctrl:
            self._replace_selection(event.char)
            self._commit()
        else:
            return None
        return "break"

    # ---------------------------------------------------------- clipboard
    def _select_all(self, _event=None):
        self.sel = (0, len(self.logical))
        self.cursor = len(self.logical)
        self._render()
        return "break"

    def _selected_text(self):
        if self.sel and self.sel[0] != self.sel[1]:
            a, b = sorted(self.sel)
            return self.logical[a:b]
        return ""

    def _copy(self, _event=None):
        text = self._selected_text()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
        return "break"

    def _cut(self, _event=None):
        self._copy()
        if self._selected_text():
            self._replace_selection("")
            self._commit()
        return "break"

    def _paste(self, _event=None):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            return "break"
        self._replace_selection(" ".join(text.split()))
        self._commit()
        return "break"

    # -------------------------------------------------------------- mouse
    def _logical_cursor_at(self, event):
        n = len(self._mapping)
        if n == 0:
            return 0
        boundary = int(self.index(f"@{event.x},{event.y}").split(".")[1])
        box = self.bbox(f"1.{min(boundary, n - 1)}")
        if box and boundary < n and event.x > box[0] + box[2] / 2:      # right half of a letter: after it
            boundary += 1
        boundary = max(0, min(n, boundary))
        rtl = self._base_rtl()
        if boundary >= n:                       # right end of the drawn text
            return 0 if rtl else len(self.logical)
        right_char = min(self._mapping[boundary])
        if rtl or self._rtl[boundary]:
            return min(len(self.logical), right_char + 1)
        return right_char

    def _on_click(self, event):
        self.focus_set()
        self.cursor = self._logical_cursor_at(event)
        self.anchor = self.cursor
        self.sel = None
        self._render()
        return "break"

    def _on_drag(self, event):
        if self.anchor is None:
            return "break"
        self.cursor = self._logical_cursor_at(event)
        self.sel = (min(self.anchor, self.cursor), max(self.anchor, self.cursor))
        self._render()
        return "break"
