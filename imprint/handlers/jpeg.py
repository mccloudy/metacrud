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

"""JPEG: the XMP packet lives in an APP1 segment labelled 'http://ns.adobe.com/xap/1.0/'.

A JPEG is a start marker followed by segments (marker, length, data) up to the
compressed image scan.  We insert or replace one APP1 segment in the header;
image data is copied through untouched.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, ImprintError
from ..registry import Handler, register
from .. import xmp

SOI = b"\xff\xd8"
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"
EXIF_HEADER = b"Exif\x00\x00"
MAX_PACKET = 65535 - 2 - len(XMP_HEADER)

Segment = Tuple[int, bytes]  # (marker byte, raw segment bytes including marker and length)


def parse_header(data: bytes) -> Tuple[List[Segment], int]:
    """Return (header segments, offset where the rest of the file starts)."""
    if not data.startswith(SOI):
        raise ImprintError("not a JPEG file")
    pos, segments = 2, []
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ImprintError("JPEG is damaged (bad marker at byte %d)" % pos)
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
            raise ImprintError("JPEG is truncated or damaged")
        segments.append((marker, data[pos:end]))
        pos = end
    raise ImprintError("JPEG is truncated (no image data found)")


def _xmp_of(segment: Segment) -> Optional[bytes]:
    marker, raw = segment
    if marker == 0xE1 and raw[4:4 + len(XMP_HEADER)] == XMP_HEADER:
        return raw[4 + len(XMP_HEADER):]
    return None


@register
class JpegHandler(Handler):
    name = "jpeg"
    description = "JPEG image"
    extensions = (".jpg", ".jpeg", ".jpe")
    storage = "XMP packet in an APP1 segment"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"\xff\xd8\xff")

    def read_bytes(self, data: bytes) -> Metadata:
        segments, _ = parse_header(data)
        for seg in segments:
            packet = _xmp_of(seg)
            if packet is not None:
                return xmp.read_packet(packet)
        return Metadata()

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        segments, rest = parse_header(data)
        index, existing = None, None
        for i, seg in enumerate(segments):
            packet = _xmp_of(seg)
            if packet is not None:
                index, existing = i, packet
                break
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        new_seg = None
        if packet is not None:
            if len(packet) > MAX_PACKET:
                raise ImprintError(
                    "metadata is too large for a JPEG (%d bytes; the limit is %d). "
                    "Shorten the values." % (len(packet), MAX_PACKET)
                )
            payload = XMP_HEADER + packet
            new_seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
        out = [SOI]
        if index is not None:
            for i, (_, raw) in enumerate(segments):
                if i == index:
                    if new_seg is not None:
                        out.append(new_seg)
                else:
                    out.append(raw)
        else:
            # Insert after the leading JFIF (APP0) and Exif (APP1) segments.
            insert_at = 0
            for i, (marker, raw) in enumerate(segments):
                if marker == 0xE0 or (marker == 0xE1 and raw[4:10] == EXIF_HEADER):
                    insert_at = i + 1
                else:
                    break
            for i, (_, raw) in enumerate(segments):
                if i == insert_at:
                    out.append(new_seg)
                out.append(raw)
            if insert_at >= len(segments):
                out.append(new_seg)
        out.append(data[rest:])
        return b"".join(out)
