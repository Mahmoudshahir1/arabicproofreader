"""System check: collects the facts that matter when something does not work on a computer."""
import os
import platform
import struct
import sys
import time
from pathlib import Path


def run_checks(root, engine=None, font_family=None, tk_version=None):
    root = Path(root)
    lines = []
    try:
        from version import VERSION
        lines.append(f"Arabic Proofreader {VERSION}")
    except ImportError:
        pass

    def add(ok, text):
        lines.append(("[ OK ] " if ok else "[FAIL] ") + text)

    add(sys.version_info >= (3, 9), f"Python {platform.python_version()} ({struct.calcsize('P') * 8}-bit) on "
                                    f"{platform.system()} {platform.release()}")
    if tk_version:
        add(True, f"Tk {tk_version}" + ("  (Arabic display fix is needed for Tk 8.6)" if str(tk_version).startswith("8.6") else ""))
    try:
        import docx
        add(True, f"python-docx {getattr(docx, '__version__', '?')}")
    except ImportError:
        add(False, "python-docx is not installed (run INSTALL_OFFLINE.bat or pip install python-docx)")
    try:
        import lxml  # noqa: F401
        add(True, "lxml is available")
    except ImportError:
        add(False, "lxml is not installed")
    if font_family:
        add(True, f"Font used for Arabic: {font_family}")
    for folder in ("dictionaries", "sessions", "output"):
        path = root / folder
        try:
            path.mkdir(exist_ok=True)
            probe = path / ".write_test"
            probe.write_text("x")
            probe.unlink()
            add(True, f"Folder '{folder}' is writable")
        except OSError as exc:
            add(False, f"Folder '{folder}' is not writable: {exc}")
    for name in ("hunspell/ar.dic", "hunspell/ar.aff", "builtin_words.txt", "word_freq.tsv"):
        add((root / "dictionaries" / name).exists(), f"dictionaries/{name}")
    if engine is not None:
        start = time.time()
        dictionary = engine.get_dictionary()
        if dictionary is None:
            add(False, "Dictionary could not be loaded: " + "; ".join(engine.warnings[-2:]))
        else:
            probe = ["الإدارة", "المدرسة", "والتقارير"]
            ok = all(dictionary.check(w) for w in probe) and not dictionary.check("الادارة")
            add(ok, f"Dictionary: {len(dictionary.stems):,} stems, {len(dictionary.builtin_words):,} extra words, "
                    f"{len(dictionary.freq):,} frequencies; loaded in {time.time() - start:.1f}s; self-test "
                    f"{'passed' if ok else 'FAILED'}")
        add(True, f"Curated corrections: {len(engine.words) + len(engine.exact):,}; "
                  f"your words: {len(engine.store.my_words):,}; custom rules: {len(engine.store.user_rules)}")
    if engine is not None and engine.warnings:
        lines.append("Warnings: " + " | ".join(engine.warnings))
    return "\n".join(lines)
