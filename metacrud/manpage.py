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

"""Manual pages for Linux: metacrud(1), metacrud-guide(7), metacrud-examples(7) and
metacrud-licenses(7).

The pages are generated, never written by hand, so they cannot fall behind:

    metacrud.1             the commands and their options, read from the
                          command-line parser, with a short description, the
                          exit status and a few examples
    metacrud-guide.7       the guide, from the Markdown of `metacrud help syntax`
    metacrud-examples.7    the examples, from that of `metacrud help examples`
    metacrud-licenses.7    the bundled vocabularies' licenses and notices, from
                          that of `metacrud help licenses`

`python build.py` writes them to dist/man/, and the Linux installer copies
them to where `man` looks.  The pages use only the basic man macros (.TH, .SH,
.SS, .PP, .TP, .IP, .RS, .RE, .nf, .fi, .br), which every `man` understands.
"""
from __future__ import annotations

import argparse
import re
from typing import Dict, List, Tuple

from . import __version__
from .guide import help_text

MANUAL = "metacrud manual"
SUMMARY = "embed metadata inside files that survives transfer"
# File name, the help topic it is made from, and its one-line description.
GUIDE_PAGES: Tuple[Tuple[str, str, str], ...] = (
    ("metacrud-guide.7", "syntax", "the metacrud guide: keys, prefixes, vocabularies, "
                                   "scopes and templates"),
    ("metacrud-examples.7", "examples", "worked examples for metacrud, as commands with "
                                        "their output"),
    ("metacrud-licenses.7", "licenses", "the licenses and notices of the vocabularies "
                                        "bundled with metacrud"),
)

# The command's short name has a page of its own that is one line, which
# tells man to show the command's page.
SHORT_NAME_PAGE = "mcrud.1"
_SHOW_COMMAND_PAGE = ".so man1/metacrud.1\n"

DESCRIPTION = """\
**metacrud** stores facts about a file inside the file itself, as
`key = value` pairs, so they travel with it between computers and file
systems. Each kind of file keeps them in its own standard place: XMP in images
and PDF files, document properties in Office files, and a block of comment
lines in text, CSV, source code and Markdown files.

Keys are names from shared vocabularies such as Dublin Core (`dc:title`,
`dc:creator`) and QUDT (`qudt:hasUnit`). A key may describe one part of a
file, such as one column of a table: `column[air_temp].qudt:hasUnit`.

Run **metacrud** with a command from the list below. `metacrud COMMAND --help`
describes one command, and **metacrud-guide**(7) explains keys, prefixes,
vocabularies and templates from the beginning.

**mcrud** is a short name for the same command, where it has been installed.
"""

EXIT_STATUS = """\
| Status | Meaning |
|---|---|
| 0 | The command did what was asked. |
| 1 | `get` found no value for the key, `delete` was given a key the file does not have, or `check` found an error (with `--strict`, a warning too). Nothing else went wrong. |
| 2 | An error: the file is missing, damaged or of an unsupported kind, a prefix has not been declared, or the command line is wrong. The file is left as it was. |
"""

EXAMPLES = """\
Give a document a title and an author, then show what it holds:

```text
metacrud set report.docx title="Q3 sales report" author="Jane Doe"
metacrud list report.docx
```

Add two keywords, keeping the ones already there:

```text
metacrud add report.docx keywords=sales keywords=finance
```

Say what unit a column of a table is in, after finding the unit's name, then
show the table's columns:

```text
metacrud terms unit | grep -F "[m/s]"
metacrud column weather.csv wind_speed unit=M-PER-SEC
metacrud columns weather.csv
```

See which fields of a template a file still lacks:

```text
metacrud list weather.csv --template
```
"""

FILES = """\
| File | Purpose |
|---|---|
| `~/.local/bin/metacrud` | The command, as the Linux installer sets it up. |
| `~/.local/bin/mcrud` | The same command under its short name. |
| `~/.local/share/metacrud/metacrud.pyz` | The application itself, a single file. |
| `~/.local/share/man/` | These manual pages. |
"""

SEE_ALSO = """\
**metacrud-guide**(7), **metacrud-examples**(7), **metacrud-licenses**(7)

`metacrud help` prints the same guide, examples and licenses in the terminal,
and `metacrud help template` a starter template to save and edit.
"""

_HEADING = re.compile(r"^(#{1,3}) (.*)$")
_ITEM = re.compile(r"^(-|\d+\.) (.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def manual_pages(parser: argparse.ArgumentParser) -> Dict[str, str]:
    """Every manual page, as file name (such as "metacrud.1") to its roff text.

    The parser is the command line's own (`build_parser()` in cli.py), whose
    commands and options metacrud(1) lists.
    """
    pages = {"metacrud.1": command_page(parser), SHORT_NAME_PAGE: _SHOW_COMMAND_PAGE}
    for filename, topic, summary in GUIDE_PAGES:
        pages[filename] = guide_page(filename, summary, help_text(topic, markdown=True))
    return pages


def command_page(parser: argparse.ArgumentParser) -> str:
    """The metacrud(1) page: what the tool is, then every command and option."""
    page = _Page("metacrud.1", SUMMARY)
    page.section("SYNOPSIS")
    page.lines.extend(_synopsis_lines(parser))
    page.section("DESCRIPTION")
    page.markdown(DESCRIPTION)
    page.section("OPTIONS")
    page.lines.extend(_option_lines(parser, with_help=True))
    page.section("COMMANDS")
    for names, command in _commands(parser):
        page.lines.extend(_command_lines(names, command, _command_help(parser, names[0])))
    page.section("EXIT STATUS")
    page.markdown(EXIT_STATUS)
    page.section("EXAMPLES")
    page.markdown(EXAMPLES)
    page.section("FILES")
    page.markdown(FILES)
    page.section("SEE ALSO")
    page.markdown(SEE_ALSO)
    return page.text()


def guide_page(filename: str, summary: str, markdown: str) -> str:
    """A section 7 page made from one of the help documents.

    The document's own title is dropped, since the page has a NAME; what comes
    before its first section goes under DESCRIPTION.
    """
    page = _Page(filename, summary)
    page.section("DESCRIPTION")
    page.markdown(markdown, skip_title=True)
    page.section("SEE ALSO")
    others = ["metacrud.1"] + [name for name, _, _ in GUIDE_PAGES if name != filename]
    page.lines.append(", ".join(_reference(name) for name in others))
    return page.text()


def escape(text: str) -> str:
    """Text made safe for roff: backslashes and hyphens kept as typed, and a
    leading dot or apostrophe stopped from being read as a request."""
    text = text.replace("\\", "\\e").replace("-", "\\-")
    if text.startswith((".", "'")):
        text = "\\&" + text
    return text


def inline(text: str) -> str:
    """A line of Markdown prose as roff: bold and `code` in bold, links as their words."""
    text = escape(_LINK.sub(r"\1", text))
    text = _BOLD.sub(r"\\fB\1\\fR", text)
    return _CODE.sub(r"\\fB\1\\fR", text)


def _reference(filename: str) -> str:
    """A page as other pages cite it: metacrud-guide.7 becomes metacrud-guide(7), name in bold."""
    name, section = filename.rsplit(".", 1)
    return "\\fB%s\\fR(%s)" % (escape(name), section)


def _argument(text: str) -> str:
    """Text as a quoted argument of a macro such as .SH."""
    return '"%s"' % text.replace('"', "\\(dq")


class _Page:
    """Collects the roff lines of one manual page."""

    def __init__(self, filename: str, summary: str) -> None:
        name, section = filename.rsplit(".", 1)
        self.lines: List[str] = [
            ".TH %s %s \"\" %s %s" % (_argument(escape(name.upper())), section,
                                      _argument(escape("metacrud " + __version__)),
                                      _argument(MANUAL)),
            ".SH NAME",
            # whatis and apropos read this line, which must be "name \- description".
            "%s \\- %s" % (escape(name), escape(summary)),
        ]

    def section(self, title: str) -> None:
        self.lines.append(".SH " + _argument(inline(title.upper())))

    def markdown(self, markdown: str, skip_title: bool = False) -> None:
        """Add a piece of Markdown, as far as the help documents use Markdown."""
        reader = _MarkdownReader(self, skip_title)
        for line in markdown.splitlines():
            reader.read_line(line)
        reader.finish()

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"


class _MarkdownReader:
    """Turns Markdown into roff, line by line: headings, paragraphs, lists,
    fenced code, tables, bold, `code` and links."""

    def __init__(self, page: _Page, skip_title: bool) -> None:
        self.page = page
        self.skip_title = skip_title
        self.in_code = False
        self.table: List[List[str]] = []

    def read_line(self, line: str) -> None:
        if line.startswith("```"):
            self._fence()
            return
        if self.in_code:
            # An empty line is written as \&, the usual way to ask roff for a blank line.
            self.page.lines.append(escape(line) or "\\&")
            return
        if line.startswith("|"):
            self.table.append([cell.strip() for cell in line.strip().strip("|").split("|")])
            return
        self._end_table()
        self._prose(line)

    def finish(self) -> None:
        self._end_table()

    def _fence(self) -> None:
        self._end_table()
        self.in_code = not self.in_code
        self.page.lines.extend([".PP", ".RS 4", ".nf"] if self.in_code else [".fi", ".RE"])

    def _prose(self, line: str) -> None:
        heading = _HEADING.match(line)
        item = _ITEM.match(line)
        if heading:
            self._heading(len(heading.group(1)), heading.group(2))
        elif item:
            mark = "\\(bu" if item.group(1) == "-" else item.group(1)
            self.page.lines.extend([".IP %s 4" % mark, inline(item.group(2))])
        elif not line.strip():
            self.page.lines.append(".PP")
        else:
            self.page.lines.append(inline(line.strip()))

    def _heading(self, level: int, title: str) -> None:
        if level == 1:
            if not self.skip_title:
                self.page.section(title)
        elif level == 2:
            self.page.section(title)
        else:
            self.page.lines.append(".SS " + _argument(inline(title)))

    def _end_table(self) -> None:
        """A table becomes one tagged paragraph per row: the first cell, then
        the others below it, each with its column's heading (left out when
        there is only one other column)."""
        if not self.table:
            return
        header, rows = self.table[0], self.table[2:]
        for row in rows:
            self.page.lines.extend([".TP", inline(row[0])])
            details = [inline(cell) if len(header) == 2 else "%s: %s" % (inline(label), inline(cell))
                       for label, cell in zip(header[1:], row[1:])]
            self.page.lines.append("\n.br\n".join(details))
        self.page.lines.append(".PP")
        self.table = []


def _commands(parser: argparse.ArgumentParser) -> List[Tuple[List[str], argparse.ArgumentParser]]:
    """Each command with its names (the name first, then its aliases), in the parser's order."""
    commands: List[Tuple[List[str], argparse.ArgumentParser]] = []
    for name, command in _subparsers(parser).choices.items():
        known = [names for names, other in commands if other is command]
        if known:
            known[0].append(name)
        else:
            commands.append(([name], command))
    return commands


def _subparsers(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action
    raise ValueError("the parser has no commands")


def _command_help(parser: argparse.ArgumentParser, name: str) -> str:
    """The one-line description a command was registered with."""
    for choice in _subparsers(parser)._choices_actions:
        if choice.dest == name:
            return choice.help or ""
    return ""


def _usage(parser: argparse.ArgumentParser) -> str:
    """How a command is typed: its name, its options in brackets, then its arguments.

    Written out here, not taken from argparse, whose wording of a usage line
    differs between Python versions.  The help option is left out: every
    command has it and OPTIONS describes it once.
    """
    actions = [action for action in parser._actions
               if not isinstance(action, argparse._HelpAction)]
    options = ["[%s]" % _option_tag(action).split(", ")[-1]
               for action in actions if action.option_strings]
    arguments = [_argument_usage(action) for action in actions if not action.option_strings]
    return " ".join([parser.prog] + options + arguments)


def _argument_usage(action: argparse.Action) -> str:
    """An argument as typed: NAME, [NAME] when optional, with ... when it repeats."""
    name = action.metavar or action.dest.upper()
    if action.nargs == "?":
        return "[%s]" % name
    if action.nargs == "*":
        return "[%s ...]" % name
    if action.nargs == "+":
        return "%s ..." % name
    return name


def _synopsis_lines(parser: argparse.ArgumentParser) -> List[str]:
    lines = []
    for names, command in _commands(parser):
        lines.extend([_bold_first_words(_usage(command), 2), ".br"])
    lines.append("\\fBmetacrud\\fR \\-\\-version")
    return lines


def _bold_first_words(usage: str, count: int) -> str:
    """A usage line with its command words (metacrud, then the command) in bold."""
    words = usage.split(" ")
    command = " ".join(words[:count])
    rest = " ".join(words[count:])
    return ("\\fB%s\\fR %s" % (escape(command), escape(rest))).rstrip()


def _option_lines(parser: argparse.ArgumentParser, with_help: bool) -> List[str]:
    """The options of one parser, each as a tagged paragraph."""
    lines = []
    for action in parser._actions:
        if action.option_strings and (with_help or not isinstance(action, argparse._HelpAction)):
            lines.extend([".TP", "\\fB%s\\fR" % escape(_option_tag(action)),
                          inline(_action_help(action))])
    return lines


def _option_tag(action: argparse.Action) -> str:
    """An option as typed: its names, then what follows it, if anything."""
    tag = ", ".join(action.option_strings)
    if action.nargs == 0:
        return tag
    value = action.metavar or "|".join(action.choices or [action.dest.upper()])
    return "%s [%s]" % (tag, value) if action.nargs == "?" else "%s %s" % (tag, value)


def _action_help(action: argparse.Action) -> str:
    if isinstance(action, argparse._HelpAction):
        return "Show a short description of metacrud, or of the command it follows, and stop."
    if isinstance(action, argparse._VersionAction):
        return "Print the version of metacrud."
    return _sentence(action.help or "")


def _sentence(text: str) -> str:
    """A help line as a sentence: capital first letter, period at the end."""
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text.endswith(".") else text + "."


def _command_lines(names: List[str], command: argparse.ArgumentParser, summary: str) -> List[str]:
    """One command: its usage as a sub-heading, what it does, then its options."""
    lines = [".SS " + _argument(escape(_usage(command))), inline(_sentence(summary))]
    if names[1:]:
        lines.append("Also typed as %s."
                     % ", ".join("\\fBmetacrud %s\\fR" % escape(alias) for alias in names[1:]))
    options = _option_lines(command, with_help=False)
    if options:
        lines.extend([".PP"] + options)
    return lines
