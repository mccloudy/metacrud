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

"""GIF: the XMP packet lives in an Application Extension named 'XMP Data', 'XMP'.

A GIF is a header, a screen descriptor with an optional color table, then
blocks (extensions and images) up to a trailer byte.  The packet is followed
in its block by a fixed 258-byte trailer that lets software unaware of XMP
step over it (XMP specification Part 3, 1.1.2).  We insert or replace that
one block; no other block is modified.

Application Extensions came with GIF 89a, so a GIF 87a file that is given
metadata is marked as GIF 89a, which every block of it already is, and the
user is told.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp

SIGNATURES = (b"GIF87a", b"GIF89a")
WITH_EXTENSIONS = b"GIF89a"
_SCREEN_SIZE = 7
_HAS_TABLE = 0x80
_TABLE_BITS = 0x07
EXTENSION, IMAGE, TRAILER = 0x21, 0x2C, 0x3B
APPLICATION = 0xFF
_IMAGE_SIZE = 10          # the introducer and the nine bytes describing the image
XMP_HEADER = bytes([EXTENSION, APPLICATION, 11]) + b"XMP DataXMP"
# 0x01, then 0xFF down to 0x00, then the block terminator: whichever byte a
# reader lands on, taken as a length, carries it to the terminator.
MAGIC_TRAILER = b"\x01" + bytes(range(255, -1, -1)) + b"\x00"
DAMAGED = "GIF is truncated or damaged"
MARKED_89A = "GIF 87a file marked as GIF 89a"


def _table_size(packed: int) -> int:
    """The length of the color table that a packed-fields byte announces."""
    return 3 * 2 ** ((packed & _TABLE_BITS) + 1) if packed & _HAS_TABLE else 0


def _after_sub_blocks(data: bytes, pos: int) -> int:
    """The position after a series of data sub-blocks and its terminator."""
    while True:
        if pos >= len(data):
            raise MetacrudError(DAMAGED)
        length = data[pos]
        pos += 1 + length
        if length == 0:
            return pos


def _block_end(data: bytes, pos: int) -> int:
    """The position after the extension or image that starts at pos."""
    if data[pos] == EXTENSION:
        return _after_sub_blocks(data, pos + 2)
    if data[pos] != IMAGE or pos + _IMAGE_SIZE > len(data):
        raise MetacrudError(DAMAGED)
    # The color table of the image, then the code size byte, then its data.
    return _after_sub_blocks(data, pos + _IMAGE_SIZE + _table_size(data[pos + 9]) + 1)


def parse_blocks(data: bytes) -> Tuple[bytes, List[bytes], bytes]:
    """Return (header with screen descriptor and color table, blocks, the trailer byte
    and whatever follows it)."""
    if data[:6] not in SIGNATURES:
        raise MetacrudError("not a GIF file")
    if len(data) < 6 + _SCREEN_SIZE:
        raise MetacrudError(DAMAGED)
    pos = 6 + _SCREEN_SIZE + _table_size(data[10])
    head, blocks = data[:pos], []
    while pos < len(data) and data[pos] != TRAILER:
        end = _block_end(data, pos)
        blocks.append(data[pos:end])
        pos = end
    if pos >= len(data):
        raise MetacrudError(DAMAGED)
    return head, blocks, data[pos:]


def _packet_of(block: bytes) -> Optional[bytes]:
    """The XMP packet a block holds, or None if it is not the XMP block."""
    if not block.startswith(XMP_HEADER):
        return None
    if not block.endswith(MAGIC_TRAILER) or len(block) < len(XMP_HEADER) + len(MAGIC_TRAILER):
        raise MetacrudError("GIF holds an XMP block that cannot be read")
    return block[len(XMP_HEADER):-len(MAGIC_TRAILER)]


def _find(blocks: List[bytes]) -> Tuple[Optional[int], Optional[bytes]]:
    """Where the XMP block is among the blocks, and its packet."""
    for index, block in enumerate(blocks):
        packet = _packet_of(block)
        if packet is not None:
            return index, packet
    return None, None


def _is_application(block: bytes) -> bool:
    return block[0] == EXTENSION and block[1] == APPLICATION


def _new_place(blocks: List[bytes]) -> int:
    """Where a new XMP block goes: after the application extensions the file
    begins with (the loop count of an animation has to stay first)."""
    place = 0
    while place < len(blocks) and _is_application(blocks[place]):
        place += 1
    return place


@register
class GifHandler(Handler):
    name = "gif"
    description = "GIF image"
    extensions = (".gif",)
    storage = "XMP packet in an application extension"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[:6] in SIGNATURES

    def read_bytes(self, data: bytes) -> Metadata:
        _, blocks, _ = parse_blocks(data)
        return xmp.read_packet(_find(blocks)[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        head, blocks, rest = parse_blocks(data)
        index, existing = _find(blocks)
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        new = [XMP_HEADER + packet + MAGIC_TRAILER] if packet is not None else []
        if index is None:
            index = _new_place(blocks)
            blocks = blocks[:index] + new + blocks[index:]
        else:
            blocks = blocks[:index] + new + blocks[index + 1:]
        return WITH_EXTENSIONS + head[len(WITH_EXTENSIONS):] + b"".join(blocks) + rest

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        was_marked = old.startswith(WITH_EXTENSIONS)
        return [MARKED_89A] if new.startswith(WITH_EXTENSIONS) and not was_marked else []
