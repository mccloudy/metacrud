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

"""The frames of an ID3v2 tag that players show, to and from entries.

    dc:title        TIT2
    dc:creator      TPE1    several values in ID3v2.4 only, one frame
    dc:rights       TCOP
    dc:date         TDRC    in ID3v2.4, as far as a second, no time zone
                    TYER    in ID3v2.3, a year
    dc:description  COMM    the comment that has no description of its own

A text frame is a byte naming the encoding, then the text; ID3v2.4 parts
several values with a zero character.  A comment frame has a three-letter
language and a short description before its text.

A frame is written only for values it can hold: a key with several values
where the frame holds one, or a date in another form, has no frame.  Text
is written in Latin-1 when that holds it, else in UTF-16 (ID3v2.3) or UTF-8
(ID3v2.4).  A frame that is compressed, encrypted or in a shape not
understood is not shown, and stays unless its key is given a value.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, List, NamedTuple, Optional, Pattern, Tuple

from ..model import Metadata
from .nativetags import Tags, clean, one_value

if TYPE_CHECKING:
    from .mp3 import Frame, Tag

_FRAMES_FROM = 3           # ID3v2.2 has three-character frames, not handled
_TIMESTAMPS_FROM = 4       # 'TDRC' and several values in a frame are ID3v2.4's
COMMENT = b"COMM"
_UNKNOWN_LANGUAGE = b"XXX"
_ENCODINGS = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}
_UTF16, _UTF8 = 1, 3
_MARK = "\ufeff"
_YEAR = re.compile(r"\d{4}$")
_TIMESTAMP = re.compile(r"\d{4}(-\d{2}(-\d{2}(T\d{2}(:\d{2}(:\d{2})?)?)?)?)?$")


class Field(NamedTuple):
    """A key and the frame that holds it."""
    key: str
    name: bytes
    several: bool = False
    shape: Optional[Pattern[str]] = None


def fields(version: int) -> List[Field]:
    """The keys a tag of this version has frames for."""
    newer = version >= _TIMESTAMPS_FROM
    return [
        Field("dc:title", b"TIT2"),
        Field("dc:creator", b"TPE1", several=newer),
        Field("dc:rights", b"TCOP"),
        Field("dc:date", b"TDRC", shape=_TIMESTAMP) if newer
        else Field("dc:date", b"TYER", shape=_YEAR),
        Field("dc:description", COMMENT),
    ]


def _text(content: bytes) -> Optional[str]:
    """The text after a frame's encoding byte, or None when it cannot be read."""
    if not content or content[0] not in _ENCODINGS:
        return None
    try:
        return content[1:].decode(_ENCODINGS[content[0]])
    except UnicodeDecodeError:
        return None


def _parts(text: str) -> List[str]:
    """The values in a frame's text: parted by zero characters, each
    perhaps with a byte-order mark of its own."""
    return [part.lstrip(_MARK) for part in text.rstrip("\x00").split("\x00")]


def _comment(content: bytes) -> Optional[Tuple[str, str]]:
    """A comment frame's (description, text), or None when it cannot be read."""
    text = _text(content[:1] + content[4:])
    if text is None or "\x00" not in text:
        return None
    description, _, comment = text.lstrip(_MARK).partition("\x00")
    return description, comment.lstrip(_MARK).rstrip("\x00")


def _values(content: bytes, field: Field) -> Optional[List[str]]:
    """The values a frame holds for its field, or None when it is not in
    a shape understood."""
    if field.name == COMMENT:
        comment = _comment(content)
        values = None if comment is None else [comment[1]]
    else:
        text = _text(content)
        values = None if text is None else _parts(text)
    if values is None or clean(values) != values:
        return None
    return values if field.several or len(values) == 1 else None


def _holds(tag: "Tag", frame: "Frame", field: Field) -> bool:
    """Whether a frame is the one a field is kept in."""
    if frame[0] != field.name:
        return False
    if field.name != COMMENT:
        return True
    comment = _comment(tag.data(frame))
    return comment is not None and not comment[0]


def read(tag: Optional["Tag"]) -> Tags:
    """The values a tag's own frames hold, by key."""
    tags: Tags = {}
    if tag is None or tag.version < _FRAMES_FROM:
        return tags
    for field in fields(tag.version):
        held = [frame for frame in tag.frames if _holds(tag, frame, field)]
        values = _values(tag.data(held[0]), field) if held else None
        if values:
            tags[field.key] = values
    return tags


def _wanted(md: Metadata, field: Field) -> List[str]:
    """The values of md that go in a field's frame; none when it cannot
    hold what md has."""
    values = md.get(field.key) if field.several else [one_value(md, field.key) or ""]
    if field.shape is not None and not all(field.shape.match(value) for value in values):
        return []
    return [] if "" in values else values


def _encoded(text: str, version: int) -> Tuple[int, str]:
    """The encoding byte and codec a text is written with."""
    try:
        text.encode("latin-1")
        return 0, "latin-1"
    except UnicodeEncodeError:
        number = _UTF8 if version >= _TIMESTAMPS_FROM else _UTF16
        return number, _ENCODINGS[number]


def _content(values: List[str], field: Field, version: int, language: bytes) -> bytes:
    """What a frame holding these values consists of."""
    text = "\x00".join(values)
    number, codec = _encoded(text, version)
    if field.name != COMMENT:
        return bytes([number]) + text.encode(codec)
    # The description, empty, and what ends it: a mark alone in UTF-16.
    ended = "".encode(codec) + (b"\x00\x00" if number == _UTF16 else b"\x00")
    return bytes([number]) + language + ended + text.encode(codec)


def updated(tag: "Tag", md: Metadata) -> List["Frame"]:
    """The tag's frames carrying md: a frame of ours replaced where it is,
    a new one after the others, every other frame as it is."""
    frames = list(tag.frames)
    for field in fields(tag.version):
        frames = _with_field(tag, frames, field, _wanted(md, field))
    return frames


def _with_field(tag: "Tag", frames: List["Frame"], field: Field,
                wanted: List[str]) -> List["Frame"]:
    """frames with a field's frame holding the values wanted, or gone
    when there are none."""
    held = [index for index, frame in enumerate(frames) if _holds(tag, frame, field)]
    current = _values(tag.data(frames[held[0]]), field) if held else []
    if current == wanted or (current is None and not wanted):
        return frames
    language = tag.data(frames[held[0]])[1:4] if held and field.name == COMMENT else b""
    content = _content(wanted, field, tag.version, language or _UNKNOWN_LANGUAGE)
    new = [tag.frame(field.name, content)] if wanted else []
    at = held[0] if held else len(frames)
    kept = [frame for index, frame in enumerate(frames) if index not in held]
    return kept[:at] + new + kept[at:]
