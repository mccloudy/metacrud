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

"""WebP: the XMP packet lives in an 'XMP ' chunk of the RIFF container.

A WebP file is a RIFF header followed by chunks (four-character code, length,
data, a padding byte when the length is odd).  A file with metadata is in the
extended layout: its first chunk is 'VP8X', whose flags say which optional
chunks are present.  We add or replace the 'XMP ' chunk, set or clear its
flag, and correct the length in the RIFF header; no other chunk is modified.

A file in the simple layout (one 'VP8 ' or 'VP8L' chunk) is given a 'VP8X'
chunk built from the image's own size and transparency.  That chunk stays
when the metadata is cleared.
"""
from __future__ import annotations

import struct
from typing import List, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp
from .riff import CHUNK_HEADER as _CHUNK_HEADER, Chunk, assemble, build_chunk, find, is_form, payload
from .riff import parse_chunks as _container_chunks

WEBP = b"WEBP"
EXTENDED, LOSSY, LOSSLESS, XMP_CHUNK = b"VP8X", b"VP8 ", b"VP8L", b"XMP "
_EXTENDED_SIZE = 10       # flags, three reserved bytes, width and height
XMP_FLAG, ALPHA_FLAG = 0x04, 0x10
_LOSSY_START = b"\x9d\x01\x2a"
_LOSSLESS_SIGNATURE = 0x2F
_SIZE_BITS = 0x3FFF       # width and height are 14 bits each
DAMAGED = "WebP is truncated or damaged"


def parse_chunks(data: bytes) -> Tuple[List[Chunk], bytes]:
    """Return (chunks, bytes after the RIFF container)."""
    return _container_chunks(data, WEBP, "WebP")


def _lossy_size(content: bytes) -> Tuple[int, int, bool]:
    """Width, height and transparency of a 'VP8 ' chunk's image."""
    if len(content) < 10 or content[3:6] != _LOSSY_START:
        raise MetacrudError("WebP image is not understood")
    width, height = struct.unpack("<HH", content[6:10])
    return width & _SIZE_BITS, height & _SIZE_BITS, False


def _lossless_size(content: bytes) -> Tuple[int, int, bool]:
    """Width, height and transparency of a 'VP8L' chunk's image."""
    if len(content) < 5 or content[0] != _LOSSLESS_SIGNATURE:
        raise MetacrudError("WebP image is not understood")
    bits = struct.unpack("<I", content[1:5])[0]
    return (bits & _SIZE_BITS) + 1, ((bits >> 14) & _SIZE_BITS) + 1, bool(bits >> 28 & 1)


def _extended_for(image: Chunk) -> Chunk:
    """The 'VP8X' chunk a file in the simple layout needs, for its one image."""
    if image[0] == LOSSY:
        width, height, alpha = _lossy_size(payload(image))
    elif image[0] == LOSSLESS:
        width, height, alpha = _lossless_size(payload(image))
    else:
        raise MetacrudError("WebP image is not understood")
    if not width or not height:
        raise MetacrudError("WebP image is not understood")
    flags = ALPHA_FLAG if alpha else 0
    canvas = struct.pack("<I", width - 1)[:3] + struct.pack("<I", height - 1)[:3]
    return build_chunk(EXTENDED, bytes([flags, 0, 0, 0]) + canvas)


def _flagged(extended: Chunk, has_xmp: bool) -> Chunk:
    """The 'VP8X' chunk with its XMP flag set or cleared, otherwise as it is."""
    raw = extended[1]
    if len(raw) < _CHUNK_HEADER + _EXTENDED_SIZE:
        raise MetacrudError(DAMAGED)
    flags = raw[_CHUNK_HEADER] | XMP_FLAG if has_xmp else raw[_CHUNK_HEADER] & ~XMP_FLAG
    return EXTENDED, raw[:_CHUNK_HEADER] + bytes([flags]) + raw[_CHUNK_HEADER + 1:]


def _with_flag(chunks: List[Chunk], has_xmp: bool) -> List[Chunk]:
    """The chunks with a 'VP8X' chunk first that says whether there is XMP."""
    if chunks[0][0] == EXTENDED:
        return [_flagged(chunks[0], has_xmp)] + chunks[1:]
    if not has_xmp:
        return chunks
    return [_flagged(_extended_for(chunks[0]), True)] + chunks


@register
class WebpHandler(Handler):
    name = "webp"
    description = "WebP image"
    extensions = (".webp",)
    storage = "XMP packet in an 'XMP ' chunk"
    binary = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return is_form(head, WEBP)

    def read_bytes(self, data: bytes) -> Metadata:
        chunks, _ = parse_chunks(data)
        return xmp.read_packet(find(chunks, XMP_CHUNK)[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        chunks, rest = parse_chunks(data)
        index, existing = find(chunks, XMP_CHUNK)
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        new = [build_chunk(XMP_CHUNK, packet)] if packet is not None else []
        if index is None:
            chunks = chunks + new
        else:
            chunks = chunks[:index] + new + chunks[index + 1:]
        return assemble(WEBP, _with_flag(chunks, packet is not None), rest)
