"""Loads and saves the editable JSON files in the dictionaries/ folder."""
import json
import os
import re
from pathlib import Path

import default_data as dd

LEXICON = "common_errors.json"
TERMS = "custom_terms.json"
USER_RULES = "user_rules.json"
SETTINGS = "settings.json"
MY_WORDS = "my_words.json"
MY_CORRECTIONS = "my_corrections.json"
_DIAC = re.compile(r"[\u064B-\u065F\u0670\u0640]")


def clean_word(word):
    """Trim and drop diacritics so that a word is stored one way."""
    return _DIAC.sub("", str(word)).strip()


class RulesStore:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.warnings = []
        self.words = {}
        self.exact = {}
        self.terms = []
        self.user_rules = []
        self.settings = dict(dd.DEFAULT_SETTINGS)
        self.ensure_files()
        self.reload()

    # ---------- file helpers ----------
    def _path(self, name):
        return self.folder / name

    def _write(self, name, data):
        path = self._path(name)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def _read(self, name, default):
        path = self._path(name)
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return default
        except (OSError, json.JSONDecodeError) as exc:
            self.warnings.append(f"{name}: could not be read ({exc}). Built-in defaults are used.")
            return default

    def ensure_files(self):
        if not self._path(LEXICON).exists():
            self._write(LEXICON, {
                "_help": "Your own additions/overrides. The built-in list (about 600 entries) is always loaded. "
                         "words: wrong stem -> right stem (prefixes handled automatically). exact: whole "
                         "word/phrase, no prefixes. disabled: built-in entries to switch off.",
                "words": {},
                "exact": {},
                "disabled": [],
            })
        if not self._path(TERMS).exists():
            self._write(TERMS, {"_help": "Terms listed here are never changed.", "terms": []})
        if not self._path(USER_RULES).exists():
            self._write(USER_RULES, {"rules": dd.DEFAULT_USER_RULES})
        if not self._path(SETTINGS).exists():
            self._write(SETTINGS, dict(dd.DEFAULT_SETTINGS))
        if not self._path(MY_WORDS).exists():
            self._write(MY_WORDS, {"_help": "Words the dictionary check treats as correct.", "words": []})
        if not self._path(MY_CORRECTIONS).exists():
            self._write(MY_CORRECTIONS, {"_help": "Your own wrong -> right pairs. words: prefix-aware; "
                                                  "exact: phrases.", "words": {}, "exact": {}})

    # ---------- loading ----------
    def reload(self):
        self.warnings = []
        lex = self._read(LEXICON, {})
        if not isinstance(lex, dict):
            lex = {}
        # built-in lists first (so new releases add entries), then the file (your edits win)
        merged = dict(dd.build_words())
        merged.update(dict(lex.get("words", {})))
        exact = dict(dd.DEFAULT_EXACT)
        exact.update(dict(lex.get("exact", {})))
        disabled = {str(x).strip() for x in lex.get("disabled", [])}
        self.words = {str(k).strip(): str(v).strip() for k, v in merged.items()
                      if str(k).strip() and str(v).strip() and not str(k).startswith("_")
                      and str(k).strip() not in disabled}
        self.exact = {" ".join(str(k).split()): str(v) for k, v in exact.items()
                      if str(k).strip() and str(v).strip() and " ".join(str(k).split()) not in disabled}

        data = self._read(TERMS, {})
        terms = data.get("terms", []) if isinstance(data, dict) else data
        self.terms = [str(t).strip() for t in terms if str(t).strip()]

        data = self._read(USER_RULES, {})
        rules = data.get("rules", []) if isinstance(data, dict) else data
        self.user_rules = [r for r in rules if isinstance(r, dict)]

        data = self._read(MY_WORDS, {})
        mine = data.get("words", []) if isinstance(data, dict) else data
        self.my_words = []
        for w in mine:
            w = clean_word(w)
            if w and w not in self.my_words:
                self.my_words.append(w)

        data = self._read(MY_CORRECTIONS, {})
        data = data if isinstance(data, dict) else {}
        self.my_pairs = {clean_word(k): clean_word(v) for k, v in dict(data.get("words", {})).items()
                         if clean_word(k) and clean_word(v)}
        self.my_exact = {" ".join(str(k).split()): str(v).strip() for k, v in dict(data.get("exact", {})).items()
                         if str(k).strip() and str(v).strip()}
        self.words.update(self.my_pairs)          # your pairs override the built-in ones
        self.exact.update(self.my_exact)

        self.settings = dict(dd.DEFAULT_SETTINGS)
        data = self._read(SETTINGS, {})
        if isinstance(data, dict):
            for key in self.settings:
                if key in data:
                    self.settings[key] = bool(data[key])

    # ---------- saving ----------
    def save_user_rules(self, rules):
        self.user_rules = [dict(r) for r in rules]
        self._write(USER_RULES, {"rules": self.user_rules})

    def save_settings(self):
        self._write(SETTINGS, self.settings)

    def add_term(self, term):
        term = term.strip()
        if term and term not in self.terms:
            self.terms.append(term)
            self._write(TERMS, {"_help": "Terms listed here are never changed.", "terms": self.terms})

    # ---------- my words / my corrections / protected terms ----------
    @staticmethod
    def split_words(text):
        return [clean_word(w) for w in re.split(r"[\s,;،؛]+", str(text)) if clean_word(w)]

    def _save_my_words(self):
        self._write(MY_WORDS, {"_help": "Words the dictionary check treats as correct.", "words": self.my_words})

    def add_words(self, words):
        added = 0
        for w in words:
            w = clean_word(w)
            if w and w not in self.my_words:
                self.my_words.append(w)
                added += 1
        if added:
            self._save_my_words()
        return added

    def remove_words(self, words):
        gone = set(words)
        self.my_words = [w for w in self.my_words if w not in gone]
        self._save_my_words()

    def _save_my_corrections(self):
        self._write(MY_CORRECTIONS, {"_help": "Your own wrong -> right pairs. words: prefix-aware; exact: phrases.",
                                     "words": self.my_pairs, "exact": self.my_exact})

    def add_correction(self, wrong, right):
        """Returns an error message, or None when saved."""
        wrong, right = " ".join(str(wrong).split()), " ".join(str(right).split())
        if not wrong or not right:
            return "Both the wrong and the right form are needed."
        if wrong == right:
            return "The wrong and the right form are the same."
        if " " in wrong:
            self.my_exact[wrong] = right
            self.exact[wrong] = right
        else:
            wrong, right = clean_word(wrong), right
            self.my_pairs[wrong] = right
            self.words[wrong] = right
        self._save_my_corrections()
        return None

    def remove_correction(self, wrong):
        self.my_pairs.pop(wrong, None)
        self.my_exact.pop(wrong, None)
        self._save_my_corrections()

    def remove_term(self, term):
        if term in self.terms:
            self.terms.remove(term)
            self._write(TERMS, {"_help": "Terms listed here are never changed.", "terms": self.terms})
