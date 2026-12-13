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

"""Compound files: the container of the older Office formats.

A compound file (.doc, .xls, .ppt and others) is a small file system: a
header, then sectors of one size.  A table (the FAT) chains sectors into
streams, a directory names the streams, and streams under 4096 bytes share
a stream of their own in pieces of 64 bytes (the mini stream).

Only what the document properties need is here: reading a stream at the top
level by name, and putting other content in such a stream.  New content
goes in the sectors the stream has.  When it needs more, sectors are added
at the end of the file and chained after them; when it needs fewer, the
ones left over are freed and made zeros.  A stream that was in the mini
stream gets sectors of its own at the end, and its pieces there are freed
and made zeros.  Nothing else in the file changes or moves.

The content written must be at least 4096 bytes, so that it belongs in
sectors of its own and not in the mini stream; a property stream is filled
out with zero bytes to that length, as Word does.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Optional

from ..model import MetacrudError

SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
_HEADER = 512
_ENTRY = 128
_FREE, _END, _FAT, _DIFAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC
_NONE = 0xFFFFFFFF
_STORAGE, _STREAM, _ROOT = 1, 2, 5
_HEADER_SLOTS = 109
_MINI_SHIFT = 6
MINI_CUTOFF = 4096
NOT_COMPOUND = "not an Office file of the older kind"
DAMAGED = "Office file is truncated or damaged"


class _Entry:
    """One entry of the directory, and where it is in the file."""

    def __init__(self, raw: bytes, offset: int) -> None:
        self.offset = offset
        length = struct.unpack("<H", raw[64:66])[0]
        if length > 64 or length % 2:
            raise MetacrudError(DAMAGED)
        self.name = raw[:max(length - 2, 0)].decode("utf-16-le", "replace")
        self.kind = raw[66]
        self.left, self.right, self.child = struct.unpack("<III", raw[68:80])
        self.start = struct.unpack("<I", raw[116:120])[0]
        self.size = struct.unpack("<Q", raw[120:128])[0]


class CompoundFile:
    """A compound file read into its tables."""

    def __init__(self, data: bytes) -> None:
        if len(data) < _HEADER or data[:8] != SIGNATURE:
            raise MetacrudError(NOT_COMPOUND)
        self.data = data
        major, order, shift, mini_shift = struct.unpack("<HHHH", data[26:34])
        if order != 0xFFFE or (major, shift) not in ((3, 9), (4, 12)) or (
                mini_shift != _MINI_SHIFT):
            raise MetacrudError(DAMAGED)
        self.major = major
        self.sector = 1 << shift
        (self.fat_count, first_directory, _, cutoff, self.first_mini_fat, _,
         self.first_difat, self.difat_count) = struct.unpack("<IIIIIIII", data[44:76])
        if cutoff != MINI_CUTOFF:
            raise MetacrudError(DAMAGED)
        self.fat_sectors = self._fat_sectors()
        self.fat = [entry for sector in self.fat_sectors
                    for entry in self._numbers(self._sector(sector))]
        self.entries = self._directory(first_directory)
        if not self.entries or self.entries[0].kind != _ROOT:
            raise MetacrudError(DAMAGED)
        self.top = self._children(self.entries[0])

    # -- sectors and chains -------------------------------------------------
    def _offset(self, sector: int) -> int:
        """Where a sector begins in the file."""
        offset = (sector + 1) * self.sector
        if sector >= _DIFAT or offset + self.sector > len(self.data):
            raise MetacrudError(DAMAGED)
        return offset

    def _sector(self, sector: int) -> bytes:
        offset = self._offset(sector)
        return self.data[offset:offset + self.sector]

    def _numbers(self, raw: bytes) -> List[int]:
        return list(struct.unpack("<%dI" % (len(raw) // 4), raw))

    def _chain(self, start: int, table: List[int]) -> List[int]:
        """The sectors of a stream, in order, as a table chains them."""
        chain: List[int] = []
        sector = start
        while sector != _END:
            if sector >= len(table) or len(chain) > len(table):
                raise MetacrudError(DAMAGED)
            chain.append(sector)
            sector = table[sector]
        return chain

    def _fat_sectors(self) -> List[int]:
        """The sectors that hold the FAT, as the header and the sectors that
        continue its list name them."""
        listed = self._numbers(self.data[76:_HEADER])
        self.list_sectors: List[int] = []
        sector = self.first_difat
        for _ in range(self.difat_count):
            numbers = self._numbers(self._sector(sector))
            self.list_sectors.append(sector)
            listed.extend(numbers[:-1])
            sector = numbers[-1]
        found = [number for number in listed if number != _FREE]
        if len(found) != self.fat_count:
            raise MetacrudError(DAMAGED)
        return found

    def _directory(self, first: int) -> List[_Entry]:
        entries = []
        for sector in self._chain(first, self.fat):
            offset = self._offset(sector)
            for place in range(offset, offset + self.sector, _ENTRY):
                entries.append(_Entry(self.data[place:place + _ENTRY], place))
        return entries

    def _children(self, storage: _Entry) -> Dict[str, _Entry]:
        """The entries directly inside a storage, by name."""
        found: Dict[str, _Entry] = {}
        waiting = [storage.child]
        while waiting:
            number = waiting.pop()
            if number == _NONE:
                continue
            if number >= len(self.entries) or len(found) > len(self.entries):
                raise MetacrudError(DAMAGED)
            entry = self.entries[number]
            if entry.name in found:
                raise MetacrudError(DAMAGED)
            found[entry.name] = entry
            waiting.extend([entry.left, entry.right])
        return found

    # -- reading ------------------------------------------------------------
    def names(self) -> List[str]:
        """The names of the streams and storages at the top level."""
        return list(self.top)

    def stream(self, name: str) -> Optional[bytes]:
        """The content of a stream at the top level, None when there is none."""
        entry = self.top.get(name)
        if entry is None or entry.kind != _STREAM:
            return None
        if entry.size < MINI_CUTOFF:
            return self._small(entry)
        chain = self._chain(entry.start, self.fat)
        content = b"".join(self._sector(sector) for sector in chain)
        if len(content) < entry.size:
            raise MetacrudError(DAMAGED)
        return content[:entry.size]

    def _mini_fat(self) -> List[int]:
        if self.first_mini_fat == _END:
            return []
        return [entry for sector in self._chain(self.first_mini_fat, self.fat)
                for entry in self._numbers(self._sector(sector))]

    def _mini_places(self, entry: _Entry) -> List[int]:
        """Where in the file each 64-byte piece of a small stream is."""
        root = self._chain(self.entries[0].start, self.fat)
        pieces = self.sector >> _MINI_SHIFT
        places = []
        for mini in self._chain(entry.start, self._mini_fat()) if entry.size else []:
            if mini // pieces >= len(root):
                raise MetacrudError(DAMAGED)
            places.append(self._offset(root[mini // pieces]) + (mini % pieces << _MINI_SHIFT))
        return places

    def _small(self, entry: _Entry) -> bytes:
        content = b"".join(self.data[place:place + (1 << _MINI_SHIFT)]
                           for place in self._mini_places(entry))
        if len(content) < entry.size:
            raise MetacrudError(DAMAGED)
        return content[:entry.size]

    # -- writing ------------------------------------------------------------
    def with_stream(self, name: str, content: bytes) -> bytes:
        """The file with other content in a stream at the top level.  The
        content must be at least MINI_CUTOFF bytes."""
        entry = self.top.get(name)
        if entry is None or entry.kind != _STREAM or len(content) < MINI_CUTOFF:
            raise MetacrudError(DAMAGED)
        writer = _Writer(self)
        needed = -(-len(content) // self.sector)
        old = [] if entry.size < MINI_CUTOFF else self._chain(entry.start, self.fat)
        if entry.size < MINI_CUTOFF:
            writer.release_small(entry)
        writer.free(old[needed:])
        chain = old[:needed] + writer.added(needed - len(old))
        writer.link(chain)
        writer.fill(chain, content)
        writer.point(entry, chain[0], len(content))
        return bytes(writer.data)


class _Writer:
    """Changes a copy of a compound file's bytes."""

    def __init__(self, source: CompoundFile) -> None:
        self.source = source
        self.sector = source.sector
        self.data = bytearray(source.data)
        # A file may end part of the way through a sector.
        self.data.extend(b"\x00" * (-len(self.data) % self.sector))
        self.fat = list(source.fat)
        self.fat_sectors = list(source.fat_sectors)
        self.list_sectors = list(source.list_sectors)

    def _offset(self, sector: int) -> int:
        return (sector + 1) * self.sector

    def fill(self, chain: List[int], content: bytes) -> None:
        """Put content in the sectors of a chain, zeros after it."""
        padded = content.ljust(len(chain) * self.sector, b"\x00")
        for index, sector in enumerate(chain):
            offset = self._offset(sector)
            self.data[offset:offset + self.sector] = padded[
                index * self.sector:(index + 1) * self.sector]

    def point(self, entry: _Entry, start: int, size: int) -> None:
        """Say in the directory where a stream begins and how long it is."""
        self.data[entry.offset + 116:entry.offset + 128] = struct.pack("<IQ", start, size)

    def free(self, chain: List[int]) -> None:
        """Free sectors and make them zeros."""
        self.fill(chain, b"")
        for sector in chain:
            self._set_fat(sector, _FREE)

    def release_small(self, entry: _Entry) -> None:
        """Free the pieces a small stream has in the mini stream, and make
        them zeros."""
        for place in self.source._mini_places(entry):
            self.data[place:place + (1 << _MINI_SHIFT)] = b"\x00" * (1 << _MINI_SHIFT)
        if not entry.size:
            return
        per_sector = self.sector // 4
        holders = self.source._chain(self.source.first_mini_fat, self.source.fat)
        for mini in self.source._chain(entry.start, self.source._mini_fat()):
            place = self._offset(holders[mini // per_sector]) + 4 * (mini % per_sector)
            self.data[place:place + 4] = struct.pack("<I", _FREE)

    def link(self, chain: List[int]) -> None:
        """Chain sectors one after another in the FAT."""
        for sector, following in zip(chain, chain[1:] + [_END]):
            self._set_fat(sector, following)

    def _set_fat(self, sector: int, value: int) -> None:
        """Set one entry of the FAT, in the table and in the file."""
        per_sector = self.sector // 4
        self.fat[sector] = value
        place = self._offset(self.fat_sectors[sector // per_sector]) + 4 * (sector % per_sector)
        self.data[place:place + 4] = struct.pack("<I", value)

    def _count(self) -> int:
        """How many sectors the file has."""
        return len(self.data) // self.sector - 1

    def added(self, count: int) -> List[int]:
        """New sectors at the end of the file, which the FAT has entries for."""
        if count <= 0:
            return []
        self._grow_fat(count)
        first = self._count()
        self.data.extend(b"\x00" * (count * self.sector))
        return list(range(first, first + count))

    def _grow_fat(self, wanted: int) -> None:
        """Add sectors to the FAT until it has an entry for every sector of
        the file and for this many more.  The sectors added are marked in
        it once it is long enough to have their entries."""
        marks: Dict[int, int] = {}
        while len(self.fat) < self._count() + wanted:
            if self._list_is_full():
                marks[self._new_list_sector()] = _DIFAT
            marks[self._new_fat_sector()] = _FAT
        for sector, mark in marks.items():
            self._set_fat(sector, mark)

    def _list_is_full(self) -> bool:
        """Whether there is nowhere left to name one more FAT sector: the
        header names 109, and each sector that continues its list the rest
        of a sector but one number, which names the next of them."""
        beyond_header = len(self.fat_sectors) - _HEADER_SLOTS
        return beyond_header >= len(self.list_sectors) * (self.sector // 4 - 1)

    def _new_list_sector(self) -> int:
        """Add a sector that continues the header's list of FAT sectors,
        named by the header or by the one before it."""
        number = self._count()
        self.data.extend(struct.pack("<I", _FREE) * (self.sector // 4 - 1)
                         + struct.pack("<I", _END))
        if self.list_sectors:
            place = self._offset(self.list_sectors[-1]) + self.sector - 4
        else:
            place = 68
        self.data[place:place + 4] = struct.pack("<I", number)
        self.list_sectors.append(number)
        self.data[72:76] = struct.pack("<I", len(self.list_sectors))
        return number

    def _new_fat_sector(self) -> int:
        """Add a sector to the FAT and name it in the list of them."""
        number = self._count()
        self.data.extend(struct.pack("<I", _FREE) * (self.sector // 4))
        count = len(self.fat_sectors)
        if count < _HEADER_SLOTS:
            place = 76 + 4 * count
        else:
            per_sector = self.sector // 4 - 1
            holder = self.list_sectors[(count - _HEADER_SLOTS) // per_sector]
            place = self._offset(holder) + 4 * ((count - _HEADER_SLOTS) % per_sector)
        self.data[place:place + 4] = struct.pack("<I", number)
        self.data[44:48] = struct.pack("<I", count + 1)
        self.fat_sectors.append(number)
        self.fat.extend([_FREE] * (self.sector // 4))
        return number
