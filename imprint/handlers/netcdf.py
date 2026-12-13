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

"""NetCDF files: the entries are attributes.

A classic NetCDF file (formats 1, 2 and 5: `CDF\\x01`, `CDF\\x02`, `CDF\\x05`)
is a header and then the data.  The header lists the dimensions, the
attributes of the file as a whole (the global attributes) and the variables,
each with attributes of its own and the place its data begins.

    any key                                 a global attribute named by the
                                            key in full: dc:title,
                                            column[depth].qudt:hasUnit
    the prefixes in use                     the global attribute
                                            imprint:prefixes
    dc:title, dc:publisher, dc:source,      also the global attributes the CF
    dc:description, dc:creator              and ACDD conventions name: title,
                                            institution, source, summary (or
                                            comment), creator_name

Every such attribute is text (NC_CHAR, UTF-8).  The attribute named by the
key is the record, as in every data format; a convention's attribute is a
copy of it, so that NetCDF tools show the value, written while the key has
one value and taken away when it has none or several.  When another program
has changed the copy, the key's own attribute is what is read and the
reader is told that they differ.  In a file that has only the convention's
attribute it is read as the key, which gets its own attribute when its
value is first changed.  Conventions' attributes that say nearly
but not exactly what a key says (keywords, license, date_created, a
variable's units and long_name) are not imprint's and stay as they are, as
does every other attribute.

A variable is not taken for a column.  An earlier version kept a key about
a column named as a variable in that variable's attributes; that is still
read, and moved to the global attributes on the next write.

Only the header is rebuilt, and of it only the attributes that change.  The
header nearly always grows, so the data after it moves and the place each
variable says its data begins is rewritten; the data itself is copied byte
for byte.  A file written with spare room after its header keeps its data
where it is while the header fits.

A NetCDF-4 file is an HDF5 file under the same extension.  It is passed to
the HDF5 handler, with the same attribute names, and so needs what that
handler needs: the h5py package.
"""
from __future__ import annotations

import struct
import unicodedata
from typing import Dict, List, Optional, Tuple

from ..model import ImprintError, Metadata
from ..registry import Handler, register
from .nativeattrs import (COLUMN, NativeNames, Wanted, copy_notes, declared_among, entries_among,
                          newly_read, not_ours, part_entries, part_keys, placed,
                          with_those_of_parts)
from . import hdf5

MAGIC = b"CDF"
VERSIONS = (1, 2, 5)
_DIMENSION, _VARIABLE, _ATTRIBUTE = 0x0A, 0x0B, 0x0C
_CHAR = 2
# The size in bytes of one value of each type.
_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 6: 8, 7: 1, 8: 2, 9: 4, 10: 8, 11: 8}
_NAME_LIMIT = 256

# The keys the conventions name attributes for, with those names: the copy
# is kept under the first that is there, else the first.
NATIVE_NAMES: NativeNames = (
    ("dc:title", ("title",)),
    ("dc:publisher", ("institution",)),
    ("dc:source", ("source",)),
    ("dc:description", ("summary", "comment")),
    ("dc:creator", ("creator_name",)),
)

DAMAGED = "NetCDF file is truncated or damaged"
MOVED = "the data was moved and the variables' offsets rewritten"
TOO_FAR = "no room for metadata: the data would begin past what this NetCDF format can say"
BAD_NAME = "%s cannot be the name of a NetCDF attribute"
THEIR_OWN = "the file has an attribute %s of its own"


class _Attribute:
    """One attribute as it is in the file: its name, type and values, and
    the bytes that are all of it."""

    def __init__(self, name: str, kind: int, values: bytes, raw: bytes) -> None:
        self.name, self.kind, self.values, self.raw = name, kind, values, raw

    def text(self) -> Optional[str]:
        """The attribute's text, or None when it is not text imprint can keep exactly."""
        if self.kind != _CHAR or b"\x00" in self.values:
            return None
        try:
            return self.values.decode("utf-8")
        except UnicodeDecodeError:
            return None


class _AttributeList:
    """A list of attributes and the bytes it was read from."""

    def __init__(self, attributes: List[_Attribute], raw: bytes) -> None:
        self.attributes, self.raw = attributes, raw


class _Variable:
    """One variable of the header: what precedes its attributes, the
    attributes, what follows them, and where its data begins."""

    def __init__(self, name: str, before: bytes, attributes: _AttributeList, after: bytes,
                 size: int, begin: int) -> None:
        self.name, self.before, self.attributes, self.after = name, before, attributes, after
        self.size, self.begin = size, begin


class _Layout:
    """The widths of the numbers of a format: 8 bytes for counts in format
    5, 8 for offsets in formats 2 and 5, else 4."""

    def __init__(self, version: int) -> None:
        self.count = 8 if version == 5 else 4
        self.offset = 4 if version == 1 else 8

    def number(self, value: int, width: int) -> bytes:
        return struct.pack(">Q" if width == 8 else ">I", value)

    def named(self, name: str) -> bytes:
        return self.padded(name.encode("utf-8"))

    def padded(self, content: bytes) -> bytes:
        """A count, the bytes it counts, and zero bytes to a multiple of four."""
        return self.number(len(content), self.count) + content + b"\x00" * (-len(content) % 4)

    def attribute(self, name: str, text: str) -> _Attribute:
        """A text attribute as it is written."""
        values = text.encode("utf-8")
        raw = self.named(name) + struct.pack(">I", _CHAR) + self.padded(values)
        return _Attribute(name, _CHAR, values, raw)

    def attribute_list(self, attributes: List[_Attribute]) -> bytes:
        if not attributes:
            return struct.pack(">I", 0) + self.number(0, self.count)
        return struct.pack(">I", _ATTRIBUTE) + self.number(len(attributes), self.count) \
            + b"".join(attribute.raw for attribute in attributes)


class _Header:
    """The header of a classic NetCDF file, read piece by piece."""

    def __init__(self, data: bytes) -> None:
        if len(data) < 4 or data[:3] != MAGIC or data[3] not in VERSIONS:
            raise ImprintError("not a NetCDF classic file")
        self.data = data
        self.layout = _Layout(data[3])
        self.pos = 4 + self.layout.count        # past the number of records
        self._skip_dimensions()
        self.start = data[:self.pos]
        self.globals = self._attributes()
        self.variables_at = self.pos
        self.variables = self._variables()
        self.end = self.pos

    def _take(self, length: int) -> bytes:
        if length < 0 or self.pos + length > len(self.data):
            raise ImprintError(DAMAGED)
        self.pos += length
        return self.data[self.pos - length:self.pos]

    def _number(self, width: int) -> int:
        return int.from_bytes(self._take(width), "big")

    def _count(self) -> int:
        return self._number(self.layout.count)

    def _counted(self) -> bytes:
        """Bytes that follow their count and are padded to a multiple of four."""
        length = self._count()
        content = self._take(length)
        self._take(-length % 4)
        return content

    def _name(self) -> str:
        try:
            return self._counted().decode("utf-8")
        except UnicodeDecodeError:
            raise ImprintError(DAMAGED)

    def _list_length(self, tag: int) -> int:
        """How many items a list has; none for a list that is absent."""
        found = self._number(4)
        length = self._count()
        if found not in (0, tag) or (found == 0 and length):
            raise ImprintError(DAMAGED)
        return length

    def _skip_dimensions(self) -> None:
        for _ in range(self._list_length(_DIMENSION)):
            self._counted()
            self._count()

    def _attributes(self) -> _AttributeList:
        start = self.pos
        found = [self._attribute() for _ in range(self._list_length(_ATTRIBUTE))]
        return _AttributeList(found, self.data[start:self.pos])

    def _attribute(self) -> _Attribute:
        start = self.pos
        name = self._name()
        kind = self._number(4)
        if kind not in _SIZES:
            raise ImprintError(DAMAGED)
        length = self._count() * _SIZES[kind]
        values = self._take(length)
        self._take(-length % 4)
        return _Attribute(name, kind, values, self.data[start:self.pos])

    def _variables(self) -> List[_Variable]:
        return [self._variable() for _ in range(self._list_length(_VARIABLE))]

    def _variable(self) -> _Variable:
        start = self.pos
        name = self._name()
        self._take(self._count() * self.layout.count)       # its dimensions
        before = self.data[start:self.pos]
        attributes = self._attributes()
        start = self.pos
        self._number(4)                                     # its type
        size = self._count()
        after = self.data[start:self.pos]
        return _Variable(name, before, attributes, after, size, self._number(self.layout.offset))

    def data_start(self) -> int:
        """Where the data begins: the lowest place a variable with data says its own does."""
        begins = [variable.begin for variable in self.variables if variable.size]
        start = min(begins) if begins else self.end
        if start < self.end or start > len(self.data):
            raise ImprintError(DAMAGED)
        return start

    def built(self, globals_raw: bytes, lists: List[bytes], moved: int) -> bytes:
        """The header with these attribute lists, the file's and one for each
        variable, and the data of the variables that have any moved by `moved` bytes."""
        parts = [self.start, globals_raw, self.data[self.variables_at:self.variables_at + 4
                                                    + self.layout.count]]
        limit = 1 << (8 * self.layout.offset - (1 if self.layout.offset == 4 else 0))
        for variable, raw in zip(self.variables, lists):
            begin = variable.begin + (moved if variable.size else 0)
            if begin >= limit:
                raise ImprintError(TOO_FAR)
            parts.extend([variable.before, raw, variable.after,
                          self.layout.number(begin, self.layout.offset)])
        return b"".join(parts)


def _named(attributes: _AttributeList) -> List[Tuple[str, Optional[str]]]:
    """The attributes of a list, each as its name and its text."""
    return [(attribute.name, attribute.text()) for attribute in attributes.attributes]


def _checked_name(name: str) -> str:
    """A name NetCDF allows for an attribute.  Raises ImprintError for one it does not."""
    plain = all(ord(char) >= 0x20 and char not in "/\x7f" for char in name)
    if not plain or name.endswith(" ") or len(name.encode("utf-8")) > _NAME_LIMIT \
            or unicodedata.normalize("NFC", name) != name:
        raise ImprintError(BAD_NAME % name)
    return name


def _check_against(wanted: Wanted, header: _Header) -> None:
    """Raise ImprintError if an attribute someone else wrote would be read
    as an entry once the file declares the prefixes wanted."""
    was = declared_among(_named(header.globals))
    for attributes in [header.globals] + [each.attributes for each in header.variables]:
        taken = newly_read(_named(attributes), was, wanted.prefixes)
        if taken is not None:
            raise ImprintError(THEIR_OWN % taken)


def _check_not_taken(attributes: _AttributeList, ours: List[str],
                     wanted: Dict[str, str]) -> None:
    """Raise ImprintError if a name wanted is that of an attribute someone else wrote."""
    taken = not_ours(_named(attributes), ours, wanted)
    if taken is not None:
        raise ImprintError(THEIR_OWN % taken)


def _updated(old: _AttributeList, ours: List[str], wanted: Dict[str, str],
             layout: _Layout) -> bytes:
    """An attribute list holding what is wanted of imprint's attributes
    (those named in `ours`), each where it was or else at the end, and
    every other attribute as it is."""
    _check_not_taken(old, ours, wanted)
    kept = [old.attributes[index] if index is not None else layout.attribute(name, text or "")
            for index, name, text in placed(_named(old), ours, wanted)]
    if kept == old.attributes:
        return old.raw
    return layout.attribute_list(kept)


@register
class NetcdfHandler(Handler):
    name = "netcdf"
    description = "NetCDF (NetCDF-4 needs the h5py package)"
    extensions = (".nc",)
    storage = "global attributes, and attributes of the variables"
    binary = True
    # A NetCDF-4 file begins as any HDF5 file does.
    shared_signature = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        classic = len(head) >= 4 and head[:3] == MAGIC and head[3] in VERSIONS
        return classic or head.startswith(hdf5.SIGNATURE)

    def read_bytes(self, data: bytes) -> Metadata:
        if data.startswith(hdf5.SIGNATURE):
            return hdf5.read(data, NATIVE_NAMES)
        header = _Header(data)
        header.data_start()
        md = Metadata()
        present = _named(header.globals)
        entries, foreign = entries_among(present, NATIVE_NAMES)
        declared = declared_among(present)
        md.entries.extend(with_those_of_parts(entries, [
            entry for variable in header.variables
            for entry in part_entries(_named(variable.attributes), declared,
                                      (COLUMN, variable.name))]))
        md.prefixes.update(declared)
        md.opaque = foreign
        md.notes.extend(copy_notes(present, NATIVE_NAMES))
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        if data.startswith(hdf5.SIGNATURE):
            return hdf5.write(data, md, NATIVE_NAMES)
        header = _Header(data)
        data_start = header.data_start()
        present = _named(header.globals)
        wanted = Wanted(md, present, NATIVE_NAMES)
        for name in wanted.globals:
            _checked_name(name)
        _check_against(wanted, header)
        foreign = entries_among(present, NATIVE_NAMES)[1]
        ours = [name for name, _ in present if name not in foreign]
        globals_raw = _updated(header.globals, ours, wanted.globals, header.layout)
        declared = declared_among(present)
        lists = [_updated(variable.attributes,
                          list(part_keys(_named(variable.attributes), declared)),
                          {}, header.layout)
                 for variable in header.variables]
        new = header.built(globals_raw, lists, 0)
        if new == data[:header.end]:
            return data
        # Spare room after the header is used while the header fits in it.
        if data_start > header.end and len(new) <= data_start:
            return new + b"\x00" * (data_start - len(new)) + data[data_start:]
        moved = len(new) - data_start
        return header.built(globals_raw, lists, moved) + data[data_start:]

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        if old.startswith(hdf5.SIGNATURE):
            return []
        before, after = _Header(old), _Header(new)
        return [MOVED] if before.data_start() != after.data_start() \
            and any(variable.size for variable in before.variables) else []
