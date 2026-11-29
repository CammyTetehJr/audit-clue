"""Read downloaded PBC documents as plain text, ordered text cells, and table rows."""

import csv
import logging
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from pypdf import PdfReader

SKIPPED_TAGS = {"style", "script", "head", "svg"}
BLOCK_TAGS = {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "br", "table", "section"}
PUNCTUATION_ONLY = re.compile(r"^[.:\s]+$")
log = logging.getLogger(__name__)
FILENAME = re.compile(r"^(?P<document_id>doc-[0-9a-f]+)__(?P<doc_type>[a-z_]+)-(?P<ref>.+)\.(?P<ext>\w+)$")


@dataclass
class Document:
    document_id: str
    doc_type: str
    ref: str
    path: Path
    cells: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    text: str = ""

    def value(self, label):
        # Value printed right after a label, e.g. "Home address" -> "8391 Foundry Avenue; Marlow Heights".
        labels = [c.lower() for c in self.cells]
        target = label.lower()
        if target in labels[:-1]:
            return self.cells[labels.index(target) + 1]
        # PDFs often print label and value on one line.
        inline = next((c for c in self.cells if c.lower().startswith(target + " ")), None)
        return inline[len(label):].strip() if inline else None

    def table(self, *headers):
        # Rows below the first header row that contains every given header, as dicts.
        for i, row in enumerate(self.rows):
            if all(h in row for h in headers):
                body = []
                for r in self.rows[i + 1:]:
                    if len(r) != len(row) or r[0] == row[0]:
                        break
                    body.append(dict(zip(row, r)))
                return [r for r in body if r.get(row[0]) not in ("None recorded", "-")]
        return []


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip_depth = 0
        self.cells, self.rows, self.text_parts = [], [], []
        self._row, self._cell = None, None

    def handle_starttag(self, tag, attrs):
        if tag in SKIPPED_TAGS:
            self.skip_depth += 1
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = []
        if tag in BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self.skip_depth -= 1
        elif tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self.skip_depth:
            return
        self.text_parts.append(data)
        text = " ".join(data.split())
        if text and not PUNCTUATION_ONLY.match(text):
            self.cells.append(text)
        if self._cell is not None:
            self._cell.append(data)


def load(path):
    path = Path(path)
    match = FILENAME.match(path.name)
    if not match:
        return None
    doc = Document(match["document_id"], match["doc_type"], match["ref"], path)
    if match["ext"] == "html":
        parser = _Extractor()
        parser.feed(path.read_text(errors="replace"))
        doc.cells, doc.rows = parser.cells, parser.rows
        doc.text = "\n".join(doc.cells)
    elif match["ext"] == "csv":
        doc.rows = [r for r in csv.reader(path.read_text(errors="replace").splitlines()) if r]
        doc.cells = [c for r in doc.rows for c in r]
        doc.text = path.read_text(errors="replace")
    elif match["ext"] == "pdf":
        doc.text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        doc.cells = [line.strip() for line in doc.text.splitlines() if line.strip()]
    return doc


def load_all(docs_dir):
    docs = []
    for path in sorted(Path(docs_dir).iterdir()):
        try:
            doc = load(path)
        except Exception:  # a damaged or unexpected file must not hide the others
            log.exception("could not read %s", path.name)
            continue
        if doc:
            docs.append(doc)
    return docs


def html_to_cells(html):
    parser = _Extractor()
    parser.feed(html)
    return parser.cells


def html_to_text(html):
    parser = _Extractor()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.text_parts).splitlines())
    return "\n".join(line for line in lines if line.strip())


def read_text(path):
    path = Path(path)
    if path.suffix == ".html":
        return html_to_text(path.read_text(errors="replace"))
    doc = load(path)
    return doc.text if doc and doc.text else f"[{path.suffix} not extracted yet: {path.name}]"
