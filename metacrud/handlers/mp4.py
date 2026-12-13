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

The tags players show are a list of items in the movie header
('moov/udta/meta/ilst'), each a box named for the tag holding 'data' boxes
of text:

    dc:title        ©nam        dc:rights  cprt
    dc:creator      ©ART        dc:date    ©day
    dc:description  ©cmt

They are read, and shown for the keys the packet has nothing for.  They
are never written: the movie header usually comes before the sound and
pictures, which would move.  So a key they hold cannot be removed, and the
user is told when the packet gives one another value than its tag.

QuickTime (.mov) and HEIF (.heic, .avif) files begin the same way and keep
XMP elsewhere; they are not handled here (QuickTime is in `quicktime`).
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp
from .nativetags import DIFFERS, Tags, clean, differing, filled, for_packet, require_kept

FILE_TYPE, UUID, FREE, FRAGMENT_INDEX = b"ftyp", b"uuid", b"free", b"mfra"
MOVIE, USER_DATA, META, ITEM_LIST, ITEM_DATA = b"moov", b"udta", b"meta", b"ilst", b"data"
ITEM_NAMES = {
    "dc:title": b"\xa9nam", "dc:creator": b"\xa9ART", "dc:description": b"\xa9cmt",
    "dc:rights": b"cprt", "dc:date": b"\xa9day",
}
_TEXT = 1                   # what a 'data' box says it holds: text in UTF-8
_DATA_HEADER = 8            # that, and a locale, before the text
_VERSION = 4                # the version and flags a 'meta' box begins with
XMP_ID = bytes.fromhex("BE7ACFCB97A942E89C71999491E3AFAC")
_HEADER = 8                 # the length and the type
_LONG_HEADER = 16           # the same with an eight-byte length after them
_LENGTH_LIMIT = 1 << 32
# Major brands of files that are laid out as MP4 is but keep XMP elsewhere.
_OTHER_BRANDS = (b"qt  ", b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm",
                 b"hevs", b"mif1", b"msf1", b"avif", b"avis", b"crx ")
WHAT = "MP4"
DAMAGED = "%s is truncated or damaged"
ENDLESS = "%s whose last box has no length cannot be changed"

Box = Tuple[bytes, bytes]  # (type, the whole box as it is in the file)


def boxes_of(data: bytes, what: str) -> List[Box]:
    """The boxes these bytes are, which must be nothing but boxes; `what`
    names the kind of file in the error for bytes that are not."""
    pos, boxes = 0, []
    while pos < len(data):
        if pos + _HEADER > len(data):
            raise MetacrudError(DAMAGED % what)
        length, kind = struct.unpack(">I4s", data[pos:pos + _HEADER])
        if length == 1:
            if pos + _LONG_HEADER > len(data):
                raise MetacrudError(DAMAGED % what)
            length = struct.unpack(">Q", data[pos + _HEADER:pos + _LONG_HEADER])[0]
            smallest = _LONG_HEADER
        elif length == 0:
            raise MetacrudError(ENDLESS % what)
        else:
            smallest = _HEADER
        if length < smallest or pos + length > len(data):
            raise MetacrudError(DAMAGED % what)
        boxes.append((kind, data[pos:pos + length]))
        pos += length
    return boxes


def content_of(box: Box) -> bytes:
    """What a box holds, after its length and type."""
    raw = box[1]
    long = struct.unpack(">I", raw[:4])[0] == 1
    return raw[_LONG_HEADER if long else _HEADER:]


def build_box(kind: bytes, content: bytes, what: str) -> Box:
    """A box of this type holding this content."""
    length = _HEADER + len(content)
    if length >= _LENGTH_LIMIT:
        raise MetacrudError("metadata too large for %s" % what)
    return kind, struct.pack(">I4s", length, kind) + content


def brand_of(boxes: List[Box]) -> bytes:
    """The major brand a file declares, b"" when it declares none."""
    if not boxes or boxes[0][0] != FILE_TYPE:
        return b""
    return boxes[0][1][_HEADER:_HEADER + 4]


def _inside(boxes: List[Box], path: Tuple[bytes, ...], what: str) -> List[Box]:
    """The boxes inside the first box of each type on the path in turn;
    none when a box on the path is missing."""
    for kind in path:
        found = [box for box in boxes if box[0] == kind]
        if not found:
            return []
        content = content_of(found[0])
        boxes = boxes_of(content[_VERSION:] if kind == META else content, what)
    return boxes


def _item_texts(item: Box, what: str) -> List[str]:
    """The texts an item of the list holds."""
    texts = []
    for box in boxes_of(content_of(item), what):
        content = content_of(box)
        if box[0] == ITEM_DATA and struct.unpack(">I", content[:4].rjust(4, b"\xff"))[0] == _TEXT:
            texts.append(content[_DATA_HEADER:].decode("utf-8"))
    return texts


def item_tags(parts: List[Box], what: str) -> Tags:
    """The values the item list in a movie header's boxes holds, by key;
    nothing when there is no list or it is not understood."""
    tags: Tags = {}
    try:
        items = _inside(parts, (USER_DATA, META, ITEM_LIST), what)
        for key, name in ITEM_NAMES.items():
            named = [item for item in items if item[0] == name]
            texts = _item_texts(named[0], what) if named else []
            if texts and clean(texts) == texts:
                tags[key] = texts
    except (MetacrudError, UnicodeDecodeError):
        return {}
    return tags


def _tags(boxes: List[Box]) -> Tags:
    """The tags of an MP4 file's own."""
    try:
        return item_tags(_inside(boxes, (MOVIE,), WHAT), WHAT)
    except MetacrudError:
        return {}


def parse_boxes(data: bytes) -> List[Box]:
    """The top-level boxes of an MP4 file."""
    boxes = boxes_of(data, WHAT)
    if not boxes or boxes[0][0] != FILE_TYPE:
        raise MetacrudError("not an MP4 file")
    if brand_of(boxes) in _OTHER_BRANDS:
        raise MetacrudError("QuickTime and HEIF files are not supported")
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
    return build_box(UUID, XMP_ID + packet, "an MP4 box")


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
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[4:_HEADER] == FILE_TYPE

    def read_bytes(self, data: bytes) -> Metadata:
        boxes = parse_boxes(data)
        return filled(xmp.read_packet(_find(boxes)[1]), _tags(boxes))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        boxes = parse_boxes(data)
        index, existing = _find(boxes)
        tags = _tags(boxes)
        require_kept(md, tags)
        packet = xmp.update_packet(existing, for_packet(md, xmp.read_packet(existing), tags))
        if packet is None and index is None:
            return data
        if index is not None and index == _our_place(boxes) - 1:
            del boxes[index]
        elif index is not None:
            boxes[index] = _blanked(boxes[index])
        if packet is not None:
            boxes.insert(_our_place(boxes), _xmp_box(packet))
        return b"".join(raw for _, raw in boxes)

    def _differing(self, data: bytes) -> List[str]:
        """The keys the packet gives other values than the file's own tags."""
        boxes = parse_boxes(data)
        return differing(xmp.read_packet(_find(boxes)[1]), _tags(boxes))

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        before = self._differing(old)
        return [DIFFERS % key for key in self._differing(new) if key not in before]
