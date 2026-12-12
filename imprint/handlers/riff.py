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

"""RIFF containers: what WebP, WAV and AVI files share.

A RIFF file is the four characters 'RIFF', the length of what follows, a
four-character form type ('WEBP', 'WAVE', 'AVI '), then chunks: a
four-character code, a length, the data, and a padding byte when the length
is odd.

WAV and AVI keep an XMP packet in a '_PMX' chunk among the top-level chunks
(XMP specification, Part 3).  XmpChunkHandler adds that chunk at the end, or
replaces it where it is, and corrects the length in the header; no other
chunk is changed.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, ImprintError
from ..registry import Handler
from .. import xmp

RIFF = b"RIFF"
HEADER_SIZE = 12          # 'RIFF', the length, the form type
CHUNK_HEADER = 8          # the code and the length
XMP_CHUNK = b"_PMX"

Chunk = Tuple[bytes, bytes]  # (code, the whole chunk as it is in the file)


def is_form(head: bytes, form: bytes) -> bool:
    """Whether a file beginning with head is a RIFF file of this form type."""
    return head[:4] == RIFF and head[8:HEADER_SIZE] == form


def parse_chunks(data: bytes, form: bytes, name: str,
                 unpadded_end: bool = False) -> Tuple[List[Chunk], bytes]:
    """Return (chunks, bytes after the RIFF container) of a file of this
    form type, which messages call name.

    With unpadded_end, a last chunk of odd length whose padding byte was
    left out is accepted, as some sound software writes it.
    """
    damaged = ImprintError("%s is truncated or damaged" % name)
    if not is_form(data, form):
        raise ImprintError("not a %s file" % name)
    end = 8 + struct.unpack("<I", data[4:8])[0]
    if end > len(data):
        raise damaged
    pos, chunks = HEADER_SIZE, []
    while pos < end:
        if pos + CHUNK_HEADER > end:
            raise damaged
        code, length = struct.unpack("<4sI", data[pos:pos + CHUNK_HEADER])
        after = pos + CHUNK_HEADER + length + (length & 1)
        if after == end + 1 and unpadded_end:
            after = end
        if after > end:
            raise damaged
        chunks.append((code, data[pos:after]))
        pos = after
    if not chunks:
        raise damaged
    return chunks, data[end:]


def payload(chunk: Chunk) -> bytes:
    """The data of a chunk, without its header and padding."""
    raw = chunk[1]
    length = struct.unpack("<I", raw[4:CHUNK_HEADER])[0]
    return raw[CHUNK_HEADER:CHUNK_HEADER + length]


def build_chunk(code: bytes, content: bytes) -> Chunk:
    """A chunk holding content, padded to an even length."""
    padding = b"\x00" * (len(content) & 1)
    return code, code + struct.pack("<I", len(content)) + content + padding


def assemble(form: bytes, chunks: List[Chunk], rest: bytes) -> bytes:
    """The file made of these chunks, then whatever followed the container."""
    body = form + b"".join(raw for _, raw in chunks)
    return RIFF + struct.pack("<I", len(body)) + body + rest


def find(chunks: List[Chunk], code: bytes) -> Tuple[Optional[int], Optional[bytes]]:
    """Where the first chunk with this code is among the chunks, and its data."""
    for index, chunk in enumerate(chunks):
        if chunk[0] == code:
            return index, payload(chunk)
    return None, None


def _padded(chunk: Chunk) -> Chunk:
    """The chunk with the padding byte an odd length needs, if it was left out."""
    code, raw = chunk
    return (code, raw + b"\x00") if len(raw) & 1 else chunk


class XmpChunkHandler(Handler):
    """A RIFF format that keeps its XMP packet in a top-level '_PMX' chunk.

    A subclass names its form type, says what messages call the format, and
    may refuse what follows the container.
    """

    form = b""
    label = ""
    binary = True
    storage = "XMP packet in a '_PMX' chunk"
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return is_form(head, cls.form)

    def check_rest(self, rest: bytes) -> None:
        """Raise ImprintError when what follows the container cannot stay
        where it is while the container grows."""

    def _chunks(self, data: bytes) -> Tuple[List[Chunk], bytes]:
        return parse_chunks(data, self.form, self.label, unpadded_end=True)

    def read_bytes(self, data: bytes) -> Metadata:
        chunks, _ = self._chunks(data)
        return xmp.read_packet(find(chunks, XMP_CHUNK)[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        chunks, rest = self._chunks(data)
        index, existing = find(chunks, XMP_CHUNK)
        packet = xmp.update_packet(existing, md)
        if packet is None and index is None:
            return data
        self.check_rest(rest)
        new = [build_chunk(XMP_CHUNK, packet)] if packet is not None else []
        if index is None:
            chunks = chunks[:-1] + [_padded(chunks[-1])] + new
        else:
            chunks = chunks[:index] + new + chunks[index + 1:]
        return assemble(self.form, chunks, rest)
