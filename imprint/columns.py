"""Columns of a table: describing them without writing scoped keys.

A CSV or TSV file has a header row that names its columns.  What is known
about a column is stored as ordinary entries scoped to it, such as
`column[air_temp].qudt:hasUnit = unit:DEG_C`.  This module reads the header
row, gathers those entries into one description per column, and sets the
four usual fields of a column by short names (COLUMN_FIELDS).

Nothing here refuses an unfamiliar column, unit or quantity kind: it is
stored as typed, and the functions return notes for the user instead.  The
notes are never written into the file.
"""
from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .handlers.text import CsvHandler
from .keys import closest_name, value_note
from .model import Entry, ImprintError, Metadata
from .registry import handler_for

# The kind of part a column is, as written in a key: column[NAME].
COLUMN_SCOPE = "column"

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

    def notes(self, stored: str) -> List[str]:
        """The notes for a stored value: one if it names a term that is not bundled."""
        # Only a field that holds a vocabulary term can name one that does not exist.
        note = value_note(stored) if self.value_prefix else None
        return [note] if note else []


# In the order they are shown: the description is last because it is the longest.
COLUMN_FIELDS: Tuple[ColumnField, ...] = (
    ColumnField("unit", "qudt:hasUnit", "Unit", "unit"),
    ColumnField("kind", "qudt:hasQuantityKind", "Kind", "quantitykind"),
    ColumnField("type", "csvw:datatype", "Type", ""),
    ColumnField("desc", "dc:description", "Description", ""),
)


@dataclass(frozen=True)
class ColumnDescription:
    """What a file says about one column.

    `values` holds the stored values of each field by its short name;
    `other_keys` lists the column's keys that are not one of the fields.
    `in_header` is False for a described column the header row does not have.
    """
    name: str
    in_header: bool
    values: Mapping[str, Tuple[str, ...]]
    other_keys: Tuple[str, ...]

    def text(self, field_name: str) -> str:
        """The stored values of a field on one line, or '' when it is not set."""
        return ", ".join(self.values.get(field_name, ()))

    def shown(self, field: ColumnField) -> str:
        """The values of a field in their short form on one line, or '' when it is not set."""
        return ", ".join(field.shown(value) for value in self.values.get(field.name, ()))


def is_table(path: str) -> bool:
    """Whether the file is a table whose columns can be described (CSV or TSV)."""
    try:
        return isinstance(handler_for(path), CsvHandler)
    except ImprintError:
        return False


def column_names(path: str) -> List[str]:
    """The column headings of a CSV or TSV file, in order, each listed once.

    The header row is the first row below the metadata block.  A file with no
    rows gives an empty list.  Raises ImprintError for a file that is not a
    CSV or TSV table.  The file is only read.
    """
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise ImprintError("cannot read %s: %s" % (path, exc.strerror or exc))
    handler = handler_for(path, data)
    if not isinstance(handler, CsvHandler):
        raise ImprintError(
            "%s is not a CSV or TSV table (.csv, .tsv, .tab); for other files use: "
            "imprint set FILE \"column[NAME].KEY=VALUE\"" % path)
    return _headings(handler.table_head(data, _HEADER_LIMIT), _delimiter(path), path)


def describe_columns(md: Metadata, header: Sequence[str]) -> List[ColumnDescription]:
    """One description per column: those of the header row in order, then any
    described column that the header row does not have."""
    described = {scope[1]: entries for scope, entries in md.by_scope()
                 if scope is not None and scope[0] == COLUMN_SCOPE}
    names = list(header) + [name for name in described if name not in header]
    return [_description(name, name in header, described.get(name, [])) for name in names]


def set_column_fields(md: Metadata, name: str, fields: Mapping[str, str],
                      header: Optional[Sequence[str]] = None) -> List[str]:
    """Set fields of one column by their short names; an empty value removes the field.

    `fields` maps short names (unit, kind, type, desc) to values.  'DEG_C' and
    'unit:DEG_C' are the same unit.  Returns notes for the user: a unit or
    quantity kind that is not bundled and, when `header` is given, a column
    the header row does not have.  Everything is stored as typed all the same.
    Raises ImprintError for a name that is not a field, before changing anything.
    """
    chosen = [(_field(field_name), value) for field_name, value in fields.items()]
    scope = (COLUMN_SCOPE, name)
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
        notes.extend(field.notes(stored))
    return notes


def column_notes(md: Metadata, header: Sequence[str]) -> List[str]:
    """The notes for the columns of a file as they stand, each said once.

    A described column the header row does not have, and a unit or quantity
    kind that is not bundled.  An empty list means nothing looks like a slip.
    """
    notes: List[str] = []
    for column in describe_columns(md, header):
        absent = column_note(column.name, header)
        if absent:
            notes.append(absent)
        for field in COLUMN_FIELDS:
            for stored in column.values.get(field.name, ()):
                notes.extend(field.notes(stored))
    return list(dict.fromkeys(notes))


def column_note(name: str, header: Sequence[str]) -> Optional[str]:
    """A sentence for the user when the header row has no column of this name, or None."""
    if name in header:
        return None
    close = closest_name(name, list(header))
    if close is None:
        return ("%s is not a column in the header row (to list them: imprint columns FILE)"
                % name)
    return "%s is not a column in the header row; did you mean %s?" % (name, close)


def _field(field_name: str) -> ColumnField:
    for field in COLUMN_FIELDS:
        if field.name == field_name:
            return field
    raise ImprintError("unknown column field %r: use one of %s"
                       % (field_name, ", ".join(field.name for field in COLUMN_FIELDS)))


def _description(name: str, in_header: bool, entries: List[Entry]) -> ColumnDescription:
    by_key: Dict[str, List[str]] = {}
    for entry in entries:
        by_key.setdefault(entry.key, []).append(entry.value)
    values = {field.name: tuple(by_key.pop(field.key))
              for field in COLUMN_FIELDS if field.key in by_key}
    return ColumnDescription(name, in_header, values, tuple(by_key))


def _delimiter(path: str) -> str:
    return "\t" if os.path.splitext(path)[1].lower() in _TAB_EXTENSIONS else ","


def _headings(text: str, delimiter: str, path: str) -> List[str]:
    """The headings in the first row that has any, without blanks or repeats."""
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if any(row):
                return list(dict.fromkeys(heading for heading in row if heading))
    except csv.Error as exc:
        raise ImprintError("cannot read the header row of %s: %s" % (path, exc))
    return []
