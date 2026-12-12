"""Writes the list of applied changes (CSV that opens in Excel, UTF-8 with BOM)."""
import csv


def write_change_list(path, suggestions):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["No.", "Where", "Paragraph", "Type", "Original", "Replacement", "Source", "Reason"])
        for n, s in enumerate(suggestions, 1):
            w.writerow([n, s.location, s.paragraph_index + 1, s.category, s.original, s.replacement,
                        s.source, s.explanation])
    return len(suggestions)
