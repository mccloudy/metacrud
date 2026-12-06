"""The built-in help: the guide, the worked examples and a starter template.

The texts are files inside the package, so they can be shown with no network
connection and from the single-file build:

    syntax      the guide: keys, prefixes, vocabularies, scopes, templates
    examples    worked examples, as commands with their output
    template    a starter template to save and edit

The guide and the examples are written in Markdown.  For the terminal they are
turned into plain text: headings underlined, code indented, tables laid out in
columns.  No colour or control codes are used, so the text reads the same in
any terminal on Windows or Linux, through a pager, or saved to a file.
"""
from __future__ import annotations

import pkgutil
import re
import textwrap
from typing import List, Tuple

from .model import ImprintError

# Topic name, one-line description, file name inside imprint/help/.
HELP_TOPICS: Tuple[Tuple[str, str, str], ...] = (
    ("syntax", "the guide: keys, prefixes, vocabularies, scopes and templates", "guide.md"),
    ("examples", "worked examples, as commands with their output", "examples.md"),
    ("template", "a starter template to save and edit", "starter.template"),
)


def help_topics() -> List[Tuple[str, str]]:
    """The help topics, each as (name, one-line description)."""
    return [(name, description) for name, description, _ in HELP_TOPICS]


def help_text(topic: str, markdown: bool = False) -> str:
    """Return the text of a help topic such as "syntax".

    The guide and the examples come as plain text for a terminal, or as the
    Markdown they are written in when markdown is true.  The starter template
    is the same either way.  Raises ImprintError if there is no such topic.
    """
    for name, _, filename in HELP_TOPICS:
        if name == topic:
            text = _read(filename)
            if markdown or not filename.endswith(".md"):
                return text
            return plain_text(text)
    raise ImprintError("no help topic %r (topics: %s)"
                       % (topic, ", ".join(name for name, _, _ in HELP_TOPICS)))


def _read(filename: str) -> str:
    try:
        data = pkgutil.get_data(__package__, "help/" + filename)
    except OSError as exc:
        raise ImprintError("the help file %s cannot be read (%s); reinstall imprint"
                           % (filename, exc))
    if data is None:
        raise ImprintError("the help file %s cannot be read; reinstall imprint" % filename)
    return data.decode("utf-8")


# The widest line the plain text is laid out to, leaving room in an 80-column terminal.
_WIDTH = 78
_HEADING = re.compile(r"^(#{1,3}) (.*)$")
_UNDERLINE = {1: "=", 2: "-", 3: "~"}
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def plain_text(markdown: str) -> str:
    """Turn the Markdown the help is written in into plain text for a terminal.

    Handles what the help documents use: headings, fenced code blocks, tables,
    bold text and links.  Text in backticks keeps its backticks.
    """
    renderer = _PlainRenderer()
    for line in markdown.splitlines():
        renderer.read_line(line)
    return renderer.finish()


class _PlainRenderer:
    """Collects the plain-text lines of a Markdown document as its lines are read."""

    def __init__(self) -> None:
        self.lines: List[str] = []
        self.in_code = False
        self.table: List[List[str]] = []

    def read_line(self, line: str) -> None:
        if line.startswith("```"):
            self.in_code = not self.in_code
            return
        if self.in_code:
            self.lines.append(("    " + line).rstrip())
            return
        if line.startswith("|"):
            self.table.append(_cells(line))
            return
        self._end_table()
        heading = _HEADING.match(line)
        if heading:
            self._heading(len(heading.group(1)), _inline(heading.group(2)))
        else:
            self.lines.append(_inline(line))

    def finish(self) -> str:
        self._end_table()
        return "\n".join(self.lines) + "\n"

    def _heading(self, level: int, text: str) -> None:
        if level == 1:
            text = text.upper()
        self.lines.append(text)
        self.lines.append(_UNDERLINE[level] * len(text))

    def _end_table(self) -> None:
        if self.table:
            header, rows = self.table[0], self.table[2:]
            self.lines.extend(_table_lines(header, rows))
            self.table = []


def _inline(text: str) -> str:
    """A line of prose without bold marks, and with a link reduced to its words."""
    return _LINK.sub(r"\1", _BOLD.sub(r"\1", text))


def _cells(line: str) -> List[str]:
    """The cells of one table row."""
    return [_inline(cell.strip()) for cell in line.strip().strip("|").split("|")]


def _table_lines(header: List[str], rows: List[List[str]]) -> List[str]:
    """A table in columns if that fits the width, otherwise one short list per row."""
    widths = [max(len(row[column]) for row in [header] + rows)
              for column in range(len(header))]
    if sum(widths) + 2 * (len(widths) - 1) <= _WIDTH:
        return _column_lines(header, rows, widths)
    return _list_lines(header, rows)


def _column_lines(header: List[str], rows: List[List[str]], widths: List[int]) -> List[str]:
    rule = ["-" * width for width in widths]
    return ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
            for row in [header, rule] + rows]


def _list_lines(header: List[str], rows: List[List[str]]) -> List[str]:
    """Each row as its first cell, then the other cells below it, labelled and wrapped."""
    lines: List[str] = []
    for row in rows:
        if lines:
            lines.append("")
        lines.append(row[0])
        for label, cell in zip(header[1:], row[1:]):
            lines.extend(textwrap.wrap("%s: %s" % (label, cell), _WIDTH, initial_indent="    ",
                                       subsequent_indent="      ",
                                       break_on_hyphens=False, break_long_words=False))
    return lines
