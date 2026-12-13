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

"""Thrift's compact protocol, as much as changing one field of a structure needs.

A Parquet file's footer is a structure in this encoding.  metacrud changes
one list in it and must pass everything else through untouched, whatever it
is, so this module does not know what the fields mean: it finds where each
field of a structure begins and ends, and writes a field header, a number, a
string and a list header.

    a field    one byte: how far its number is from the last field's (1 to
               15) in the high half and its type in the low half; when the
               number is further off, the type alone and then the number
    a number   the bits seven at a time, lowest first ("varint"); a signed
               one folded so small magnitudes are short ("zigzag")
    a string   its length as a number, then its bytes
    a list     one byte: its length (below 15) and the type of its items,
               or 15 and the type and then the length as a number
"""
from __future__ import annotations

from typing import List, Tuple

from ..model import MetacrudError

STOP = 0
TRUE, FALSE, BYTE, I16, I32, I64, DOUBLE, BINARY, LIST, SET, MAP, STRUCT, UUID = range(1, 14)
DAMAGED = "structure is truncated or damaged"
_DEEPEST = 64


class Field:
    """One field of a structure: its number and type, the bytes of its
    header and of its value, and the number of the field before it."""

    def __init__(self, number: int, kind: int, header: bytes, value: bytes,
                 after: int) -> None:
        self.number, self.kind, self.header, self.value, self.after = \
            number, kind, header, value, after


class Reader:
    """Reads the pieces of compact-protocol data, keeping its place."""

    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data, self.pos = data, pos

    def byte(self) -> int:
        if self.pos >= len(self.data):
            raise MetacrudError(DAMAGED)
        self.pos += 1
        return self.data[self.pos - 1]

    def take(self, length: int) -> bytes:
        if length < 0 or self.pos + length > len(self.data):
            raise MetacrudError(DAMAGED)
        self.pos += length
        return self.data[self.pos - length:self.pos]

    def varint(self) -> int:
        value = shift = 0
        while True:
            byte = self.byte()
            value |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return value
            shift += 7
            if shift > 63:
                raise MetacrudError(DAMAGED)

    def binary(self) -> bytes:
        return self.take(self.varint())

    def list_header(self) -> Tuple[int, int]:
        """The length of a list and the type of its items."""
        first = self.byte()
        length = first >> 4
        return (self.varint() if length == 15 else length), first & 0x0F

    def fields(self) -> List[Field]:
        """The fields of the structure that begins here, to its stop byte."""
        found: List[Field] = []
        last = 0
        while True:
            start = self.pos
            first = self.byte()
            if first == STOP:
                return found
            kind, delta = first & 0x0F, first >> 4
            number = last + delta if delta else _unzigzag(self.varint())
            value_at = self.pos
            self.skip(kind, 0)
            found.append(Field(number, kind, self.data[start:value_at],
                               self.data[value_at:self.pos], last))
            last = number

    def skip(self, kind: int, depth: int) -> None:
        """Step over a value of a type, whatever it holds."""
        if depth > _DEEPEST:
            raise MetacrudError(DAMAGED)
        if kind in (TRUE, FALSE):
            return
        if kind == BYTE:
            self.take(1)
        elif kind in (I16, I32, I64):
            self.varint()
        elif kind == DOUBLE:
            self.take(8)
        elif kind == BINARY:
            self.binary()
        elif kind == UUID:
            self.take(16)
        elif kind in (LIST, SET):
            self._skip_items(depth)
        elif kind == MAP:
            self._skip_map(depth)
        elif kind == STRUCT:
            self._skip_struct(depth)
        else:
            raise MetacrudError(DAMAGED)

    def _skip_items(self, depth: int) -> None:
        length, kind = self.list_header()
        for _ in range(length):
            self._skip_item(kind, depth)

    def _skip_item(self, kind: int, depth: int) -> None:
        # In a list a true or false takes a byte; as a field it is the type itself.
        if kind in (TRUE, FALSE):
            self.take(1)
        else:
            self.skip(kind, depth + 1)

    def _skip_map(self, depth: int) -> None:
        length = self.varint()
        if not length:
            return
        kinds = self.byte()
        for _ in range(length):
            self._skip_item(kinds >> 4, depth)
            self._skip_item(kinds & 0x0F, depth)

    def _skip_struct(self, depth: int) -> None:
        while True:
            first = self.byte()
            if first == STOP:
                return
            if not first >> 4:
                self.varint()
            self.skip(first & 0x0F, depth + 1)


def _unzigzag(value: int) -> int:
    return (value >> 1) ^ -(value & 1)


def varint(value: int) -> bytes:
    """A number that is not negative, seven bits to a byte, lowest first."""
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def binary(content: bytes) -> bytes:
    """A string: its length, then its bytes."""
    return varint(len(content)) + content


def list_header(length: int, kind: int) -> bytes:
    if length < 15:
        return bytes([(length << 4) | kind])
    return bytes([0xF0 | kind]) + varint(length)


def field_header(number: int, kind: int, after: int) -> bytes:
    """The header of a field that follows the field numbered `after`."""
    delta = number - after
    if 0 < delta <= 15:
        return bytes([(delta << 4) | kind])
    folded = (number << 1) ^ (number >> 15)
    return bytes([kind]) + varint(folded & 0xFFFF)


def structure(fields: List[Field]) -> bytes:
    """A structure of these fields in this order.  A field keeps the header
    it was read with while the field before it is the one it followed."""
    out = []
    last = 0
    for field in fields:
        kept = field.header and field.after == last
        out.append(field.header if kept else field_header(field.number, field.kind, last))
        out.append(field.value)
        last = field.number
    return b"".join(out) + bytes([STOP])
