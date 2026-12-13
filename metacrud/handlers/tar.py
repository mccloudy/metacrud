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

"""tar archives: the entries are a record in a pax global header.

A tar archive is a run of members, each a 512-byte header and its content
filled out to 512 bytes.  The pax format (POSIX.1-2001) lets an archive
begin with a global header: a member of type 'g' whose content is records,
"LENGTH KEYWORD=VALUE\\n", that say something about the whole archive.  A
program that does not know a keyword passes over it.  The block a text file
gets is the value of one record, under a keyword of metacrud's own:

    METACRUD.block=---metacrud 1.0---
    @prefix dc = http://purl.org/dc/elements/1.1/
    dc:title = Survey data
    ---end---

An archive that begins with a global header (as `git archive` writes, with
the commit in `comment`) gets the record added to that header, after the
ones it has.  Any other archive gets a global header put before its first
member.  Nothing else in the archive changes, and clearing takes out
exactly what was added.

Compressed archives (.tar.gz, .tgz and the like) are not handled: the
header is inside the compressed stream.
"""
from __future__ import annotations

import io
import re
import tarfile
from typing import List, Optional, Tuple

from ..model import (
    BLOCK_START, BLOCK_START_PATTERN, FM_PREFIX, FORMER_NAME, Metadata, MetacrudError,
)
from ..registry import Handler, register

BLOCK = 512
GLOBAL = b"g"
KEYWORD = FM_PREFIX.upper().encode("ascii") + b".block"
# The keyword under the tool's former name: still read, replaced on a write.
FORMER_KEYWORD = FORMER_NAME.upper().encode("ascii") + b".block"
_KEYWORDS = (KEYWORD, FORMER_KEYWORD)
HEADER_NAME = b"pax_global_header"
_START = re.compile(r"^%s$" % BLOCK_START_PATTERN)
_END = "---end---"
_NAME, _SIZE, _CHECKSUM, _TYPE, _MAGIC = (
    slice(0, 100), slice(124, 136), slice(148, 156), slice(156, 157), slice(257, 263))
_USTAR = b"ustar"
_DIGITS = re.compile(rb"^([0-7]+)([ \x00]*)$")
NOT_TAR = "not a tar archive"
NOT_UNDERSTOOD = "tar archive's global header is not understood"
NO_MEMBERS = "tar archive has no members"

Record = Tuple[bytes, bytes]  # (keyword, the whole record as it is in the file)


def _checksum(header: bytes) -> int:
    """The sum a header's checksum field has to hold."""
    return sum(header[:_CHECKSUM.start]) + 8 * ord(" ") + sum(header[_CHECKSUM.stop:])


def _octal(field: bytes) -> int:
    """The number in a header field written as octal digits."""
    match = _DIGITS.match(field)
    if match is None:
        raise MetacrudError(NOT_UNDERSTOOD)
    return int(match.group(1), 8)


def _refilled(field: bytes, value: int) -> bytes:
    """A header field holding another number, written as it was: as many
    digits, and what followed them."""
    match = _DIGITS.match(field)
    if match is None:
        raise MetacrudError(NOT_UNDERSTOOD)
    digits = b"%0*o" % (len(match.group(1)), value)
    if len(digits) != len(match.group(1)):
        raise MetacrudError("metadata too large for the tar archive's global header")
    return digits + match.group(2)


def _padded(content: bytes) -> bytes:
    """Content filled out with zero bytes to whole blocks."""
    return content + b"\x00" * (-len(content) % BLOCK)


def _record(keyword: bytes, value: bytes) -> bytes:
    """A pax record: its own length, the keyword, the value."""
    rest = b" " + keyword + b"=" + value + b"\n"
    length = len(rest) + len(str(len(rest)))
    if len(str(length)) != len(str(len(rest))):
        length += 1
    return str(length).encode("ascii") + rest


def _records(content: bytes) -> List[Record]:
    """The records in a global header's content."""
    records: List[Record] = []
    pos = 0
    while pos < len(content):
        space = content.find(b" ", pos, pos + 12)
        if space < 0 or not content[pos:space].isdigit():
            raise MetacrudError(NOT_UNDERSTOOD)
        end = pos + int(content[pos:space])
        raw = content[pos:end]
        equals = raw.find(b"=")
        if end > len(content) or equals < 0 or not raw.endswith(b"\n"):
            raise MetacrudError(NOT_UNDERSTOOD)
        records.append((raw[space - pos + 1:equals], raw))
        pos = end
    return records


def _value(record: Record) -> bytes:
    keyword, raw = record
    return raw[raw.index(b"=") + 1:-1]


def _new_header(size: int) -> bytes:
    """The header of a global header member of metacrud's own."""
    fields = [
        (HEADER_NAME, 100), (b"0000644\x00", 8), (b"0000000\x00", 8), (b"0000000\x00", 8),
        (b"%011o\x00" % size, 12), (b"00000000000\x00", 12), (b" " * 8, 8), (GLOBAL, 1),
        (b"", 100), (_USTAR + b"\x00", 6), (b"00", 2),
    ]
    header = b"".join(value.ljust(width, b"\x00") for value, width in fields)
    header = header.ljust(BLOCK, b"\x00")
    return header[:_CHECKSUM.start] + b"%06o\x00 " % _checksum(header) + header[_CHECKSUM.stop:]


def _resized(header: bytes, size: int) -> bytes:
    """A header saying its member's content has another length."""
    header = header[:_SIZE.start] + _refilled(header[_SIZE], size) + header[_SIZE.stop:]
    return (header[:_CHECKSUM.start] + _refilled(header[_CHECKSUM], _checksum(header))
            + header[_CHECKSUM.stop:])


class _Archive:
    """A tar archive as its global header, when it begins with one, and
    everything after it."""

    def __init__(self, data: bytes) -> None:
        self.empty = not data.strip(b"\x00")
        self._check(data)
        self.header = b""
        self.records: List[Record] = []
        self.rest = data
        first = data[:BLOCK]
        if first[_TYPE] != GLOBAL:
            return
        size = _octal(first[_SIZE])
        end = BLOCK + size + (-size % BLOCK)
        if end > len(data):
            raise MetacrudError(NOT_TAR)
        self.header = first
        self.records = _records(data[BLOCK:BLOCK + size])
        self.rest = data[end:]

    def _check(self, data: bytes) -> None:
        """Raise for bytes that are not a tar archive, as `tarfile` reads one."""
        first = data[:BLOCK]
        blank = not first.strip(b"\x00")
        if len(first) < BLOCK or len(data) % BLOCK or (
                not blank and _octal_or_none(first[_CHECKSUM]) != _checksum(first)):
            raise MetacrudError(NOT_TAR)
        if self.empty:
            return
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
                archive.getmembers()
        except (tarfile.TarError, EOFError, ValueError):
            raise MetacrudError(NOT_TAR)

    def block(self) -> Optional[str]:
        """The block of lines in the global header, None when there is none."""
        ours = [record for record in self.records if record[0] in _KEYWORDS]
        if not ours:
            return None
        try:
            return _value(ours[-1]).decode("utf-8")
        except UnicodeDecodeError:
            raise MetacrudError(NOT_UNDERSTOOD)

    def with_block(self, block: Optional[str]) -> bytes:
        """The archive with this block in place of the one it has."""
        records = [record for record in self.records if record[0] not in _KEYWORDS]
        if block is not None:
            records.append((KEYWORD, _record(KEYWORD, block.encode("utf-8"))))
        if not records:
            return self.rest
        content = b"".join(raw for _, raw in records)
        header = _resized(self.header, len(content)) if self.header else _new_header(
            len(content))
        return header + _padded(content) + self.rest


def _octal_or_none(field: bytes) -> Optional[int]:
    match = _DIGITS.match(field)
    return int(match.group(1), 8) if match else None


def _metadata(block: Optional[str]) -> Metadata:
    """The metadata a block of lines holds."""
    if block is None:
        return Metadata()
    lines = block.split("\n")
    if len(lines) < 2 or not _START.match(lines[0]) or lines[-1] != _END:
        raise MetacrudError(NOT_UNDERSTOOD)
    return Metadata.from_lines(lines[1:-1])


def _block(md: Metadata) -> Optional[str]:
    """The block of lines for md, None when there is nothing to store."""
    if md.is_empty():
        return None
    return "\n".join([BLOCK_START] + md.lines() + [_END])


@register
class TarHandler(Handler):
    name = "tar"
    description = "tar archive"
    extensions = (".tar",)
    storage = "a record in a pax global header at the start of the archive"
    # An old archive has nothing to know it by, so the extension is enough
    # and the handler checks the rest.
    binary = False

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head[_MAGIC][:len(_USTAR)] == _USTAR

    def read_bytes(self, data: bytes) -> Metadata:
        return _metadata(_Archive(data).block())

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        archive = _Archive(data)
        block = _block(md)
        if block == archive.block():
            return data
        if archive.empty:
            # A global header and nothing after it is not an archive programs read.
            raise MetacrudError(NO_MEMBERS)
        return archive.with_block(block)
