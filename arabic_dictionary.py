"""Pure-Python reader for the AyaSpell (Hunspell) Arabic dictionary.

No extra packages are needed. It reads dictionaries/hunspell/ar.dic and ar.aff
(~466,000 stems + prefix/suffix rules) and can

  check(word)    -> True when the word is valid (stem + allowed prefixes/suffixes)
  suggest(word)  -> valid words reachable by fixing common Arabic confusions
                    (alef/hamza forms ا أ إ آ, ة/ه, ي/ى, ض/ظ)

AyaSpell: Taha Zerrouki et al., tri-licensed GPL 2+/LGPL 2.1+/MPL 1.1+ (see COPYING there).
"""
from itertools import combinations
from pathlib import Path
import pickle
import re

IGNORE_DEFAULT = "ًٌٍَُِّْـٰ"
STEM_PREFIXES = ("", "و", "ف", "ب", "ل", "ال", "وال", "فال", "بال", "لل", "ولل", "فلل", "ول", "فل", "وب", "فب")
ALEFS = "اأإآ"
CONFUSION = {
    # never suggest a madda (آ) or ة -> ه: both produced wrong guesses on real documents
    "ا": "اأإ", "أ": "اأإ", "إ": "اأإ", "آ": "اأإ",
    "ى": "يى", "ي": "يى",
    "ه": "ةه",
    "ض": "ضظ", "ظ": "ضظ",
}


class _Rule:
    __slots__ = ("flag", "strip", "add", "cond", "cont", "cross")

    def __init__(self, flag, strip, add, cond, cont, cross):
        self.flag, self.strip, self.add, self.cond, self.cont, self.cross = flag, strip, add, cond, cont, cross


class ArabicDictionary:
    def __init__(self, folder, data_dir=None):
        folder = Path(folder)
        self.dic_path = folder / "ar.dic"
        self.aff_path = folder / "ar.aff"
        self.cache_path = folder / "ar_cache.pkl"
        self._cache = {}
        self.extra = set()
        self.user_words = set()
        self.builtin_words = set()
        self.freq = {}
        if not self._load_cache():
            self._parse()
            self._save_cache()
        self._load_lists(Path(data_dir) if data_dir else folder.parent)

    # ------------------------------------------------------------ extra word lists
    def _load_lists(self, data_dir):
        """builtin_words.txt (extra valid words) and word_freq.tsv (frequencies used to rank suggestions)."""
        words = data_dir / "builtin_words.txt"
        freq = data_dir / "word_freq.tsv"
        try:
            if words.exists():
                self.builtin_words = {self.normalize(w) for w in words.read_text(encoding="utf-8-sig").split() if w}
            if freq.exists():
                for line in freq.read_text(encoding="utf-8-sig").splitlines():
                    word, _, count = line.partition("\t")
                    if word and count.strip().isdigit():
                        self.freq[word] = int(count)
        except OSError:
            pass
        self.extra = self.user_words | self.builtin_words

    # ------------------------------------------------------------ loading
    def _load_cache(self):
        try:
            if (self.cache_path.exists()
                    and self.cache_path.stat().st_mtime >= max(self.dic_path.stat().st_mtime,
                                                               self.aff_path.stat().st_mtime)):
                with open(self.cache_path, "rb") as fh:
                    (self.stems, self.sfx, self.pfx, self.max_sfx, self.max_pfx,
                     self.ignore, self.iconv) = pickle.load(fh)
                return True
        except Exception:
            pass
        return False

    def _save_cache(self):
        try:
            with open(self.cache_path, "wb") as fh:
                pickle.dump((self.stems, self.sfx, self.pfx, self.max_sfx, self.max_pfx,
                             self.ignore, self.iconv), fh, protocol=4)
        except OSError:
            pass

    def _parse(self):
        aliases = [frozenset()]            # 1-based
        self.ignore = IGNORE_DEFAULT
        self.iconv = {}
        cond_cache = {}
        raw_rules = []
        lines = self.aff_path.read_text(encoding="utf-8-sig").split("\n")
        group = {}
        for line in lines:
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if not parts:
                continue
            key = parts[0]
            if key == "AF" and len(parts) >= 2:
                blob = parts[1]
                if blob.isdigit():          # "AF 333" is the count header, not an alias
                    continue
                aliases.append(frozenset(blob[i:i + 2] for i in range(0, len(blob), 2)))
            elif key == "IGNORE" and len(parts) >= 2:
                self.ignore = parts[1]
            elif key == "ICONV" and len(parts) >= 3:
                self.iconv[parts[1]] = parts[2]
            elif key in ("PFX", "SFX"):
                if len(parts) == 4 and parts[2] in ("Y", "N"):
                    group[(key, parts[1])] = parts[2] == "Y"
                elif len(parts) >= 5:
                    raw_rules.append(parts[:5])

        self.sfx, self.pfx = {}, {}
        self.max_sfx = self.max_pfx = 0
        for kind, flag, strip, add, cond in raw_rules:
            cont = frozenset()
            if "/" in add:
                add, _, c = add.partition("/")
                cont = aliases[int(c)] if c.isdigit() and int(c) < len(aliases) else frozenset()
            strip = "" if strip == "0" else strip
            add = "" if add == "0" else add
            if cond == ".":
                rx = None
            else:
                rx = cond_cache.get((kind, cond))
                if rx is None:
                    try:
                        rx = re.compile(cond + "$" if kind == "SFX" else "^" + cond)
                    except re.error:
                        continue
                    cond_cache[(kind, cond)] = rx
            rule = _Rule(flag, strip, add, rx, cont, group.get((kind, flag), False))
            table = self.sfx if kind == "SFX" else self.pfx
            table.setdefault(add, []).append(rule)
            if kind == "SFX":
                self.max_sfx = max(self.max_sfx, len(add))
            else:
                self.max_pfx = max(self.max_pfx, len(add))

        self.stems = {}
        text = self.dic_path.read_text(encoding="utf-8-sig").split("\n")
        for line in text[1:]:
            if not line:
                continue
            stem, _, alias = line.partition("/")
            stem = stem.strip()
            if not stem:
                continue
            flags = aliases[int(alias)] if alias.isdigit() and int(alias) < len(aliases) else frozenset()
            old = self.stems.get(stem)
            self.stems[stem] = flags if old is None else (old | flags)

    # ------------------------------------------------------------- lookup
    def normalize(self, word):
        for src, dst in self.iconv.items():
            if src in word:
                word = word.replace(src, dst)
        return "".join(ch for ch in word if ch not in self.ignore)

    def _has(self, stem, *flags):
        have = self.stems.get(stem)
        return have is not None and all(f in have for f in flags)

    def _sfx_matches(self, t, need=None):
        for k in range(0, min(len(t) - 1, self.max_sfx) + 1):
            add = t[len(t) - k:] if k else ""
            for r in self.sfx.get(add, ()):
                if need is not None and need not in r.cont:
                    continue
                stem = t[:len(t) - k] + r.strip
                if stem and (r.cond is None or r.cond.search(stem)):
                    yield r, stem

    def _pfx_matches(self, t, need=None):
        for k in range(0, min(len(t) - 1, self.max_pfx) + 1):
            add = t[:k]
            for r in self.pfx.get(add, ()):
                if need is not None and need not in r.cont:
                    continue
                stem = r.strip + t[k:]
                if stem and (r.cond is None or r.cond.search(stem)):
                    yield r, stem

    def check(self, word):
        return self._score_word(word) > 0

    EXTRA_PREFIXES = ("", "و", "ف", "ب", "ل", "ك", "ال", "وال", "فال", "بال", "كال", "لل", "ولل", "فلل",
                      "ول", "فل", "وب", "فب", "وك", "فك")
    EXTRA_SUFFIXES = ("", "ه", "ها", "هم", "هن", "هما", "ك", "كما", "كم", "كن", "نا", "ي", "ات", "ين", "ون", "ان")

    def set_extra(self, words):
        """Your own words: accepted as correct (also with common prefixes and pronoun/plural endings)."""
        self.user_words = {self.normalize(w) for w in words if w and w.strip()}
        self.extra = self.user_words | self.builtin_words
        self._cache.clear()

    def _extra_ok(self, w):
        for p in self.EXTRA_PREFIXES:
            if not w.startswith(p):
                continue
            rest = w[len(p):]
            for q in self.EXTRA_SUFFIXES:
                if (not q or rest.endswith(q)) and rest[:len(rest) - len(q)] in self.extra:
                    return True
        return False

    def frequency(self, word):
        """Corpus frequency of a word or of its lemma after removing prefixes/endings (0 = unknown)."""
        w = self.normalize(word)
        if not self.freq:
            return 0
        best = self.freq.get(w, 0)
        for p in self.EXTRA_PREFIXES:
            if not w.startswith(p):
                continue
            rest = w[len(p):]
            for q in self.EXTRA_SUFFIXES:
                if not q or rest.endswith(q):
                    stem = rest[:len(rest) - len(q)]
                    if stem in self.freq and self.freq[stem] > best:
                        best = self.freq[stem]
        return best

    def _score_word(self, word):
        """0 = unknown; otherwise a richness score (number of flags of the matched stem)."""
        w = self.normalize(word)
        if not w:
            return 1
        hit = self._cache.get(w)
        if hit is None:
            hit = self._check(w)
            if not hit and self.extra and self._extra_ok(w):
                hit = 1
            self._cache[w] = hit
        return hit

    def _check(self, w):
        fl = self.stems.get(w)
        if fl is not None:
            return max(1, len(fl))
        # suffix only (one or two nested levels)
        for s1, t in self._sfx_matches(w):
            fl = self.stems.get(t)
            if fl and s1.flag in fl:
                return len(fl)
            for s2, t2 in self._sfx_matches(t, need=s1.flag):
                fl2 = self.stems.get(t2)
                if fl2 and s2.flag in fl2:
                    return len(fl2)
        # prefix, with or without suffix. A prefix flag may sit on the stem itself or in the
        # continuation flags of the suffix rule that is applied (often an empty suffix).
        for p1, u in self._pfx_matches(w):
            fl = self.stems.get(u)
            if fl and p1.flag in fl:
                return len(fl)
            for p2, u2 in self._pfx_matches(u, need=p1.flag):
                fl2 = self.stems.get(u2)
                if fl2 and p2.flag in fl2:
                    return len(fl2)
            if not p1.cross:
                continue
            for s1, t in self._sfx_matches(u):
                if not s1.cross:
                    continue
                fl = self.stems.get(t)
                if fl and s1.flag in fl and (p1.flag in fl or p1.flag in s1.cont):
                    return len(fl)
                for s2, t2 in self._sfx_matches(t, need=s1.flag):
                    if not s2.cross:
                        continue
                    fl2 = self.stems.get(t2)
                    if fl2 and s2.flag in fl2 and (
                            p1.flag in fl2 or p1.flag in s2.cont or p1.flag in s1.cont):
                        return len(fl2)
        return 0

    # ---------------------------------------------------------- suggestions
    def suggest(self, word, limit=4, max_candidates=600):
        """Valid words one to three confusable-letter edits away, best first."""
        w = self.normalize(word)
        if not w or self.check(w):
            return []
        if "آ" in w:                              # a madda is deliberate; never "correct" it
            return []
        stem_starts = {len(p) for p in STEM_PREFIXES if w.startswith(p)}
        positions = []
        for i, c in enumerate(w):
            if c not in CONFUSION:
                continue
            if c in ALEFS and i not in stem_starts:      # hamza guesses only where a word (stem) begins
                continue
            positions.append(i)
        if w.startswith("ال") and positions and positions[0] == 0:
            positions = positions[1:]          # keep the definite article's alef
        positions = positions[:9]
        tried = 0
        for changes in (1, 2, 3):
            found = {}
            for combo in combinations(positions, changes):
                variants = [w]
                for idx in combo:
                    opts = [c for c in CONFUSION[w[idx]] if c != w[idx]]
                    if w[idx] in "أإ":                 # hamza forms are not swapped with each other
                        opts = [c for c in opts if c == "ا"]
                    elif w[idx] == "ا":
                        opts = [c for c in opts if c in "أإ"]
                    variants = [v[:idx] + o + v[idx + 1:] for v in variants for o in opts]
                for cand in variants:
                    tried += 1
                    if tried > max_candidates:
                        break
                    score = self._score_word(cand)
                    if score:
                        found[cand] = score
                if tried > max_candidates:
                    break
            if found:
                ranked = sorted(found, key=lambda c: (-(self.frequency(c) if self.frequency(c) >= 1000 else 0), c.count("إ"), -found[c], c))
                return ranked[:limit]
            if tried > max_candidates:
                break
        return []
