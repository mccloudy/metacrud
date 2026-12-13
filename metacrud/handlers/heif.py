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

"""HEIC and AVIF pictures: the XMP packet is an item of the 'meta' box.

A HEIF file (HEIC and AVIF are both HEIF) is boxes, as an MP4 file is.  Its
'meta' box lists the file's items: the picture, and what describes it.  The
packet is one more item, of type 'mime' and content type
'application/rdf+xml', said to describe the main picture by a 'cdsc'
reference, which is how the HEIF standard (ISO 23008-12) and the software
that writes these files store XMP.  Three boxes in 'meta' say so:

    iinf   the items: ours is added, named "XMP"
    iloc   where each item's bytes are, by their distance from the start
           of the file
    iref   which item refers to which: ours describes the main picture

The packet itself goes in a box of its own ('mdat') after everything else.

Adding an item makes 'meta' longer, and 'meta' comes before the picture's
bytes, so those move and every distance in 'iloc' that points past 'meta'
is rewritten by the same amount.  The picture's bytes are never changed,
only where they are; the user is told when that happens.  A later change to
the packet touches the last box and one length, and moves nothing.

Refused: a file with a movie header (a picture sequence, whose own tables
would have to be rewritten too), items kept in other files, and tables in a
layout not understood.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp
from .mp4 import FILE_TYPE, Box, boxes_of, brand_of, build_box, content_of

META, MOVIE, DATA, ITEM_DATA = b"meta", b"moov", b"mdat", b"idat"
LOCATIONS, INFOS, INFO, REFERENCES, PRIMARY = b"iloc", b"iinf", b"infe", b"iref", b"pitm"
DESCRIBES, MIME = b"cdsc", b"mime"
XMP_TYPE = b"application/rdf+xml"
XMP_NAME = b"XMP"
BRANDS = (b"heic", b"heix", b"heim", b"heis", b"mif1", b"avif")
WHAT = "HEIF file"
_FULL = 4                  # the version and flags a 'full' box begins with
_IN_FILE, _IN_ITEM_DATA = 0, 1
NOT_HEIF = "not a HEIC or AVIF picture"
NOT_UNDERSTOOD = "HEIF file is laid out in a way that is not understood"
SEQUENCE = "HEIF picture sequences are not supported"
OFFSETS_REWRITTEN = ("the picture's bytes were moved and their offsets rewritten; "
                     "the file may not come back byte for byte")


def _number(raw: bytes) -> int:
    """A big-endian number of any length; no bytes is zero."""
    return int.from_bytes(raw, "big")


def _packed(value: int, size: int) -> bytes:
    """A number in a field of a size, which it has to fit."""
    if size == 0 and value == 0:
        return b""
    if value < 0 or value >= 1 << (8 * size):
        raise MetacrudError(NOT_UNDERSTOOD)
    return value.to_bytes(size, "big")


class _Reader:
    """Reads fields off the front of some bytes."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw
        self.pos = 0

    def take(self, size: int) -> bytes:
        if self.pos + size > len(self.raw):
            raise MetacrudError(NOT_UNDERSTOOD)
        self.pos += size
        return self.raw[self.pos - size:self.pos]

    def number(self, size: int) -> int:
        return _number(self.take(size))

    def text(self) -> bytes:
        """A string that ends with a zero byte, or with the bytes."""
        end = self.raw.find(b"\x00", self.pos)
        end = len(self.raw) if end < 0 else end
        text = self.raw[self.pos:end]
        self.pos = min(end + 1, len(self.raw))
        return text

    def at_end(self) -> bool:
        return self.pos >= len(self.raw)


class _Item:
    """Where one item's bytes are, as 'iloc' says it."""

    def __init__(self, number: int, method: int, reference: int, base: int,
                 extents: List[Tuple[int, int, int]]) -> None:
        self.number = number
        self.method = method           # the whole 16-bit field, as stored
        self.reference = reference
        self.base = base
        self.extents = extents         # (index, offset, length)

    @property
    def in_file(self) -> bool:
        return self.method & 15 == _IN_FILE

    def places(self) -> List[Tuple[int, int]]:
        """(start, length) of each piece of the item."""
        return [(self.base + offset, length) for _, offset, length in self.extents]


class _Locations:
    """The 'iloc' box: where the bytes of each item are."""

    def __init__(self, box: Box) -> None:
        reader = _Reader(content_of(box))
        self.version = reader.number(1)
        self.flags = reader.take(3)
        if self.version > 2:
            raise MetacrudError(NOT_UNDERSTOOD)
        sizes = reader.number(2)
        self.offset_size, self.length_size = sizes >> 12, sizes >> 8 & 15
        self.base_size, self.index_size = sizes >> 4 & 15, sizes & 15
        self.id_size = 4 if self.version == 2 else 2
        self.items = [self._item(reader) for _ in range(reader.number(self.id_size))]
        if not reader.at_end():
            raise MetacrudError(NOT_UNDERSTOOD)

    def _item(self, reader: _Reader) -> _Item:
        number = reader.number(self.id_size)
        method = reader.number(2) if self.version else _IN_FILE
        reference = reader.number(2)
        base = reader.number(self.base_size)
        extents = []
        for _ in range(reader.number(2)):
            index = reader.number(self.index_size) if self.version else 0
            extents.append((index, reader.number(self.offset_size),
                            reader.number(self.length_size)))
        return _Item(number, method, reference, base, extents)

    def item(self, number: int) -> Optional[_Item]:
        for item in self.items:
            if item.number == number:
                return item
        return None

    def placed(self, number: int, start: int, length: int) -> _Item:
        """An item whose bytes are one piece of the file, written in the
        fields this table has."""
        if self.length_size not in (4, 8):
            raise MetacrudError(NOT_UNDERSTOOD)
        if self.offset_size in (4, 8):
            return _Item(number, _IN_FILE, 0, 0, [(0, start, length)])
        if self.base_size in (4, 8):
            return _Item(number, _IN_FILE, 0, start, [(0, 0, length)])
        raise MetacrudError(NOT_UNDERSTOOD)

    def moved(self, item: _Item, by: int) -> _Item:
        """An item whose bytes are a number of bytes further on in the file."""
        if item.base or not self.offset_size:
            return _Item(item.number, item.method, item.reference, item.base + by,
                         item.extents)
        extents = [(index, offset + by, length) for index, offset, length in item.extents]
        return _Item(item.number, item.method, item.reference, item.base, extents)

    def box(self) -> Box:
        sizes = (self.offset_size << 12 | self.length_size << 8
                 | self.base_size << 4 | self.index_size)
        out = [bytes([self.version]), self.flags, _packed(sizes, 2),
               _packed(len(self.items), self.id_size)]
        for item in self.items:
            out.append(_packed(item.number, self.id_size))
            if self.version:
                out.append(_packed(item.method, 2))
            out.append(_packed(item.reference, 2))
            out.append(_packed(item.base, self.base_size))
            out.append(_packed(len(item.extents), 2))
            for index, offset, length in item.extents:
                if self.version:
                    out.append(_packed(index, self.index_size))
                out.append(_packed(offset, self.offset_size))
                out.append(_packed(length, self.length_size))
        return build_box(LOCATIONS, b"".join(out), WHAT)


class _Infos:
    """The 'iinf' box: what each item is."""

    def __init__(self, box: Box) -> None:
        content = content_of(box)
        self.version = content[0] if content else 0
        self.flags = content[1:_FULL]
        count_size = 2 if self.version == 0 else 4
        if self.version > 1 or len(content) < _FULL + count_size:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.entries = boxes_of(content[_FULL + count_size:], WHAT)
        if _number(content[_FULL:_FULL + count_size]) != len(self.entries):
            raise MetacrudError(NOT_UNDERSTOOD)

    def numbers(self) -> List[int]:
        return [_entry_number(entry) for entry in self.entries]

    def packets(self) -> List[int]:
        """The numbers of the items that are XMP packets."""
        return [_entry_number(entry) for entry in self.entries if _is_packet(entry)]

    def box(self) -> Box:
        count = _packed(len(self.entries), 2 if self.version == 0 else 4)
        content = bytes([self.version]) + self.flags + count
        return build_box(INFOS, content + b"".join(raw for _, raw in self.entries), WHAT)


def _entry_number(entry: Box) -> int:
    """The number of the item an 'infe' box is about."""
    content = content_of(entry)
    if entry[0] != INFO or len(content) < _FULL + 4:
        raise MetacrudError(NOT_UNDERSTOOD)
    return _number(content[_FULL:_FULL + (4 if content[0] == 3 else 2)])


def _is_packet(entry: Box) -> bool:
    """Whether an 'infe' box says its item is an XMP packet."""
    content = content_of(entry)
    if content[0] not in (2, 3):
        return False
    reader = _Reader(content[_FULL + (4 if content[0] == 3 else 2) + 2:])
    if reader.take(4) != MIME:
        return False
    reader.text()
    if reader.text() != XMP_TYPE:
        return False
    if reader.text():
        raise MetacrudError("HEIF file keeps its XMP in an encoding that is not supported")
    return True


def _packet_entry(number: int) -> Box:
    """The 'infe' box that says an item is an XMP packet."""
    wide = number > 0xFFFF
    content = (bytes([3 if wide else 2, 0, 0, 0]) + _packed(number, 4 if wide else 2)
               + b"\x00\x00" + MIME + XMP_NAME + b"\x00" + XMP_TYPE + b"\x00")
    return build_box(INFO, content, WHAT)


class _References:
    """The 'iref' box: which item refers to which."""

    def __init__(self, box: Optional[Box]) -> None:
        content = content_of(box) if box else b"\x00\x00\x00\x00"
        self.version = content[0]
        self.flags = content[1:_FULL]
        if self.version > 1:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.id_size = 4 if self.version else 2
        self.entries = boxes_of(content[_FULL:], WHAT)

    def _from(self, entry: Box) -> int:
        return _number(content_of(entry)[:self.id_size])

    def without(self, number: int) -> None:
        """Drop the references an item makes."""
        self.entries = [entry for entry in self.entries if self._from(entry) != number]

    def describe(self, number: int, target: int) -> None:
        """Say that one item describes another."""
        content = (_packed(number, self.id_size) + _packed(1, 2)
                   + _packed(target, self.id_size))
        self.entries.append(build_box(DESCRIBES, content, WHAT))

    def box(self) -> Box:
        content = bytes([self.version]) + self.flags
        return build_box(REFERENCES, content + b"".join(raw for _, raw in self.entries), WHAT)


def _only(boxes: List[Box], kind: bytes) -> Optional[int]:
    """Where the one box of a type is among the boxes, None when there is
    none.  Raises when there are several."""
    places = [index for index, box in enumerate(boxes) if box[0] == kind]
    if len(places) > 1:
        raise MetacrudError(NOT_UNDERSTOOD)
    return places[0] if places else None


def _length(boxes: List[Box]) -> int:
    return sum(len(raw) for _, raw in boxes)


class _Picture:
    """A HEIF file taken apart as far as its items."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.boxes = boxes_of(data, WHAT)
        if brand_of(self.boxes) not in BRANDS:
            raise MetacrudError(NOT_HEIF)
        if _only(self.boxes, MOVIE) is not None:
            raise MetacrudError(SEQUENCE)
        self.place = _only(self.boxes, META)
        if self.place is None:
            raise MetacrudError(NOT_UNDERSTOOD)
        content = content_of(self.boxes[self.place])
        self.head = content[:_FULL]
        self.parts = boxes_of(content[_FULL:], WHAT)
        places = [_only(self.parts, kind) for kind in (LOCATIONS, INFOS, PRIMARY)]
        if None in places:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.locations = _Locations(self.parts[places[0]])
        self.infos = _Infos(self.parts[places[1]])
        self.primary = self._primary(self.parts[places[2]])
        referred = _only(self.parts, REFERENCES)
        self.references = _References(None if referred is None else self.parts[referred])
        packets = self.infos.packets()
        if len(packets) > 1:
            raise MetacrudError("HEIF file has more than one XMP item")
        self.number: Optional[int] = packets[0] if packets else None

    def _primary(self, box: Box) -> int:
        content = content_of(box)
        return _number(content[_FULL:_FULL + (4 if content[0] else 2)])

    # -- reading ------------------------------------------------------------
    def packet(self) -> Optional[bytes]:
        """The XMP packet in the file, None when it has none."""
        if self.number is None:
            return None
        item = self.locations.item(self.number)
        if item is None or item.reference:
            raise MetacrudError(NOT_UNDERSTOOD)
        source = self.data if item.in_file else self._item_data(item)
        pieces = [source[start:start + length] for start, length in item.places()]
        if sum(map(len, pieces)) != sum(length for _, length in item.places()):
            raise MetacrudError(NOT_UNDERSTOOD)
        return b"".join(pieces)

    def _item_data(self, item: _Item) -> bytes:
        """The bytes an item kept inside 'meta' is cut from."""
        place = _only(self.parts, ITEM_DATA)
        if item.method & 15 != _IN_ITEM_DATA or place is None:
            raise MetacrudError(NOT_UNDERSTOOD)
        return content_of(self.parts[place])

    # -- writing ------------------------------------------------------------
    def with_packet(self, packet: Optional[bytes]) -> bytes:
        """The file holding this packet in place of the one it has."""
        boxes = self._without_old_packet()
        number = self._item_number()
        self.locations.items = [item for item in self.locations.items if item.number != number]
        if packet is None:
            self.infos.entries = [entry for entry in self.infos.entries
                                  if _entry_number(entry) != number]
            self.references.without(number)
        elif self.number is None:
            self.infos.entries.append(_packet_entry(number))
            self.references.describe(number, self.primary)
        if packet is not None:
            # A place-holder of the right size; the real place is known
            # once the length of 'meta' is.
            self.locations.items.append(self.locations.placed(number, 0, len(packet)))
        by = len(self._meta()[1]) - len(self.boxes[self.place][1])
        self._move_items(by, number)
        if packet is not None:
            start = _length(boxes) + by + len(build_box(DATA, b"", WHAT)[1])
            self.locations.items[-1] = self.locations.placed(number, start, len(packet))
            boxes = boxes + [build_box(DATA, packet, WHAT)]
        boxes[self.place] = self._meta()
        return b"".join(raw for _, raw in boxes)

    def _item_number(self) -> int:
        """The number of the packet's item: the one it has, else one above
        every number in use."""
        if self.number is not None:
            return self.number
        used = self.infos.numbers() + [item.number for item in self.locations.items]
        return max(used + [self.primary]) + 1

    def _without_old_packet(self) -> List[Box]:
        """The file's boxes without the bytes of the packet it has: its
        own last box dropped, bytes elsewhere made zeros."""
        if self.number is None:
            return list(self.boxes)
        item = self.locations.item(self.number)
        if item is None or not item.in_file:
            return list(self.boxes)
        last = self.boxes[-1]
        own_start = len(self.data) - len(content_of(last))
        if last[0] == DATA and item.places() == [(own_start, len(content_of(last)))]:
            return self.boxes[:-1]
        return boxes_of(self._blanked(item), WHAT)

    def _blanked(self, item: _Item) -> bytes:
        """The file with the item's bytes made zeros, where no other item
        shares them."""
        data = bytearray(self.data)
        others = [place for other in self.locations.items
                  if other is not item and other.in_file for place in other.places()]
        for start, length in item.places():
            shared = any(start < other + size and other < start + length
                         for other, size in others)
            if not shared:
                data[start:start + length] = b"\x00" * length
        return bytes(data)

    def _move_items(self, by: int, ours: int) -> None:
        """Rewrite where the items after 'meta' are, 'meta' having grown by
        a number of bytes."""
        start = _length(self.boxes[:self.place])
        end = start + len(self.boxes[self.place][1])
        moved = []
        for item in self.locations.items:
            if item.number == ours or not item.in_file or not item.extents:
                moved.append(item)
                continue
            if item.reference:
                raise MetacrudError("HEIF items kept in other files are not supported")
            after = [place >= end for place, _ in item.places()]
            inside = [start < place < end for place, _ in item.places()]
            if any(inside) or (any(after) and not all(after)):
                raise MetacrudError(NOT_UNDERSTOOD)
            moved.append(self.locations.moved(item, by) if by and all(after) else item)
        self.locations.items = moved

    def _meta(self) -> Box:
        """The 'meta' box with the three tables as they now are."""
        parts = []
        for part in self.parts:
            if part[0] == LOCATIONS:
                parts.append(self.locations.box())
            elif part[0] == INFOS:
                parts.append(self.infos.box())
                if _only(self.parts, REFERENCES) is None and self.references.entries:
                    parts.append(self.references.box())
            elif part[0] == REFERENCES:
                if self.references.entries:
                    parts.append(self.references.box())
            else:
                parts.append(part)
        return build_box(META, self.head + b"".join(raw for _, raw in parts), WHAT)


def _meta_length(data: bytes) -> int:
    """How long the 'meta' box of a HEIF file is."""
    boxes = boxes_of(data, WHAT)
    return len(boxes[_only(boxes, META)][1])


@register
class HeifHandler(Handler):
    name = "heif"
    description = "HEIC and AVIF pictures"
    extensions = (".heic", ".heif", ".avif")
    storage = "XMP packet as an item of the 'meta' box, its bytes in a box at the end"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[4:8] == FILE_TYPE

    def read_bytes(self, data: bytes) -> Metadata:
        return xmp.read_packet(_Picture(data).packet())

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        picture = _Picture(data)
        existing = picture.packet()
        packet = xmp.update_packet(existing, md)
        if packet == existing:
            return data
        return picture.with_packet(packet)

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        if _meta_length(old) == _meta_length(new):
            return []
        return [OFFSETS_REWRITTEN]
