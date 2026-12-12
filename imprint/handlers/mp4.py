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

"""MP4 video and sound: the XMP packet lives in a 'uuid' box at the end.

An MP4 file is a run of boxes: a four-byte length, a four-character type,
the content.  (A length of 1 means the real length follows in eight bytes.)
The XMP specification (Part 3) puts the packet in a top-level box of type
'uuid' whose content begins with the sixteen bytes that identify XMP.

Tables inside the file point at the sound and pictures by their distance
from the start of the file, so nothing may move.  We therefore add the box
after everything else, where it moves nothing, and replace or remove it
there.  The one box that has to stay last, the index of a fragmented file
('mfra', found by counting back from the end), keeps its place after ours.
An XMP box other software put elsewhere is blanked where it is, as a 'free'
box of the same length, and the packet goes to the end.

QuickTime (.mov) and HEIF (.heic, .avif) files begin the same way and keep
XMP elsewhere; they are not handled.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, ImprintError
from ..registry import Handler, register
from .. import xmp

FILE_TYPE, UUID, FREE, FRAGMENT_INDEX = b"ftyp", b"uuid", b"free", b"mfra"
XMP_ID = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC")
_HEADER = 8                 # the length and the type
_LONG_HEADER = 16           # the same with an eight-byte length after them
_LENGTH_LIMIT = 1 << 32
# Major brands of files that are laid out as MP4 is but keep XMP elsewhere.
_OTHER_BRANDS = (b"qt  ", b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm",
                 b"hevs", b"mif1", b"msf1", b"avif", b"avis", b"crx ")
DAMAGED = "MP4 is truncated or damaged"

Box = Tuple[bytes, bytes]  # (type, the whole box as it is in the file)


def parse_boxes(data: bytes) -> List[Box]:
    """The top-level boxes of the file, which must be nothing but boxes."""
    pos, boxes = 0, []
    while pos < len(data):
        if pos + _HEADER > len(data):
            raise ImprintError(DAMAGED)
        length, kind = struct.unpack(">I4s", data[pos:pos + _HEADER])
        if length == 1:
            if pos + _LONG_HEADER > len(data):
                raise ImprintError(DAMAGED)
            length = struct.unpack(">Q", data[pos + _HEADER:pos + _LONG_HEADER])[0]
            smallest = _LONG_HEADER
        elif length == 0:
            raise ImprintError("MP4 whose last box has no length cannot be changed")
        else:
            smallest = _HEADER
        if length < smallest or pos + length > len(data):
            raise ImprintError(DAMAGED)
        boxes.append((kind, data[pos:pos + length]))
        pos += length
    if not boxes or boxes[0][0] != FILE_TYPE:
        raise ImprintError("not an MP4 file")
    if boxes[0][1][_HEADER:_HEADER + 4] in _OTHER_BRANDS:
        raise ImprintError("QuickTime and HEIF files are not supported")
    return boxes


def _packet_of(box: Box) -> Optional[bytes]:
    """The XMP packet in a box, or None when the box is not XMP's."""
    kind, raw = box
    if kind != UUID or raw[_HEADER:_HEADER + len(XMP_ID)] != XMP_ID:
        return None
    return raw[_HEADER + len(XMP_ID):]


def _find(boxes: List[Box]) -> Tuple[Optional[int], Optional[bytes]]:
    """Where the XMP box is among the boxes, and its packet."""
    for index, box in enumerate(boxes):
        packet = _packet_of(box)
        if packet is not None:
            return index, packet
    return None, None


def _xmp_box(packet: bytes) -> Box:
    """The box holding this packet."""
    length = _HEADER + len(XMP_ID) + len(packet)
    if length >= _LENGTH_LIMIT:
        raise ImprintError("metadata too large for an MP4 box")
    return UUID, struct.pack(">I4s", length, UUID) + XMP_ID + packet


def _blanked(box: Box) -> Box:
    """A 'free' box of the same length, holding zeros."""
    raw = box[1]
    return FREE, raw[:4] + FREE + b"\x00" * (len(raw) - _HEADER)


def _our_place(boxes: List[Box]) -> int:
    """Where our box goes among the boxes: last, but before the index of a
    fragmented file, which has to stay last."""
    return len(boxes) - 1 if boxes[-1][0] == FRAGMENT_INDEX else len(boxes)


@register
class Mp4Handler(Handler):
    name = "mp4"
    description = "MP4 video and sound"
    extensions = (".mp4", ".m4v", ".m4a")
    storage = "XMP packet in a 'uuid' box at the end of the file"
    binary = True
    # QuickTime, HEIF and some camera raw files begin as MP4 does.
    shared_signature = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[4:_HEADER] == FILE_TYPE

    def read_bytes(self, data: bytes) -> Metadata:
        return xmp.read_packet(_find(parse_boxes(data))[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        boxes = parse_boxes(data)
        index, existing = _find(boxes)
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        if index is not None and index == _our_place(boxes) - 1:
            del boxes[index]
        elif index is not None:
            boxes[index] = _blanked(boxes[index])
        if packet is not None:
            boxes.insert(_our_place(boxes), _xmp_box(packet))
        return b"".join(raw for _, raw in boxes)
