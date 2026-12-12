"""Rule-based Arabic spelling and punctuation engine.

Sources of suggestions (highest priority first):
  1. your custom rules        (dictionaries/user_rules.json, editable in the app)
  2. exact replacements       (dictionaries/common_errors.json -> "exact")
  3. word lexicon             (dictionaries/common_errors.json -> "words", prefix-aware)
  4. dictionary spell-check   (AyaSpell, ~290k stems; suggests the closest valid spelling)
  5. grammar / punctuation / spacing rules (switchable in the Rules menu)
Everything is only a *suggestion*; nothing is applied until you accept it.
"""
from dataclasses import dataclass
import re

from rules_store import RulesStore
import default_data as _dd
from arabic_dictionary import ArabicDictionary

WORD_CH = r"[\w\u064B-\u065F\u0670\u0640]"
W_BEFORE = rf"(?<!{WORD_CH})"
W_AFTER = rf"(?!{WORD_CH})"
WORD_RE = re.compile(rf"{WORD_CH}+")
DIAC_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")
TRAIL_DIAC_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]+$")
LATIN_OR_DIGIT = re.compile(r"[A-Za-z\d]")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|\S+@\S+\.\S+")
CITE_RE = re.compile(r"[\(\[【][^\)\]】\n]*\d[^\)\]】\n]*[\)\]】]")

PREFIX_FULL = r"(?:[وف]?(?:ال|لل|[بك]ال|[بل])?)"
PREFIX_ARTICLE = r"(?:[وف]?(?:ال|لل|[بك]ال))?"   # a prefix is only allowed together with the article
PUNCT = "،؛؟.,:!"
CLOSERS = ")]}»”’\"'…"
NBSP = "\u00a0"

ARABIC_TOKEN = re.compile(r"(?<![\w\u064B-\u065F\u0670\u0640])[\u0621-\u064A]{3,}(?![\w\u064B-\u065F\u0670\u0640])")
REPEAT_WORDS = ["في", "من", "على", "إلى", "الى", "عن", "مع", "أن", "ثم"]
TAM_MAP = {"تم": "تمت", "يتم": "تتم", "سيتم": "ستتم"}
DEMONSTRATIVE_EXCEPTIONS = {"الخليفة", "الداعية", "الراوية", "العلامة", "الحمزة", "الرحالة", "النسابة"}
PREPOSITIONS = {"في", "فى", "عن", "من", "على", "علي", "إلى", "الى", "بعد", "قبل", "مع", "ب", "ل"}
TAM_EXCEPTIONS = {"مباشرة", "عادة", "كافة", "دائمة"}

EXPLAIN = {
    "Taa marbuta": "Feminine nouns/adjectives end with ة, not ه. If this ه is the pronoun «his», reject.",
    "Alef maqsura": "Final ي/ى spelling: the standard form is «{right}».",
    "Tanween": "Tanween al-fath is written on the alef: «{right}».",
    "Hamza/Alef": "Hamza/alef spelling: the standard form is «{right}».",
    "Spelling": "Standard spelling: «{right}».",
}


def tanween_before_alef(word):
    """كبيراً -> كبيرًا : move the fathatan from the alef to the letter before it."""
    if len(word) >= 3 and word.endswith("\u0627\u064B") and "\u0621" <= word[-3] <= "\u064A":
        return word[:-2] + "\u064B\u0627"
    return word


def strip_diac(s):
    return DIAC_RE.sub("", s)


def vis(s):
    """Make spaces visible in the review list."""
    return s.replace(" ", "␣").replace(NBSP, "␣")


def classify(wrong, right):
    if wrong and right:
        if wrong[-1] == "ه" and right[-1] == "ة":
            return "Taa marbuta"
        if "\u064B" in right and "\u064B" not in wrong:
            return "Tanween"
        if wrong[-1] in "يى" and right[-1] in "يى" and wrong[-1] != right[-1]:
            return "Alef maqsura"
        if wrong[0] in "اأإآ" and right[0] in "اأإآ" and wrong[0] != right[0]:
            return "Hamza/Alef"
    return "Spelling"


@dataclass
class Suggestion:
    id: int
    paragraph_index: int
    start: int
    end: int
    original: str
    replacement: str
    category: str
    explanation: str
    context: str
    context_start: int = 0
    context_end: int = 0
    source: str = "built-in"
    location: str = "Body"
    shown_original: str = ""
    shown_replacement: str = ""
    status: str = "Pending"
    initial_replacement: str = ""


@dataclass
class Cand:
    start: int
    end: int
    original: str
    replacement: str
    category: str
    explanation: str
    source: str
    priority: int
    shown_original: str = ""
    shown_replacement: str = ""


# ------------------------------------------------------------- custom rules
class UserRule:
    KINDS = ("word", "ending", "beginning", "contains", "regex")

    def __init__(self, d):
        self.enabled = bool(d.get("enabled", True))
        self.kind = d.get("kind", "word")
        if self.kind not in self.KINDS:
            raise ValueError(f"Unknown rule kind: {self.kind}")
        self.find = str(d.get("find", ""))
        self.replace = str(d.get("replace", ""))
        if not self.find:
            raise ValueError("'Find' cannot be empty.")
        self.category = str(d.get("category") or "Custom")
        self.note = str(d.get("note", ""))
        exc = d.get("exceptions", [])
        if isinstance(exc, str):
            exc = re.split(r"[\s,،]+", exc.strip())
        self.exceptions = {strip_diac(x) for x in exc if x}
        try:
            self.min_length = int(d.get("min_length", 0) or 0)
        except (TypeError, ValueError):
            raise ValueError("Minimum length must be a number.")
        self.allow_prefixes = bool(d.get("allow_prefixes", False))
        self.rx = None
        if self.kind == "regex":
            try:
                self.rx = re.compile(self.find)
            except re.error as exc_:
                raise ValueError(f"Invalid regular expression: {exc_}")
        elif self.kind == "word":
            prefix = PREFIX_FULL if self.allow_prefixes else "(?:)"
            parts = [re.escape(x) for x in self.find.split(" ")]
            self.rx = re.compile(
                rf"{W_BEFORE}(?P<pre>{prefix})(?P<w>{'[ ' + NBSP + ']+'.join(parts)}){W_AFTER}")
        self.explanation = f"Custom rule: «{self.find}» → «{self.replace}»." + (f" {self.note}" if self.note else "")

    def _skip(self, token):
        return strip_diac(token) in self.exceptions or bool(LATIN_OR_DIGIT.search(token))

    def candidates(self, text):
        out = []
        if self.kind == "word":
            for m in self.rx.finditer(text):
                if strip_diac(m.group(0)) in self.exceptions:
                    continue
                out.append((m.start(), m.end(), m.group(0), m.group("pre") + self.replace))
        elif self.kind == "regex":
            for m in self.rx.finditer(text):
                if m.end() == m.start():
                    continue
                try:
                    rep = m.expand(self.replace)
                except (re.error, IndexError):
                    rep = self.replace
                out.append((m.start(), m.end(), m.group(0), rep))
        else:
            for m in WORD_RE.finditer(text):
                token = m.group(0)
                if self._skip(token):
                    continue
                core = TRAIL_DIAC_RE.sub("", token)
                if len(strip_diac(core)) < self.min_length:
                    continue
                if self.kind == "ending":
                    if not core.endswith(self.find):
                        continue
                    new = core[:len(core) - len(self.find)] + self.replace + token[len(core):]
                elif self.kind == "beginning":
                    if not token.startswith(self.find):
                        continue
                    new = self.replace + token[len(self.find):]
                else:
                    if self.find not in token:
                        continue
                    new = token.replace(self.find, self.replace)
                if new != token:
                    out.append((m.start(), m.end(), token, new))
        return out


# ---------------------------------------------------------------- the engine
class Proofreader:
    def __init__(self, folder):
        self.store = RulesStore(folder)
        self.warnings = []
        self._dictionary = None
        self._dictionary_failed = False
        self._suggest_cache = {}
        self.reload()

    # ---------- optional big dictionary ----------
    def dictionary_available(self):
        folder = self.store.folder / "hunspell"
        return (folder / "ar.dic").exists() and (folder / "ar.aff").exists()

    def get_dictionary(self):
        """Loaded on first use (about 1-2 seconds the first time, then cached on disk)."""
        if self._dictionary is None and not self._dictionary_failed:
            try:
                if not self.dictionary_available():
                    raise FileNotFoundError("dictionaries/hunspell/ar.dic and ar.aff not found")
                self._dictionary = ArabicDictionary(self.store.folder / "hunspell", self.store.folder)
                self._dictionary.set_extra(self.store.my_words)
            except Exception as exc:                      # keep the app usable without it
                self._dictionary_failed = True
                self.warnings.append(f"Dictionary spell-check disabled: {exc}")
        return self._dictionary

    @property
    def settings(self):
        return self.store.settings

    def set_setting(self, key, value):
        self.store.settings[key] = bool(value)
        self.store.save_settings()

    # ---------- loading / compiling ----------
    def reload(self):
        self.store.reload()
        self.warnings = list(self.store.warnings)
        if getattr(self, "_dictionary_failed", False):
            self._dictionary_failed = False
        words = self.store.words
        self.words = words
        self._suggest_cache = {}
        if self._dictionary is not None:
            self._dictionary.set_extra(self.store.my_words)
        self.exact = self.store.exact
        long_keys = [k for k in words if len(strip_diac(k)) >= 4]
        short_keys = [k for k in words if len(strip_diac(k)) < 4]
        self._rx_long = self._build_lex(long_keys, PREFIX_FULL)
        self._rx_short = self._build_lex(short_keys, PREFIX_ARTICLE)
        self._rx_exact = None
        if self.exact:
            alts = []
            for k in sorted(self.exact, key=len, reverse=True):
                alts.append(f"[ {NBSP}]+".join(re.escape(x) for x in k.split(" ")))
            self._rx_exact = re.compile(rf"{W_BEFORE}(?:{'|'.join(alts)}){W_AFTER}")
        self._rx_repeat = re.compile(
            rf"{W_BEFORE}({'|'.join(REPEAT_WORDS)})([ {NBSP}]+)\1{W_AFTER}")
        self.user_rules = []
        for i, d in enumerate(self.store.user_rules, 1):
            if not d.get("enabled", True):
                continue
            try:
                self.user_rules.append(UserRule(d))
            except ValueError as exc:
                self.warnings.append(f"Custom rule #{i} skipped: {exc}")

    @staticmethod
    def _build_lex(keys, prefix):
        if not keys:
            return None
        alt = "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
        return re.compile(rf"{W_BEFORE}(?P<pre>{prefix})(?P<stem>{alt}){W_AFTER}")

    # ---------- rule preview helpers (used by the rules dialog) ----------
    @staticmethod
    def validate_rule(d):
        try:
            UserRule(d)
        except ValueError as exc:
            return str(exc)
        return None

    @staticmethod
    def preview_rule(d, sample):
        rule = UserRule(dict(d, enabled=True))
        cands = sorted(rule.candidates(sample), key=lambda c: c[0], reverse=True)
        out = sample
        for start, end, _orig, rep in cands:
            out = out[:start] + rep + out[end:]
        return out, len(cands)

    # ---------- protection ----------
    def _protected_spans(self, text):
        spans = [m.span() for m in URL_RE.finditer(text)]
        spans += [m.span() for m in CITE_RE.finditer(text)]
        spans += [m.span() for m in WORD_RE.finditer(text) if LATIN_OR_DIGIT.search(m.group(0))]
        for term in list(self.store.terms) + list(_dd.BUILTIN_TERMS):
            for m in re.finditer(rf"{W_BEFORE}{re.escape(term)}{W_AFTER}", text):
                spans.append(m.span())
        return spans

    @staticmethod
    def _overlaps(spans, start, end):
        return any(start < e and end > s for s, e in spans)

    # ---------- candidate generation ----------
    def _candidates(self, text):
        out = []
        st = self.settings

        for rule in self.user_rules:
            for start, end, orig, rep in rule.candidates(text):
                out.append(Cand(start, end, orig, rep, rule.category, rule.explanation,
                                "custom rule", 0, orig, rep))

        if self._rx_exact:
            for m in self._rx_exact.finditer(text):
                key = " ".join(m.group(0).split())
                rep = self.exact.get(key)
                if rep and st.get("tanween_before_alef"):
                    rep = tanween_before_alef(rep)
                if rep and rep != m.group(0):
                    cat = classify(key, rep)
                    out.append(Cand(m.start(), m.end(), m.group(0), rep, cat,
                                    EXPLAIN[cat].format(right=rep), "dictionary", 1, m.group(0), rep))

        for rx in (self._rx_long, self._rx_short):
            if not rx:
                continue
            for m in rx.finditer(text):
                stem = m.group("stem")
                right = self.words[stem]
                cat = classify(stem, right)
                if st.get("tanween_before_alef"):
                    right = tanween_before_alef(right)
                rep = m.group("pre") + right
                if rep == m.group(0):
                    continue
                out.append(Cand(m.start(), m.end(), m.group(0), rep, cat,
                                EXPLAIN[cat].format(right=rep), "dictionary", 2, m.group(0), rep))

        for m in re.finditer(rf"{W_BEFORE}([\u0621-\u064A]{{2,}})إلى{W_AFTER}", text):
            # a blind find-and-replace of «الى» -> «إلى» also hit words such as كالتالى -> كالتإلى
            word = m.group(0)
            right = m.group(1) + "الي"
            out.append(Cand(m.start(), m.end(), word, right, "Spelling",
                            f"A find-and-replace turned «الى» into «إلى» inside a word. Standard form: «{right}».",
                            "built-in", 1, word, right))

        if st.get("repeated_words"):
            for m in self._rx_repeat.finditer(text):
                word = m.group(1)
                rep = self.exact.get(word, word)
                out.append(Cand(m.start(), m.end(), m.group(0), rep, "Repeated word",
                                "Remove the accidental repeated word.", "built-in", 1,
                                vis(m.group(0)), rep))

        if st.get("tam_feminine"):
            for m in re.finditer(
                    rf"{W_BEFORE}(تم|يتم|سيتم)(?=[ {NBSP}]+((?:ال)?[\u0621-\u064A]{{3,}}ة){W_AFTER})", text):
                nxt = re.match(rf"[ {NBSP}]+((?:ال)?[\u0621-\u064A]{{3,}}ة)", text[m.end():]).group(1)
                if nxt in TAM_EXCEPTIONS:
                    continue
                rep = TAM_MAP[m.group(1)]
                out.append(Cand(m.start(), m.end(), m.group(1), rep, "Grammar",
                                f"The verb should agree with the feminine noun «{nxt}»: «{rep}». "
                                "Verify the sentence before accepting.", "built-in", 3,
                                m.group(1), rep))

        if st.get("tam_feminine"):
            for m in re.finditer(
                    rf"{W_BEFORE}(هذا|ذلك)(?=[ {NBSP}]+(ال[\u0621-\u064A]{{3,}}ة){W_AFTER})", text):
                nxt = re.match(rf"[ {NBSP}]+(ال[\u0621-\u064A]{{3,}}ة)", text[m.end():]).group(1)
                if nxt in DEMONSTRATIVE_EXCEPTIONS:
                    continue
                before = re.search(rf"({WORD_CH}+)[ {NBSP}]*$", text[:m.start()])
                if before and before.group(1) in PREPOSITIONS:
                    continue                      # «بما في ذلك X», «عن ذلك X»: fixed phrases
                rep = "هذه" if m.group(1) == "هذا" else "تلك"
                out.append(Cand(m.start(), m.end(), m.group(1), rep, "Grammar",
                                f"«{nxt}» is feminine, so the demonstrative should be «{rep}». "
                                "Verify the sentence before accepting.", "built-in", 3, m.group(1), rep))

        if st.get("attach_waw"):
            for m in re.finditer(rf"{W_BEFORE}و([ {NBSP}]+)(?=[\u0621-\u064A])", text):
                out.append(Cand(m.start(), m.end(), m.group(0), "و", "Spacing",
                                "The conjunction «و» is attached to the following word.",
                                "built-in", 3, vis(m.group(0)), "و"))

        if st.get("double_spaces"):
            for m in re.finditer(r"(?<=\S)[ ]{2,}(?=\S)", text):
                out.append(Cand(m.start(), m.end(), m.group(0), " ", "Spacing",
                                "Collapse repeated spaces into one.", "built-in", 5,
                                vis(m.group(0)), "␣"))

        if st.get("tanween_before_alef"):
            for m in WORD_RE.finditer(text):
                word = m.group(0)
                new = tanween_before_alef(word)
                if new != word:
                    out.append(Cand(m.start(), m.end(), word, new, "Tanween style",
                                    "Style: the fathatan is written on the letter before the alef "
                                    f"(«{new}»). Switch this off in Rules if you prefer the alef first.",
                                    "style rule", 4, word, new))

        if st.get("dictionary_check"):
            out += self._dictionary_cands(text)

        if st.get("punctuation"):
            out += self._punctuation(text)
        return out

    def _dictionary_cands(self, text):
        dictionary = self.get_dictionary()
        if dictionary is None:
            return []
        out = []
        for m in ARABIC_TOKEN.finditer(text):
            word = m.group(0)
            if word in self._suggest_cache:
                options = self._suggest_cache[word]
            else:
                options = [] if dictionary.check(word) else dictionary.suggest(word)
                self._suggest_cache[word] = options
            if not options:
                continue
            note = ""
            if len(options) > 1:
                note = " Other possibilities: " + "، ".join(options[1:]) + " (edit the suggestion if needed)."
            if len(word) >= 3 and word[:-1] == options[0][:-1] and {word[-1], options[0][-1]} == {"ى", "ي"}:
                right = options[0]
                out.append(Cand(m.start(), m.end(), word, right, "Alef maqsura",
                                EXPLAIN["Alef maqsura"].format(right=right), "dictionary check", 3, word, right))
                continue
            out.append(Cand(m.start(), m.end(), word, options[0], "Dictionary",
                            f"«{word}» is not in the Arabic dictionary. Closest valid spelling: "
                            f"«{options[0]}». This is a guess – check the sentence.{note}",
                            "dictionary check", 3, word, options[0]))
        return out

    @staticmethod
    def _punctuation(text):
        out = []
        for m in re.finditer(rf"[ {NBSP}]+([{re.escape(PUNCT)}])", text):
            if m.start() == 0 or text[m.start() - 1] == "\n":
                continue
            nxt = text[m.end():m.end() + 1]
            prev = text[m.start() - 1]
            if m.group(1) in ".,:" and nxt.isdigit() and prev.isdigit():
                continue
            out.append(Cand(m.start(), m.end(), m.group(0), m.group(1), "Punctuation",
                            "Remove whitespace immediately before punctuation.", "built-in", 4,
                            vis(m.group(0)), m.group(1)))
        for m in re.finditer(rf"[{re.escape(PUNCT)}]", text):
            i, ch = m.start(), m.group(0)
            nxt = text[i + 1:i + 2]
            prev = text[i - 1:i] if i else ""
            if not nxt or nxt.isspace() or nxt.isdigit():
                continue
            if nxt in PUNCT or nxt in CLOSERS or prev in PUNCT or prev == "…":
                continue
            if nxt in "(-–—*[":                       # footnote marks ".(1)", ":-", "؟(*)" are deliberate
                continue
            if ch == "." and nxt.isalpha():           # abbreviations such as أ.د or أح.د
                k = i
                while k > 0 and text[k - 1].isalpha():
                    k -= 1
                if i - k <= 2:
                    continue
            if ch in ".,:" and prev.isascii() and prev.isalnum() and nxt.isascii() and nxt.isalnum():
                continue
            if ch == ":" and text[i + 1:i + 3] == "//":
                continue
            out.append(Cand(i, i + 1, ch, ch + " ", "Punctuation", "Add a space after punctuation.",
                            "built-in", 4, ch, ch + "␣"))
        return out

    def check_document(self, paragraphs, progress=None):
        """progress(done, total) is called every few paragraphs (used for the progress bar)."""
        found, next_id = [], 1
        total = len(paragraphs)
        for done, record in enumerate(paragraphs):
            if progress and done % 25 == 0:
                progress(done, total)
            text = record.text
            if not text.strip():
                continue
            protected = self._protected_spans(text)
            cands = [c for c in self._candidates(text)
                     if c.original != c.replacement and not self._overlaps(protected, c.start, c.end)]
            chosen = []
            for c in sorted(cands, key=lambda c: (c.priority, -(c.end - c.start), c.start)):
                if not any(c.start < k.end and c.end > k.start for k in chosen):
                    chosen.append(c)
            for c in sorted(chosen, key=lambda c: c.start):
                lo = max(0, c.start - 55)
                context = text[lo:min(len(text), c.end + 55)]
                found.append(Suggestion(
                    next_id, record.index, c.start, c.end, c.original, c.replacement, c.category,
                    c.explanation, context, c.start - lo, c.end - lo, c.source,
                    getattr(record, "location", "Body"), c.shown_original or c.original,
                    c.shown_replacement or c.replacement, initial_replacement=c.replacement))
                next_id += 1
        return found
