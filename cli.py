"""Command-line runner (useful for testing and batch work).

  python cli.py input.docx --list
  python cli.py input.docx --apply-all -o output/fixed.docx
  python cli.py input.docx --apply-all --skip-category Grammar --skip-category Spacing
"""
import argparse
from pathlib import Path

from word_reader import load_document
from proofreader import Proofreader
from word_exporter import export_corrected_document

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--list", action="store_true", help="print all suggestions")
    ap.add_argument("--add-word", action="append", default=[], help="add a word the dictionary must accept")
    ap.add_argument("--add-words-file", help="text file with words to add (spaces / commas / new lines)")
    ap.add_argument("--apply-all", action="store_true", help="accept everything and export")
    ap.add_argument("--skip-category", action="append", default=[])
    ap.add_argument("--tracked", action="store_true", help="export as Word tracked changes")
    ap.add_argument("--check", action="store_true", help="print a system check and exit")
    ap.add_argument("--include-guesses", action="store_true",
                    help="also apply 'Dictionary' guesses (skipped by default)")
    args = ap.parse_args()

    engine = Proofreader(ROOT / "dictionaries")
    if args.check:
        import diagnostics
        print(diagnostics.run_checks(ROOT, engine))
        return
    for w in engine.warnings:
        print("WARNING:", w)
    if not args.input:
        ap.error("the input .docx file is required")
    new_words = list(args.add_word)
    if args.add_words_file:
        with open(args.add_words_file, encoding="utf-8-sig") as fh:
            new_words += engine.store.split_words(fh.read())
    if new_words:
        print(f"Added {engine.store.add_words(new_words)} word(s) to my_words.json")
        engine.reload()
    _doc, records = load_document(args.input)
    suggestions = engine.check_document(records)
    if args.list or not args.apply_all:
        for s in suggestions:
            print(f"{s.id:>3} [{s.category}] {s.shown_original} -> {s.shown_replacement}   ({s.location} ¶{s.paragraph_index})")
    print(f"{len(suggestions)} suggestion(s)")
    if args.apply_all:
        skip = set(args.skip_category) | (set() if args.include_guesses else {"Dictionary"})
        accepted = [s for s in suggestions if s.category not in skip]
        out = args.output or str(ROOT / "output" / (Path(args.input).stem + "_proofread.docx"))
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        applied, skipped = export_corrected_document(args.input, out, accepted, tracked=args.tracked)
        print(f"Applied {applied} change(s) -> {out}" + ("  (tracked changes)" if args.tracked else ""))
        from changelog import write_change_list
        csv_path = str(Path(out).with_suffix("")) + "_changes.csv"
        write_change_list(csv_path, accepted)
        print("Change list ->", csv_path)
        for msg in skipped:
            print("SKIPPED:", msg)


if __name__ == "__main__":
    main()
