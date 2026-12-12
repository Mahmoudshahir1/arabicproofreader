"""Dialog for creating your own replacement rules (e.g. every word ending in ي -> ى)."""
import re
import tkinter as tk
from tkinter import ttk

from arabic_entry import ArabicEntry
from localize import messagebox

KINDS = [
    ("word", "Whole word"),
    ("ending", "Word ends with"),
    ("beginning", "Word starts with"),
    ("contains", "Contains (inside a word)"),
    ("regex", "Regular expression (advanced)"),
]
KIND_TO_LABEL = dict(KINDS)
LABEL_TO_KIND = {v: k for k, v in KINDS}

PRESETS = [
    ("Words ending ي become ى", {"kind": "ending", "find": "ي", "replace": "ى", "min_length": 3,
                                    "exceptions": ["الذي", "التي", "علي", "اللي", "أي"]}),
    ("Words ending ى become ي", {"kind": "ending", "find": "ى", "replace": "ي", "min_length": 3,
                                    "exceptions": ["حتى", "متى", "مستشفى", "على", "إلى", "لدى"]}),
    ("Words ending ه become ة", {"kind": "ending", "find": "ه", "replace": "ة", "min_length": 4,
                                    "exceptions": ["الله", "هذه", "فيه", "منه", "عنه", "له", "به"]}),
    ("Words starting ا become أ", {"kind": "beginning", "find": "ا", "replace": "أ", "min_length": 3,
                                      "exceptions": ["الى", "الذي", "التي", "اللي"]}),
    ("Replace one word (any prefix)", {"kind": "word", "find": "", "replace": "", "allow_prefixes": True}),
]


class RulesDialog(tk.Toplevel):
    def __init__(self, master, engine, on_saved=None, display=None, font=None, ui=None, untr=None):
        super().__init__(master)
        self.title("Custom replacement rules")
        self.geometry("980x640")
        self.minsize(900, 600)
        self.transient(master)
        self.engine = engine
        self.on_saved = on_saved
        self.v = display or (lambda s: s)
        self.ui = ui or (lambda s: s)
        self.untr = untr or (lambda s: s)
        self.font = font
        self.rules = [dict(r) for r in engine.store.user_rules]
        self.current = None
        self._build()
        self._reload_tree()
        self.grab_set()

    # ------------------------------------------------------------------ UI
    def _build(self):
        ttk.Label(self, padding=(10, 8), wraplength=940, text=(
            "Create your own rules. Each rule produces suggestions that you still review and accept. "
            "Example: rule type 'Word ends with', find ي, replace ى. Use exceptions for words that must "
            "not change (separate them with spaces)."
        )).pack(fill="x")

        body = ttk.Frame(self, padding=(10, 0))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        right = ttk.LabelFrame(body, text="Rule details", padding=8)
        right.pack(side="right", fill="y", padx=(10, 0))

        cols = ("on", "kind", "find", "replace", "exceptions")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse", height=12)
        for col, title, width in (("on", "On", 40), ("kind", "Type", 150), ("find", "Find", 90),
                                  ("replace", "Replace", 90), ("exceptions", "Exceptions", 180)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, stretch=(col == "exceptions"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        row = ttk.Frame(left)
        row.pack(fill="x", pady=6)
        ttk.Button(row, text="Delete selected", command=self._delete).pack(side="left")
        ttk.Button(row, text="Enable / disable", command=self._toggle).pack(side="left", padx=6)

        # ---- form
        self.kind_var = tk.StringVar(value=self.ui(KIND_TO_LABEL["ending"]))
        self.find_var = tk.StringVar()
        self.repl_var = tk.StringVar()
        self.exc_var = tk.StringVar()
        self.min_var = tk.StringVar(value="0")
        self.prefix_var = tk.BooleanVar(value=False)
        self.cat_var = tk.StringVar(value="Custom")
        self.note_var = tk.StringVar()
        self.enabled_var = tk.BooleanVar(value=True)
        self.preset_var = tk.StringVar()

        def label(r, text):
            ttk.Label(right, text=text).grid(row=r, column=0, sticky="w", pady=3)

        label(0, "Quick start")
        self.preset_map = {self.v(p[0]): p[1] for p in PRESETS}
        preset = ttk.Combobox(right, textvariable=self.preset_var, state="readonly", width=34,
                              values=list(self.preset_map))
        preset.grid(row=0, column=1, sticky="we")
        preset.bind("<<ComboboxSelected>>", self._load_preset)

        label(1, "Rule type")
        ttk.Combobox(right, textvariable=self.kind_var, state="readonly", width=34,
                     values=[self.ui(v) for _, v in KINDS]).grid(row=1, column=1, sticky="we")
        label(2, "Find")
        ArabicEntry(right, self.find_var, font=self.font, width=36).grid(row=2, column=1, sticky="we")
        label(3, "Replace with")
        ArabicEntry(right, self.repl_var, font=self.font, width=36).grid(row=3, column=1, sticky="we")
        label(4, "Exceptions")
        ArabicEntry(right, self.exc_var, font=self.font, width=36).grid(row=4, column=1, sticky="we")
        label(5, "Minimum word length")
        ttk.Spinbox(right, from_=0, to=30, textvariable=self.min_var, width=6).grid(row=5, column=1, sticky="w")
        ttk.Checkbutton(right, text="Whole word: also match with prefixes (waw, fa, ba, lam, al)",
                        variable=self.prefix_var).grid(row=6, column=0, columnspan=2, sticky="w")
        label(7, "Category label")
        ttk.Entry(right, textvariable=self.cat_var, width=36).grid(row=7, column=1, sticky="we")
        label(8, "Note")
        ttk.Entry(right, textvariable=self.note_var, width=36).grid(row=8, column=1, sticky="we")
        ttk.Checkbutton(right, text="Rule is enabled", variable=self.enabled_var).grid(
            row=9, column=0, columnspan=2, sticky="w")

        btns = ttk.Frame(right)
        btns.grid(row=10, column=0, columnspan=2, pady=8, sticky="we")
        ttk.Button(btns, text="Add as new rule", command=self._add).pack(side="left")
        ttk.Button(btns, text="Update selected", command=self._update).pack(side="left", padx=6)

        test = ttk.LabelFrame(right, text="Test the rule on a sample", padding=6)
        test.grid(row=11, column=0, columnspan=2, sticky="we")
        self.sample_var = tk.StringVar(value="ذهبنا الى مستشفي كبير في القاهرة")
        self.result_var = tk.StringVar()
        ArabicEntry(test, self.sample_var, font=self.font, width=44).pack(fill="x")
        ttk.Button(test, text="Test", command=self._test).pack(anchor="w", pady=4)
        self.result_label = ttk.Label(test, textvariable=self.result_var, anchor="e", font=self.font)
        self.result_label.pack(fill="x")
        right.columnconfigure(1, weight=1)

        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Save and close", command=self._save).pack(side="right")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right", padx=6)

    # -------------------------------------------------------------- helpers
    def _reload_tree(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rules):
            self.tree.insert("", "end", iid=str(i), values=(
                "✔" if r.get("enabled", True) else "", self.ui(KIND_TO_LABEL.get(r.get("kind"), r.get("kind"))),
                self.v(r.get("find", "")), self.v(r.get("replace", "")),
                self.v(" ".join(r.get("exceptions", [])))))
        if self.current is not None and self.current < len(self.rules):
            self.tree.selection_set(str(self.current))

    def _form_rule(self):
        exceptions = [x for x in re.split(r"[\s,،]+", self.exc_var.get().strip()) if x]
        return {
            "enabled": self.enabled_var.get(),
            "kind": LABEL_TO_KIND.get(self.untr(self.kind_var.get()), "word"),
            "find": self.find_var.get(),
            "replace": self.repl_var.get(),
            "exceptions": exceptions,
            "min_length": self.min_var.get() or 0,
            "allow_prefixes": self.prefix_var.get(),
            "category": self.cat_var.get().strip() or "Custom",
            "note": self.note_var.get().strip(),
        }

    def _fill_form(self, r):
        self.kind_var.set(self.ui(KIND_TO_LABEL.get(r.get("kind", "word"))))
        self.find_var.set(r.get("find", ""))
        self.repl_var.set(r.get("replace", ""))
        self.exc_var.set(" ".join(r.get("exceptions", [])))
        self.min_var.set(str(r.get("min_length", 0)))
        self.prefix_var.set(bool(r.get("allow_prefixes", False)))
        self.cat_var.set(r.get("category", "Custom"))
        self.note_var.set(r.get("note", ""))
        self.enabled_var.set(bool(r.get("enabled", True)))

    def _valid(self, rule):
        problem = self.engine.validate_rule(rule)
        if problem:
            messagebox.showerror("Invalid rule", problem, parent=self)
            return False
        return True

    # -------------------------------------------------------------- actions
    def _load_preset(self, _event=None):
        data = self.preset_map.get(self.preset_var.get())
        if data is not None:
            base = {"enabled": True, "category": "Custom", "note": "", "min_length": 0,
                    "allow_prefixes": False, "exceptions": []}
            base.update(data)
            self._fill_form(base)

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if sel:
            self.current = int(sel[0])
            self._fill_form(self.rules[self.current])

    def _add(self):
        rule = self._form_rule()
        if self._valid(rule):
            self.rules.append(rule)
            self.current = len(self.rules) - 1
            self._reload_tree()

    def _update(self):
        if self.current is None or self.current >= len(self.rules):
            messagebox.showinfo("Select a rule", "Select a rule in the list first.", parent=self)
            return
        rule = self._form_rule()
        if self._valid(rule):
            self.rules[self.current] = rule
            self._reload_tree()

    def _delete(self):
        if self.current is None or self.current >= len(self.rules):
            return
        del self.rules[self.current]
        self.current = None
        self._reload_tree()

    def _toggle(self):
        if self.current is None or self.current >= len(self.rules):
            return
        rule = self.rules[self.current]
        rule["enabled"] = not rule.get("enabled", True)
        self.enabled_var.set(rule["enabled"])
        self._reload_tree()

    def _test(self):
        rule = self._form_rule()
        if not self._valid(rule):
            return
        new, count = self.engine.preview_rule(rule, self.sample_var.get())
        self.result_var.set(f"{self.ui(f'{count} change(s):')}   {self.v(new)}")

    def _save(self):
        self.engine.store.save_user_rules(self.rules)
        self.engine.reload()
        if self.on_saved:
            self.on_saved()
        self.destroy()
