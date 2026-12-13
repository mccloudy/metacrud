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

"""Ogg sound (Vorbis and Opus): the entries are Vorbis comments.

An Ogg file is a run of pages.  Each has a header (the characters 'OggS', a
flag byte, a position, the stream's serial number, the page's number in
sequence, a checksum, and a table of segment lengths) and then the segments.
Packets are laid across pages: a packet is the segments up to and including
the first shorter than 255 bytes.

The first page holds the codec's identification packet.  The comment packet
comes next ('\\x03vorbis' or 'OpusTags', then the comments of
vorbiscomment.py), in Vorbis followed by the setup packet; the sound starts
on a fresh page after them.

We rewrite the comment packet and lay the header packets out on pages again.
The sound's packets are never changed.  When the header then takes more or
fewer pages than before, every later page has to be renumbered and its
checksum recalculated, so those pages' headers change though their content
does not.

Only a file holding one Vorbis or Opus stream is handled: not video, and not
several streams one after another.
"""
from __future__ import annotations

import struct
from typing import List, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from . import vorbiscomment

CAPTURE = b"OggS"
_HEADER = struct.Struct("<4sBBqIIIB")   # up to the segment table
_SEQUENCE_AT, _CHECKSUM_AT = 18, 22
CONTINUED, FIRST = 0x01, 0x02
_FULL = 255                 # a segment of this length says the packet goes on
_NO_PACKET_ENDS = -1        # the position of a page on which no packet ends
VORBIS_ID, VORBIS_COMMENTS = b"\x01vorbis", b"\x03vorbis"
OPUS_ID, OPUS_COMMENTS = b"OpusHead", b"OpusTags"
# For each codec: how its identification packet begins, how its comment
# packet begins, and how many packets the header has after the first page.
_CODECS = ((VORBIS_ID, VORBIS_COMMENTS, 2), (OPUS_ID, OPUS_COMMENTS, 1))
DAMAGED = "Ogg is truncated or damaged"
NOT_UNDERSTOOD = "Ogg header is not laid out as expected"


def _checksum_table() -> List[int]:
    """The table for Ogg's checksum: CRC-32 with polynomial 0x04C11DB7,
    most significant bit first, which is not the one zlib calculates."""
    table = []
    for byte in range(256):
        value = byte << 24
        for _ in range(8):
            value = ((value << 1) ^ 0x04C11DB7 if value & 0x80000000 else value << 1) & 0xFFFFFFFF
        table.append(value)
    return table


_TABLE = _checksum_table()


def checksum(page: bytes) -> int:
    """The checksum of a page whose checksum field holds zeros."""
    value = 0
    for byte in page:
        value = ((value << 8) & 0xFFFFFFFF) ^ _TABLE[(value >> 24) ^ byte]
    return value


def _sealed(page: bytes, sequence: int) -> bytes:
    """The page with this sequence number and the checksum that goes with it."""
    blank = (page[:_SEQUENCE_AT] + struct.pack("<I", sequence) + b"\x00\x00\x00\x00"
             + page[_CHECKSUM_AT + 4:])
    return blank[:_CHECKSUM_AT] + struct.pack("<I", checksum(blank)) + blank[_CHECKSUM_AT + 4:]


class Page:
    """One page as it is in the file."""

    def __init__(self, raw: bytes):
        self.raw = raw
        _, _, self.flags, _, self.serial, self.sequence, _, count = _HEADER.unpack_from(raw)
        self.lacing = raw[_HEADER.size:_HEADER.size + count]
        self.body = raw[_HEADER.size + count:]


def parse_pages(data: bytes) -> List[Page]:
    """The pages of the file, which must be nothing but pages."""
    pos, pages = 0, []
    while pos < len(data):
        if data[pos:pos + 4] != CAPTURE or pos + _HEADER.size > len(data):
            raise MetacrudError(DAMAGED if pages else "not an Ogg file")
        count = data[pos + _HEADER.size - 1]
        table_end = pos + _HEADER.size + count
        end = table_end + sum(data[pos + _HEADER.size:table_end])
        if end > len(data):
            raise MetacrudError(DAMAGED)
        pages.append(Page(data[pos:end]))
        pos = end
    if not pages:
        raise MetacrudError("not an Ogg file")
    return pages


def _packets(pages: List[Page]) -> List[bytes]:
    """The packets these pages hold, which must end with the last page."""
    packets, current, pos_in_page = [], b"", 0
    for page in pages:
        pos_in_page = 0
        for length in page.lacing:
            current += page.body[pos_in_page:pos_in_page + length]
            pos_in_page += length
            if length < _FULL:
                packets.append(current)
                current = b""
    if current:
        raise MetacrudError(NOT_UNDERSTOOD)
    return packets


class Stream:
    """A file's one stream: its first page, the pages of the rest of its
    header, the packets on those, and the pages of sound."""

    def __init__(self, data: bytes):
        pages = parse_pages(data)
        first = pages[0]
        if any(page.serial != first.serial for page in pages):
            raise MetacrudError("Ogg with more than one stream is not supported")
        identification = _packets(pages[:1])
        if not first.flags & FIRST or len(identification) != 1:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.marker, wanted = _codec(identification[0])
        self.first = first
        self.header_pages = _header_pages(pages[1:], wanted)
        self.packets = _packets(self.header_pages)
        if len(self.packets) != wanted or not self.packets[0].startswith(self.marker):
            raise MetacrudError(NOT_UNDERSTOOD)
        self.sound = pages[1 + len(self.header_pages):]

    def comments(self) -> Tuple[bytes, List[bytes], bytes]:
        """Return (vendor string, comments, what follows them in the packet)."""
        content = self.packets[0][len(self.marker):]
        try:
            vendor, comments, end = vorbiscomment.parse(content)
        except MetacrudError as exc:
            raise MetacrudError("Ogg %s" % exc)
        return vendor, comments, content[end:]

    def with_comments(self, comments: List[bytes]) -> bytes:
        """The file with these comments in place of its own."""
        vendor, _, rest = self.comments()
        packet = self.marker + vorbiscomment.build(vendor, comments) + rest
        header = lay_out([packet] + self.packets[1:], self.first.serial, self.first.sequence + 1)
        sound = [page.raw for page in self.sound]
        moved = len(header) - len(self.header_pages)
        if moved:
            sound = [_sealed(page.raw, page.sequence + moved) for page in self.sound]
        return self.first.raw + b"".join(header) + b"".join(sound)


def _codec(identification: bytes) -> Tuple[bytes, int]:
    """Return (how the comment packet begins, how many packets the header
    has after the first page) for the codec this packet announces."""
    for begins, marker, wanted in _CODECS:
        if identification.startswith(begins):
            return marker, wanted
    raise MetacrudError("Ogg stream is neither Vorbis nor Opus")


def _header_pages(pages: List[Page], wanted: int) -> List[Page]:
    """The pages, from the second of the file on, on which that many
    packets end."""
    ended = 0
    for index, page in enumerate(pages):
        ended += sum(1 for length in page.lacing if length < _FULL)
        if ended >= wanted:
            return pages[:index + 1]
    raise MetacrudError(DAMAGED)


def _lacing(packet: bytes) -> List[int]:
    """The segment lengths a packet is cut into."""
    return [_FULL] * (len(packet) // _FULL) + [len(packet) % _FULL]


def lay_out(packets: List[bytes], serial: int, sequence: int) -> List[bytes]:
    """Pages holding these packets one after another, numbered from sequence."""
    lengths = [length for packet in packets for length in _lacing(packet)]
    content = b"".join(packets)
    pages, pos = [], 0
    for start in range(0, len(lengths), _FULL):
        table = lengths[start:start + _FULL]
        flags = CONTINUED if start and lengths[start - 1] == _FULL else 0
        position = 0 if any(length < _FULL for length in table) else _NO_PACKET_ENDS
        size = sum(table)
        page = (_HEADER.pack(CAPTURE, 0, flags, position, serial, 0, 0, len(table))
                + bytes(table) + content[pos:pos + size])
        pages.append(_sealed(page, sequence + len(pages)))
        pos += size
    return pages


@register
class OggHandler(Handler):
    name = "ogg"
    description = "Ogg sound (Vorbis, Opus)"
    extensions = (".ogg", ".oga", ".opus")
    storage = "Vorbis comments: TITLE, ARTIST, DESCRIPTION, the rest in METACRUD"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(CAPTURE)

    def read_bytes(self, data: bytes) -> Metadata:
        return vorbiscomment.read_comments(Stream(data).comments()[1])

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        stream = Stream(data)
        comments = stream.comments()[1]
        new = vorbiscomment.updated(comments, md)
        if new == comments:
            return data
        return stream.with_comments(new)
