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

"""NetCDF classic files: the entries are attributes.

A classic NetCDF file (formats 1, 2 and 5: `CDF\\x01`, `CDF\\x02`, `CDF\\x05`)
is a header and then the data.  The header lists the dimensions, the
attributes of the file as a whole (the global attributes) and the variables,
each with attributes of its own and the place its data begins.

    dc:title, dc:publisher, dc:source,      the global attributes the CF and
    dc:description, dc:creator              ACDD conventions name: title,
                                            institution, source, summary (or
                                            comment), creator_name
    any other key                           a global attribute named by the
                                            key in full: dcterms:license
    a key about a column that is a          an attribute of that variable,
    variable: column[depth].qudt:hasUnit    named by the key: qudt:hasUnit
    a key about any other part              a global attribute named by the
                                            key in full
    the prefixes in use                     the global attribute
                                            imprint:prefixes

Every such attribute is text (NC_CHAR, UTF-8).  A convention's attribute is
used only for one value; a key with several is an attribute named by the
key, and the convention's attribute goes.  Attributes imprint does not
write, and those in another type, stay as they are.

Only the header is rebuilt, and of it only the attributes that change.  The
header nearly always grows, so the data after it moves and the place each
variable says its data begins is rewritten; the data itself is copied byte
for byte.  A file written with spare room after its header keeps its data
where it is while the header fits.

A NetCDF-4 file is an HDF5 file under the same extension, and is not handled
here.
"""
from __future__ import annotations

import struct
import unicodedata
from typing import Dict, List, Optional, Tuple

from ..model import Entry, ImprintError, Metadata, format_key, prefixes_beside_native
from ..registry import Handler, register
from .nativeattrs import (PREFIXES_NAME, grouped, key_named, prefixes_in, prefixes_text,
                          text_of, values_of)

MAGIC = b"CDF"
VERSIONS = (1, 2, 5)
HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"
_DIMENSION, _VARIABLE, _ATTRIBUTE = 0x0A, 0x0B, 0x0C
_CHAR = 2
# The size in bytes of one value of each type.
_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 6: 8, 7: 1, 8: 2, 9: 4, 10: 8, 11: 8}
_NAME_LIMIT = 256
COLUMN = "column"

# The keys kept in attributes the conventions name, with those names: the
# first is written, any is read.
NATIVE_NAMES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("dc:title", ("title",)),
    ("dc:publisher", ("institution",)),
    ("dc:source", ("source",)),
    ("dc:description", ("summary", "comment")),
    ("dc:creator", ("creator_name",)),
)
_NATIVE_PREFIXES = ("dc",)

DAMAGED = "NetCDF file is truncated or damaged"
NETCDF4 = "a NetCDF-4 file is HDF5, which is not supported"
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
        if data.startswith(HDF5_SIGNATURE):
            raise ImprintError(NETCDF4)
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


def _native_key(name: str) -> Optional[str]:
    """The key a convention's attribute name stands for, or None."""
    for key, names in NATIVE_NAMES:
        if name in names:
            return key
    return None


def _declared(attributes: List[_Attribute]) -> Dict[str, str]:
    """The prefixes the file declares, in its attribute that lists them."""
    for attribute in attributes:
        text = attribute.text()
        if attribute.name == PREFIXES_NAME and text is not None:
            return prefixes_in(text)
    return {}


def _global_entries(attributes: List[_Attribute]) -> Tuple[List[Entry], List[str]]:
    """The entries the file's own attributes hold, and the names of the
    attributes that are not imprint's to edit."""
    texts = {attribute.name: attribute.text() for attribute in attributes}
    declared = _declared(attributes)
    by_key = {name: key_named(name, declared) for name, text in texts.items()
              if text is not None}
    held = {found for found in by_key.values() if found is not None}
    entries: List[Entry] = []
    foreign: List[str] = []
    for attribute in attributes:
        name, text = attribute.name, texts[attribute.name]
        found = by_key.get(name)
        native = _native_key(name)
        if name == PREFIXES_NAME and text is not None:
            continue
        if found is not None:
            entries.extend(Entry(found[0], found[1], value) for value in values_of(text))
        elif text is not None and native and (None, native) not in held \
                and _is_first_name(name, native, texts):
            entries.append(Entry(None, native, text))
        else:
            foreign.append(name)
    return entries, foreign


def _is_first_name(name: str, key: str, texts: Dict[str, Optional[str]]) -> bool:
    """Whether an attribute is the one read for a key several names stand
    for: the first of them that the file has as text."""
    names = dict(NATIVE_NAMES)[key]
    present = [each for each in names if texts.get(each) is not None]
    return present[0] == name


def _variable_keys(variable: _Variable, declared: Dict[str, str]) -> Dict[str, str]:
    """The attributes of a variable that are read as entries about it: the
    key each is named by, by the attribute's name."""
    keys = {}
    for attribute in variable.attributes.attributes:
        found = key_named(attribute.name, declared)
        if found is not None and found[0] is None and attribute.text() is not None:
            keys[attribute.name] = found[1]
    return keys


def _variable_entries(variable: _Variable, declared: Dict[str, str]) -> List[Entry]:
    """The entries a variable's attributes hold about it as a column."""
    keys = _variable_keys(variable, declared)
    return [Entry((COLUMN, variable.name), keys[attribute.name], value)
            for attribute in variable.attributes.attributes if attribute.name in keys
            for value in values_of(attribute.text() or "")]


def _checked_name(name: str) -> str:
    """A name NetCDF allows for an attribute.  Raises ImprintError for one it does not."""
    plain = all(ord(char) >= 0x20 and char not in "/\x7f" for char in name)
    if not plain or name.endswith(" ") or len(name.encode("utf-8")) > _NAME_LIMIT \
            or unicodedata.normalize("NFC", name) != name:
        raise ImprintError(BAD_NAME % name)
    return name


def _native_name(key: str, values: List[str], present: List[str]) -> Optional[str]:
    """The convention's attribute a whole-file key is kept in, or None when
    it is kept under its own name: a key no convention names, or one with
    several values."""
    names = dict(NATIVE_NAMES).get(key)
    if names is None or len(values) != 1:
        return None
    there = [name for name in names if name in present]
    return there[0] if there else names[0]


class _Wanted:
    """The attributes a file is to have for some metadata: the file's own by
    name, and each variable's by the variable's name."""

    def __init__(self, md: Metadata, header: _Header) -> None:
        self.globals: Dict[str, str] = {}
        self.of_variable: Dict[str, Dict[str, str]] = {}
        variables = {variable.name for variable in header.variables}
        present = [attribute.name for attribute in header.globals.attributes
                   if attribute.text() is not None]
        beside: List[Entry] = []
        for scope, key, values in grouped(md.entries):
            text = text_of(values)
            native = _native_name(key, values, present) if scope is None else None
            if native is not None:
                self.globals[native] = values[0]
                continue
            beside.extend(Entry(scope, key, value) for value in values)
            if scope is not None and len(scope) == 2 and scope[0] == COLUMN \
                    and scope[1] in variables:
                self.of_variable.setdefault(scope[1], {})[_checked_name(key)] = text
            else:
                self.globals[_checked_name(format_key(scope, key))] = text
        self.prefixes = prefixes_beside_native(md, beside, _NATIVE_PREFIXES)
        if self.prefixes:
            self.globals[PREFIXES_NAME] = prefixes_text(self.prefixes)

    def check_against(self, header: _Header) -> None:
        """Raise ImprintError if an attribute someone else wrote would be
        read as an entry once the file declares the prefixes wanted."""
        was = _declared(header.globals.attributes)
        lists = [header.globals] + [variable.attributes for variable in header.variables]
        for attributes in lists:
            for attribute in attributes.attributes:
                if attribute.text() is not None and key_named(attribute.name, was) is None \
                        and key_named(attribute.name, self.prefixes) is not None:
                    raise ImprintError(THEIR_OWN % attribute.name)


def _updated(old: _AttributeList, ours: List[str], wanted: Dict[str, str],
             layout: _Layout) -> bytes:
    """An attribute list holding what is wanted of imprint's attributes
    (those named in `ours`), each where it was or else at the end, and
    every other attribute as it is."""
    kept: List[_Attribute] = []
    left = dict(wanted)
    for attribute in old.attributes:
        if attribute.name not in ours:
            kept.append(attribute)
        elif attribute.name in left:
            text = left.pop(attribute.name)
            kept.append(attribute if attribute.text() == text
                        else layout.attribute(attribute.name, text))
    kept.extend(layout.attribute(name, text) for name, text in left.items())
    if kept == old.attributes:
        return old.raw
    return layout.attribute_list(kept)


def _read_as_entries(header: _Header) -> List[str]:
    """The names of the global attributes whose text is read as entries or prefixes."""
    foreign = _global_entries(header.globals.attributes)[1]
    return [attribute.name for attribute in header.globals.attributes
            if attribute.name not in foreign]


@register
class NetcdfHandler(Handler):
    name = "netcdf"
    description = "NetCDF classic"
    extensions = (".nc",)
    storage = "global attributes, and attributes of the variables"
    binary = True
    # A NetCDF-4 file begins as any HDF5 file does.
    shared_signature = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        classic = len(head) >= 4 and head[:3] == MAGIC and head[3] in VERSIONS
        return classic or head.startswith(HDF5_SIGNATURE)

    def read_bytes(self, data: bytes) -> Metadata:
        header = _Header(data)
        header.data_start()
        md = Metadata()
        entries, foreign = _global_entries(header.globals.attributes)
        md.entries.extend(entries)
        declared = _declared(header.globals.attributes)
        for variable in header.variables:
            md.entries.extend(_variable_entries(variable, declared))
        md.prefixes.update(declared)
        md.opaque = foreign
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        header = _Header(data)
        data_start = header.data_start()
        wanted = _Wanted(md, header)
        wanted.check_against(header)
        globals_raw = _updated(header.globals, _read_as_entries(header), wanted.globals,
                               header.layout)
        declared = _declared(header.globals.attributes)
        lists = [_updated(variable.attributes, list(_variable_keys(variable, declared)),
                          wanted.of_variable.get(variable.name, {}), header.layout)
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
        before, after = _Header(old), _Header(new)
        return [MOVED] if before.data_start() != after.data_start() \
            and any(variable.size for variable in before.variables) else []
