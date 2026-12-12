"""DOCX loading and paragraph indexing. Never writes to the source file."""
from dataclasses import dataclass
from docx import Document

from docx_text import iter_paragraphs, text_of


@dataclass
class ParagraphRecord:
    index: int
    text: str
    location: str = "Body"


def load_document(path):
    document = Document(str(path))
    records = [ParagraphRecord(i, text_of(p), label)
               for i, (label, p) in enumerate(iter_paragraphs(document))]
    return document, records
