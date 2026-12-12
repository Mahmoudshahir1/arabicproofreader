"""Exports accepted suggestions into a separate DOCX copy.

The original is re-opened and never modified. Only the characters that actually change
are edited, so run formatting, tables, images and fields are preserved. Standard
WordprocessingML only (no tracked changes, no comments).
"""
import os
from docx import Document

from docx_text import (RevisionInfo, flush_parts, iter_paragraphs, minimal_edit, replace_range,
                       replace_range_tracked, text_of)


def export_corrected_document(source_path, destination_path, accepted_suggestions, tracked=False,
                              author="Arabic Proofreader"):
    """Returns (applied_count, skipped_messages).

    tracked=True records every change as a Word tracked change (accept/reject them in Word's Review tab)."""
    source = os.path.abspath(str(source_path))
    destination = os.path.abspath(str(destination_path))
    if os.path.normcase(source) == os.path.normcase(destination):
        raise ValueError("The output path must differ from the original file.")
    if os.path.exists(destination) and os.path.samefile(source, destination):
        raise ValueError("The output path must differ from the original file.")

    doc = Document(source)
    paragraphs = iter_paragraphs(doc)
    grouped = {}
    for s in accepted_suggestions:
        grouped.setdefault(s.paragraph_index, []).append(s)

    applied, skipped = 0, []
    rev = RevisionInfo(author) if tracked else None
    for index, suggestions in grouped.items():
        if index >= len(paragraphs):
            raise ValueError("Document structure changed since proofreading.")
        _label, p = paragraphs[index]
        for s in sorted(suggestions, key=lambda x: x.start, reverse=True):   # right to left
            if s.replacement == s.original:
                continue
            if text_of(p)[s.start:s.end] != s.original:
                skipped.append(f"Text changed since review: {s.original!r}")
                continue
            a, b, new = minimal_edit(s.original, s.replacement)
            try:
                if tracked:
                    replace_range_tracked(p, s.start + a, s.start + b, new, rev)
                else:
                    replace_range(p, s.start + a, s.start + b, new)
                applied += 1
            except ValueError as exc:
                skipped.append(f"{s.original!r}: {exc}")
    flush_parts(doc)
    doc.save(destination)
    return applied, skipped
