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

"""PNG: the XMP packet lives in an iTXt chunk with keyword 'XML:com.adobe.xmp'.

A PNG is a signature followed by chunks (length, type, data, CRC).  We insert or
replace one ancillary chunk after IHDR; no other chunk is modified.
"""
from __future__ import annotations

import struct
import zlib
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp

SIGNATURE = b"\x89PNG\r\n\x1a\n"
XMP_KEYWORD = b"XML:com.adobe.xmp"

Chunk = Tuple[bytes, bytes]  # (type, data)


def parse_chunks(data: bytes) -> Tuple[List[Chunk], bytes]:
    """Return (chunks, trailing bytes after IEND)."""
    if not data.startswith(SIGNATURE):
        raise MetacrudError("not a PNG file")
    pos, chunks = len(SIGNATURE), []
    while pos + 12 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        end = pos + 12 + length
        if end > len(data):
            raise MetacrudError("PNG is truncated or damaged (chunk %r)" % ctype)
        chunks.append((ctype, data[pos + 8:pos + 8 + length]))
        pos = end
        if ctype == b"IEND":
            break
    if not chunks or chunks[0][0] != b"IHDR" or chunks[-1][0] != b"IEND":
        raise MetacrudError("PNG is truncated or damaged")
    return chunks, data[pos:]


def build_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def _xmp_from_itxt(payload: bytes) -> Optional[bytes]:
    if not payload.startswith(XMP_KEYWORD + b"\x00"):
        return None
    rest = payload[len(XMP_KEYWORD) + 1:]
    if len(rest) < 2:
        return None
    compressed = rest[0]
    rest = rest[2:]
    lang_end = rest.find(b"\x00")
    trans_end = rest.find(b"\x00", lang_end + 1)
    if lang_end < 0 or trans_end < 0:
        return None
    text = rest[trans_end + 1:]
    if compressed:
        try:
            text = zlib.decompress(text)
        except zlib.error:
            raise MetacrudError("PNG holds a compressed XMP chunk that cannot be decoded")
    return text


@register
class PngHandler(Handler):
    name = "png"
    description = "PNG image"
    extensions = (".png",)
    storage = "XMP packet in an iTXt chunk"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(SIGNATURE)

    def _find(self, chunks: List[Chunk]) -> Tuple[Optional[int], Optional[bytes]]:
        for i, (ctype, payload) in enumerate(chunks):
            if ctype == b"iTXt":
                packet = _xmp_from_itxt(payload)
                if packet is not None:
                    return i, packet
        return None, None

    def read_bytes(self, data: bytes) -> Metadata:
        chunks, _ = parse_chunks(data)
        _, packet = self._find(chunks)
        return xmp.read_packet(packet)

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        chunks, trailer = parse_chunks(data)
        index, existing = self._find(chunks)
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        out = [SIGNATURE]
        new_chunk = None
        if packet is not None:
            new_chunk = build_chunk(b"iTXt", XMP_KEYWORD + b"\x00\x00\x00\x00\x00" + packet)
        # Re-emit every chunk from its original bytes; only the XMP chunk changes.
        pos = len(SIGNATURE)
        for i, (ctype, payload) in enumerate(chunks):
            raw = data[pos:pos + 12 + len(payload)]
            pos += len(raw)
            if i == index:
                if new_chunk is not None:
                    out.append(new_chunk)
                continue
            out.append(raw)
            if i == 0 and index is None and new_chunk is not None:
                out.append(new_chunk)
        out.append(trailer)
        return b"".join(out)
