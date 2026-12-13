# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""The built-in help: the guide, the worked examples, a starter template and
the example set.

The texts are files inside the package, so they can be shown with no network
connection and from the single-file build:

    syntax      the guide: keys, prefixes, vocabularies, scopes, templates
    examples    worked examples, as commands with their output
    template    a starter template to save and edit
    config      the example metacrud.conf, every setting explained
    vocabulary  the example vocabulary.conf, every setting explained

The last two belong to the example set (metacrud/example/): a configuration
file, a template and a vocabulary with its settings, each commented so that
it can be read on its own.  `write_examples` copies the set into a folder.

The guide and the examples are written in Markdown.  For the terminal they are
turned into plain text: headings underlined, code indented, tables laid out in
columns.  No color or control codes are used, so the text reads the same in
any terminal on Windows or Linux, through a pager, or saved to a file.
"""
from __future__ import annotations

import os
import pkgutil
import re
import textwrap
from typing import List, Tuple

from .model import MetacrudError
from .vocabulary import Vocabulary, bundled_vocabularies

_EXAMPLE_FOLDER = "example/"
# The files of the example set, as paths inside metacrud/example/.
EXAMPLE_FILES: Tuple[str, ...] = (
    "metacrud.conf",
    "templates/weather.template",
    "vocabularies/weather/vocabulary.conf",
    "vocabularies/weather/weather.ttl",
)

# Stands for the one help document that is not a file: it is made from the
# bundled vocabularies, so their notices are written in one place only.
_LICENSES = "licenses.md"
_LICENSES_OPENING = """\
# Licenses of the bundled vocabularies

The vocabularies that come with metacrud are each under a license of their
own. This is what each license asks to be said, vocabulary by vocabulary.
"""

# Topic name, one-line description, file inside the package.
HELP_TOPICS: Tuple[Tuple[str, str, str], ...] = (
    ("syntax", "the guide: keys, prefixes, vocabularies, scopes and templates",
     "help/guide.md"),
    ("examples", "worked examples, as commands with their output", "help/examples.md"),
    ("template", "a starter template to save and edit", "help/starter.template"),
    ("config", "an example metacrud.conf, every setting explained",
     _EXAMPLE_FOLDER + "metacrud.conf"),
    ("vocabulary", "an example vocabulary.conf, every setting explained",
     _EXAMPLE_FOLDER + "vocabularies/weather/vocabulary.conf"),
    ("licenses", "the licenses and notices of the bundled vocabularies", _LICENSES),
)


def help_topics() -> List[Tuple[str, str]]:
    """The topics of the built-in help.

    Returns:
        Each topic as its name and a one-line description, in the order
        ``metacrud help`` lists them.

    Example:
        >>> [name for name, description in metacrud.help_topics()]
        ['syntax', 'examples', 'template', 'config', 'vocabulary', 'licenses']
    """
    return [(name, description) for name, description, _ in HELP_TOPICS]


def help_text(topic: str, markdown: bool = False) -> str:
    """Get the text of a help topic.

    Args:
        topic: The topic's name, one of :func:`help_topics`.
        markdown: Return the guide and the examples as the Markdown they
            are written in, instead of plain text for a terminal.  The
            other topics are the same either way.

    Returns:
        The text.

    Raises:
        MetacrudError: There is no such topic, or the text that comes
            with metacrud cannot be read.

    Example:
        >>> metacrud.help_text("syntax").splitlines()[0]
        'THE METACRUD GUIDE'
        >>> metacrud.help_text("syntax", markdown=True).splitlines()[0]
        '# The metacrud guide'
    """
    for name, _, filename in HELP_TOPICS:
        if name == topic:
            text = license_notices() if filename == _LICENSES else _read(filename)
            if markdown or not filename.endswith(".md"):
                return text
            return plain_text(text)
    raise MetacrudError("no help topic %r (topics: %s)"
                        % (topic, ", ".join(name for name, _, _ in HELP_TOPICS)))


def license_notices() -> str:
    """The licenses and notices of the bundled vocabularies, as a Markdown document.

    Each notice is the vocabulary's own attribution, word for word, broken
    into lines for a terminal.
    """
    lines = _LICENSES_OPENING.splitlines()
    for vocabulary in bundled_vocabularies():
        lines.extend(_license_section(vocabulary))
    return "\n".join(lines) + "\n"


def _license_section(vocabulary: Vocabulary) -> List[str]:
    paragraphs = [
        "Version %s, from %s" % (vocabulary.version, vocabulary.source),
        "License: %s (%s)" % (vocabulary.license, vocabulary.license_url)]
    paragraphs.extend("License of the %s: %s (%s)" % (part.covers, part.license, part.license_url)
                      for part in vocabulary.other_licenses)
    paragraphs.extend(vocabulary.attribution.split("\n\n"))
    lines = ["", "## %s (`%s`)" % (vocabulary.title, vocabulary.prefix)]
    for paragraph in paragraphs:
        lines.append("")
        lines.extend(textwrap.wrap(paragraph, _WIDTH, break_long_words=False,
                                   break_on_hyphens=False))
    return lines


def example_files() -> List[Tuple[str, str]]:
    """The example set: a commented configuration, a template and a vocabulary.

    Returns:
        Each file as its path inside the set, written with ``/``, and its
        text.

    Raises:
        MetacrudError: The files that come with metacrud cannot be read.

    Example:
        >>> for name, text in metacrud.example_files():
        ...     print(name)
        metacrud.conf
        templates/weather.template
        vocabularies/weather/vocabulary.conf
        vocabularies/weather/weather.ttl
    """
    return [(name, _read(_EXAMPLE_FOLDER + name)) for name in EXAMPLE_FILES]


def write_examples(folder: str) -> List[str]:
    """Write the example set into a folder, making the folder if need be.

    Nothing is ever replaced.

    Args:
        folder: Where to write the files.

    Returns:
        The paths written.

    Raises:
        MetacrudError: One of the files is already there, in which case
            nothing is written, or a file cannot be written.

    Example:
        >>> import os, tempfile
        >>> folder = os.path.join(tempfile.mkdtemp(), "examples")
        >>> written = metacrud.write_examples(folder)
        >>> os.path.basename(written[0])
        'metacrud.conf'
        >>> sorted(os.listdir(folder))
        ['metacrud.conf', 'templates', 'vocabularies']
    """
    files = [(os.path.join(folder, *name.split("/")), text) for name, text in example_files()]
    for path, _ in files:
        if os.path.lexists(path):
            raise MetacrudError("%s: file exists" % path)
    for path, text in files:
        _write_new(path, text)
    return [path for path, _ in files]


def _write_new(path: str, text: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as exc:
        raise MetacrudError("%s: %s" % (path, exc.strerror or exc))


def _read(filename: str) -> str:
    try:
        data = pkgutil.get_data(__package__, filename)
    except OSError as exc:
        raise MetacrudError("the help file %s cannot be read (%s); reinstall metacrud"
                            % (filename, exc))
    if data is None:
        raise MetacrudError("the help file %s cannot be read; reinstall metacrud" % filename)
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
    """Each row as its first cell, then the other cells below it, labeled and wrapped."""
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
