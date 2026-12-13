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
    """One of the usual fields a column is described by.

    The built-in four are :data:`COLUMN_FIELDS`; :func:`column_fields`
    gives those in force under a configuration.

    Attributes:
        name: The short name used on the command line, such as ``"unit"``.
        key: The key the field is stored under, such as ``"qudt:hasUnit"``.
        label: The field's name in words.
        value_prefix: The prefix its values carry, such as ``"unit"``;
            empty when the value is plain text.

    Example:
        >>> for field in metacrud.COLUMN_FIELDS:
        ...     print(field.name, field.key, field.label)
        unit qudt:hasUnit Unit
        kind qudt:hasQuantityKind Kind
        type csvw:datatype Type
        desc dc:description Description
    """
    name: str
    key: str
    label: str
    value_prefix: str

    def stored(self, value: str) -> str:
        """A value as it is stored for this field.

        Args:
            value: The value as typed, with or without the field's prefix.

        Returns:
            The value with the field's prefix, when the field has one and the
            value has none.

        Example:
            >>> unit = metacrud.COLUMN_FIELDS[0]
            >>> unit.stored("DEG_C"), unit.stored("unit:DEG_C")
            ('unit:DEG_C', 'unit:DEG_C')
        """
        if self.value_prefix and ":" not in value:
            return "%s:%s" % (self.value_prefix, value)
        return value

    def shown(self, stored: str) -> str:
        """The short form of a stored value.

        Args:
            stored: The value as it is stored.

        Returns:
            The value without the field's prefix.

        Example:
            >>> metacrud.COLUMN_FIELDS[0].shown("unit:DEG_C")
            'DEG_C'
        """
        start = self.value_prefix + ":"
        if self.value_prefix and stored.startswith(start):
            return stored[len(start):]
        return stored

    def notes(self, stored: str, config: Optional[Config] = None) -> List[str]:
        """What the user is to be told about a stored value of this field.

        Args:
            stored: The value as it is stored.
            config: The configuration to use; without it, the one in force in
                the current folder is read (:func:`load_config`).

        Returns:
            One sentence when the value names a term that does not exist,
            otherwise nothing.  A value is stored whatever is said about it.

        Example:
            >>> unit = metacrud.COLUMN_FIELDS[0]
            >>> unit.notes("unit:M", metacrud.Config())
            []
            >>> unit.notes("unit:Meter", metacrud.Config())
            ['unit:Meter is not a unit term (to list them: metacrud terms unit)']
        """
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

    Attributes:
        key: The key in full.
        values: Its stored values; empty for a usual field that is not set.
        field: The usual field the key is (:class:`ColumnField`), None for
            any other key.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> column = metacrud.describe_columns(md, ["depth"])[0]
        >>> unit = column.properties()[0]
        >>> unit.key, unit.values
        ('qudt:hasUnit', ('unit:M',))
    """
    key: str
    values: Tuple[str, ...]
    field: Optional[ColumnField] = None

    def name(self, short: bool) -> str:
        """What to call the key.

        Args:
            short: Use a usual field's label in place of its key.

        Returns:
            The key in full, or the label.

        Example:
            >>> field = metacrud.COLUMN_FIELDS[0]
            >>> unit = metacrud.ColumnProperty("qudt:hasUnit", ("unit:M",), field)
            >>> unit.name(short=False), unit.name(short=True)
            ('qudt:hasUnit', 'Unit')
        """
        return self.field.label if short and self.field else self.key

    def shown(self, value: str, short: bool) -> str:
        """A stored value as it is shown.

        Args:
            value: The value as it is stored.
            short: Leave a usual field's prefix off.

        Returns:
            The value in full, or its short form.

        Example:
            >>> field = metacrud.COLUMN_FIELDS[0]
            >>> unit = metacrud.ColumnProperty("qudt:hasUnit", ("unit:M",), field)
            >>> unit.shown("unit:M", short=False), unit.shown("unit:M", short=True)
            ('unit:M', 'M')
        """
        return self.field.shown(value) if short and self.field else value

    def text(self, short: bool) -> str:
        """The key's values on one line, as they are shown.

        Args:
            short: Leave a usual field's prefix off each value.

        Returns:
            The values with ``", "`` between them; ``""`` when the key is not
            set.

        Example:
            >>> field = metacrud.COLUMN_FIELDS[0]
            >>> unit = metacrud.ColumnProperty("qudt:hasUnit", ("unit:M",), field)
            >>> unit.text(short=True)
            'M'
        """
        return ", ".join(self.shown(value, short) for value in self.values)


@dataclass(frozen=True)
class ColumnDescription:
    """What a file says about one column.

    :func:`describe_columns` makes these.

    Attributes:
        name: The column's heading.
        in_header: False for a described column the header row does not
            have.
        values: The stored values of each usual field that is set, by the
            field's short name.
        others: The stored values of the column's other keys, by key.
        fields: The usual fields the description was made with.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> md.set("dcterms:source", ["echo sounder"], ("column", "depth"))
        >>> column = metacrud.describe_columns(md, ["depth", "temp"])[0]
        >>> column.name, column.in_header
        ('depth', True)
        >>> column.values, column.others
        ({'unit': ('unit:M',)}, {'dcterms:source': ('echo sounder',)})
    """
    name: str
    in_header: bool
    values: Mapping[str, Tuple[str, ...]]
    others: Mapping[str, Tuple[str, ...]]
    fields: Tuple[ColumnField, ...] = COLUMN_FIELDS

    @property
    def other_keys(self) -> Tuple[str, ...]:
        """The column's keys that are not one of the usual fields.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dcterms:source", ["echo sounder"], ("column", "depth"))
            >>> metacrud.describe_columns(md, ["depth"])[0].other_keys
            ('dcterms:source',)
        """
        return tuple(self.others)

    def properties(self) -> List[ColumnProperty]:
        """Every key of the column with its values.

        Returns:
            The usual fields first, set or not, then the other keys.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dcterms:source", ["echo sounder"], ("column", "depth"))
            >>> column = metacrud.describe_columns(md, ["depth"])[0]
            >>> for each in column.properties():
            ...     print(each.key, each.values)
            qudt:hasUnit ()
            qudt:hasQuantityKind ()
            csvw:datatype ()
            dc:description ()
            dcterms:source ('echo sounder',)
        """
        usual = [ColumnProperty(field.key, tuple(self.values.get(field.name, ())), field)
                 for field in self.fields]
        return usual + [ColumnProperty(key, tuple(values)) for key, values in self.others.items()]

    def text(self, field_name: str) -> str:
        """The stored values of a usual field on one line.

        Args:
            field_name: The field's short name, such as ``"unit"``.

        Returns:
            The values with ``", "`` between them; ``""`` when the field is
            not set.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
            >>> column = metacrud.describe_columns(md, ["depth"])[0]
            >>> column.text("unit"), column.text("kind")
            ('unit:M', '')
        """
        return ", ".join(self.values.get(field_name, ()))

    def shown(self, field: ColumnField) -> str:
        """The values of a usual field on one line, in their short form.

        Args:
            field: The field, one of ``fields``.

        Returns:
            The values without the field's prefix, with ``", "`` between them;
            ``""`` when the field is not set.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
            >>> column = metacrud.describe_columns(md, ["depth"])[0]
            >>> column.shown(column.fields[0])
            'M'
        """
        return ", ".join(field.shown(value) for value in self.values.get(field.name, ()))


def column_fields(config: Optional[Config] = None) -> Tuple[ColumnField, ...]:
    """The usual fields of a column as a configuration has them.

    The built-in four, less those the configuration takes away, with those
    it adds placed before the description.  A short name it gives to the
    key of a built-in field renames that field.

    Args:
        config: The configuration to use; without it, the one in force in
            the current folder is read (:func:`load_config`).

    Returns:
        The fields, in the order they are shown.

    Raises:
        MetacrudError: The configuration cannot be read.

    Example:
        >>> [field.name for field in metacrud.column_fields(metacrud.Config())]
        ['unit', 'kind', 'type', 'desc']
        >>> config = metacrud.Config(column_fields=(("source", "dcterms:source"), ("type", "")))
        >>> [field.name for field in metacrud.column_fields(config)]
        ['unit', 'kind', 'source', 'desc']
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
    r"""Whether a file holds tables whose columns can be described.

    Args:
        path: The file.

    Returns:
        True for a CSV or TSV file and for a workbook (``.xlsx``,
        ``.ods``); False for any other file, and for one that cannot be
        read.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "table.csv")
        >>> with open(path, "w") as table:
        ...     _ = table.write("depth,temp\n1.5,11.2\n")
        >>> metacrud.is_table(path)
        True
    """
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
    r"""The names of a workbook's sheets.

    Args:
        path: The file.

    Returns:
        The names in the workbook's order; empty for a file that is not a
        workbook.

    Raises:
        MetacrudError: The file cannot be read.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "table.csv")
        >>> with open(path, "w") as table:
        ...     _ = table.write("depth,temp\n1.5,11.2\n")
        >>> metacrud.sheet_names(path)
        []
    """
    return [name for name, _ in workbook_sheets(path) or []]


def column_names(path: str, sheet: Optional[str] = None) -> List[str]:
    r"""The column headings of a table.

    For a CSV or TSV file the header row is the first row below the
    metadata block.  For a workbook it is the first row with content of
    the sheet named, or of its only sheet when none is named.  The file is
    only read.

    Args:
        path: The file.
        sheet: The sheet of a workbook whose columns are meant.

    Returns:
        The headings in order, each once; empty for a table with no rows.

    Raises:
        MetacrudError: The file cannot be read or holds no table, a sheet
            is named for a file that is not a workbook or that the
            workbook does not have, or none is named for a workbook with
            several.

    Example:
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "table.csv")
        >>> with open(path, "w") as table:
        ...     _ = table.write("depth,temp\n1.5,11.2\n")
        >>> metacrud.column_names(path)
        ['depth', 'temp']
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
    """Gather what some metadata says about each column of a table.

    Args:
        md: The metadata.
        header: The table's column headings, as :func:`column_names`
            gives them.
        usual: The usual fields, as :func:`column_fields` gives them.
        sheet: The sheet of a workbook whose columns are meant.

    Returns:
        A description for each column of the header row, in order, then
        one for each described column the header row does not have.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> md.set("qudt:hasUnit", ["unit:DEG_C"], ("column", "tmp"))
        >>> columns = metacrud.describe_columns(md, ["depth", "temp"])
        >>> [(column.name, column.in_header, column.text("unit")) for column in columns]
        [('depth', True, 'unit:M'), ('temp', True, ''), ('tmp', False, 'unit:DEG_C')]
    """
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
    """Set keys of one column.

    A name is a short name of a usual field (``unit``, ``kind``, ``type``,
    ``desc``, unless ``usual`` says otherwise) or any key in full, such as
    ``dcterms:source``.  ``DEG_C`` and ``unit:DEG_C`` are the same unit.  A
    column, unit or quantity kind that does not exist is stored as typed
    all the same; the notes say so.

    Args:
        md: The metadata to change.
        name: The column's heading.
        fields: The value to set for each name.  An empty value removes
            the key.
        header: The table's column headings.  Given them, a column the
            header row does not have is noted.
        usual: The usual fields, as :func:`column_fields` gives them.
        config: The configuration whose vocabularies the values are held
            against; without it, the one in force in the current folder
            is read (:func:`load_config`).
        sheet: The sheet of a workbook whose column is meant.

    Returns:
        Sentences for the user: usually nothing.

    Raises:
        MetacrudError: A name is neither a short name nor a key; nothing
            is changed then.

    Example:
        >>> md = metacrud.Metadata()
        >>> metacrud.set_column_fields(md, "depth", {"unit": "M", "desc": "Depth below"})
        []
        >>> md.get("qudt:hasUnit", ("column", "depth"))
        ['unit:M']
        >>> metacrud.set_column_fields(md, "dept", {"unit": "M"}, header=["depth", "temp"])
        ['dept is not a column in the header row; did you mean depth?']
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
    """What the user is to be told about the columns of a table as they stand.

    Args:
        md: The metadata.
        header: The table's column headings.
        usual: The usual fields, as :func:`column_fields` gives them.
        config: The configuration whose vocabularies the values are held
            against; without it, the one in force in the current folder
            is read (:func:`load_config`).
        sheet: The sheet of a workbook whose columns are meant.

    Returns:
        A sentence, each once, for every described column the header row
        does not have and every unit or quantity kind that does not
        exist.  Empty when nothing looks like a slip.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("qudt:hasUnit", ["unit:Meter"], ("column", "depth"))
        >>> metacrud.column_notes(md, ["depth", "temp"], config=metacrud.Config())
        ['unit:Meter is not a unit term (to list them: metacrud terms unit)']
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
    """Say so when a header row has no column of a name.

    Args:
        name: The column's name as typed.
        header: The table's column headings.

    Returns:
        A sentence for the user, with the nearest heading when one is
        close; None when the header row has the column.

    Example:
        >>> metacrud.column_note("dept", ["depth", "temp"])
        'dept is not a column in the header row; did you mean depth?'
        >>> metacrud.column_note("depth", ["depth", "temp"]) is None
        True
    """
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
