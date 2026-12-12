"""Dialog: add your own words to the dictionary.

Tab 1  My words        words the dictionary check must treat as correct (names, technical terms, new words)
Tab 2  Corrections     your own "wrong -> right" pairs (the app then suggests the right form)
Tab 3  Protected terms words / phrases that are never changed
Everything is saved immediately in the dictionaries/ folder.
"""
import re
import tkinter as tk
from tkinter import ttk

from arabic_entry import ArabicEntry
from localize import filedialog, messagebox

MAX_ROWS = 3000


class WordsDialog(tk.Toplevel):
    def __init__(self, master, engine, display=None, font=None, on_saved=None, prefill="", ui=None):
        super().__init__(master)
        self.title("Add words to the dictionary")
        self.geometry("820x600")
        self.minsize(720, 520)
        self.transient(master)
        self.engine = engine
        self.store = engine.store
        self.v = display or (lambda s: s)
        self.ui = ui or (lambda s: s)
        self.font = font
        self.on_saved = on_saved
        self.changed = False
        self._maps = {}

        ttk.Label(self, padding=(12, 10), wraplength=780, text=(
            "Teach the app your own vocabulary. Changes are saved at once. After closing this window the document "
            "is checked again if you have not made any decisions yet.")).pack(fill="x")
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10)
        self._tab_words(prefill)
        self._tab_corrections()
        self._tab_terms()
        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Close", command=self._close).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grab_set()

    # ------------------------------------------------------------- helpers
    def _make_tree(self, parent, columns, widths):
        wrap = ttk.Frame(parent)
        wrap.pack(fill="both", expand=True, pady=6)
        tree = ttk.Treeview(wrap, columns=[c for c, _ in columns], show="headings", selectmode="extended")
        for (col, title), width in zip(columns, widths):
            tree.heading(col, text=title)
            tree.column(col, width=width, stretch=True)
        bar = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        return tree

    def _fill(self, tree, rows):
        """rows = list of tuples of logical strings; shown shaped, kept by index."""
        tree.delete(*tree.get_children())
        self._maps[str(tree)] = rows
        for i, row in enumerate(rows[:MAX_ROWS]):
            tree.insert("", "end", iid=str(i), values=tuple(self.v(x) for x in row))

    def _selected_rows(self, tree):
        rows = self._maps.get(str(tree), [])
        return [rows[int(i)] for i in tree.selection() if int(i) < len(rows)]

    def _entry(self, parent, var, width=30):
        return ArabicEntry(parent, var, font=self.font, width=width)

    def _preview(self, parent, var):
        label = ttk.Label(parent, text=self.v(var.get()), anchor="e", font=self.font)
        var.trace_add("write", lambda *_: label.config(text=self.v(var.get())))
        return label

    def _read_file(self, title="Choose a text file"):
        path = filedialog.askopenfilename(parent=self, title=title,
                                          filetypes=[("Text files", "*.txt *.csv *.tsv"), ("All files", "*.*")])
        if not path:
            return None
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                return fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            messagebox.showerror("Could not read the file", str(exc), parent=self)
            return None

    # ----------------------------------------------------------- tab: words
    def _tab_words(self, prefill):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="My words")
        ttk.Label(tab, wraplength=760, text=(
            "Words listed here are treated as correct by the dictionary check, also with attached prefixes "
            "(و ف ب ل ال) and common endings. Use them for names, technical terms and new words. "
            "Type several words separated by spaces, commas or new lines.")).pack(anchor="w")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(8, 0))
        self.word_var = tk.StringVar(value=prefill)
        self._entry(row, self.word_var, 40).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Add", command=self._add_words).pack(side="left", padx=6)
        ttk.Button(row, text="Import from .txt file…", command=self._import_words).pack(side="left")
        self.words_tree = self._make_tree(tab, [("word", "Your words")], [400])
        foot = ttk.Frame(tab)
        foot.pack(fill="x")
        self.words_count = ttk.Label(foot, text="")
        self.words_count._dynamic = True
        self.words_count.pack(side="left")
        ttk.Button(foot, text="Delete selected", command=self._delete_words).pack(side="right")
        self._refresh_words()

    def _refresh_words(self):
        words = list(reversed(self.store.my_words))
        self._fill(self.words_tree, [(w,) for w in words])
        extra = f" (showing the newest {MAX_ROWS})" if len(words) > MAX_ROWS else ""
        self.words_count.config(text=self.ui(f"{len(words)} word(s){extra}"))

    def _add_words(self):
        words = self.store.split_words(self.word_var.get())
        if not words:
            messagebox.showinfo("Nothing to add", "Type a word first.", parent=self)
            return
        added = self.store.add_words(words)
        self.word_var.set("")
        self.changed = self.changed or bool(added)
        self._refresh_words()

    def _import_words(self):
        text = self._read_file("Choose a file with one word per line")
        if text is None:
            return
        added = self.store.add_words(self.store.split_words(text))
        self.changed = self.changed or bool(added)
        self._refresh_words()
        messagebox.showinfo("Import finished", f"{added} new word(s) added.", parent=self)

    def _delete_words(self):
        rows = self._selected_rows(self.words_tree)
        if rows:
            self.store.remove_words([r[0] for r in rows])
            self.changed = True
            self._refresh_words()

    # ------------------------------------------------------ tab: corrections
    def _tab_corrections(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="Corrections (wrong → right)")
        ttk.Label(tab, wraplength=760, text=(
            "Teach the app a mistake: whenever it finds the wrong form it suggests the right form. "
            "Single words also work with attached prefixes (a pair for كمبيوتر also fixes للكمبيوتر). "
            "A wrong form with spaces is replaced as a phrase.")).pack(anchor="w")
        grid = ttk.Frame(tab)
        grid.pack(fill="x", pady=(8, 0))
        self.wrong_var, self.right_var = tk.StringVar(), tk.StringVar()
        ttk.Label(grid, text="Wrong").grid(row=0, column=0, sticky="w")
        ttk.Label(grid, text="Right").grid(row=0, column=1, sticky="w", padx=(10, 0))
        self._entry(grid, self.wrong_var, 30).grid(row=1, column=0, sticky="we")
        self._entry(grid, self.right_var, 30).grid(row=1, column=1, sticky="we", padx=(10, 0))
        ttk.Button(grid, text="Add pair", command=self._add_pair).grid(row=1, column=2, padx=6)
        ttk.Button(grid, text="Import from file…", command=self._import_pairs).grid(row=1, column=3)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        self.pairs_tree = self._make_tree(tab, [("wrong", "Wrong"), ("right", "Right")], [300, 300])
        foot = ttk.Frame(tab)
        foot.pack(fill="x")
        ttk.Label(foot, text="File format for import: one pair per line, written wrong=right (or wrong,right).").pack(
            side="left")
        ttk.Button(foot, text="Delete selected", command=self._delete_pairs).pack(side="right")
        self._refresh_pairs()

    def _all_pairs(self):
        pairs = list(self.store.my_pairs.items()) + list(self.store.my_exact.items())
        return list(reversed(pairs))

    def _refresh_pairs(self):
        self._fill(self.pairs_tree, self._all_pairs())

    def _add_pair(self):
        problem = self.store.add_correction(self.wrong_var.get(), self.right_var.get())
        if problem:
            messagebox.showinfo("Cannot add", problem, parent=self)
            return
        self.wrong_var.set("")
        self.right_var.set("")
        self.changed = True
        self._refresh_pairs()

    def _import_pairs(self):
        text = self._read_file("Choose a file with wrong=right pairs")
        if text is None:
            return
        added = skipped = 0
        for line in text.splitlines():
            parts = re.split(r"\s*[=,\t]\s*", line.strip(), maxsplit=1)
            if len(parts) == 2 and not self.store.add_correction(parts[0], parts[1]):
                added += 1
            elif line.strip():
                skipped += 1
        self.changed = self.changed or bool(added)
        self._refresh_pairs()
        messagebox.showinfo("Import finished", f"{added} pair(s) added, {skipped} line(s) skipped.", parent=self)

    def _delete_pairs(self):
        rows = self._selected_rows(self.pairs_tree)
        if rows:
            for wrong, _right in rows:
                self.store.remove_correction(wrong)
            self.changed = True
            self._refresh_pairs()

    # ------------------------------------------------------------ tab: terms
    def _tab_terms(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="Protected terms")
        ttk.Label(tab, wraplength=760, text=(
            "Words and phrases listed here are never changed by any rule (names, product names, fixed "
            "expressions). Unlike 'My words' they are matched exactly as written.")).pack(anchor="w")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(8, 0))
        self.term_var = tk.StringVar()
        self._entry(row, self.term_var, 40).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Add", command=self._add_term).pack(side="left", padx=6)
        self.terms_tree = self._make_tree(tab, [("term", "Protected terms")], [400])
        foot = ttk.Frame(tab)
        foot.pack(fill="x")
        ttk.Button(foot, text="Delete selected", command=self._delete_terms).pack(side="right")
        self._refresh_terms()

    def _refresh_terms(self):
        self._fill(self.terms_tree, [(t,) for t in reversed(self.store.terms)])

    def _add_term(self):
        term = " ".join(self.term_var.get().split())
        if not term:
            return
        self.store.add_term(term)
        self.term_var.set("")
        self.changed = True
        self._refresh_terms()

    def _delete_terms(self):
        rows = self._selected_rows(self.terms_tree)
        if rows:
            for (term,) in rows:
                self.store.remove_term(term)
            self.changed = True
            self._refresh_terms()

    # ----------------------------------------------------------------- close
    def _close(self):
        if self.changed:
            self.engine.reload()
            if self.on_saved:
                self.on_saved()
        self.destroy()
