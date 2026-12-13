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

"""Vorbis comments: the name and value store of FLAC and Ogg files.

A comment header is a vendor string (the encoder's name) and a list of
comments, each 'NAME=value' in UTF-8.  Names are not case-sensitive.

Seven keys have a name there, one of those the Vorbis comment
specification lists, and are kept under it, one comment for each value:

    dc:title         TITLE
    dc:creator       ARTIST
    dc:description   DESCRIPTION
    dc:date          DATE
    dc:rights        COPYRIGHT
    dc:publisher     ORGANIZATION
    dcterms:license  LICENSE

Every other key, scoped keys and prefix declarations are the lines of the
text form, in one comment named METACRUD:

    METACRUD=@prefix local = urn:metacrud:local/
    local:station = R-17

A key with a name of its own that is found among those lines (earlier
versions kept the last four there) still reads as it did: for a key that
holds one value it is the value, whatever the comment of that name says,
and a value both have is read once.  It goes to its own comment on the
next write.

Comments of any other name (ALBUM, GENRE and so on) and the vendor string
are kept where and as they are, and are not shown.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Optional, Tuple

from ..model import (
    FM_PREFIX, FORMER_NAME, Metadata, Entry, MetacrudError, SINGLE_VALUED, prefixes_beside_native,
)

NATIVE_NAMES = {
    "TITLE": "dc:title", "ARTIST": "dc:creator", "DESCRIPTION": "dc:description",
    "DATE": "dc:date", "COPYRIGHT": "dc:rights", "ORGANIZATION": "dc:publisher",
    "LICENSE": "dcterms:license",
}
_NATIVE_KEYS = {key: name for name, key in NATIVE_NAMES.items()}
_NATIVE_PREFIXES = ("dc", "dcterms")
OURS = FM_PREFIX.upper()
# The comment's name, and the one it had under the tool's former name, which
# is still read and is replaced on a write.
_OUR_NAMES = (OURS, FORMER_NAME.upper())
DAMAGED = "comment header is truncated or damaged"


def _counted(data: bytes, pos: int) -> Tuple[bytes, int]:
    """Return (the bytes a four-byte length at pos announces, where they end)."""
    if pos + 4 > len(data):
        raise MetacrudError(DAMAGED)
    end = pos + 4 + struct.unpack("<I", data[pos:pos + 4])[0]
    if end > len(data):
        raise MetacrudError(DAMAGED)
    return data[pos + 4:end], end


def parse(data: bytes) -> Tuple[bytes, List[bytes], int]:
    """Return (vendor string, comments, where the header ends in data)."""
    vendor, pos = _counted(data, 0)
    if pos + 4 > len(data):
        raise MetacrudError(DAMAGED)
    count = struct.unpack("<I", data[pos:pos + 4])[0]
    pos += 4
    comments = []
    for _ in range(count):
        comment, pos = _counted(data, pos)
        comments.append(comment)
    return vendor, comments, pos


def build(vendor: bytes, comments: List[bytes]) -> bytes:
    """The comment header holding these."""
    parts = [struct.pack("<I", len(vendor)), vendor, struct.pack("<I", len(comments))]
    for comment in comments:
        parts += [struct.pack("<I", len(comment)), comment]
    return b"".join(parts)


def _name_of(comment: bytes) -> str:
    """The comment's name in capitals, or '' when it has none we can read."""
    name, equals, _ = comment.partition(b"=")
    try:
        return name.decode("ascii").upper() if equals else ""
    except UnicodeDecodeError:
        return ""


def _value_of(comment: bytes) -> str:
    """The comment's value."""
    try:
        return comment.partition(b"=")[2].decode("utf-8")
    except UnicodeDecodeError:
        raise MetacrudError("comment is not UTF-8")


def read_comments(comments: List[bytes]) -> Metadata:
    """The entries these comments hold."""
    md = Metadata()
    named: List[Entry] = []
    lines: List[Entry] = []
    for comment in comments:
        name = _name_of(comment)
        if name in NATIVE_NAMES:
            named.append(Entry(None, NATIVE_NAMES[name], _value_of(comment)))
        elif name in _OUR_NAMES:
            ours = Metadata.from_lines(_value_of(comment).split("\n"))
            lines.extend(ours.entries)
            md.prefixes.update(ours.prefixes)
    md.entries = [entry for entry in named if not _overruled(entry, lines)]
    md.entries.extend(entry for entry in lines if not _said_already(entry, md.entries))
    return md


def _overruled(entry: Entry, lines: List[Entry]) -> bool:
    """Whether our comment has its own value for the key of a named
    comment that holds one value."""
    return entry.key in SINGLE_VALUED and any(
        _is_native(line) and line.key == entry.key for line in lines)


def _said_already(entry: Entry, named: List[Entry]) -> bool:
    """Whether an entry from our comment repeats a value a comment with a
    name of the format's own has."""
    return _is_native(entry) and any(
        other.key == entry.key and other.value == entry.value for other in named)


def _is_native(entry: Entry) -> bool:
    """Whether an entry is kept under a name of the format's own."""
    return entry.scope is None and entry.key in _NATIVE_KEYS


def _our_comment(md: Metadata) -> Optional[bytes]:
    """The METACRUD comment for the entries with no name of the format's
    own, or None when there are none."""
    rest = Metadata()
    rest.entries = [entry for entry in md.entries if not _is_native(entry)]
    if not rest.entries:
        return None
    rest.prefixes = prefixes_beside_native(md, rest.entries, _NATIVE_PREFIXES)
    return ("%s=%s" % (OURS, "\n".join(rest.lines()))).encode("utf-8")


def _wanted(md: Metadata) -> Dict[str, List[bytes]]:
    """For each native name, the values md has for it, still to be placed."""
    wanted: Dict[str, List[bytes]] = {name: [] for name in NATIVE_NAMES}
    for entry in md.entries:
        if _is_native(entry):
            wanted[_NATIVE_KEYS[entry.key]].append(entry.value.encode("utf-8"))
    return wanted


def updated(comments: List[bytes], md: Metadata) -> List[bytes]:
    """The comments carrying md: ours replaced where they are, new ones at
    the end, every other comment as it is."""
    wanted = _wanted(md)
    ours = _our_comment(md)
    out = []
    for comment in comments:
        name = _name_of(comment)
        if name in wanted:
            if wanted[name]:
                out.append(comment.partition(b"=")[0] + b"=" + wanted[name].pop(0))
        elif name in _OUR_NAMES:
            if ours is not None:
                out.append(ours)
                ours = None
        else:
            out.append(comment)
    for name, values in wanted.items():
        out.extend(name.encode("ascii") + b"=" + value for value in values)
    if ours is not None:
        out.append(ours)
    return out
