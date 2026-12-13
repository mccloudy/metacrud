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

"""TIFF: the XMP packet is the value of tag 700 in the first image directory.

A TIFF is an eight-byte header that points at a directory of tags; each tag
holds its value or points at it, and each directory points at the next
(another page).  Image data and tag values may be anywhere in the file, so
nothing is ever moved: the packet and a copy of the first directory, with
tag 700 pointing at the packet, are added at the end of the file and the
header is pointed at the copy.  The directory it replaces stays where it
was, unused.

What a write would otherwise leave behind is dropped first: when the first
directory is the last thing in the file, alone or with its packet just
before it, the new packet and directory take their place.  So the file does
not grow with every edit.  A packet left elsewhere in the file is blanked.

Camera raw files (DNG, NEF, CR2 and others) begin as a TIFF does and are not
handled: this handler is used only for its own extensions.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp

_ORDERS = {b"II": "<", b"MM": ">"}
_CLASSIC, _BIG = 42, 43
_HEADER_SIZE = 8
_ENTRY_SIZE = 12
XMP_TAG = 700
BYTE, UNDEFINED = 1, 7
_INLINE = 4               # a value this short is held in the entry itself
_LIMIT = 0xFFFFFFFF
DAMAGED = "TIFF is truncated or damaged"
UNREADABLE = "TIFF holds XMP that cannot be read"

Span = Tuple[int, int]    # where a packet starts and ends in the file


class Directory:
    """The first image directory of a TIFF: where it is, its entries as they
    are in the file, and its pointer to the next directory."""

    def __init__(self, offset: int, entries: List[bytes], following: bytes):
        self.offset = offset
        self.entries = entries
        self.following = following

    @property
    def end(self) -> int:
        return self.offset + 2 + _ENTRY_SIZE * len(self.entries) + len(self.following)


def byte_order(data: bytes) -> str:
    """'<' or '>' for a TIFF's byte order.  Raises for anything but a classic TIFF."""
    order = _ORDERS.get(data[:2])
    if order is None or len(data) < _HEADER_SIZE:
        raise MetacrudError("not a TIFF file")
    version = struct.unpack(order + "H", data[2:4])[0]
    if version == _BIG:
        raise MetacrudError("BigTIFF files are not supported")
    if version != _CLASSIC:
        raise MetacrudError("not a TIFF file")
    return order


def first_directory(data: bytes, order: str) -> Directory:
    """The directory the header points at."""
    offset = struct.unpack(order + "I", data[4:_HEADER_SIZE])[0]
    if offset < _HEADER_SIZE or offset + 2 > len(data):
        raise MetacrudError(DAMAGED)
    count = struct.unpack(order + "H", data[offset:offset + 2])[0]
    start = offset + 2
    end = start + _ENTRY_SIZE * count
    if count == 0 or end + 4 > len(data):
        raise MetacrudError(DAMAGED)
    entries = [data[at:at + _ENTRY_SIZE] for at in range(start, end, _ENTRY_SIZE)]
    return Directory(offset, entries, data[end:end + 4])


def _tag(entry: bytes, order: str) -> int:
    return struct.unpack(order + "H", entry[:2])[0]


def packet_span(data: bytes, order: str, directory: Directory) -> Optional[Span]:
    """Where the packet named by tag 700 is, or None when there is no such tag."""
    for entry in directory.entries:
        if _tag(entry, order) != XMP_TAG:
            continue
        kind, count, offset = struct.unpack(order + "HII", entry[2:])
        if kind not in (BYTE, UNDEFINED) or count <= _INLINE or offset + count > len(data):
            raise MetacrudError(UNREADABLE)
        return offset, offset + count
    return None


def _replaceable_from(data: bytes, directory: Directory, span: Optional[Span]) -> int:
    """Where the part of the file begins that holds nothing but the first
    directory, and its packet when that is just before it: the end of the
    file when the directory is not the last thing in it."""
    if directory.end != len(data):
        return len(data)
    if span is not None and span[0] < directory.offset <= span[1] + 1:
        return span[0]
    return directory.offset


def _kept(data: bytes, start: int, span: Optional[Span]) -> bytes:
    """The file up to start, an old packet in it blanked, ending on an even offset."""
    kept = data[:start]
    if span is not None and span[1] <= start:
        kept = kept[:span[0]] + b"\x00" * (span[1] - span[0]) + kept[span[1]:]
    return kept + b"\x00" * (len(kept) & 1)


def _entries_with(directory: Directory, order: str, span: Optional[Span]) -> List[bytes]:
    """The directory's entries in their order, tag 700 pointing at span or absent."""
    entries = [entry for entry in directory.entries if _tag(entry, order) != XMP_TAG]
    if span is None:
        return entries
    place = len([entry for entry in entries if _tag(entry, order) < XMP_TAG])
    ours = struct.pack(order + "HHII", XMP_TAG, BYTE, span[1] - span[0], span[0])
    return entries[:place] + [ours] + entries[place:]


@register
class TiffHandler(Handler):
    name = "tiff"
    description = "TIFF image"
    extensions = (".tif", ".tiff")
    storage = "XMP packet in tag 700 of the first image directory"
    binary = True
    shared_signature = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        order = _ORDERS.get(head[:2])
        if order is None or len(head) < 4:
            return False
        return struct.unpack(order + "H", head[2:4])[0] in (_CLASSIC, _BIG)

    def read_bytes(self, data: bytes) -> Metadata:
        order = byte_order(data)
        span = packet_span(data, order, first_directory(data, order))
        return xmp.read_packet(data[span[0]:span[1]] if span else None)

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        order = byte_order(data)
        directory = first_directory(data, order)
        span = packet_span(data, order, directory)
        packet = xmp.update_packet(data[span[0]:span[1]] if span else None, md)
        if packet is None and span is None:
            return data
        kept = _kept(data, _replaceable_from(data, directory, span), span)
        body = packet + b"\x00" * (len(packet) & 1) if packet is not None else b""
        new_span = (len(kept), len(kept) + len(packet)) if packet is not None else None
        entries = _entries_with(directory, order, new_span)
        at = len(kept) + len(body)
        if at + 2 + _ENTRY_SIZE * len(entries) + 4 > _LIMIT:
            raise MetacrudError("TIFF would pass 4 GB")
        table = struct.pack(order + "H", len(entries)) + b"".join(entries) + directory.following
        return kept[:4] + struct.pack(order + "I", at) + kept[_HEADER_SIZE:] + body + table
