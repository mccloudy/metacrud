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

"""ZIP archives: the entries are a block of lines in the archive comment.

A ZIP file ends with the end-of-central-directory record, whose last field is
a comment of up to 65,535 bytes about the archive as a whole.  The block is
the one a text file gets, without comment markers, in UTF-8:

    ---metacrud 1.0---
    @prefix dc = http://purl.org/dc/elements/1.1/
    dc:title = Survey data
    ---end---

Only the comment and its length change; the archive is never rebuilt.  A
comment someone else wrote stays, with the block on a line of its own after
it.
"""
from __future__ import annotations

import io
import re
import struct
import zipfile
from typing import Optional, Tuple

from ..model import BLOCK_START, BLOCK_START_PATTERN, Metadata, MetacrudError
from ..registry import Handler, register

LOCAL_FILE = b"PK\x03\x04"
END_RECORD = b"PK\x05\x06"
_RECORD_SIZE = 22          # the record without its comment
_LENGTH_AT = 20            # where the comment's length is in the record
COMMENT_LIMIT = 0xFFFF
_END = b"---end---\n"
_BLOCK_RE = re.compile(
    rb"(?:\A|(?<=\n))" + BLOCK_START_PATTERN.encode("ascii")
    + rb"\n(?:[^\n]*\n)*?---end---\n\Z")
DAMAGED = "ZIP is truncated or damaged"


def _record_start(data: bytes) -> int:
    """Where the end-of-central-directory record begins: the last place its
    signature is followed by a comment that runs exactly to the end."""
    pos = len(data) - _RECORD_SIZE
    lowest = max(0, pos - COMMENT_LIMIT)
    while pos >= lowest:
        pos = data.rfind(END_RECORD, lowest, pos + len(END_RECORD))
        if pos < 0:
            break
        length = struct.unpack("<H", data[pos + _LENGTH_AT:pos + _RECORD_SIZE])[0]
        if pos + _RECORD_SIZE + length == len(data):
            return pos
        pos -= 1
    raise MetacrudError(DAMAGED)


def split_archive(data: bytes) -> Tuple[bytes, bytes]:
    """Return (everything up to the comment's length, the comment)."""
    start = _record_start(data)
    comment = data[start + _RECORD_SIZE:]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            seen = archive.comment
    except (zipfile.BadZipFile, ValueError, OSError):
        raise MetacrudError(DAMAGED)
    if seen != comment:
        raise MetacrudError(DAMAGED)
    return data[:start + _LENGTH_AT], comment


def split_comment(comment: bytes) -> Tuple[bytes, Optional[bytes]]:
    """Return (what others wrote, our block or None).  The line break that
    sets the block apart from what is before it belongs to neither."""
    found = _BLOCK_RE.search(comment)
    if found is None:
        return comment, None
    others = comment[:found.start()]
    return others[:-1] if others else others, found.group(0)


def _block(md: Metadata) -> bytes:
    """The block holding md."""
    lines = [BLOCK_START] + md.lines()
    return "\n".join(lines).encode("utf-8") + b"\n" + _END


def _comment_with(others: bytes, md: Metadata) -> bytes:
    """The archive comment: what others wrote, then our block when md has entries."""
    if md.is_empty():
        return others
    comment = (others + b"\n" if others else b"") + _block(md)
    if len(comment) > COMMENT_LIMIT:
        raise MetacrudError("metadata too large for a ZIP comment (%d bytes at most)" % COMMENT_LIMIT)
    return comment


def _metadata(block: Optional[bytes]) -> Metadata:
    """The entries in our block."""
    if block is None:
        return Metadata()
    try:
        text = block.decode("utf-8")
    except UnicodeDecodeError:
        raise MetacrudError("ZIP comment is not understood")
    return Metadata.from_lines(text.split("\n")[1:-2])


@register
class ZipHandler(Handler):
    name = "zip"
    description = "ZIP archive"
    extensions = (".zip",)
    storage = "block of lines in the archive comment"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(LOCAL_FILE)

    def read_bytes(self, data: bytes) -> Metadata:
        return _metadata(split_comment(split_archive(data)[1])[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        before, comment = split_archive(data)
        others = split_comment(comment)[0]
        new = _comment_with(others, md)
        return before + struct.pack("<H", len(new)) + new
