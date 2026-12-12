"""Saves your Accept / Reject decisions so that you can close the app and continue later.

A session file is named after the SHA-1 of the .docx, so the same file is recognised again even if it moves.
Sessions live in the `sessions` folder next to the app.
"""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path


def file_hash(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def suggestion_key(s):
    return [s.paragraph_index, s.start, s.end, s.original, s.category]


class SessionStore:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _path(self, digest):
        return self.folder / f"{digest}.json"

    def save(self, digest, source_name, suggestions):
        decided = [s for s in suggestions if s.status != "Pending" or s.replacement != _orig_repl(s)]
        if not decided:
            self.forget(digest)
            return 0
        self.folder.mkdir(parents=True, exist_ok=True)
        data = {
            "source": source_name,
            "saved": datetime.now().isoformat(timespec="seconds"),
            "decisions": [{"key": suggestion_key(s), "status": s.status, "replacement": s.replacement}
                          for s in decided],
        }
        tmp = self._path(digest).with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self._path(digest))
        return len(decided)

    def load(self, digest):
        try:
            return json.loads(self._path(digest).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def forget(self, digest):
        try:
            self._path(digest).unlink()
        except OSError:
            pass

    @staticmethod
    def restore(data, suggestions):
        """Apply saved decisions; returns how many matched."""
        index = {tuple(suggestion_key(s)): s for s in suggestions}
        done = 0
        for d in (data or {}).get("decisions", []):
            s = index.get(tuple(d.get("key", [])))
            if s is not None:
                s.status = d.get("status", "Pending")
                s.replacement = d.get("replacement", s.replacement)
                s.shown_replacement = s.replacement
                done += 1
        return done


def _orig_repl(s):
    return getattr(s, "initial_replacement", s.replacement)
