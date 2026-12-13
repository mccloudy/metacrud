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

"""JPEG: the XMP packet lives in an APP1 segment labeled 'http://ns.adobe.com/xap/1.0/'.

A JPEG is a start marker followed by segments (marker, length, data) up to the
compressed image scan.  We insert or replace the XMP segments in the header;
image data is copied through untouched.

A segment holds under 64 KB.  A larger packet is stored as the XMP
specification lays down (Part 3, "Extended XMP in JPEG"): a standard packet
that fits, and the rest cut into further APP1 segments labeled
'http://ns.adobe.com/xmp/extension/', each carrying the MD5 digest of the
whole extended part, its length and the piece's offset.  The standard packet
names the digest; extended segments that do not answer to it are not read,
and a file that has such segments is not written to.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp

SOI = b"\xff\xd8"
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"
EXIF_HEADER = b"Exif\x00\x00"
MAX_PACKET = 65535 - 2 - len(XMP_HEADER)
EXTENSION_HEADER = b"http://ns.adobe.com/xmp/extension/\x00"
# Signature, digest, full length and offset come before the piece itself.
_PIECE_AT = 4 + len(EXTENSION_HEADER) + 32 + 4 + 4
# The size the specification suggests; a reader takes any.
PIECE_SIZE = 65400
NOT_READ = "Extended XMP does not match the packet; not read"
NOT_WRITTEN = "JPEG has Extended XMP that does not match the packet"

Segment = Tuple[int, bytes]  # (marker byte, raw segment bytes including marker and length)
Piece = Tuple[str, int, int, bytes]  # (digest, length of the whole, offset, data)


def parse_header(data: bytes) -> Tuple[List[Segment], int]:
    """Return (header segments, offset where the rest of the file starts)."""
    if not data.startswith(SOI):
        raise MetacrudError("not a JPEG file")
    pos, segments = 2, []
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise MetacrudError("JPEG is damaged (bad marker at byte %d)" % pos)
        while pos < len(data) and data[pos + 1] == 0xFF:  # fill bytes
            pos += 1
        marker = data[pos + 1]
        if marker in (0xDA, 0xD9):  # start of scan / end of image: header is over
            return segments, pos
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:  # markers without a length
            segments.append((marker, data[pos:pos + 2]))
            pos += 2
            continue
        (length,) = struct.unpack(">H", data[pos + 2:pos + 4])
        end = pos + 2 + length
        if length < 2 or end > len(data):
            raise MetacrudError("JPEG is truncated or damaged")
        segments.append((marker, data[pos:end]))
        pos = end
    raise MetacrudError("JPEG is truncated (no image data found)")


def _xmp_of(segment: Segment) -> Optional[bytes]:
    marker, raw = segment
    if marker == 0xE1 and raw[4:4 + len(XMP_HEADER)] == XMP_HEADER:
        return raw[4 + len(XMP_HEADER):]
    return None


def _extension_of(segment: Segment) -> Optional[Piece]:
    """The piece of extended XMP a segment holds, None for any other segment."""
    marker, raw = segment
    signed = raw[4:4 + len(EXTENSION_HEADER)] == EXTENSION_HEADER
    if marker != 0xE1 or not signed or len(raw) < _PIECE_AT:
        return None
    digest = raw[_PIECE_AT - 40:_PIECE_AT - 8].decode("ascii", "replace")
    length, offset = struct.unpack(">II", raw[_PIECE_AT - 8:_PIECE_AT])
    return digest.upper(), length, offset, raw[_PIECE_AT:]


def _joined(pieces: List[Piece], digest: str) -> Optional[bytes]:
    """The extended part with this digest put together from its pieces, None
    when a piece is missing or the whole is not what the digest says."""
    parts, end = [], 0
    for _, length, offset, data in sorted(p for p in pieces if p[0] == digest):
        if offset != end:
            return None
        parts.append(data)
        end += len(data)
    whole = b"".join(parts)
    if not parts or end != length or xmp.digest_of(whole) != digest:
        return None
    return whole


def _current_xmp(segments: List[Segment]) -> Tuple[Optional[int], Optional[xmp.Packet], bool]:
    """(index of the standard XMP segment, the file's whole packet, whether
    every extended segment belongs to it).

    The packet is the standard one with its extended part taken in.  Extended
    segments the standard packet does not name are left out, as are those of
    a part that is incomplete.
    """
    pieces = [p for p in map(_extension_of, segments) if p is not None]
    for index, segment in enumerate(segments):
        standard = _xmp_of(segment)
        if standard is not None:
            break
    else:
        return None, None, not pieces
    packet = xmp.Packet.parse(standard)
    digest = packet.take_extended_digest()
    if digest is None:
        return index, packet, not pieces
    digest = digest.upper()
    extended = _joined(pieces, digest)
    if extended is None:
        return index, packet, False
    packet.absorb(xmp.Packet.parse(extended))
    return index, packet, all(p[0] == digest for p in pieces)


def _segment(payload: bytes) -> bytes:
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def _xmp_segments(packet: xmp.Packet) -> List[bytes]:
    """The segments that store a packet: one when it fits, as most do, else
    the standard packet followed by the pieces of its extended part."""
    standard, extended = xmp.partition(packet, MAX_PACKET)
    out = [_segment(XMP_HEADER + standard)]
    if extended is None:
        return out
    if len(extended) > 0xFFFFFFFF:
        raise MetacrudError("metadata is too large for a JPEG")
    head = EXTENSION_HEADER + xmp.digest_of(extended).encode("ascii")
    for offset in range(0, len(extended), PIECE_SIZE):
        place = struct.pack(">II", len(extended), offset)
        out.append(_segment(head + place + extended[offset:offset + PIECE_SIZE]))
    return out


def _insert_at(segments: List[Segment], index: Optional[int]) -> int:
    """How many of the segments that are not XMP come before the XMP: those
    before the packet there was, else the leading JFIF and Exif segments."""
    if index is not None:
        return sum(1 for s in segments[:index] if _extension_of(s) is None)
    count = 0
    for marker, raw in segments:
        if marker != 0xE0 and not (marker == 0xE1 and raw[4:10] == EXIF_HEADER):
            break
        count += 1
    return count


@register
class JpegHandler(Handler):
    name = "jpeg"
    description = "JPEG image"
    extensions = (".jpg", ".jpeg", ".jpe")
    storage = "XMP packet in an APP1 segment (Extended XMP past 64 KB)"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"\xff\xd8\xff")

    def read_bytes(self, data: bytes) -> Metadata:
        segments, _ = parse_header(data)
        _, packet, sound = _current_xmp(segments)
        md = packet.to_metadata() if packet is not None else Metadata()
        if not sound:
            md.notes.append(NOT_READ)
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        segments, rest = parse_header(data)
        index, packet, sound = _current_xmp(segments)
        if not sound:
            raise MetacrudError(NOT_WRITTEN)
        packet = packet if packet is not None else xmp.Packet()
        new = _xmp_segments(packet) if packet.update(md) else []
        if not new and index is None:
            return data
        others = [raw for i, (marker, raw) in enumerate(segments)
                  if i != index and _extension_of((marker, raw)) is None]
        at = _insert_at(segments, index)
        return b"".join([SOI] + others[:at] + new + others[at:] + [data[rest:]])
