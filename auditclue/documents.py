"""Turn downloaded PBC documents into plain text."""

from html.parser import HTMLParser
from pathlib import Path

SKIPPED_TAGS = {"style", "script", "head", "svg"}
BLOCK_TAGS = {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "br", "table", "section"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIPPED_TAGS:
            self.skip_depth += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self.skip_depth -= 1

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def html_to_text(html):
    parser = _TextExtractor()
    parser.feed(html)
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line.strip(" |"))


def read_text(path):
    path = Path(path)
    if path.suffix == ".html":
        return html_to_text(path.read_text(errors="replace"))
    if path.suffix in (".csv", ".txt"):
        return path.read_text(errors="replace")
    return f"[{path.suffix} not extracted yet: {path.name}]"
