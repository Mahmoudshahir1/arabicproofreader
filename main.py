"""Tkinter desktop interface for Arabic_Proofreader."""
from pathlib import Path
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont

from version import VERSION
from word_reader import load_document
from proofreader import Proofreader
from correction_manager import CorrectionManager
from word_exporter import export_corrected_document
from rules_dialog import RulesDialog
from words_dialog import WordsDialog
from i18n import Translator
from localize import Localizer, filedialog, messagebox
from docx_view import build_model
from document_view import DocumentView
from arabic_entry import ArabicEntry
import arabic_display
from session import SessionStore, file_hash
from stats import StatsStore
from changelog import write_change_list
import diagnostics
from arabic_display import has_arabic, visual, visual_ranges, wrap_logical

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
ALL = "All"
SETTING_LABELS = [
    ("punctuation", "Punctuation spacing rules"),
    ("double_spaces", "Collapse double spaces"),
    ("repeated_words", "Repeated-word rule"),
    ("attach_waw", "Attach a standalone waw (و) to the next word"),
    ("tam_feminine", "Grammar: tam / yatim + feminine noun"),
    ("dictionary_check", "Dictionary spell-check (guesses the correct spelling)"),
    ("tanween_before_alef", "Tanween style: write the fathatan before the alef"),
]
# Suggestions that are guesses: "Accept all" leaves them pending unless you filter to that type.
GUESS_CATEGORIES = {"Dictionary"}


class ArabicProofreaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"Arabic Proofreader {VERSION}")
        self.root.geometry("1180x740")
        self.root.minsize(940, 600)
        self.source_path = None
        self.document = None
        self.paragraphs = []
        self.manager = CorrectionManager()
        self.engine = Proofreader(ROOT / "dictionaries")
        self.i18n = Translator(self.engine.settings.get("ui_arabic", False))
        self.shape_menus = tk.BooleanVar(value=self.engine.settings.get("shape_menus", False))
        self.lang_var = tk.StringVar(value="ar" if self.i18n.arabic else "en")
        self.fix_display = tk.BooleanVar(value=self.engine.settings.get("fix_arabic_display", True))
        arabic_display.set_enabled(self.fix_display.get())
        self.loc = Localizer(self.i18n, lambda: self.shape_menus.get() or sys.platform != "win32")
        self.loc.install()
        self._last_status = "Ready. The original document is never modified."
        families = set(tkfont.families())
        self.font_family = next((f for f in ("Tahoma", "Segoe UI", "Arial", "DejaVu Sans") if f in families),
                                tkfont.nametofont("TkDefaultFont").actual("family"))
        self.ar_font = tkfont.Font(family=self.font_family, size=11)
        ttk.Style().configure("Treeview", font=(self.font_family, 10), rowheight=24)
        self._ctx_after = None
        self._ctx_current = None
        self.sessions = SessionStore(ROOT / "sessions")
        self.stats = StatsStore(ROOT / "stats.json")
        self.doc_hash = None
        self._save_after = None
        self.export_tracked = tk.BooleanVar(value=self.engine.settings.get("export_tracked", False))
        self.manager.on_change = self._on_manager_change
        self.view_model = None
        self.docview = None
        self._view_after = None
        self._build_menu()
        self._build_ui()
        self._bind_keys()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        if self.i18n.arabic:
            self.apply_language(initial=True)
        if self.engine.warnings:
            messagebox.showwarning("Dictionary warning", "\n".join(self.engine.warnings))

    # ------------------------------------------------------------------ menu
    def _build_menu(self):
        bar = tk.Menu(self.root)
        file_menu = tk.Menu(bar, tearoff=0)
        file_menu.add_command(label="Open DOCX…", accelerator="Ctrl+O", command=self.open_file)
        file_menu.add_command(label="Run proofreading", accelerator="F5", command=self.run_proofreading)
        file_menu.add_command(label="Export reviewed DOCX…", accelerator="Ctrl+E", command=self.export)
        file_menu.add_checkbutton(label="Export as Word tracked changes", variable=self.export_tracked,
                                  command=self._toggle_tracked)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        bar.add_cascade(label="File", menu=file_menu)

        view = tk.Menu(bar, tearoff=0)
        view.add_command(label="Document view (like Word)…", accelerator="F6", command=self.open_document_view)
        bar.add_cascade(label="View", menu=view)

        edit = tk.Menu(bar, tearoff=0, postcommand=self._update_edit_menu)
        edit.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        edit.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        edit.add_separator()
        edit.add_command(label="Save session now", command=lambda: self.save_session(True))
        edit.add_command(label="Forget saved session for this file", command=self.forget_session)
        self.edit_menu = edit
        bar.add_cascade(label="Edit", menu=edit)

        rules = tk.Menu(bar, tearoff=0)
        rules.add_command(label="Add words to the dictionary…", command=self.open_words)
        rules.add_command(label="Custom replacement rules…", command=self.open_rules)
        rules.add_command(label="Reload dictionaries", command=self.reload_dictionaries)
        rules.add_command(label="Open dictionaries folder", command=self.open_dictionaries)
        rules.add_separator()
        self.setting_vars = {}
        for key, label in SETTING_LABELS:
            var = tk.BooleanVar(value=self.engine.settings.get(key, True))
            self.setting_vars[key] = var
            rules.add_checkbutton(label=label, variable=var, command=lambda k=key: self._toggle_setting(k))
        rules.add_separator()
        rules.add_checkbutton(label="Fix Arabic display (joins letters, right-to-left)",
                              variable=self.fix_display, command=self._toggle_display)
        bar.add_cascade(label="Rules", menu=rules)

        rules.add_separator()
        rules.add_command(label="Accuracy statistics…", command=self.show_stats)
        lang = tk.Menu(bar, tearoff=0)
        lang.add_radiobutton(label="English", variable=self.lang_var, value="en", command=self.apply_language)
        lang.add_radiobutton(label="العربية", variable=self.lang_var, value="ar", command=self.apply_language)
        lang.add_separator()
        lang.add_checkbutton(label="Shape menu text (turn on if menu Arabic looks reversed)",
                             variable=self.shape_menus, command=self._toggle_shape_menus)
        bar.add_cascade(label="Language / اللغة", menu=lang)
        helpm = tk.Menu(bar, tearoff=0)
        helpm.add_command(label="System check…", command=self.show_system_check)
        helpm.add_command(label="Keyboard shortcuts", command=lambda: messagebox.showinfo(
            "Keyboard shortcuts",
            "In the suggestions list:\n  Enter / A  = Accept (then jump to next pending)\n"
            "  Delete / R = Reject\n  U = Back to pending\n\n"
            "Ctrl+O open · F5 proofread · Ctrl+E export"))
        bar.add_cascade(label="Help", menu=helpm)
        self.root.config(menu=bar)

    # -------------------------------------------------------------------- UI
    def _build_ui(self):
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")
        ttk.Button(top, text="Open DOCX", command=self.open_file).pack(side="left")
        self.file_label = ttk.Label(top, text="No document selected")
        self.file_label._dynamic = True
        self.file_label.pack(side="left", padx=12)
        ttk.Button(top, text="Apply all & export…", command=self.apply_all_and_export).pack(side="right")
        ttk.Button(top, text="Run proofreading", command=self.run_proofreading).pack(side="right", padx=6)

        bar = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        bar.pack(fill="x")
        ttk.Label(bar, text="Type:").pack(side="left")
        self.cat_var = tk.StringVar(value=ALL)
        self.cat_box = ttk.Combobox(bar, textvariable=self.cat_var, state="readonly", width=16, values=[ALL])
        self.cat_box.pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Status:").pack(side="left")
        self.status_var = tk.StringVar(value=ALL)
        self.st_box = st_box = ttk.Combobox(bar, textvariable=self.status_var, state="readonly", width=10,
                              values=[ALL, "Pending", "Accepted", "Rejected"])
        st_box.pack(side="left", padx=(4, 10))
        for box in (self.cat_box, st_box):
            box.bind("<<ComboboxSelected>>", lambda _e: self._refresh())
        ttk.Button(bar, text="Accept all pending", command=lambda: self._bulk("Accepted")).pack(side="left")
        ttk.Button(bar, text="Reject all pending", command=lambda: self._bulk("Rejected")).pack(side="left", padx=6)
        ttk.Button(bar, text="Reset shown to pending", command=lambda: self._bulk("Pending")).pack(side="left")

        footer = ttk.Frame(self.root)
        footer.pack(side="bottom", fill="x")
        self.counts = ttk.Label(footer, text="", padding=8)
        self.counts._dynamic = True
        self.counts.pack(side="right")
        self.status = ttk.Label(footer, text="Ready. The original document is never modified.", padding=8)
        self.status._dynamic = True
        self.status.pack(side="left", fill="x", expand=True)

        body = ttk.Panedwindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        left = ttk.Frame(body, padding=4)
        right = ttk.Frame(body, padding=4)
        body.add(left, weight=3)
        body.add(right, weight=2)
        self.body = body
        self.root.after(200, lambda: self.body.sashpos(0, 600))

        ttk.Label(left, text="Suggestions — select one to review (Ctrl/Shift to select several)").pack(anchor="w")
        wrap = ttk.Frame(left)
        wrap.pack(fill="both", expand=True, pady=6)
        cols = ("status", "category", "where", "original", "suggested")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="extended")
        for col, title, width in (("status", "Status", 72), ("category", "Type", 112), ("where", "Where", 80),
                                  ("original", "Original text", 150), ("suggested", "Suggestion", 150)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, stretch=True, minwidth=60)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.tag_configure("Accepted", background="#dff3df")
        self.tree.tag_configure("Rejected", background="#ececec", foreground="#777777")
        self.tree.bind("<<TreeviewSelect>>", self.show_selected)

        ttk.Label(right, text="Review").pack(anchor="w")
        self.context = tk.Text(right, height=12, wrap="none", font=self.ar_font)
        self.context.pack(fill="both", expand=True, pady=6)
        self.context.tag_configure("rtl", justify="right", rmargin=6)
        self.context.tag_configure("hl", background="#ffe58a")
        self.context.tag_configure("bold", font=(self.font_family, 10, "bold"))
        self.context.tag_configure("muted", foreground="#666666")
        self.context.configure(state="disabled")
        self.context.bind("<Configure>", self._on_context_resize)

        edit = ttk.LabelFrame(right, text="Suggested replacement (editable before you accept)", padding=6)
        edit.pack(fill="x")
        self.repl_var = tk.StringVar()
        self.repl_entry = ArabicEntry(edit, self.repl_var, font=self.ar_font, width=40)
        self.repl_entry.pack(fill="x")

        buttons = ttk.Frame(right)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Accept", command=lambda: self._decide("Accepted")).pack(side="left")
        ttk.Button(buttons, text="Reject", command=lambda: self._decide("Rejected")).pack(side="left", padx=6)
        ttk.Button(buttons, text="Pending", command=lambda: self._decide("Pending")).pack(side="left")
        ttk.Button(buttons, text="Never change", command=self.ignore_word).pack(side="left", padx=6)
        ttk.Button(buttons, text="Add word…", command=self.add_selected_word).pack(side="left")
        ttk.Button(right, text="Export reviewed DOCX…", command=self.export).pack(anchor="e", pady=(8, 0))



    def _bind_keys(self):
        r = self.root
        r.bind("<Control-o>", lambda _e: self.open_file())
        r.bind("<F5>", lambda _e: self.run_proofreading())
        r.bind("<Control-e>", lambda _e: self.export())
        r.bind("<F6>", lambda _e: self.open_document_view())
        r.bind("<Control-z>", lambda _e: self.undo())
        r.bind("<Control-y>", lambda _e: self.redo())
        for seq in ("<Return>", "<KeyPress-a>", "<KeyPress-A>"):
            self.tree.bind(seq, lambda _e: (self._decide("Accepted"), "break")[1])
        for seq in ("<Delete>", "<KeyPress-r>", "<KeyPress-R>"):
            self.tree.bind(seq, lambda _e: (self._decide("Rejected"), "break")[1])
        for seq in ("<KeyPress-u>", "<KeyPress-U>"):
            self.tree.bind(seq, lambda _e: (self._decide("Pending"), "break")[1])

    # --------------------------------------------------------------- helpers
    def v(self, text, base=None):
        """Text as it must be drawn by Tk (Tk 8.6 cannot join/reorder Arabic by itself)."""
        return visual(text, base) if self.fix_display.get() and text else text

    def _toggle_display(self):
        arabic_display.set_enabled(self.fix_display.get())
        self.engine.set_setting("fix_arabic_display", self.fix_display.get())
        self.file_label.config(text=self.v(self.source_path.name) if self.source_path else "No document selected")
        self._refresh()
        self._render_context()
        self._update_preview()

    def _say(self, text):
        self._last_status = text
        self.status.config(text=self.loc.ui(text))

    def _visible(self):
        cat, st = self.loc.untr(self.cat_var.get()), self.loc.untr(self.status_var.get())
        return [s for s in self.manager.suggestions
                if (cat == ALL or s.category == cat) and (st == ALL or s.status == st)]

    def _selected_ids(self):
        return [int(i) for i in self.tree.selection()]

    def _update_counts(self):
        c = self.manager.counts()
        self.counts.config(text=self.loc.ui(f"Pending {c['Pending']} · Accepted {c['Accepted']} · "
                                            f"Rejected {c['Rejected']} · Total {len(self.manager.suggestions)}"))

    def _row_values(self, s):
        return (self.loc.ui(s.status), self.loc.ui(s.category), f"{self.loc.ui(s.location)} ¶{s.paragraph_index + 1}",
                self.v(s.shown_original), self.v(s.shown_replacement))

    def _refresh(self, select_ids=None, only=None):
        """Rebuild the list. With `only` (ids that changed) and an unchanged view, just update those rows."""
        visible = self._visible()
        ids = [s.id for s in visible]
        if only is not None and ids == getattr(self, "_shown_ids", None):
            for sid in only:
                if self.tree.exists(str(sid)):
                    s = self.manager.get(sid)
                    self.tree.item(str(sid), values=self._row_values(s), tags=(s.status,))
            self._update_counts()
            return
        keep = select_ids if select_ids is not None else self._selected_ids()
        top = self.tree.yview()[0]
        cats = [ALL] + self.manager.categories()
        self.cat_box.config(values=[self.loc.ui(c) for c in cats])
        if self.loc.untr(self.cat_var.get()) not in cats:
            self.cat_var.set(self.loc.ui(ALL))
            visible = self._visible()
            ids = [s.id for s in visible]
        self.tree.delete(*self.tree.get_children())
        for s in visible:
            self.tree.insert("", "end", iid=str(s.id), tags=(s.status,), values=self._row_values(s))
        self._shown_ids = ids
        present = set(ids)
        keep = [i for i in keep if i in present]
        if keep:
            self.tree.selection_set([str(i) for i in keep])
        self.tree.yview_moveto(top)
        self._update_counts()

    def _update_preview(self):
        self.repl_entry.refresh()

    def _on_context_resize(self, _event=None):
        if self._ctx_after:
            self.root.after_cancel(self._ctx_after)
        self._ctx_after = self.root.after(150, self._render_context)

    def _set_context(self, s):
        self._ctx_current = s
        self._render_context()

    def _put(self, text, tags=(), highlight=None, base=None):
        """Insert one display line; `highlight` = logical (start, end) inside `text`."""
        t = self.context
        if not text:
            t.insert("end", "\n")
            return
        if highlight and self.fix_display.get() and has_arabic(text):
            vis, ranges = visual_ranges(text, *highlight, base)
        else:
            vis = self.v(text, base)
            ranges = []
            if highlight and not has_arabic(text):
                ranges = [highlight]
        pos = 0
        for a, b in ranges:
            t.insert("end", vis[pos:a], tags)
            t.insert("end", vis[a:b], tuple(tags) + ("hl",))
            pos = b
        t.insert("end", vis[pos:] + "\n", tags)

    def _put_wrapped(self, text, width, rtl, highlight=None):
        measure = self.ar_font.measure
        base = "R" if rtl else "L"
        for line, off in wrap_logical(text, width, lambda x: measure(x)):
            hl = None
            if highlight:
                a, b = max(highlight[0] - off, 0), min(highlight[1] - off, len(line))
                if a < b:
                    hl = (a, b)
            self._put(line, ("rtl",) if rtl else (), hl, base)

    def _render_context(self):
        s = self._ctx_current
        t = self.context
        t.configure(state="normal")
        t.delete("1.0", "end")
        if s is None:
            t.configure(state="disabled")
            return
        width = max(200, int((t.winfo_width() - 24) * 0.93))
        ar = self.loc.arabic
        head = ("rtl",) if ar else ()
        ui = self.loc.ui
        t.insert("end", ui(s.category) + "\n" if ar else s.category, ("bold",) + head)
        info = f"{ui(s.status)}   ·   {ui(s.location)} ¶{s.paragraph_index + 1}   ·   {ui(s.source)}\n\n"
        t.insert("end", info if ar else f"   ·   {s.status}   ·   {s.location} ¶{s.paragraph_index + 1}   ·   {s.source}\n\n",
                 ("muted",) + head)
        t.insert("end", ui("Context:") + "\n", ("bold",) + head)
        self._put_wrapped(s.context, width, True, (s.context_start, s.context_end))
        t.insert("end", "\n" + ui("Original:") + "\n", ("bold",) + head)
        self._put(s.shown_original, ("rtl",), None, "R")
        t.insert("end", "\n" + ui("Suggested:") + "\n", ("bold",) + head)
        self._put(s.shown_replacement, ("rtl",), None, "R")
        t.insert("end", "\n")
        self._put_wrapped(self.loc.tr(s.explanation), width, ar)
        t.configure(state="disabled")

    def show_selected(self, _event=None):
        ids = self._selected_ids()
        if not ids:
            self._set_context(None)
            self.repl_var.set("")
            return
        s = self.manager.get(ids[0])
        self._set_context(s)
        self.repl_var.set(s.replacement)
        if self._view_alive():
            self.docview.focus_suggestion(s.id)

    def _commit_edit(self, sid):
        s = self.manager.get(sid)
        text = self.repl_var.get()
        if text != s.replacement:
            self.manager.set_replacement(sid, text)

    def _next_pending_after(self, sid):
        ordered = self.manager.suggestions
        visible = {s.id for s in self._visible()}
        idx = next((i for i, s in enumerate(ordered) if s.id == sid), -1)
        for s in ordered[idx + 1:] + ordered[:idx + 1]:
            if s.status == "Pending" and s.id in visible:
                return s.id
        return None

    # --------------------------------------------------------------- actions
    def _decide(self, status):
        ids = self._selected_ids()
        if not ids:
            messagebox.showinfo("Select a suggestion", "Choose a suggestion first.")
            return
        edited = set()
        if status == "Accepted" and len(ids) == 1:
            text = self.repl_var.get()
            s = self.manager.get(ids[0])
            if text != s.replacement:
                self.manager.accept_with_replacement(ids[0], text)
                edited.add(ids[0])
            else:
                self.manager.accept_many(ids)
            if text != s.initial_replacement:
                edited.add(ids[0])
        else:
            {"Accepted": self.manager.accept_many, "Rejected": self.manager.reject_many,
             "Pending": self.manager.reset_many}[status](ids)
        if status in ("Accepted", "Rejected"):
            for sid in ids:
                self.stats.record(self.manager.get(sid).category, status, sid in edited)
        self._refresh(select_ids=ids, only=ids)
        if status != "Pending":
            nxt = self._next_pending_after(ids[-1])
            if nxt is not None:
                self.tree.selection_set(str(nxt))
                self.tree.see(str(nxt))
        self.show_selected()

    def _bulk(self, status):
        shown = self._visible()
        if status == "Pending":
            targets = [s for s in shown if s.status != "Pending"]
        else:
            targets = [s for s in shown if s.status == "Pending"]
        held_back = 0
        if status == "Accepted" and self.loc.untr(self.cat_var.get()) not in GUESS_CATEGORIES:
            held_back = len([s for s in targets if s.category in GUESS_CATEGORIES])
            targets = [s for s in targets if s.category not in GUESS_CATEGORIES]
        if not targets:
            messagebox.showinfo("Nothing to do", "No matching suggestions in the current view.")
            return
        verb = {"Accepted": "Accept", "Rejected": "Reject", "Pending": "Reset"}[status]
        extra = (f"\n\n{held_back} dictionary guess(es) stay pending. Set Type = Dictionary to review "
                 "and accept them." if held_back else "")
        if status != "Pending" and not messagebox.askyesno(
                f"{verb} all", f"{verb} {len(targets)} suggestion(s) in the current view?{extra}"):
            return
        ids = [s.id for s in targets]
        {"Accepted": self.manager.accept_many, "Rejected": self.manager.reject_many,
         "Pending": self.manager.reset_many}[status](ids)
        self._refresh()
        self._say(f"{status}: {len(ids)} suggestion(s).")

    def open_file(self):
        path = filedialog.askopenfilename(title="Choose a Word document",
                                          filetypes=[("Word document", "*.docx")])
        if not path:
            return
        try:
            self.document, self.paragraphs = load_document(path)
        except Exception as exc:
            messagebox.showerror("Could not open document", str(exc))
            return
        self.source_path = Path(path)
        self.view_model = None
        if self.docview is not None and self.docview.winfo_exists():
            self.docview.destroy()
        self.docview = None
        try:
            self.doc_hash = file_hash(path)
        except OSError:
            self.doc_hash = None
        self._set_file_label()
        self.manager.clear()
        self._refresh()
        self._set_context(None)
        self._say(f"Loaded {len(self.paragraphs)} paragraphs. Original file is read-only.")

    def run_proofreading(self):
        if not self.document:
            messagebox.showinfo("Open a file", "Choose a .docx document first.")
            return
        c = self.manager.counts()
        if c["Accepted"] + c["Rejected"] and not messagebox.askyesno(
                "Run again?", "Running again resets your Accept/Reject decisions. Continue?"):
            return
        progress = self._open_progress()
        try:
            self.engine.reload()
            suggestions = self.engine.check_document(
                self.paragraphs, progress=lambda done, total: self._progress(progress, done, total))
            self.manager.set_suggestions(suggestions)
            self.cat_var.set(self.loc.ui(ALL))
            self.status_var.set(self.loc.ui(ALL))
            restored = self._offer_restore(suggestions)
            self._refresh(select_ids=[])
            self._set_context(None)
            msg = f"Found {len(suggestions)} suggestion(s). Nothing has been changed."
            if restored:
                msg += f"  Restored {restored} decision(s) from your earlier session."
            if self.engine.warnings:
                msg += "  Warning: " + " | ".join(self.engine.warnings)
            self._say(msg)
        except Exception as exc:
            messagebox.showerror("Proofreading failed", str(exc))
        finally:
            progress.destroy()

    # ----- progress bar
    def _open_progress(self):
        win = tk.Toplevel(self.root)
        win.title("Proofreading")
        win.transient(self.root)
        win.resizable(False, False)
        ttk.Label(win, text="Checking the document… (the dictionary loads the first time, a few seconds)",
                  padding=(16, 12)).pack()
        bar = ttk.Progressbar(win, length=420, mode="determinate")
        bar.pack(padx=16, pady=(0, 16))
        win.bar = bar
        self._localize_window(win)
        self.root.update()
        return win

    def _progress(self, win, done, total):
        win.bar["maximum"] = max(total, 1)
        win.bar["value"] = done
        win.update()

    # ----- sessions
    def _offer_restore(self, suggestions):
        if not self.doc_hash:
            return 0
        data = self.sessions.load(self.doc_hash)
        if not data or not data.get("decisions"):
            return 0
        if not messagebox.askyesno(
                "Continue earlier session?",
                f"You already reviewed this file on {data.get('saved', 'an earlier day')} "
                f"({len(data['decisions'])} decision(s) saved).\n\nRestore those decisions?"):
            return 0
        return self.sessions.restore(data, suggestions)

    def _schedule_autosave(self):
        if self._save_after:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(600, self.save_session)

    def save_session(self, announce=False):
        self._save_after = None
        if not self.doc_hash or not self.manager.suggestions or not self.source_path:
            return
        n = self.sessions.save(self.doc_hash, self.source_path.name, self.manager.suggestions)
        if announce:
            self._say(f"Session saved ({n} decision(s)).")

    def forget_session(self):
        if self.doc_hash:
            self.sessions.forget(self.doc_hash)
            self._say("The saved session for this file was deleted.")

    def _on_close(self):
        try:
            self.save_session()
        finally:
            self.root.destroy()

    # ----- undo / redo
    def _update_edit_menu(self):
        self.edit_menu.entryconfig("Undo", state="normal" if self.manager.can_undo else "disabled")
        self.edit_menu.entryconfig("Redo", state="normal" if self.manager.can_redo else "disabled")

    def undo(self):
        ids = self.manager.undo()
        self._after_history(ids, "Undid")

    def redo(self):
        ids = self.manager.redo()
        self._after_history(ids, "Redid")

    def _after_history(self, ids, verb):
        if not ids:
            self._say("Nothing to " + ("undo." if verb == "Undid" else "redo."))
            return
        self._refresh(select_ids=ids, only=ids)
        self.show_selected()
        self._say(f"{verb} {len(ids)} change(s).")

    def ignore_word(self):
        ids = self._selected_ids()
        if not ids:
            messagebox.showinfo("Select a suggestion", "Choose a suggestion first.")
            return
        s = self.manager.get(ids[0])
        term = s.original.strip()
        if not term or " " in term or s.category in ("Punctuation", "Spacing", "Repeated word", "Grammar"):
            messagebox.showinfo("Not a single word", "This option is for single words only.")
            return
        self.engine.store.add_term(term)
        same = [x.id for x in self.manager.suggestions if x.original == s.original]
        self.manager.reject_many(same)
        self._refresh()
        self._say(f"«{self.v(term)}» was added to custom_terms.json and will not be suggested again.")

    def apply_all_and_export(self):
        if not self.document:
            messagebox.showinfo("Open a file", "Choose a .docx document first.")
            return
        if not self.manager.suggestions:
            self.run_proofreading()
            if not self.manager.suggestions:
                return
        c = self.manager.counts()
        pending = [s for s in self.manager.suggestions if s.status == "Pending"]
        sure = [s for s in pending if s.category not in GUESS_CATEGORIES]
        guesses = len(pending) - len(sure)
        text = (f"Accept all {len(sure)} pending suggestion(s) and export?\n"
                f"({c['Accepted']} already accepted, {c['Rejected']} rejected stay as they are.)")
        if guesses:
            text += (f"\n\n{guesses} dictionary guess(es) will NOT be applied (they are guesses). "
                     "Review them with Type = Dictionary if you want them.")
        if not messagebox.askyesno("Apply all", text):
            return
        self.manager.accept_many([s.id for s in sure])
        self._refresh()
        self.export()

    def export(self):
        if not self.document or not self.source_path:
            messagebox.showinfo("No document", "Open a document first.")
            return
        accepted = self.manager.accepted_suggestions()
        if not accepted:
            messagebox.showinfo("Nothing accepted", "Accept at least one suggestion before exporting.")
            return
        out_dir = ROOT / "output"
        out_dir.mkdir(exist_ok=True)
        default = out_dir / f"{self.source_path.stem}_proofread.docx"
        path = filedialog.asksaveasfilename(
            title="Save reviewed document", defaultextension=".docx", initialfile=default.name,
            initialdir=str(default.parent), filetypes=[("Word document", "*.docx")])
        if not path:
            return
        try:
            applied, skipped = export_corrected_document(self.source_path, path, accepted,
                                                         tracked=self.export_tracked.get())
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc))
            return
        self._say(f"Created reviewed copy: {path}  ({applied} change(s) applied)")
        text = f"A new DOCX copy was created with {applied} change(s). The original was not changed."
        if self.export_tracked.get():
            text += "\nThe changes are Word tracked changes: accept or reject them in Word's Review tab."
        try:
            csv_path = Path(path).with_name(Path(path).stem + "_changes.csv")
            write_change_list(csv_path, accepted)
            text += f"\n\nA list of the changes was saved as:\n{csv_path.name}"
        except OSError:
            pass
        if skipped:
            text += "\n\nSkipped:\n" + "\n".join(skipped[:10])
        messagebox.showinfo("Export complete", text)

    # ----------------------------------------------------------- rules/menu
    # ----- language
    def _localize_window(self, win):
        """Translate and mirror a window that was just created (dialogs, document view, ...)."""
        self.loc.apply(win)                   # also shapes Arabic fragments inside English texts
        if self.loc.arabic:
            self.loc.mirror(win, True)

    def _toggle_shape_menus(self):
        self.engine.set_setting("shape_menus", self.shape_menus.get())
        self.loc.apply(self.root)

    def _set_file_label(self):
        if self.source_path:
            self.file_label.config(text=self.v(self.source_path.name), font=(self.font_family, 10))
        else:
            self.file_label.config(text=self.loc.ui("No document selected"))

    def apply_language(self, initial=False):
        arabic = self.lang_var.get() == "ar"
        self.i18n.arabic = arabic
        self.loc.reset_cache()
        if not initial:
            self.engine.set_setting("ui_arabic", arabic)
        self.loc.apply(self.root)
        self.loc.mirror(self.root, arabic)
        for win in self.root.winfo_children():
            if isinstance(win, tk.Toplevel):
                self.loc.apply(win)
                self.loc.mirror(win, arabic)
        statuses = [ALL, "Pending", "Accepted", "Rejected"]
        current_status = self.loc.untr(self.status_var.get())
        current_cat = self.loc.untr(self.cat_var.get())
        self.st_box.config(values=[self.loc.ui(x) for x in statuses])
        self.status_var.set(self.loc.ui(current_status if current_status in statuses else ALL))
        self.cat_var.set(self.loc.ui(current_cat))
        self._set_file_label()
        self._say(self._last_status)
        self._refresh()
        self._render_context()
        self.root.after(80, lambda: self.body.sashpos(0, max(300, self.root.winfo_width() - 600)) if arabic
                        else self.body.sashpos(0, 600))

    # ----- document view (Word-like page)
    def _view_alive(self):
        return self.docview is not None and self.docview.winfo_exists()

    def _on_manager_change(self):
        self._schedule_autosave()
        if self._view_alive():
            if self._view_after:
                self.root.after_cancel(self._view_after)
            self._view_after = self.root.after(350, self._refresh_view)

    def _refresh_view(self):
        self._view_after = None
        if self._view_alive():
            self.docview.refresh()

    def open_document_view(self):
        if not self.document:
            messagebox.showinfo("Open a file", "Choose a .docx document first.")
            return
        if self._view_alive():
            self.docview.lift()
            self.docview.focus_force()
            return
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            if self.view_model is None:
                self.view_model = build_model(self.document)
            self.docview = DocumentView(self.root, self.view_model, lambda: self.manager.suggestions,
                                        self.select_suggestion, font_family=self.font_family,
                                        localize=self._localize_window, ui=self.loc.ui)
        except Exception as exc:
            messagebox.showerror("Document view", str(exc))
        finally:
            self.root.config(cursor="")

    def select_suggestion(self, sid):
        """Called when you click a highlighted word in the document view."""
        try:
            self.manager.get(sid)
        except KeyError:
            return
        if not self.tree.exists(str(sid)):
            self.cat_var.set(self.loc.ui(ALL))
            self.status_var.set(self.loc.ui(ALL))
            self._refresh(select_ids=[sid])
        self.tree.selection_set(str(sid))
        self.tree.see(str(sid))
        self.show_selected()

    def open_words(self, prefill=""):
        dlg = WordsDialog(self.root, self.engine, display=self.v, font=self.ar_font, prefill=prefill,
                          on_saved=self._words_saved, ui=self.loc.ui)
        self._localize_window(dlg)

    def add_selected_word(self):
        """Opens the add-words dialog with the selected suggestion's word filled in."""
        ids = self._selected_ids()
        prefill = ""
        if ids:
            original = self.manager.get(ids[0]).original.strip()
            if original and " " not in original:
                prefill = original
        self.open_words(prefill)

    def _words_saved(self):
        c = self.manager.counts()
        if self.document and c["Accepted"] + c["Rejected"] == 0:
            self.run_proofreading()
            self._say("Dictionary updated and the document was checked again. " + self.status.cget("text"))
        else:
            self._say("Dictionary updated. Run proofreading to apply it (this resets your decisions).")

    def open_rules(self):
        dlg = RulesDialog(self.root, self.engine, display=self.v, font=self.ar_font, ui=self.loc.ui,
                          untr=self.loc.untr, on_saved=lambda: self._say(
                              "Custom rules saved. Choose “Run proofreading” to apply them."))
        self._localize_window(dlg)

    def reload_dictionaries(self):
        self.engine.reload()
        for key, var in self.setting_vars.items():
            var.set(self.engine.settings.get(key, True))
        msg = "Dictionaries reloaded. Run proofreading to apply."
        if self.engine.warnings:
            msg += "  " + " | ".join(self.engine.warnings)
        self._say(msg)

    def open_dictionaries(self):
        folder = str(ROOT / "dictionaries")
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)            # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as exc:
            messagebox.showerror("Could not open folder", str(exc))

    def _toggle_tracked(self):
        self.engine.set_setting("export_tracked", self.export_tracked.get())
        self._say("Exports will be " + ("Word tracked changes." if self.export_tracked.get() else "plain edited text."))

    def show_stats(self):
        win = tk.Toplevel(self.root)
        win.title("Accuracy statistics")
        win.geometry("900x420")
        win.transient(self.root)
        ttk.Label(win, padding=10, wraplength=860, text=(
            "How often you accepted, rejected or edited each type of suggestion. Only decisions made one by one "
            "count (not the bulk buttons). Use this to find rules that are mostly rejected, and types that are "
            "safe to accept in bulk.")).pack(fill="x")
        cols = ("type", "reviewed", "accepted", "rejected", "edited", "rate", "advice")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=10)
        for col, title, width in (("type", "Type", 120), ("reviewed", "Reviewed", 70), ("accepted", "Accepted", 70),
                                  ("rejected", "Rejected", 70), ("edited", "Edited", 60),
                                  ("rate", "Accept rate", 80), ("advice", "Advice", 380)):
            tree.heading(col, text=title)
            tree.column(col, width=width, stretch=(col == "advice"))
        tree.pack(fill="both", expand=True, padx=10)
        rows = self.stats.rows()
        for cat, total, acc, rej, edit, rate, advice in rows:
            tree.insert("", "end", values=(self.loc.ui(cat), total, acc, rej, edit, f"{rate:.0%}", self.loc.ui(advice)))
        if not rows:
            tree.insert("", "end", values=(self.loc.ui("No decisions recorded yet"), "", "", "", "", "", ""))

        def reset():
            if messagebox.askyesno("Reset statistics", "Delete all recorded statistics?", parent=win):
                self.stats.reset()
                win.destroy()

        row = ttk.Frame(win, padding=10)
        row.pack(fill="x")
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(row, text="Reset statistics", command=reset).pack(side="right", padx=6)
        self._localize_window(win)

    def show_system_check(self):
        win = tk.Toplevel(self.root)
        win.title("System check")
        win.geometry("860x460")
        win.transient(self.root)
        report = diagnostics.run_checks(ROOT, self.engine, self.font_family, tk.TkVersion)
        box = tk.Text(win, wrap="word", font=("Consolas" if "Consolas" in tkfont.families() else "TkFixedFont", 10))
        box.insert("1.0", report)
        box.pack(fill="both", expand=True, padx=10, pady=10)
        row = ttk.Frame(win, padding=(10, 0, 10, 10))
        row.pack(fill="x")

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(report)
            self._say("System check copied to the clipboard.")

        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(row, text="Copy to clipboard", command=copy).pack(side="right", padx=6)
        self._localize_window(win)

    def _toggle_setting(self, key):
        self.engine.set_setting(key, self.setting_vars[key].get())
        self._say("Setting saved. Run proofreading again to apply it.")


if __name__ == "__main__":
    root = tk.Tk()
    ArabicProofreaderApp(root)
    root.mainloop()
