# Arabic_Proofreader  (version 7.1)

## What is new in version 7.1 (tested on two real reports of 22,000-30,000 words)
- **Document view for big documents:** pages are cut by estimated line heights and only the pages near the scroll
  position are drawn, so a 100-page report no longer produces a blank view. Word widths are measured once and cached.
- **Fewer wrong suggestions:** «بما في ذلك» is no longer turned into «بما في تلك»; the dictionary no longer turns
  ة into ه (الجيوسياسية), no longer invents a madda (ولايات -> ولآيات) and no longer swaps أ and إ; names such as
  السلمي are left alone; footnote marks like ".(1)", ":-" and abbreviations like "أ.د" no longer get a space.
- **Safe ى -> ي correction:** words ending in ى whose ي form is the only valid spelling (فى، التى، الاقتصادى،
  الأراضى) are now the safe type *Alef maqsura* (included in *Accept all*) instead of a dictionary guess.
- **Find-and-replace damage:** words broken by replacing «الى» with «إلى» (كالتإلى، الصومإلى) are repaired.
- More curated words (political and administrative vocabulary) and run-together phrases (لاتوجد -> لا توجد).
- 61 automated tests.

## What is new in version 7.0
- **Document view (like Word)** - menu View, or F6. Shows the document as a page: right-to-left paragraphs, fonts, bold,
  italic, colours, alignment, indents, tables (merged cells, right-to-left tables), headers, footers and footnotes.
  Suggestions are highlighted (yellow pending, green accepted, grey rejected). Switch between *Original* and
  *After accepted changes* to see the result before exporting. Click a highlight to select its suggestion; selecting a
  suggestion scrolls the page and flashes the word. Zoom with + / -. No pagination or images.
- **Arabic interface** - menu *Language / اللغة*. The whole app (menus, buttons, messages, reasons, dialogs, document
  view) switches to Arabic and the layout is mirrored right-to-left. Your choice is remembered. If the menu Arabic looks
  reversed on your computer, tick *Shape menu text* in the same menu.
- Fixed identifiers such as Q4_K_M being drawn in the wrong order.
- 56 automated tests (`run_tests.bat`).

## What is new in version 6.1
- **Tanween style rule:** words ending in alef + fathatan are rewritten with the fathatan on the letter before the
  alef (كبيراً -> كبيرًا, جداً -> جدًا). On by default; switch it off in Rules -> *Tanween style*. The curated
  tanween corrections follow the same style (عاجلا -> عاجلًا).
- **Arabic entry boxes:** the editable replacement box (and all Arabic input boxes in the dialogs) now show joined,
  right-to-left Arabic while you type, with a correct caret, selection and mouse clicks.
- Fixed the highlight position when a word carries diacritics.

## What is new in version 6
- **Bigger dictionary:** about 600 curated corrections (hamza, taa marbuta, tanween, names, places, words with ؤ/ئ),
  57,000 extra valid words (names and places included) and word frequencies that rank the dictionary suggestions.
- **Undo / redo** (Ctrl+Z / Ctrl+Y) and **saved sessions**: decisions are saved automatically and offered again
  when you reopen the same file.
- **Export as Word tracked changes** (File menu) and an automatic **change list** (`..._changes.csv`) next to every export.
- **Accuracy statistics** (Rules menu): how often you accept, reject or edit each type, with advice.
- **System check** (Help menu or `python cli.py --check`) for troubleshooting on any computer.
- **Progress bar** for large documents; the list updates in place for fast reviewing.
- **Automated tests:** `python -m unittest discover -s tests` (or double-click `run_tests.bat`).
- New grammar rules: «هذا/ذلك + feminine noun»; fixed a bug that turned «واحد» into «وأحد».
- `build_exe.bat` builds a Windows program with PyInstaller (written but untested).

Desktop app (Tkinter) that suggests Arabic spelling and punctuation fixes in `.docx` files.
You review every suggestion, then export a **new** reviewed copy. The original is never changed.

## Install and run
```bash
python -m pip install -r requirements.txt
python main.py
```
Python 3.9+. Microsoft Word is not required. On first run the `dictionaries/` folder is created automatically.

## Workflow
1. **Open DOCX** → **Run proofreading**.
2. Review suggestions: **Accept** (Enter / A), **Reject** (Delete / R), or edit the replacement text first.
3. Use **Accept all pending** (respects the Type/Status filters) or **Apply all & export…** to do everything at once.
4. **Export reviewed DOCX…** writes a new file.

## Apply all
- *Accept all pending* – accepts every pending suggestion in the current view. Use the **Type** filter to accept
  only one category (for example only Punctuation). Rejected ones stay rejected.
- *Reset shown to pending* – undo a bulk decision.
- *Apply all & export…* – accepts everything still pending and exports in one step.

## Adding your own words  (Rules -> Add words to the dictionary...)
| Tab | What it does |
|---|---|
| My words | Words the dictionary check treats as **correct** (names, technical terms, new words), also with prefixes (و ف ب ل ال) and common endings. Add one or many (spaces, commas or new lines) or import a `.txt` file. |
| Corrections (wrong -> right) | Your own mistake pairs. The app suggests the right form; single words also work with attached prefixes, wrong forms with spaces are replaced as phrases. Import a file with `wrong=right` lines. |
| Protected terms | Words/phrases that are never changed by any rule. |

The review panel has an **Add word...** button that opens the dialog with the selected word filled in.
Everything is saved at once in `dictionaries/my_words.json`, `my_corrections.json` and `custom_terms.json`; after
closing the dialog the document is checked again if you have not made decisions yet.
Command line: `python cli.py doc.docx --add-word ترانسفورمر --add-words-file words.txt --list`.

## Your own replacement rules  (Rules → Custom replacement rules…)
| Type | Example |
|---|---|
| Word ends with | every word ending in `ي` becomes `ى` |
| Word starts with | `ا` → `أ` at the start of a word |
| Contains | replace a letter sequence inside words |
| Whole word | replace one word (optionally also with prefixes و ف ب ل ال) |
| Regular expression | advanced patterns |

Options: exceptions (words that must never change), minimum word length, category label, and a **Test** box that
shows the result on a sample sentence. Rules are stored in `dictionaries/user_rules.json`.
Most Arabic words ending in ي are correct (عربي، الذي), so use exceptions and review each suggestion.

## Arabic display (Tkinter fix)
Tk 8.6 cannot join Arabic letters or reverse right-to-left text, so Arabic looked disconnected and back to front.
The app now draws Arabic through `arabic_display.py` (joined letters, correct order, own word-wrapping). Documents and
dictionaries are never changed by it. Turn it off in Rules -> *Fix Arabic display* if your Tk already shapes Arabic.
Text you type into an entry box appears as typed; the *Preview* line shows the joined result.

## Large Arabic dictionary (spell-check)
The app bundles the **AyaSpell** Arabic dictionary (about 290,000 stems with Hunspell prefix/suffix rules,
in `dictionaries/hunspell/`). It is read by a built-in pure-Python engine, so nothing extra is installed and no
internet is needed.
- Words that are not in the dictionary get a **Dictionary** suggestion: the closest valid spelling found by
  trying the usual confusions (ا أ إ آ, ة ه, ي ى, ض ظ). Example: الانترنت، الاحصائيات، اساتذه.
- These are **guesses**, so *Accept all pending* and *Apply all & export* leave them pending. To accept them,
  set **Type = Dictionary** and use *Accept all pending*.
- Names and technical terms that are not in the dictionary are simply left alone unless a different valid
  spelling exists. Use **Never change this word** (or `custom_terms.json`) for those.
- Switch it off in Rules → *Dictionary spell-check*. First use takes a few seconds, then a cache file is created.
- Limits: the dictionary cannot tell «مدرسه» (his teacher) from a typo of «مدرسة», so the curated lexicon and
  your custom rules still handle ه/ة and ي/ى cases. Verb forms with attached pronouns may not all be recognised.
- AyaSpell is by Taha Zerrouki et al., tri-licensed GPL 2+ / LGPL 2.1+ / MPL 1.1+ (see `dictionaries/hunspell/COPYING`).

## Dictionaries (`dictionaries/`)
- `common_errors.json` – `words`: wrong → right stem (prefixes و ف ب ل ال لل are handled automatically);
  `exact`: whole words/phrases without prefix handling. Add your own pairs.
- `custom_terms.json` – terms that are never changed (also filled by **Never change this word**).
- `user_rules.json` – custom rules. `settings.json` – the switches in the Rules menu.

## What is checked
Hamza/alef (الادارة، الاحد، إعتماد), taa marbuta (هامه), alef maqsura (مستشفي), tanween (عاجلا), common
phrases (انشاء الله، الى), repeated words, spaces around punctuation, double spaces, detached «و», and
تم/يتم + feminine noun (تم مراجعة → تمت مراجعة). Names, Latin terms, numbers, dates, URLs and citations are protected.
Scanned: body, tables (including merged cells), text boxes, headers, footers, footnotes, endnotes.

## Command line
```bash
python cli.py input.docx --list
python cli.py input.docx --apply-all -o output/fixed.docx --skip-category Grammar
```

## Notes and limits
- Rule-based, not a full Arabic grammar parser. Ambiguous cases (e.g. a final ه that is the pronoun «his») are
  suggestions only – reject them.
- Only changed characters are edited, so run formatting is kept; no tracked changes or comments are created.
- Test representative documents in your Word version before production use.

## Installing without internet
If `pip install -r requirements.txt` cannot reach pypi.org, run `INSTALL_OFFLINE.bat` (or
`python -m pip install --no-index --find-links wheels python-docx`). The `wheels` folder contains python-docx and
its dependencies for 64-bit Windows, Python 3.9 to 3.14.
