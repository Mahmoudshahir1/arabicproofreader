"""Tracks explicit human decisions for each suggestion, with undo / redo."""


class CorrectionManager:
    MAX_HISTORY = 500

    def __init__(self):
        self.suggestions = []
        self._by_id = {}
        self._undo = []
        self._redo = []
        self.on_change = None          # optional callback, called after every change

    # ---------------------------------------------------------------- basics
    def clear(self):
        self.suggestions = []
        self._by_id = {}
        self._undo, self._redo = [], []

    def set_suggestions(self, suggestions):
        self.suggestions = list(suggestions)
        self._by_id = {s.id: s for s in self.suggestions}
        self._undo, self._redo = [], []

    def get(self, suggestion_id):
        return self._by_id[suggestion_id]

    def _changed(self):
        if self.on_change:
            self.on_change()

    # ----------------------------------------------------------- history core
    def _apply(self, ids, status=None, replacement=None):
        """One undoable step. Entries: (id, old_status, old_repl, new_status, new_repl)."""
        step = []
        for sid in ids:
            s = self._by_id[sid]
            new_status = status if status is not None else s.status
            new_repl = replacement if replacement is not None else s.replacement
            if (new_status, new_repl) != (s.status, s.replacement):
                step.append((sid, s.status, s.replacement, new_status, new_repl))
                s.status = new_status
                s.replacement = new_repl
                s.shown_replacement = new_repl
        if step:
            self._undo.append(step)
            del self._undo[:-self.MAX_HISTORY]
            self._redo.clear()
            self._changed()
        return len(step)

    def undo(self):
        """Returns the ids that changed (empty list when there is nothing to undo)."""
        if not self._undo:
            return []
        step = self._undo.pop()
        for sid, old_status, old_repl, _ns, _nr in step:
            s = self._by_id[sid]
            s.status, s.replacement, s.shown_replacement = old_status, old_repl, old_repl
        self._redo.append(step)
        self._changed()
        return [e[0] for e in step]

    def redo(self):
        if not self._redo:
            return []
        step = self._redo.pop()
        for sid, _os, _or, new_status, new_repl in step:
            s = self._by_id[sid]
            s.status, s.replacement, s.shown_replacement = new_status, new_repl, new_repl
        self._undo.append(step)
        self._changed()
        return [e[0] for e in step]

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    # -------------------------------------------------------------- decisions
    def accept(self, suggestion_id):
        self._apply([suggestion_id], "Accepted")

    def reject(self, suggestion_id):
        self._apply([suggestion_id], "Rejected")

    def reset(self, suggestion_id):
        self._apply([suggestion_id], "Pending")

    def accept_many(self, ids):
        self._apply(list(ids), "Accepted")

    def reject_many(self, ids):
        self._apply(list(ids), "Rejected")

    def reset_many(self, ids):
        self._apply(list(ids), "Pending")

    def set_replacement(self, suggestion_id, text):
        self._apply([suggestion_id], None, text)

    def accept_with_replacement(self, suggestion_id, text):
        """Accept and edit in one undoable step."""
        self._apply([suggestion_id], "Accepted", text)

    # ---------------------------------------------------------------- queries
    def accepted_suggestions(self):
        return [s for s in self.suggestions if s.status == "Accepted"]

    def counts(self):
        out = {"Pending": 0, "Accepted": 0, "Rejected": 0}
        for s in self.suggestions:
            out[s.status] = out.get(s.status, 0) + 1
        return out

    def categories(self):
        return sorted({s.category for s in self.suggestions})
