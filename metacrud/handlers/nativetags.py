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

"""A format's own tags beside an XMP packet.

Sound and video files have tags of their own that players show (ID3 frames,
a RIFF 'INFO' list, an MP4 item list).  A handler that keeps the entries as
XMP reads those tags as well, as a mapping of key to values:

    {"dc:title": ["Tone"], "dc:creator": ["Ann Lee", "Bo Chen"]}

The packet wins.  A tag only supplies a key the packet has nothing for, and
such a key is not copied into the packet until its values change, so a file
tagged by other software is not rewritten by being read and written back.

Where the tags can be changed (MP3, WAV, AVI) the handler brings them into
step with the packet.  Where they cannot be without moving what the file's
tables point at (MP4, QuickTime) only the packet is written: a key the
tags hold cannot be taken away (`require_kept`), and one given another
value is told to the user (`differing`).
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from ..model import Entry, MetacrudError, Metadata

Tags = Dict[str, List[str]]

STAYS = "%s: the file's own tag cannot be removed"
DIFFERS = "%s differs from the file's own tag"

_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def clean(values: List[str]) -> List[str]:
    """The values of a tag that can be entries: not empty, and without the
    control characters no entry may hold."""
    return [value for value in values if value and not _CONTROL.search(value)]


def filled(md: Metadata, tags: Tags) -> Metadata:
    """md, read from a packet, with the tags' values for the keys it lacks."""
    for key, values in tags.items():
        if not md.get(key):
            md.entries.extend(Entry(None, key, value) for value in values)
    return md


def for_packet(md: Metadata, held: Metadata, tags: Tags) -> Metadata:
    """What of md the packet is to carry, held being what it carries now:
    everything, but for a key only the tags hold whose values are unchanged."""
    out = md.copy()
    for key, values in tags.items():
        if not held.get(key) and md.get(key) == values:
            out.delete(key)
    return out


def one_value(md: Metadata, key: str) -> Optional[str]:
    """The value of a whole-file key for a tag that holds one value, or None
    when md has none or several."""
    values = md.get(key)
    return values[0] if len(values) == 1 else None


def require_kept(md: Metadata, tags: Tags) -> None:
    """Raise when md lacks a key the tags hold: the tag would stay and
    the key be read from it again."""
    for key in tags:
        if not md.get(key):
            raise MetacrudError(STAYS % key)


def differing(held: Metadata, tags: Tags) -> List[str]:
    """The keys the packet (held) gives other values than the tags do."""
    return [key for key, values in tags.items() if held.get(key) not in ([], values)]
