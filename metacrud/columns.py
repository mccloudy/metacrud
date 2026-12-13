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

"""Columns of a table: describing them without writing scoped keys.

A CSV or TSV file has a header row that names its columns.  What is known
about a column is stored as ordinary entries scoped to it, such as
`column[air_temp].qudt:hasUnit = unit:DEG_C`.  This module reads the header
row, gathers those entries into one description per column, and sets the
keys of a column: the usual fields by short names, any other key by its full
name.

A workbook (.xlsx, .ods) has a table on each sheet, whose header row is the
sheet's first row with content.  A column of a sheet is a part of that
sheet: `sheet[Summary].column[depth].qudt:hasUnit = unit:M`.  The functions
here take the sheet's name for such a column, and None for a column of a
file that is one table.  The usual fields are the four of COLUMN_FIELDS unless the
configuration adds to them or takes some away (column_fields).

Nothing here refuses an unfamiliar column, unit or quantity kind: it is
stored as typed, and the functions return notes for the user instead.  The
notes are never written into the file.
"""
from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass, replace
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .config import Config, load_config
from .handlers.text import CsvHandler
from .keys import closest_name, describe_key, value_note
from .model import Entry, MetacrudError, Metadata, Scope, normalize_key, scope_in, scope_within
from .registry import handler_for
from .values import term_prefix

# The kind of part a column is, as written in a key: column[NAME].
COLUMN_SCOPE = "column"
# The kind of part a sheet of a workbook is: sheet[NAME].
SHEET_SCOPE = "sheet"

# How much of a file is read to find its header row.
_HEADER_LIMIT = 1024 * 1024

_TAB_EXTENSIONS = (".tsv", ".tab")


@dataclass(frozen=True)
class ColumnField:
    """One of the fields a column is described by.

    `name` is the short name used on the command line, `key` the key it is
    stored under, and `value_prefix` the prefix its values carry (empty when
    the value is plain text).
    """
    name: str
    key: str
    label: str
    value_prefix: str

    def stored(self, value: str) -> str:
        """The value as it is stored: 'DEG_C' becomes 'unit:DEG_C' for the unit field."""
        if self.value_prefix and ":" not in value:
            return "%s:%s" % (self.value_prefix, value)
        return value

    def shown(self, stored: str) -> str:
        """The short form of a stored value: 'unit:DEG_C' becomes 'DEG_C' for the unit field."""
        start = self.value_prefix + ":"
        if self.value_prefix and stored.startswith(start):
            return stored[len(start):]
        return stored

    def notes(self, stored: str, config: Optional[Config] = None) -> List[str]:
        """The notes for a stored value: one if it names a term that does not exist."""
        # Only a field that holds a vocabulary term can name one that does not exist.
        note = value_note(stored, config) if self.value_prefix else None
        return [note] if note else []


# The built-in usual fields, in the order they are shown: the description is
# last because it is the longest.
COLUMN_FIELDS: Tuple[ColumnField, ...] = (
    ColumnField("unit", "qudt:hasUnit", "Unit", "unit"),
    ColumnField("kind", "qudt:hasQuantityKind", "Kind", "quantitykind"),
    ColumnField("type", "csvw:datatype", "Type", ""),
    ColumnField("desc", "dc:description", "Description", ""),
)


@dataclass(frozen=True)
class ColumnProperty:
    """One key of a column and the values stored under it.

    `field` is set when the key is one of the usual fields.
    """
    key: str
    values: Tuple[str, ...]
    field: Optional[ColumnField] = None

    def name(self, short: bool) -> str:
        """What to call the key: its full name, or a usual field's label when short."""
        return self.field.label if short and self.field else self.key

    def shown(self, value: str, short: bool) -> str:
        """A stored value as it is shown: in full, or without a usual field's prefix when short."""
        return self.field.shown(value) if short and self.field else value

    def text(self, short: bool) -> str:
        """The values on one line as they are shown, or '' when the key is not set."""
        return ", ".join(self.shown(value, short) for value in self.values)


@dataclass(frozen=True)
class ColumnDescription:
    """What a file says about one column.

    `values` holds the stored values of each usual field by its short name,
    `others` those of the column's other keys by key.  `in_header` is False
    for a described column the header row does not have.  `fields` are the
    usual fields the description was made with.
    """
    name: str
    in_header: bool
    values: Mapping[str, Tuple[str, ...]]
    others: Mapping[str, Tuple[str, ...]]
    fields: Tuple[ColumnField, ...] = COLUMN_FIELDS

    @property
    def other_keys(self) -> Tuple[str, ...]:
        """The column's keys that are not one of the usual fields."""
        return tuple(self.others)

    def properties(self) -> List[ColumnProperty]:
        """Every key of the column: the usual fields first, set or not, then the others."""
        usual = [ColumnProperty(field.key, tuple(self.values.get(field.name, ())), field)
                 for field in self.fields]
        return usual + [ColumnProperty(key, tuple(values)) for key, values in self.others.items()]

    def text(self, field_name: str) -> str:
        """The stored values of a field on one line, or '' when it is not set."""
        return ", ".join(self.values.get(field_name, ()))

    def shown(self, field: ColumnField) -> str:
        """The values of a field in their short form on one line, or '' when it is not set."""
        return ", ".join(field.shown(value) for value in self.values.get(field.name, ()))


def column_fields(config: Optional[Config] = None) -> Tuple[ColumnField, ...]:
    """The usual fields of a column as the configuration has them.

    The built-in four, less those the configuration takes away, with those it
    adds placed before the description.  A short name it gives to the key of
    a built-in field renames that field.  Without `config` the configuration
    of the current folder is read.  Raises MetacrudError if it cannot be read.
    """
    config = config or load_config()
    names = _names_by_key(config.column_fields)
    # A built-in field goes when its short name is taken away or given to another key.
    mentioned = [name for name, _ in config.column_fields]
    built_in = [replace(field, name=names.get(field.key, field.name))
                for field in COLUMN_FIELDS if field.key in names or field.name not in mentioned]
    added = [_added_field(name, key, config) for key, name in names.items()
             if field_for_key(key) is None]
    last = [field for field in built_in if field.key == COLUMN_FIELDS[-1].key]
    return tuple([field for field in built_in if field not in last] + added + last)


def _names_by_key(configured: Sequence[Tuple[str, str]]) -> Dict[str, str]:
    """The short name each key is given; the first name given to a key keeps it."""
    names: Dict[str, str] = {}
    for name, key in configured:
        if key:
            names.setdefault(key, name)
    return names


def _added_field(name: str, key: str, config: Config) -> ColumnField:
    """A field the configuration adds: labeled as its vocabulary labels the key."""
    known = describe_key(key, config)
    label = known.label if known is not None and known.label else name
    return ColumnField(name, key, label, term_prefix(key, config))


def is_table(path: str) -> bool:
    """Whether the file holds tables whose columns can be described: a CSV
    or TSV file, or a workbook."""
    try:
        sheets, header = _table_file(path)
    except MetacrudError:
        return False
    return header is not None or bool(sheets)


def workbook_sheets(path: str) -> Optional[List[Tuple[str, List[str]]]]:
    """The sheets of a workbook in order, each as its name and the headings
    of its columns; None for a file that is not a workbook.  Raises
    MetacrudError if the file cannot be read."""
    return _table_file(path)[0]


def sheet_names(path: str) -> List[str]:
    """The names of a workbook's sheets, in order; [] for a file that is
    not a workbook.  Raises MetacrudError if the file cannot be read."""
    return [name for name, _ in workbook_sheets(path) or []]


def column_names(path: str, sheet: Optional[str] = None) -> List[str]:
    """The column headings of a table, in order, each listed once.

    For a CSV or TSV file the header row is the first row below the metadata
    block.  For a workbook it is the first row with content of the sheet
    named, or of its only sheet when none is named.  A table with no rows
    gives an empty list.  Raises MetacrudError for a file that holds no
    table, a sheet named for a file that is not a workbook, a sheet the
    workbook does not have, and no sheet named for a workbook with several.
    The file is only read.
    """
    return table_header(path, sheet)[1]


def table_header(path: str, sheet: Optional[str] = None) -> Tuple[Optional[str], List[str]]:
    """The table of a file that is meant and its column headings: the name
    of the sheet (None for a CSV or TSV file), then the headings as
    column_names gives them.  Raises MetacrudError as column_names does."""
    sheets, header = _table_file(path)
    if sheets is not None:
        try:
            name = chosen_sheet([each for each, _ in sheets], sheet)
        except MetacrudError as exc:
            raise MetacrudError("%s: %s" % (path, exc))
        return name, dict(sheets)[name]
    if header is None:
        raise MetacrudError(
            "%s is not a table (.csv, .tsv, .tab, .xlsx, .ods); for other files use: "
            "metacrud set FILE \"column[NAME].KEY=VALUE\"" % path)
    if sheet is not None:
        raise MetacrudError("%s: not a workbook" % path)
    return None, header


def chosen_sheet(names: Sequence[str], sheet: Optional[str]) -> str:
    """The sheet of a workbook that is meant: the one named, or its only
    sheet when none is.  Raises MetacrudError when that settles nothing."""
    listed = "sheets: %s" % ", ".join(names) if names else "no sheets"
    if sheet is None:
        if len(names) == 1:
            return names[0]
        raise MetacrudError("no sheet named (%s)" % listed)
    if sheet not in names:
        close = closest_name(sheet, list(names))
        raise MetacrudError("no sheet %s%s" % (sheet, "; did you mean %s?" % close if close
                                               else " (%s)" % listed))
    return sheet


def _table_file(path: str) -> Tuple[Optional[List[Tuple[str, List[str]]]], Optional[List[str]]]:
    """What a file holds of tables: the sheets of a workbook with their
    headings, else None; and the headings of a CSV or TSV file, else None."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise MetacrudError("cannot read %s: %s" % (path, exc.strerror or exc))
    handler = handler_for(path, data)
    if isinstance(handler, CsvHandler):
        return None, _headings(handler.table_head(data, _HEADER_LIMIT), _delimiter(path), path)
    try:
        return handler.sheets(data), None
    except MetacrudError as exc:
        raise MetacrudError("%s: %s" % (path, exc))


def column_scope(name: str, sheet: Optional[str] = None) -> tuple:
    """The scope of a column: of the file's one table, or of a sheet of a workbook."""
    return scope_in(sheet_scope(sheet), COLUMN_SCOPE, name)


def sheet_scope(sheet: Optional[str]) -> Scope:
    """The scope of a sheet, or None for no sheet."""
    return None if sheet is None else (SHEET_SCOPE, sheet)


def sheet_of(scope: Scope) -> Optional[str]:
    """The sheet whose column a scope is, or None for any other scope."""
    outer = scope_within(scope)
    if scope is None or scope[0] != COLUMN_SCOPE or outer is None:
        return None
    return outer[1] if outer[0] == SHEET_SCOPE and scope_within(outer) is None else None


def described_sheets(md: Metadata) -> List[str]:
    """The sheets the metadata describes a column of, in the order first met."""
    names = [sheet_of(entry.scope) for entry in md.entries]
    return list(dict.fromkeys(name for name in names if name is not None))


def describe_columns(md: Metadata, header: Sequence[str],
                     usual: Sequence[ColumnField] = COLUMN_FIELDS,
                     sheet: Optional[str] = None) -> List[ColumnDescription]:
    """One description per column: those of the header row in order, then any
    described column that the header row does not have.

    `usual` are the usual fields, as column_fields gives them, and `sheet`
    the sheet of a workbook whose columns are meant."""
    within = sheet_scope(sheet)
    described = {scope[1]: entries for scope, entries in md.by_scope()
                 if scope is not None and scope[0] == COLUMN_SCOPE
                 and scope_within(scope) == within}
    names = list(header) + [name for name in described if name not in header]
    return [_description(name, name in header, described.get(name, []), tuple(usual))
            for name in names]


def set_column_fields(md: Metadata, name: str, fields: Mapping[str, str],
                      header: Optional[Sequence[str]] = None,
                      usual: Sequence[ColumnField] = COLUMN_FIELDS,
                      config: Optional[Config] = None,
                      sheet: Optional[str] = None) -> List[str]:
    """Set keys of one column; an empty value removes the key.

    `fields` maps names to values.  A name is a short name of a usual field
    (unit, kind, type, desc, unless `usual` says otherwise) or any full key,
    such as dcterms:source.  'DEG_C' and 'unit:DEG_C' are the same unit.
    Returns notes for the user: a unit or quantity kind that does not exist
    and, when `header` is given, a column the header row does not have.
    Everything is stored as typed all the same.  Raises MetacrudError for a
    name that is neither, before changing anything.  `config` is the
    configuration whose vocabularies the values are checked against, and
    `sheet` the sheet of a workbook whose column is meant.
    """
    config = config or load_config()
    chosen = [(_field(field_name, usual), value) for field_name, value in fields.items()]
    scope = column_scope(name, sheet)
    notes = []
    absent = column_note(name, header) if header is not None else None
    if absent:
        notes.append(absent)
    for field, value in chosen:
        if value == "":
            md.delete(field.key, scope)
            continue
        stored = field.stored(value)
        md.set(field.key, [stored], scope)
        notes.extend(field.notes(stored, config))
    return notes


def column_notes(md: Metadata, header: Sequence[str],
                 usual: Sequence[ColumnField] = COLUMN_FIELDS,
                 config: Optional[Config] = None,
                 sheet: Optional[str] = None) -> List[str]:
    """The notes for the columns of a table as they stand, each said once.

    A described column the header row does not have, and a unit or quantity
    kind that does not exist.  An empty list means nothing looks like a slip.
    """
    config = config or load_config()
    notes: List[str] = []
    for column in describe_columns(md, header, usual, sheet):
        absent = column_note(column.name, header)
        if absent:
            notes.append(absent)
        for field in column.fields:
            for stored in column.values.get(field.name, ()):
                notes.extend(field.notes(stored, config))
    return list(dict.fromkeys(notes))


def column_note(name: str, header: Sequence[str]) -> Optional[str]:
    """A sentence for the user when the header row has no column of this name, or None."""
    if name in header:
        return None
    close = closest_name(name, list(header))
    if close is None:
        return ("%s is not a column in the header row (to list them: metacrud columns FILE)"
                % name)
    return "%s is not a column in the header row; did you mean %s?" % (name, close)


def field_for_key(key: str,
                  usual: Sequence[ColumnField] = COLUMN_FIELDS) -> Optional[ColumnField]:
    """The usual field stored under a key, or None for any other key."""
    for field in usual:
        if field.key == key:
            return field
    return None


def _field(field_name: str, usual: Sequence[ColumnField]) -> ColumnField:
    """The field a name stands for: a usual one, or a full key holding plain values."""
    for field in usual:
        if field.name == field_name:
            return field
    if ":" in field_name:
        key = normalize_key(field_name)
        return field_for_key(key, usual) or ColumnField(key, key, key, "")
    raise MetacrudError("unknown column field %r: use one of %s, or a full key such as "
                        "dcterms:source"
                        % (field_name, ", ".join(field.name for field in usual)))


def _description(name: str, in_header: bool, entries: List[Entry],
                 usual: Tuple[ColumnField, ...]) -> ColumnDescription:
    by_key: Dict[str, List[str]] = {}
    for entry in entries:
        by_key.setdefault(entry.key, []).append(entry.value)
    values = {field.name: tuple(by_key.pop(field.key))
              for field in usual if field.key in by_key}
    others = {key: tuple(found) for key, found in by_key.items()}
    return ColumnDescription(name, in_header, values, others, usual)


def _delimiter(path: str) -> str:
    return "\t" if os.path.splitext(path)[1].lower() in _TAB_EXTENSIONS else ","


def _headings(text: str, delimiter: str, path: str) -> List[str]:
    """The headings in the first row that has any, without blanks or repeats."""
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if any(row):
                return list(dict.fromkeys(heading for heading in row if heading))
    except csv.Error as exc:
        raise MetacrudError("cannot read the header row of %s: %s" % (path, exc))
    return []
