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

"""QuickTime movies: the XMP packet lives in the movie header's user data.

A QuickTime file is boxes, as an MP4 file is.  The XMP specification (Part
3) puts the packet in an 'XMP_' box inside 'udta' (user data) inside 'moov'
(the movie header), and that is where it goes: 'udta' is added to 'moov'
when there is none, and both get their new lengths.

Tables in the movie header point at the sound and pictures by their
distance from the start of the file, so those must not move.  A header at
the end of the file, which is where cameras and phones write it, can change
length freely.  A header before the sound and pictures can change only when
a 'free' box right after it takes up the difference, or when the new packet
fits where the old one was: a packet is then filled out with spaces to the
old one's length, which is what the padding other software leaves in an XMP
packet is for.  Otherwise the file is left alone.

The tags players show are text boxes in the same user data, each a length,
a language and the text, or an item list as in an MP4 file:

    dc:title        ©nam        dc:rights  ©cpy
    dc:creator      ©ART        dc:date    ©day
    dc:description  ©cmt

They are read, and shown for the keys the packet has nothing for, and are
never written, as in an MP4 file (see `mp4`).
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp
from .mp4 import FILE_TYPE, FREE, Box, boxes_of, brand_of, build_box, content_of, item_tags
from .nativetags import DIFFERS, Tags, clean, differing, filled, for_packet, require_kept

MOVIE, USER_DATA, XMP_BOX, COMPRESSED, SKIP = b"moov", b"udta", b"XMP_", b"cmov", b"skip"
# Boxes that hold nothing a table points at.
_PADDING = (FREE, SKIP)
BRAND = b"qt  "
WHAT = "QuickTime file"
# Some writers end the user data with four zero bytes.
_TERMINATOR = b"\x00\x00\x00\x00"
_SMALLEST_BOX = 8
TEXT_NAMES = {
    "dc:title": b"\xa9nam", "dc:creator": b"\xa9ART", "dc:description": b"\xa9cmt",
    "dc:rights": b"\xa9cpy", "dc:date": b"\xa9day",
}
_TEXT_HEADER = 4            # the text's length and its language, two bytes each
_ISO_LANGUAGES = 0x400      # a language from here on is an ISO code and the text UTF-8
NOT_QUICKTIME = "not a QuickTime file"
NO_MOVIE = "QuickTime file has no single movie header"
WOULD_MOVE = "no room for metadata without moving the movie data"


def _user_data(content: bytes) -> Tuple[List[Box], bytes]:
    """The boxes of a user data box, and the terminator after them if any."""
    if content.endswith(_TERMINATOR):
        try:
            return boxes_of(content[:-len(_TERMINATOR)], WHAT), _TERMINATOR
        except MetacrudError:
            pass
    return boxes_of(content, WHAT), b""


def _place_of(boxes: List[Box], kind: bytes) -> Optional[int]:
    """Where the first box of a type is among the boxes."""
    for index, box in enumerate(boxes):
        if box[0] == kind:
            return index
    return None


def _padding(length: int, former: Optional[Box]) -> Box:
    """A padding box this long: the former one with its content cut short
    or zeros added, a 'free' box of zeros when there was none."""
    kind = former[0] if former else FREE
    content = content_of(former)[:length - _SMALLEST_BOX] if former else b""
    return build_box(kind, content.ljust(length - _SMALLEST_BOX, b"\x00"), WHAT)


def _text(box: Box) -> Optional[str]:
    """The first text of a user data text box, or None when it cannot be read."""
    content = content_of(box)
    if len(content) < _TEXT_HEADER:
        return None
    length, language = struct.unpack(">HH", content[:_TEXT_HEADER])
    raw = content[_TEXT_HEADER:_TEXT_HEADER + length]
    try:
        text = raw.decode("utf-8" if language >= _ISO_LANGUAGES else "mac_roman")
    except UnicodeDecodeError:
        return None
    return text if len(raw) == length and clean([text]) else None


class _Movie:
    """A QuickTime file taken apart as far as the XMP packet."""

    def __init__(self, data: bytes) -> None:
        self.boxes = boxes_of(data, WHAT)
        if brand_of(self.boxes) not in (b"", BRAND):
            raise MetacrudError(NOT_QUICKTIME)
        if [kind for kind, _ in self.boxes].count(MOVIE) != 1:
            raise MetacrudError(NO_MOVIE)
        self.place = _place_of(self.boxes, MOVIE)
        self.parts = boxes_of(content_of(self.boxes[self.place]), WHAT)
        if _place_of(self.parts, COMPRESSED) is not None:
            raise MetacrudError("compressed QuickTime movie headers are not supported")
        self.user = _place_of(self.parts, USER_DATA)
        self.items: List[Box] = []
        self.tail = b""
        if self.user is not None:
            self.items, self.tail = _user_data(content_of(self.parts[self.user]))
        if [kind for kind, _ in self.items].count(XMP_BOX) > 1:
            raise MetacrudError("QuickTime file has more than one XMP box")

    def tags(self) -> Tags:
        """The values of the file's own tags, by key: the text boxes of the
        user data, then for a key they lack the item list."""
        tags: Tags = {}
        for key, name in TEXT_NAMES.items():
            index = _place_of(self.items, name)
            text = _text(self.items[index]) if index is not None else None
            if text is not None:
                tags[key] = [text]
        return {**item_tags(self.parts, WHAT), **tags}

    def packet(self) -> Optional[bytes]:
        """The XMP packet in the file, None when it has none."""
        index = _place_of(self.items, XMP_BOX)
        return None if index is None else content_of(self.items[index])

    def with_packet(self, packet: Optional[bytes]) -> bytes:
        """The file holding this packet in place of the one it has."""
        boxes = self._boxes_with(packet)
        if boxes is None and packet is not None:
            boxes = self._boxes_with(self._filled_out(packet))
        if boxes is None:
            raise MetacrudError(WOULD_MOVE)
        return b"".join(raw for _, raw in boxes)

    def _boxes_with(self, packet: Optional[bytes]) -> Optional[List[Box]]:
        """The file's boxes with this packet, None when it cannot be put
        there without moving what the tables point at."""
        parts = self._parts_with(self._items_with(packet))
        return self._fitted(build_box(MOVIE, b"".join(raw for _, raw in parts), WHAT))

    def _filled_out(self, packet: bytes) -> bytes:
        """The packet made as long as the one in the file, with spaces
        before its last line, when it is shorter."""
        existing = self.packet()
        end = xmp.PACKET_END.encode("utf-8")
        if existing is None or len(packet) > len(existing) or not packet.endswith(end):
            return packet
        return packet[:-len(end)] + b" " * (len(existing) - len(packet)) + end

    def _items_with(self, packet: Optional[bytes]) -> List[Box]:
        """The user data's boxes with this packet."""
        items = list(self.items)
        index = _place_of(items, XMP_BOX)
        if index is not None:
            del items[index]
        if packet is not None:
            items.insert(len(items) if index is None else index,
                         build_box(XMP_BOX, packet, WHAT))
        return items

    def _parts_with(self, items: List[Box]) -> List[Box]:
        """The movie header's boxes with these in its user data.  User data
        left with nothing in it goes, as it came."""
        parts = list(self.parts)
        user = build_box(USER_DATA, b"".join(raw for _, raw in items) + self.tail, WHAT)
        if self.user is None:
            return parts + [user] if items else parts
        if items or self.tail:
            parts[self.user] = user
        else:
            del parts[self.user]
        return parts

    def _fitted(self, movie: Box) -> Optional[List[Box]]:
        """The file's boxes with the movie header replaced by this one,
        None when something a table points at would have to move."""
        before, after = self.boxes[:self.place], self.boxes[self.place + 1:]
        if all(kind in _PADDING for kind, _ in after):
            return before + [movie] + after
        padding = after[0] if after[0][0] in _PADDING else None
        if padding is not None:
            after = after[1:]
        old = len(self.boxes[self.place][1]) + (len(padding[1]) if padding else 0)
        room = old - len(movie[1])
        if room == 0:
            return before + [movie] + after
        if room < _SMALLEST_BOX:
            return None
        return before + [movie, _padding(room, padding)] + after


@register
class QuickTimeHandler(Handler):
    name = "quicktime"
    description = "QuickTime movie"
    extensions = (".mov", ".qt")
    storage = "XMP packet in the movie header's user data ('moov/udta/XMP_')"
    # An old QuickTime file has no 'ftyp' box to know it by, so the
    # extension is enough and the handler checks the rest.
    binary = False
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[4:8] == FILE_TYPE

    def read_bytes(self, data: bytes) -> Metadata:
        movie = _Movie(data)
        return filled(xmp.read_packet(movie.packet()), movie.tags())

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        movie = _Movie(data)
        existing = movie.packet()
        require_kept(md, movie.tags())
        packet = xmp.update_packet(existing, for_packet(md, xmp.read_packet(existing),
                                                        movie.tags()))
        if packet == existing:
            return data
        return movie.with_packet(packet)

    def _differing(self, data: bytes) -> List[str]:
        """The keys the packet gives other values than the file's own tags."""
        movie = _Movie(data)
        return differing(xmp.read_packet(movie.packet()), movie.tags())

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        before = self._differing(old)
        return [DIFFERS % key for key in self._differing(new) if key not in before]
