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

"""FLAC sound: the entries are Vorbis comments in a metadata block.

A FLAC file is the characters 'fLaC', then metadata blocks (a byte giving
the block's type, with its top bit set on the last block; three bytes of
length; the content), then the sound.  The first block describes the stream;
the block of type 4 holds the Vorbis comments (see vorbiscomment.py).

We replace that block's content, or add the block after the first when the
file has none.  Every other block, padding included, and the sound are not
changed.
"""
from __future__ import annotations

from typing import List, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from . import vorbiscomment

SIGNATURE = b"fLaC"
STREAM_INFO, COMMENTS = 0, 4
_LAST = 0x80
_BLOCK_HEADER = 4
_LENGTH_LIMIT = 1 << 24
DAMAGED = "FLAC is truncated or damaged"

Block = Tuple[int, bytes]  # (type, content)


def parse_blocks(data: bytes) -> Tuple[List[Block], bytes]:
    """Return (metadata blocks, the sound after them)."""
    if not data.startswith(SIGNATURE):
        raise MetacrudError("not a FLAC file")
    pos, blocks, last = len(SIGNATURE), [], False
    while not last:
        if pos + _BLOCK_HEADER > len(data):
            raise MetacrudError(DAMAGED)
        last, kind = bool(data[pos] & _LAST), data[pos] & ~_LAST
        end = pos + _BLOCK_HEADER + int.from_bytes(data[pos + 1:pos + _BLOCK_HEADER], "big")
        if end > len(data):
            raise MetacrudError(DAMAGED)
        blocks.append((kind, data[pos + _BLOCK_HEADER:end]))
        pos = end
    if blocks[0][0] != STREAM_INFO:
        raise MetacrudError(DAMAGED)
    return blocks, data[pos:]


def assemble(blocks: List[Block], sound: bytes) -> bytes:
    """The file made of these blocks and the sound."""
    parts = [SIGNATURE]
    for index, (kind, content) in enumerate(blocks):
        if len(content) >= _LENGTH_LIMIT:
            raise MetacrudError("metadata too large for a FLAC file")
        flag = _LAST if index == len(blocks) - 1 else 0
        parts += [bytes([flag | kind]), len(content).to_bytes(3, "big"), content]
    return b"".join(parts) + sound


def _comment_block(blocks: List[Block]) -> int:
    """Where the comment block is among the blocks, or -1."""
    for index, (kind, _) in enumerate(blocks):
        if kind == COMMENTS:
            return index
    return -1


def _comments(blocks: List[Block]) -> Tuple[bytes, List[bytes]]:
    """The vendor string and the comments of the file's comment block."""
    index = _comment_block(blocks)
    if index < 0:
        return b"", []
    try:
        vendor, comments, _ = vorbiscomment.parse(blocks[index][1])
    except MetacrudError as exc:
        raise MetacrudError("FLAC %s" % exc)
    return vendor, comments


@register
class FlacHandler(Handler):
    name = "flac"
    description = "FLAC sound"
    extensions = (".flac",)
    storage = "Vorbis comments: TITLE, ARTIST, DESCRIPTION, the rest in METACRUD"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(SIGNATURE)

    def read_bytes(self, data: bytes) -> Metadata:
        return vorbiscomment.read_comments(_comments(parse_blocks(data)[0])[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        blocks, sound = parse_blocks(data)
        vendor, comments = _comments(blocks)
        new = vorbiscomment.updated(comments, md)
        if new == comments:
            return data
        index = _comment_block(blocks)
        if index < 0:
            index = 1
            blocks.insert(index, (COMMENTS, b""))
        if new or vendor:
            blocks[index] = (COMMENTS, vorbiscomment.build(vendor, new))
        else:
            del blocks[index]
        return assemble(blocks, sound)
