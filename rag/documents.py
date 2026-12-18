"""Split a directory of current policies into source-addressable passages."""

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class Passage:
    file: str
    title: str
    section: str
    page: int | None
    text: str

    @property
    def source(self) -> str:
        parts = [self.file, self.title, self.section]
        if self.page:
            parts.append(f"p. {self.page}")
        return " / ".join(filter(None, parts))

    @property
    def searchable(self) -> str:
        return f"{self.title} {self.section}\n{self.text}"


def split_text(text: str, limit: int = 900):
    """Keep short paragraphs together and split long ones at word boundaries."""
    text = " ".join(text.split())
    while len(text) > limit:
        end = text.rfind(" ", 0, limit + 1)
        if end < 1:
            end = limit
        yield text[:end]
        text = text[end:].lstrip()
    if text:
        yield text


def read_file(path: Path, name: str):
    title = path.stem
    if path.suffix.lower() == ".pdf":
        for number, page in enumerate(PdfReader(path).pages, 1):
            text = page.extract_text()
            if not text.strip():
                raise ValueError(
                    f"{name} page {number} has no text. Check for scans or blank pages."
                )
            for part in split_text(text):
                yield Passage(name, title, "", number, part)
        return

    section = ""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    block = []
    for line in [*lines, ""]:
        heading = re.match(r"^(#{1,6})\s+(.+)", line)
        if line.strip() and not heading:
            block.append(line)
            continue
        for part in split_text(" ".join(block)):
            yield Passage(name, title, section, None, part)
        block.clear()
        if heading:
            if heading[1] == "#":
                title, section = heading[2].strip(), ""
            else:
                section = heading[2].strip()


def load(directory: Path) -> list[Passage]:
    passages = []
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.suffix.lower() in {".md", ".txt", ".pdf"}:
            name = path.relative_to(directory).as_posix()
            document = list(read_file(path, name))
            if not document:
                raise ValueError(f"No policy text in {name}")
            passages.extend(document)
    if not passages:
        raise ValueError(f"No readable policies in {directory}")
    return passages
