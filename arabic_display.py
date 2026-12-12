"""Display helper: makes Arabic readable in Tk 8.6 (Tkinter on Windows/Linux).

Tk 8.6 draws characters one by one: it neither joins Arabic letters nor reorders right-to-left text, so Arabic
appears disconnected and reversed. `visual()` converts logical text into what must be drawn left-to-right:
  1. letters are replaced by their joined presentation forms (U+FE70-FEFC), incl. lam-alef ligatures;
  2. right-to-left runs are reversed, numbers/Latin words stay left-to-right.
Only used for DISPLAY. Documents and the data inside the app always keep the normal logical text.
No third-party packages are required.
"""
import re

# letter: (isolated, final, initial, medial)   - 2-tuples are right-joining only
_FORMS = {
    "\u0621": ("\uFE80",),
    "\u0622": ("\uFE81", "\uFE82"), "\u0623": ("\uFE83", "\uFE84"), "\u0624": ("\uFE85", "\uFE86"),
    "\u0625": ("\uFE87", "\uFE88"), "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),
    "\u0627": ("\uFE8D", "\uFE8E"),
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"), "\u0629": ("\uFE93", "\uFE94"),
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"), "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"), "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),
    "\u062F": ("\uFEA9", "\uFEAA"), "\u0630": ("\uFEAB", "\uFEAC"),
    "\u0631": ("\uFEAD", "\uFEAE"), "\u0632": ("\uFEAF", "\uFEB0"),
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"), "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"), "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"), "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"), "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"), "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"), "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"), "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),
    "\u0648": ("\uFEED", "\uFEEE"), "\u0649": ("\uFEEF", "\uFEF0"),
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),
}
# lam + alef ligatures: alef variant -> (isolated, final)
_LAM_ALEF = {
    "\u0622": ("\uFEF5", "\uFEF6"), "\u0623": ("\uFEF7", "\uFEF8"),
    "\u0625": ("\uFEF9", "\uFEFA"), "\u0627": ("\uFEFB", "\uFEFC"),
}
_TRANSPARENT = set("\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0653\u0654\u0655\u0670")
_MIRROR = str.maketrans("()[]{}<>«»", ")(][}{><»«")
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_JOIN_NEUTRAL = set(".,:/-%")

ENABLED = True          # the app switches this with Rules -> Fix Arabic display (used by ArabicEntry)


def set_enabled(flag):
    global ENABLED
    ENABLED = bool(flag)


def is_rtl_letter(ch):
    """True for Arabic letters/marks (also their presentation forms), not for digits."""
    return bool(ch) and bool(_ARABIC_RE.match(ch[0])) and not ch[0].isdigit()


def has_arabic(text):
    return bool(_ARABIC_RE.search(text))


def _is_rtl_char(ch):
    return bool(_ARABIC_RE.match(ch))


def _shape(text):
    """Logical text -> list of (display_char, (logical indices...)) still in logical order."""
    n = len(text)
    out = []
    i = 0

    def prev_joins(idx):
        j = idx - 1
        while j >= 0 and text[j] in _TRANSPARENT:
            j -= 1
        return j >= 0 and (text[j] in _FORMS and len(_FORMS[text[j]]) == 4 or text[j] == "\u0640")

    def next_joins(idx):
        j = idx + 1
        while j < n and text[j] in _TRANSPARENT:
            j += 1
        return j < n and (text[j] in _FORMS and len(_FORMS[text[j]]) >= 2 or text[j] == "\u0640")

    while i < n:
        ch = text[i]
        if ch in _TRANSPARENT and out:
            base_char, base_src = out[-1]
            out[-1] = (base_char + ch, base_src + (i,))
            i += 1
            continue
        if ch in _FORMS:
            forms = _FORMS[ch]
            if ch == "\u0644" and i + 1 < n and text[i + 1] in _LAM_ALEF:
                iso, fin = _LAM_ALEF[text[i + 1]]
                out.append((fin if prev_joins(i) else iso, (i, i + 1)))
                i += 2
                continue
            if len(forms) == 1:
                out.append((forms[0], (i,)))
            else:
                pj = prev_joins(i)
                if len(forms) == 2:
                    out.append((forms[1] if pj else forms[0], (i,)))
                else:
                    nj = next_joins(i)
                    if pj and nj:
                        out.append((forms[3], (i,)))
                    elif pj:
                        out.append((forms[1], (i,)))
                    elif nj:
                        out.append((forms[2], (i,)))
                    else:
                        out.append((forms[0], (i,)))
        else:
            out.append((ch, (i,)))
        i += 1
    return out


def _classify(chars):
    """R, L (Latin/digit) or N (neutral) per element."""
    kinds = []
    for ch, _src in chars:
        first = ch[0]
        if _is_rtl_char(first) and not first.isdigit():
            kinds.append("R")
        elif first.isdigit():
            kinds.append("D")
        elif first.isalpha() or first == "_":      # "_" belongs to identifiers such as Q4_K_M
            kinds.append("L")
        else:
            kinds.append("N")
    # separators inside numbers (2026-11-29, 12.5) stay with the number
    for k in range(1, len(chars) - 1):
        if kinds[k] == "N" and chars[k][0] in _JOIN_NEUTRAL and chars[k - 1][0][0].isdigit() and chars[k + 1][0][0].isdigit():
            kinds[k] = "D"
    return kinds


def visual_with_map(text, base=None):
    """Return (visual_text, mapping) where mapping[i] is the tuple of logical indices of visual char i."""
    if not has_arabic(text):
        return text, [(i,) for i in range(len(text))]
    chars = _shape(text)
    kinds = _classify(chars)
    if base is None:
        base = "R"
        for k in kinds:
            if k in ("R", "L"):
                base = k
                break
    # resolve neutrals: take the direction of the neighbours when they agree, otherwise the base
    resolved = list(kinds)
    idx = 0
    while idx < len(kinds):
        if kinds[idx] != "N":
            idx += 1
            continue
        j = idx
        while j < len(kinds) and kinds[j] == "N":
            j += 1
        left = kinds[idx - 1] if idx > 0 else base
        right = kinds[j] if j < len(kinds) else base
        if left == "D":                     # a number counts as R when judging neutrals (Unicode rule N1)
            left = "R"
        if right == "D":
            right = "R"
        d = left if left == right else base
        for t in range(idx, j):
            resolved[t] = d
        idx = j
    resolved = ["L" if d == "D" else d for d in resolved]      # digits are drawn left-to-right
    # runs
    runs = []
    for item, d in zip(chars, resolved):
        if runs and runs[-1][0] == d:
            runs[-1][1].append(item)
        else:
            runs.append((d, [item]))
    if base == "R":
        runs.reverse()
    result = []
    for d, items in runs:
        if d == "R":
            items = [(c.translate(_MIRROR), src) for c, src in reversed(items)]
        result.extend(items)
    chars_out, mapping = [], []
    for c, src in result:                     # an item can be a letter plus its diacritics
        for ch in c:
            chars_out.append(ch)
            mapping.append(src)
    return "".join(chars_out), mapping


def visual(text, base=None):
    return visual_with_map(text, base)[0]


def visual_ranges(text, start, end, base=None):
    """Visual text plus the contiguous (begin, end) character ranges that show logical text[start:end]."""
    vis, mapping = visual_with_map(text, base)
    hits = [i for i, src in enumerate(mapping) if any(start <= s < end for s in src)]
    ranges = []
    for i in hits:
        if ranges and ranges[-1][1] == i:
            ranges[-1][1] = i + 1
        else:
            ranges.append([i, i + 1])
    return vis, [tuple(r) for r in ranges]


def wrap_logical(text, max_width, measure):
    """Greedy word wrap of logical text. measure(visual_string) -> pixel width.
    Returns a list of (line_text, offset_in_text)."""
    lines = []
    for para_start, para in _paragraphs(text):
        words = [(m.start(), m.group(0)) for m in re.finditer(r"\S+", para)]
        if not words:
            lines.append(("", para_start))
            continue
        cur_start = words[0][0]
        cur_end = words[0][0] + len(words[0][1])
        for pos, word in words[1:]:
            candidate = para[cur_start:pos + len(word)]
            if measure(visual(candidate)) <= max_width:
                cur_end = pos + len(word)
            else:
                lines.append((para[cur_start:cur_end], para_start + cur_start))
                cur_start, cur_end = pos, pos + len(word)
        lines.append((para[cur_start:cur_end], para_start + cur_start))
    return lines


def _paragraphs(text):
    pos = 0
    for part in text.split("\n"):
        yield pos, part
        pos += len(part) + 1
