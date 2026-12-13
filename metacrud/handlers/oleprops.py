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

"""Property set streams: where the older Office formats keep document
properties ([MS-OLEPS]).

A property stream holds one or two sections.  A section is a list of
properties, each a number (its id) and a typed value: text in the section's
code page, text in UTF-16, a time, a number.  Property 1 names the code
page.  In the section for a document's own (custom) properties, property 0
is a dictionary giving each id a name.

A value is kept as the bytes it has in the file unless it is one being
changed, so what other software wrote there comes back as it was: other
types, thumbnails, everything.
"""
from __future__ import annotations

import codecs
import struct
from typing import Dict, List, Optional, Tuple

from ..model import MetacrudError

DICTIONARY, CODE_PAGE = 0, 1
_I2, _LPSTR, _LPWSTR, _FILETIME = 0x02, 0x1E, 0x1F, 0x40
UTF8, UTF16 = 65001, 1200
_DEFAULT_CODE_PAGE = 1252
_HEAD = 28                 # byte order, version, system, class id, section count
_BYTE_ORDER = b"\xfe\xff"
NOT_UNDERSTOOD = "Office file's document properties are not understood"


def _codec(code_page: int) -> str:
    """The name Python has for a Windows code page."""
    known = {UTF8: "utf-8", UTF16: "utf-16-le", 10000: "mac_roman"}
    name = known.get(code_page, "cp%d" % code_page)
    try:
        return codecs.lookup(name).name
    except LookupError:
        raise MetacrudError(NOT_UNDERSTOOD)


def _padded(raw: bytes) -> bytes:
    """Bytes filled out with zeros to a multiple of four."""
    return raw + b"\x00" * (-len(raw) % 4)


def text_value(text: str, code_page: int) -> bytes:
    """A text property in a section's code page."""
    encoded = text.encode(_codec(code_page)) + (b"\x00\x00" if code_page == UTF16 else b"\x00")
    return _padded(struct.pack("<II", _LPSTR, len(encoded)) + encoded)


def wide_text_value(text: str) -> bytes:
    """A text property in UTF-16, for text the code page cannot hold."""
    encoded = (text + "\x00").encode("utf-16-le")
    return _padded(struct.pack("<II", _LPWSTR, len(encoded) // 2) + encoded)


def time_value(ticks: int) -> bytes:
    """A time property: 100-nanosecond steps since the start of 1601."""
    return struct.pack("<IQ", _FILETIME, ticks)


def code_page_value(code_page: int) -> bytes:
    return struct.pack("<IHH", _I2, code_page, 0)


def text_of(raw: bytes, code_page: int) -> Optional[str]:
    """The text of a property, None for a property that is not text."""
    if len(raw) < 8:
        return None
    kind, count = struct.unpack("<II", raw[:8])
    kind &= 0xFFFF
    if kind == _LPSTR:
        encoded, codec = raw[8:8 + count], _codec(code_page)
    elif kind == _LPWSTR:
        encoded, codec = raw[8:8 + 2 * count], "utf-16-le"
    else:
        return None
    try:
        return encoded.decode(codec).split("\x00", 1)[0]
    except UnicodeDecodeError:
        raise MetacrudError(NOT_UNDERSTOOD)


def time_of(raw: bytes) -> Optional[int]:
    """The ticks of a time property, None for a property that is not a time."""
    if len(raw) < 12 or struct.unpack("<I", raw[:4])[0] & 0xFFFF != _FILETIME:
        return None
    return struct.unpack("<Q", raw[4:12])[0]


def fits(text: str, code_page: int) -> bool:
    """Whether a section's code page can hold a text."""
    try:
        text.encode(_codec(code_page))
    except UnicodeEncodeError:
        return False
    return "\x00" not in text


class Section:
    """One section of a property stream: its format id and its properties
    as stored, by id, in the order they are listed."""

    def __init__(self, format_id: bytes, properties: Optional[Dict[int, bytes]] = None) -> None:
        self.format_id = format_id
        self.properties: Dict[int, bytes] = dict(properties or {})

    @classmethod
    def parse(cls, format_id: bytes, raw: bytes) -> "Section":
        if len(raw) < 8:
            raise MetacrudError(NOT_UNDERSTOOD)
        size, count = struct.unpack("<II", raw[:8])
        if size > len(raw) or 8 + 8 * count > size:
            raise MetacrudError(NOT_UNDERSTOOD)
        listed = [struct.unpack("<II", raw[8 + 8 * index:16 + 8 * index])
                  for index in range(count)]
        ends = sorted({offset for _, offset in listed} | {size})
        properties: Dict[int, bytes] = {}
        for number, offset in listed:
            if offset < 8 + 8 * count or offset >= size or number in properties:
                raise MetacrudError(NOT_UNDERSTOOD)
            properties[number] = raw[offset:ends[ends.index(offset) + 1]]
        return cls(format_id, properties)

    @property
    def code_page(self) -> int:
        raw = self.properties.get(CODE_PAGE)
        if raw is None or len(raw) < 6:
            return _DEFAULT_CODE_PAGE
        return struct.unpack("<H", raw[4:6])[0]

    def text(self, number: int) -> Optional[str]:
        raw = self.properties.get(number)
        return None if raw is None else text_of(raw, self.code_page)

    def serialized(self) -> bytes:
        values = [_padded(raw) for raw in self.properties.values()]
        offset = 8 + 8 * len(values)
        index = []
        for number, raw in zip(self.properties, values):
            index.append(struct.pack("<II", number, offset))
            offset += len(raw)
        return struct.pack("<II", offset, len(values)) + b"".join(index) + b"".join(values)

    # -- the dictionary of a section of named properties --------------------
    def names(self) -> Dict[int, str]:
        """The name of each property, as the section's dictionary gives it."""
        raw = self.properties.get(DICTIONARY)
        if raw is None:
            return {}
        wide = self.code_page == UTF16
        codec = _codec(self.code_page)
        names: Dict[int, str] = {}
        pos = 4
        try:
            for _ in range(struct.unpack("<I", raw[:4])[0]):
                number, length = struct.unpack("<II", raw[pos:pos + 8])
                size = 2 * length if wide else length
                names[number] = raw[pos + 8:pos + 8 + size].decode(codec).split("\x00", 1)[0]
                pos += 8 + size + (-size % 4 if wide else 0)
        except (struct.error, UnicodeDecodeError):
            raise MetacrudError(NOT_UNDERSTOOD)
        return names

    def set_names(self, names: Dict[int, str]) -> None:
        """Write the section's dictionary."""
        wide = self.code_page == UTF16
        out = [struct.pack("<I", len(names))]
        for number, name in names.items():
            encoded = (name + "\x00").encode(_codec(self.code_page))
            length = len(encoded) // 2 if wide else len(encoded)
            out.append(struct.pack("<II", number, length) + (_padded(encoded) if wide
                                                             else encoded))
        rest = {number: raw for number, raw in self.properties.items()
                if number != DICTIONARY}
        self.properties = {DICTIONARY: b"".join(out)}
        self.properties.update(rest)

    def in_utf8(self) -> "Section":
        """The section with its code page made UTF-8: its dictionary and the
        text values in the old code page written again."""
        names = self.names()
        properties: Dict[int, bytes] = {}
        for number, raw in self.properties.items():
            kind = struct.unpack("<I", raw[:4])[0] & 0xFFFF if len(raw) >= 4 else 0
            if number == CODE_PAGE:
                properties[number] = code_page_value(UTF8)
            elif number != DICTIONARY and kind == _LPSTR:
                properties[number] = text_value(text_of(raw, self.code_page) or "", UTF8)
            else:
                properties[number] = raw
        properties.setdefault(CODE_PAGE, code_page_value(UTF8))
        changed = Section(self.format_id, properties)
        if DICTIONARY in self.properties:
            changed.set_names(names)
        return changed


class PropertyStream:
    """A property stream: what it begins with, and its sections."""

    def __init__(self, raw: bytes) -> None:
        if len(raw) < _HEAD or raw[:2] != _BYTE_ORDER:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.head = raw[:_HEAD - 4]
        count = struct.unpack("<I", raw[_HEAD - 4:_HEAD])[0]
        if count not in (1, 2) or len(raw) < _HEAD + 20 * count:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.sections: List[Section] = []
        for index in range(count):
            listed = raw[_HEAD + 20 * index:_HEAD + 20 * index + 20]
            offset = struct.unpack("<I", listed[16:])[0]
            self.sections.append(Section.parse(listed[:16], raw[offset:]))

    def section(self, format_id: bytes) -> Optional[Section]:
        for section in self.sections:
            if section.format_id == format_id:
                return section
        return None

    def replace(self, section: Section) -> None:
        """Put a section in place of the one with its format id, or after
        the others when there is none."""
        for index, existing in enumerate(self.sections):
            if existing.format_id == section.format_id:
                self.sections[index] = section
                return
        self.sections.append(section)

    def serialized(self) -> bytes:
        bodies = [section.serialized() for section in self.sections]
        offset = _HEAD + 20 * len(bodies)
        listed = []
        for section, body in zip(self.sections, bodies):
            listed.append(section.format_id + struct.pack("<I", offset))
            offset += len(body)
        return (self.head + struct.pack("<I", len(bodies)) + b"".join(listed)
                + b"".join(bodies))


def free_ids(used: List[int]) -> Tuple[int, ...]:
    """Ids for new named properties: from 2 up, leaving out those in use."""
    taken = set(used)
    return tuple(number for number in range(2, 2 + len(taken) + 4096) if number not in taken)
