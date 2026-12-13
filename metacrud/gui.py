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

"""The metadata window's entry point and its widget-free logic.

Opened by the right-click "Show metadata" entry, or with:  metacrud gui FILE

The widgets are in gui_window.py, which needs Tkinter. Everything here works
without it, so the editing logic can be used and tested with no display.
"""
from __future__ import annotations

import os
import sys
import time
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

from .checks import ERROR, WARNING, Finding, find_problems
from .columns import (COLUMN_FIELDS, COLUMN_SCOPE, ColumnDescription, ColumnField,
                      ColumnProperty, column_fields, column_names, column_notes, column_scope,
                      describe_columns, field_for_key, is_table, set_column_fields)
from .keys import KeyChoice, complete_key, describe_key, key_group, known_keys, \
    matching_keys, near_miss_note
from .model import MetacrudError, Metadata, Scope, parse_key, format_key, split_scope
from .registry import objections, write, handler_for
from .config import Config, load_config
from .template import (Template, TemplateField, combine_templates, load_template,
                       load_templates, template_names)
from .values import ValueChoice, matching_values, value_choices
from .vocabulary import local_prefixes

WINDOW_TITLE = "File metadata"
# Row ids of template fields the file lacks; stored entries use their index.
MISSING_ROW = "missing:"
# Row ids of the headings in the table of entries.
HEADING_ROW = "heading:"
# The heading over a template's rows; other rows are headed by their vocabulary.
TEMPLATE_HEADING = "Template %s"
# The ways the window shows a file: a name and the words on its button.  The
# first two suit every file: the entries under headings, and the entries
# alone.  The others are for the columns of a table.
VIEW_SECTIONED = "sectioned"
VIEW_ENTRIES = "entries"
VIEW_OUTLINE = "outline"
VIEW_FORM = "form"
VIEWS: Tuple[Tuple[str, str], ...] = (
    (VIEW_SECTIONED, "Sectioned"),
    (VIEW_ENTRIES, "All entries"),
    (VIEW_OUTLINE, "Column outline"),
    (VIEW_FORM, "Column form"),
)
VIEW_LABELS: Dict[str, str] = dict(VIEWS)
# The views that are the table of entries, and those of a table's columns.
ENTRY_VIEWS = (VIEW_SECTIONED, VIEW_ENTRIES)
COLUMN_VIEWS = (VIEW_OUTLINE, VIEW_FORM)
# Row ids of the column outline: a column's heading, and a usual field it has
# no value for.  Each is followed by the column's number; stored entries use
# their index, as in the table of all entries.
COLUMN_ROW = "column:"
UNSET_ROW = "unset:"


def view_named(words: str) -> str:
    """The view the configuration names by the words on its button, in any case."""
    for name, label in VIEWS:
        if label.lower() == words.lower():
            return name
    raise MetacrudError("there is no view %r" % words)


# What is written at the start of a row that a check has a finding about.
ROW_MARKS: Dict[str, str] = {WARNING: "!", ERROR: "!!"}


class OutlineRow(NamedTuple):
    """One line under a column in the outline: a key, and one value or None when unset."""
    row_id: str
    prop: ColumnProperty
    value: Optional[str]
HELP_TITLE = "metacrud help"
# The buttons of the help window: a help topic and the words on its button.
HELP_BUTTONS: Tuple[Tuple[str, str], ...] = (
    ("syntax", "Guide"),
    ("examples", "Examples"),
    ("template", "Starter template"),
    ("config", "Example configuration"),
    ("vocabulary", "Example vocabulary settings"),
    ("licenses", "Licenses"),
)


def filter_choices(text: str, choices: List[KeyChoice]) -> List[KeyChoice]:
    """The choices to list for what has been typed so far in the key box.

    A choice is kept when the typed text occurs in its key or its label, so
    "creat" finds dc:creator and the short name author, whose label is Creator.  Case is ignored, a
    scope such as "column[air_temp]." in front is ignored, and with nothing
    typed every choice is listed.
    """
    wanted = split_scope(text.strip())[1].lower()
    return [choice for choice in choices
            if wanted in choice.key.lower() or wanted in choice.label.lower()]


def groups_start_open(text: str) -> bool:
    """Whether the groups of listed keys are shown open for what has been typed.

    With nothing typed every known key is listed, so the groups are closed
    and only their names show; once something is typed the list is short
    and the keys it found are shown.  A scope in front does not count.
    """
    return bool(split_scope(text.strip())[1])


def grouped_choices(choices: List[KeyChoice]) -> List[Tuple[str, List[KeyChoice]]]:
    """The choices under their group names, groups in order of first appearance."""
    groups: Dict[str, List[KeyChoice]] = {}
    for choice in choices:
        groups.setdefault(choice.group, []).append(choice)
    return list(groups.items())


def picked_key(text: str, choice: KeyChoice) -> str:
    """The key box's new text when a choice is picked: a typed scope stays in front."""
    head = split_scope(text.strip())[0]
    if head and not split_scope(choice.key)[0]:
        return head + choice.key
    return choice.key


# How much of a description the dialog shows under the key box: about three lines.
DESCRIPTION_LIMIT = 190


def shortened(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    """A description cut to a few lines: its first sentences, then " …".

    Text within the limit is returned whole.  Longer text keeps the whole
    sentences that fit, or whole words where even the first sentence is too long.
    """
    if len(text) <= limit:
        return text
    sentence_end = text.rfind(". ", 0, limit)
    if sentence_end >= limit // 3:
        return text[:sentence_end + 1] + " …"
    return text[:text.rfind(" ", 0, limit)].rstrip(" ,;:") + " …"


# How many values a list in the window shows at once; typing narrows it.
VALUE_LIST_LIMIT = 200
# What separates a value from its description on one line of a drop-down list.
_LINE_GAP = "   "


def listed_values(text: str, choices: List[ValueChoice]) -> List[ValueChoice]:
    """The values to list for the text in a value box.

    Half-typed text narrows the list to what it finds, the closest first.
    Text that is already one of the values, like an empty box, lists them
    all, so another can be picked in its place.
    """
    typed = text.strip()
    if any(typed in (choice.value, choice.name()) for choice in choices):
        return list(choices)
    return matching_values(typed, choices)


def value_line(choice: ValueChoice, short: bool = False) -> str:
    """A value and what it is on one line of a drop-down list: 'DEG_C   Degree Celsius  (°C)'."""
    shown = choice.name() if short else choice.value
    description = choice.description()
    return shown + _LINE_GAP + description if description else shown


def line_value(line: str) -> str:
    """The value at the start of a line that value_line wrote."""
    return line.split(_LINE_GAP)[0]


def key_description(raw: str, choices: Optional[List[KeyChoice]] = None,
                    config: Optional[Config] = None) -> str:
    """What to show under the key box about the key in it.

    The key's label, definition and how many values it holds; or, while it is
    the start of known keys, how to complete it; or, for a key that looks like
    a slip, the likely intended one; or nothing.
    """
    if not raw.strip():
        return ""
    known = describe_key(raw, config)
    if known is not None:
        return known.description()
    matches = matching_keys(raw.strip(), choices or [])
    if len(matches) == 1:
        return "Press Tab for %s." % matches[0]
    if matches:
        return ("%d known keys start with this. Press Tab to complete it as far as they "
                "agree, and again to step through them." % len(matches))
    return near_miss_note(raw, config) or ""


class KeyCompleter:
    """What the Tab key does in the key box, press after press.

    As in a terminal: the first press extends the typed text as far as the
    known keys agree.  When several keys still match, further presses step
    through them one at a time, and go round again after the last.
    """

    def __init__(self, choices: List[KeyChoice]) -> None:
        self.choices = choices
        self.typed = ""
        self.matches: Tuple[str, ...] = ()
        self.index = 0

    def press(self, text: str) -> Optional[str]:
        """The key box's new text after Tab, or None if nothing can be completed."""
        if self.stepping(text):
            self.index = (self.index + 1) % len(self.matches)
            return self.matches[self.index]
        self.matches = ()
        result = complete_key(text, self.choices)
        if result.text != text:
            return result.text
        if not [match for match in result.matches if match != text]:
            return None
        self.typed, self.matches, self.index = text, result.matches, 0
        if self.matches[0] == text:
            self.index = 1
        return self.matches[self.index]

    def stepping(self, text: str) -> bool:
        """Whether the text is the match Tab last put in the box, untouched since."""
        return bool(self.matches) and text == self.matches[self.index]

    def listing_text(self, text: str) -> str:
        """The text the list of choices should match: what was typed before stepping began."""
        return self.typed if self.stepping(text) else text

    def pick(self, text: str, key: str) -> None:
        """Note a key put in the box from the list, so the list stays as it was shown."""
        typed = self.listing_text(text)
        if not (self.stepping(text) and key in self.matches):
            self.matches = (key,)
        self.typed, self.index = typed, self.matches.index(key)


def _missing_tk_message() -> str:
    if sys.platform.startswith("linux"):
        return ("The metadata window needs Tkinter, which is not installed.\n"
                "Install it with your package manager, for example:\n"
                "  Debian/Ubuntu:  sudo apt install python3-tk\n"
                "  Fedora/RHEL:    sudo dnf install python3-tkinter\n"
                "  Arch:           sudo pacman -S tk\n"
                "The command line (metacrud list/set/delete) works without it.")
    return ("The metadata window needs Tkinter, which this Python installation lacks.\n"
            "Reinstall Python from python.org with the 'tcl/tk' option checked.\n"
            "The command line (metacrud list/set/delete) works without it.")


class StepTimer:
    """With --debug, prints how long after start each step finished."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self.started = time.perf_counter()

    def log(self, what: str) -> None:
        """Print the step and the seconds since start, when enabled."""
        if self.enabled:
            print("[metacrud %7.3fs] %s" % (time.perf_counter() - self.started, what),
                  file=sys.stderr, flush=True)


class MetadataEditor:
    """What the window is editing: the open file, its metadata and unsaved changes.

    The template decides which fields are shown as not yet set; it may be
    several combined, and use_templates changes which.  `usual` are the
    fields listed for every column of a table; the default is the built-in
    four.  `config` says which templates there are to choose from.
    """

    def __init__(self, template: Optional[Template] = None,
                 usual: Sequence[ColumnField] = COLUMN_FIELDS,
                 config: Optional[Config] = None) -> None:
        self.config = config or load_config()
        self.template = template or load_template(None, self.config)
        # Every template that has been in use, so one given as a file can be chosen again.
        self.held: Dict[str, Template] = {part.name: part for part in self.template.parts}
        self.usual = tuple(usual)
        self.path: Optional[str] = None
        self.md = Metadata()
        self.md.offered = local_prefixes(self.config)
        self.storage = ""
        self.dirty = False
        # Whether the open file is a table, and the headings of its header row.
        self.tabular = False
        self.header: List[str] = []
        # The sheets of an open workbook with their headings, and the name
        # of the one whose columns are shown; none for any other file.
        self.sheets: List[Tuple[str, List[str]]] = []
        self.sheet: Optional[str] = None

    def load(self, path: str) -> None:
        """Read a file's metadata, dropping any unsaved changes.

        Raises MetacrudError or OSError and keeps the current file if it fails.
        """
        with open(path, "rb") as fh:
            data = fh.read()
        handler = handler_for(path, data)
        md = handler.read(data)
        md.offered = local_prefixes(self.config)
        sheets = handler.sheets(data) or []
        tabular = bool(sheets) or is_table(path)
        header = sheets[0][1] if sheets else column_names(path) if tabular else []
        self.path, self.md, self.storage, self.dirty = path, md, handler.storage, False
        self.tabular, self.header = tabular, header
        self.sheets, self.sheet = sheets, sheets[0][0] if sheets else None

    def sheet_names(self) -> List[str]:
        """The sheets of the open workbook, in its order; none for any other file."""
        return [name for name, _ in self.sheets]

    def choose_sheet(self, name: str) -> None:
        """Show the columns of another sheet of the open workbook.  Raises
        MetacrudError for a sheet it does not have."""
        headers = dict(self.sheets)
        if name not in headers:
            raise MetacrudError("no sheet %s" % name)
        self.sheet, self.header = name, headers[name]

    def load_status(self) -> str:
        """The status line for a file just read: where its metadata is kept,
        and anything the reader had to say about it."""
        return "  ".join(["Stored as: " + self.storage]
                         + ["Note: " + note for note in self.md.notes])

    def objections(self) -> List[str]:
        """What is wrong with saving the metadata as it stands, though it
        can be done: something the format says a file must have is gone.
        Raises MetacrudError or OSError."""
        return objections(self.path, self.md)

    def save(self, force: bool = False) -> List[str]:
        """Write the metadata to the open file and return what the writer
        had to say about it. A save there are objections to goes ahead only
        when forced. Raises MetacrudError or OSError."""
        return write(self.path, self.md, compact=self.config.compact, force=force,
                     json_form=self.config.json_form, xmp_form=self.config.xmp_form)

    def force_question(self, objections: List[str]) -> str:
        """What to ask before saving over objections."""
        return "\n".join(sentence[0].upper() + sentence[1:] + "." for sentence in objections) \
            + "\n\nSave anyway?"

    def saved_status(self, notes: List[str]) -> str:
        """The status line for a file just saved, with what save returned."""
        return "  ".join(["Saved."] + ["Note: " + note for note in notes])

    def add(self, raw_key: str, value: str) -> None:
        """Add a value under a key as the user typed it. Raises MetacrudError."""
        scope, key = parse_key(raw_key)
        self.md.add(key, value, scope)
        self.dirty = True

    def edit(self, index: int, value: str) -> None:
        """Replace the value of the entry in the given row. Raises MetacrudError."""
        entry = self.md.entries[index]
        values = self.md.get(entry.key, entry.scope)
        same_key_rows = [row for row, other in enumerate(self.md.entries)
                         if other.key == entry.key and other.scope == entry.scope]
        values[same_key_rows.index(index)] = value
        self.md.set(entry.key, values, entry.scope)
        self.dirty = True

    def delete(self, index: int) -> None:
        """Remove the entry in the given row."""
        del self.md.entries[index]
        self.dirty = True

    def clear(self) -> None:
        """Remove all metadata."""
        self.md.clear()
        self.dirty = True

    def missing_fields(self) -> List[TemplateField]:
        """The template fields the open file has no value for."""
        if not self.path:
            return []
        return self.template.missing(self.md)

    def template_choices(self) -> List[Tuple[str, bool]]:
        """The templates to choose from, each with whether it is in use.

        Those in use come first, in the order they apply; then the others
        that have been in use or can be used by name.
        """
        chosen = [part.name for part in self.template.parts]
        others = sorted(set(self.held) | set(template_names(self.config)))
        return ([(name, True) for name in chosen]
                + [(name, False) for name in others if name not in chosen])

    def use_templates(self, names: Sequence[str]) -> None:
        """Use these templates, in this order, in place of those in use.

        Raises MetacrudError and keeps the templates in use if one cannot be
        loaded, if two cannot be combined, or if none is named.
        """
        parts = [self.held.get(name) or load_template(name, self.config) for name in names]
        self.template = combine_templates(parts)
        self.held.update((part.name, part) for part in parts)

    def sections(self) -> List[Tuple[str, List[str]]]:
        """The rows of the table of entries, each under a heading.

        Each pair is a heading and the ids of the rows beneath it.  First a
        pair per template, headed TEMPLATE_HEADING with its title: the stored
        entries it lists and its fields the file lacks.  Entries no template
        lists follow, headed by the vocabulary their key comes from, the
        vocabularies in name order.  A section's stored rows are in key order,
        and after them its fields not set, in key order too.
        """
        missing = self.missing_fields()
        found = [(TEMPLATE_HEADING % title, self._section_rows(fields, missing))
                 for title, fields in self.template.sections()]
        placed = [row for _, rows in found for row in rows]
        return found + self._vocabulary_sections(placed)

    def table_sections(self, view: str) -> List[Tuple[str, List[str]]]:
        """The rows of the table of entries as a view shows them.

        VIEW_SECTIONED gives `sections()`.  VIEW_ENTRIES gives the stored
        entries alone, in key order, under no heading.
        """
        if view == VIEW_ENTRIES:
            stored = [str(index) for index in range(len(self.md.entries))]
            return [("", self._in_key_order(stored, []))]
        return self.sections()

    def _in_key_order(self, rows: List[str], missing: List[TemplateField]) -> List[str]:
        """Rows sorted by the key they show, whatever its case.

        Keys about the file as a whole come before those about a part of it.
        Rows with the same key stay as they were given: the values of a key
        are kept in the order they are stored.
        """
        ordered = sorted((self._row_order(row, missing), position)
                         for position, row in enumerate(rows))
        return [rows[position] for _, position in ordered]

    def _row_order(self, row: str, missing: List[TemplateField]) -> Tuple[bool, str]:
        """Where a row sorts: whether its key is about a part, then the key in lower case."""
        if row.startswith(MISSING_ROW):
            field = missing[int(row[len(MISSING_ROW):])]
            return field.scope is not None, field.label().lower()
        entry = self.md.entries[int(row)]
        return entry.scope is not None, format_key(entry.scope, entry.key).lower()

    def _vocabulary_sections(self, placed: List[str]) -> List[Tuple[str, List[str]]]:
        """The entries not among the placed rows, under the names of their vocabularies."""
        groups: Dict[str, List[str]] = {}
        for index, entry in enumerate(self.md.entries):
            if str(index) not in placed:
                groups.setdefault(key_group(entry.key, self.config), []).append(str(index))
        return [(heading, self._in_key_order(groups[heading], []))
                for heading in sorted(groups, key=str.lower)]

    def _section_rows(self, fields: List[TemplateField],
                      missing: List[TemplateField]) -> List[str]:
        """The row ids of one template's fields: those stored, then those not set.

        Each of the two runs is in key order.
        """
        listed = [(field.scope, field.key) for field in fields]
        stored = [str(index) for index, entry in enumerate(self.md.entries)
                  if (entry.scope, entry.key) in listed]
        unset = [MISSING_ROW + str(number) for number, field in enumerate(missing)
                 if field in fields]
        return self._in_key_order(stored, missing) + self._in_key_order(unset, missing)

    def key_choices(self) -> List[KeyChoice]:
        """The keys to offer when one is added: the template's, the known ones, the file's."""
        return known_keys(self.template, self.md, self.config)

    def value_choices(self, raw_key: str) -> List[ValueChoice]:
        """The values to offer for a key as the user typed it; none when it takes any text.

        For the unit of a column that has a quantity kind, that kind's units come first.
        """
        try:
            scope, key = parse_key(raw_key)
        except MetacrudError:
            return []
        return value_choices(key, scope, self.md, self.config)

    def has_suggestions(self) -> bool:
        """Whether the template suggests a value for any field the file lacks."""
        return any(field.suggestion for field in self.missing_fields())

    def fill(self, field: TemplateField, value: str) -> None:
        """Give a template field a value.  A blank value is not stored.

        Raises MetacrudError.
        """
        if not value.strip():
            return
        self.template.fill(self.md, field, value)
        self.dirty = True

    def apply_suggestions(self) -> None:
        """Set every missing field the template suggests a value for.  Raises MetacrudError."""
        if self.template.apply_suggestions(self.md):
            self.dirty = True

    def rows(self) -> List[Tuple[str, str]]:
        """The key and one-line value to show for each entry, in order."""
        return [(format_key(entry.scope, entry.key), entry.value.replace("\n", " / "))
                for entry in self.md.entries]

    def row_description(self, row_id: str) -> str:
        """What is known about the key of a table row, or "" if nothing is.

        A row id is the index of a stored entry, MISSING_ROW and a number for
        a template field the file lacks, or a row id of the column outline.
        """
        known = describe_key(self._row_key(row_id), self.config)
        return known.description() if known is not None else ""

    def findings(self) -> List[Finding]:
        """What looks like a slip in the metadata as it stands.  Never stored in the file.

        Template fields that are not set are left out: they have rows of
        their own that say so.
        """
        if not self.path:
            return []
        header = self.header if self.tabular and not self.sheets else None
        return find_problems(self.md, None, header, self.config,
                             handler_for(self.path).form_kind, self.sheets or None)

    def row_findings(self) -> Dict[str, List[Finding]]:
        """The findings about each row that has any, by row id.

        The rows are stored entries and, for a column the header row does
        not have, its heading in the outline and each of its entries.
        """
        findings = self.findings()
        by_row: Dict[str, List[Finding]] = {}
        for index, entry in enumerate(self.md.entries):
            by_row[str(index)] = [finding for finding in findings if finding.is_about(entry)]
        for number, column in enumerate(self.columns()):
            by_row[COLUMN_ROW + str(number)] = [
                finding for finding in findings
                if not finding.key and finding.scope == column_scope(column.name, self.sheet)]
        return {row: about for row, about in by_row.items() if about}

    def row_severities(self) -> Dict[str, str]:
        """How each row with a finding is to be marked: ERROR if any is one, else WARNING."""
        return {row: ERROR if any(finding.severity == ERROR for finding in about) else WARNING
                for row, about in self.row_findings().items()}

    def row_said(self, row_id: str) -> List[str]:
        """The findings about a row, each as `severity: message`."""
        return ["%s: %s" % (finding.severity, finding.message)
                for finding in self.row_findings().get(row_id, ())]

    def row_note(self, row_id: str) -> str:
        """What to say about a row at length: each finding on a line, then what its key means."""
        said = "\n".join(self.row_said(row_id))
        described = self.row_description(row_id)
        return "\n\n".join(part for part in (said, described) if part)

    def row_line(self, row_id: str) -> str:
        """What to say about a row in one line: its findings, or else what its key means."""
        return "  ".join(self.row_said(row_id)) or self.row_description(row_id)

    def _row_key(self, row_id: str) -> str:
        """The key shown in a table row, or "" if there is no such row."""
        if row_id.startswith(UNSET_ROW):
            return self.unset_key(row_id)
        missing = row_id.startswith(MISSING_ROW)
        number = row_id[len(MISSING_ROW):] if missing else row_id
        if not number.isdigit():
            return ""
        labels = ([field.label() for field in self.missing_fields()] if missing
                  else [key for key, _ in self.rows()])
        return labels[int(number)] if int(number) < len(labels) else ""

    def views(self) -> Tuple[Tuple[str, str], ...]:
        """The views that suit the open file: the column views are for tables only."""
        return VIEWS if self.tabular else VIEWS[:len(ENTRY_VIEWS)]

    def columns(self) -> List[ColumnDescription]:
        """The columns of the open table, or of the sheet chosen of a workbook:
        the header row's, then any other described."""
        return describe_columns(self.md, self.header, self.usual, self.sheet) \
            if self.tabular else []

    def outline(self) -> List[Tuple[ColumnDescription, List[OutlineRow]]]:
        """The columns of the open table, each with the lines listed beneath it.

        A usual field with no value gets one line saying so; a key with
        several values gets a line for each.
        """
        return [(column, self._outline_rows(number, column))
                for number, column in enumerate(self.columns())]

    def _outline_rows(self, number: int, column: ColumnDescription) -> List[OutlineRow]:
        scope = column_scope(column.name, self.sheet)
        rows = []
        for prop in column.properties():
            stored = [OutlineRow(str(index), prop, entry.value)
                      for index, entry in enumerate(self.md.entries)
                      if entry.scope == scope and entry.key == prop.key]
            unset = OutlineRow("%s%d:%s" % (UNSET_ROW, number, prop.key), prop, None)
            rows.extend(stored or [unset])
        return rows

    def unset_key(self, row_id: str) -> str:
        """The key, with its column, that an unset line of the outline stands for; "" if none."""
        number, _, key = row_id[len(UNSET_ROW):].partition(":")
        columns = self.columns()
        if not number.isdigit() or int(number) >= len(columns):
            return ""
        return format_key(column_scope(columns[int(number)].name, self.sheet), key)

    def column_key_start(self, name: str) -> str:
        """The start of a key about a column, to which the key's own name is added."""
        return format_key(column_scope(name, self.sheet), "")

    def set_column_value(self, name: str, key: str, text: str) -> None:
        """Give one key of a column the text typed in its box; blank text removes it.

        Text equal to what the box showed, in full or short, changes nothing.
        Raises MetacrudError, also for a key that holds several values: those
        are changed one at a time, as entries.
        """
        text = text.strip()
        values = tuple(self.md.get(key, column_scope(name, self.sheet)))
        prop = ColumnProperty(key, values, field_for_key(key, self.usual))
        if text in (prop.text(False), prop.text(True)):
            return
        if len(values) > 1:
            raise MetacrudError("%s of %s holds several values; change them in %s or %s"
                                % (key, name, VIEW_LABELS[VIEW_OUTLINE], VIEW_LABELS[VIEW_ENTRIES]))
        set_column_fields(self.md, name, {key: text}, usual=self.usual, config=self.config,
                          sheet=self.sheet)
        self.dirty = True

    def add_in_columns(self, raw_key: str, value: str) -> None:
        """Add a value from a column view, where 'DEG_C' is a way to write 'unit:DEG_C'.

        Raises MetacrudError.
        """
        scope, key = parse_key(raw_key)
        self.add(raw_key, self._column_stored(scope, key, value))

    def edit_in_columns(self, index: int, value: str) -> None:
        """Replace an entry's value from a column view, as add_in_columns writes it.

        Raises MetacrudError.
        """
        entry = self.md.entries[index]
        self.edit(index, self._column_stored(entry.scope, entry.key, value))

    def _column_stored(self, scope: Scope, key: str, value: str) -> str:
        """A value typed in a column view as it is stored: a usual field's prefix is added."""
        field = field_for_key(key, self.usual) if scope and scope[0] == COLUMN_SCOPE else None
        return field.stored(value.strip()) if field else value

    def column_notes(self) -> List[str]:
        """What looks like a slip in the columns as they stand.  Never stored in the file."""
        return column_notes(self.md, self.header, self.usual, self.config, self.sheet) \
            if self.tabular else []

    def title(self) -> str:
        """The window title: the file name, starred while there are unsaved changes."""
        if not self.path:
            return WINDOW_TITLE
        return "%s%s - %s" % ("*" if self.dirty else "", os.path.basename(self.path),
                              WINDOW_TITLE)


def main(path: Optional[str] = None, debug: bool = False,
         templates: Sequence[str] = (), include_default: bool = True) -> int:
    """Open the window, on a file if one is given. Returns the exit status.

    templates are template files or names of library or built-in templates,
    used besides the default ones (those the configuration names, else the
    built-in standard fields) unless include_default is False.  Raises
    MetacrudError if one of them or the configuration cannot be loaded.
    """
    timer = StepTimer(debug or bool(os.environ.get("METACRUD_DEBUG")))
    config = load_config(path)
    fields = load_templates(templates, config, include_default)
    try:
        # Imported here because Tkinter is optional: the command line works without it.
        from . import gui_window
    except ImportError:
        print("metacrud: " + _missing_tk_message(), file=sys.stderr)
        return 3
    timer.log("tkinter imported")
    return gui_window.run(path, timer, fields, config.short_names, column_fields(config),
                          config, view_named(config.view))
