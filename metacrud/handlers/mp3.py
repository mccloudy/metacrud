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

"""MP3 sound: the XMP packet lives in a frame of the ID3v2 tag.

An MP3 file may begin with an ID3v2 tag: the characters 'ID3', a version,
flags, the tag's length, then frames (a four-character name, a length,
flags, data) and usually some zero bytes of padding.  The XMP specification
(Part 3) puts the packet in a 'PRIV' frame whose owner is 'XMP'.

We add that frame after the tag's other frames, or replace it where it is,
and correct the tag's length; the padding and the sound are not changed.
A file with no tag gets one, and loses it again when the metadata is
cleared.

The title, creators, rights, date and description are also in the frames
players show (id3text.py), kept in step with the packet on every write.
When other software has set such a frame and the packet has nothing for
its key, the frame's value is shown.  The packet wins when both speak.
Every other frame is left as it is.
"""
from __future__ import annotations

import struct
from typing import List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler, register
from .. import xmp
from . import id3text
from .nativetags import filled, for_packet

ID3 = b"ID3"
_HEADER_SIZE = 10          # of the tag and of a frame alike
_NEW_VERSION = 3           # the version of a tag we create (ID3v2.3)
_FRAMES_FROM = 3           # ID3v2.2 has three-character frames and no 'PRIV'
_SYNCSAFE_FROM = 4         # frame lengths are 7 bits a byte from ID3v2.4
_FORMAT_FLAGS = 9          # where a frame says its data is not as written
_LAYER_III = 1             # as the two layer bits of a frame header say it
PRIVATE = b"PRIV"
XMP_OWNER = b"XMP\x00"
DAMAGED = "ID3 tag is truncated or damaged"

Frame = Tuple[bytes, bytes]  # (name, the whole frame as it is in the file)


def _syncsafe(number: int) -> bytes:
    """A length as four bytes of seven bits each."""
    if number >= 1 << 28:
        raise MetacrudError("metadata too large for an ID3 tag")
    return bytes((number >> shift) & 0x7F for shift in (21, 14, 7, 0))


def _from_syncsafe(four: bytes) -> int:
    """The length in four bytes of seven bits each."""
    if any(byte & 0x80 for byte in four):
        raise MetacrudError(DAMAGED)
    return (four[0] << 21) | (four[1] << 14) | (four[2] << 7) | four[3]


def _is_sound(data: bytes) -> bool:
    """Whether data begins with the header of an MPEG audio frame of layer
    III, which is what an MP3 file holds.  (Text in UTF-16 begins with two
    bytes that pass for the header of a layer I frame.)"""
    if len(data) < 4 or data[0] != 0xFF or data[1] & 0xE0 != 0xE0:
        return False
    version, layer = (data[1] >> 3) & 3, (data[1] >> 1) & 3
    bitrate, rate = data[2] >> 4, (data[2] >> 2) & 3
    return version != 1 and layer == _LAYER_III and bitrate != 15 and rate != 3


class Tag:
    """The ID3v2 tag a file begins with, taken apart."""

    def __init__(self, version: int, revision: int, frames: List[Frame], padding: bytes):
        self.version, self.revision = version, revision
        self.frames, self.padding = frames, padding

    def to_bytes(self) -> bytes:
        """The tag as it goes in the file."""
        body = b"".join(raw for _, raw in self.frames) + self.padding
        return ID3 + bytes([self.version, self.revision, 0]) + _syncsafe(len(body)) + body

    def frame(self, name: bytes, content: bytes) -> Frame:
        """A frame of this tag's version holding content."""
        if self.version >= _SYNCSAFE_FROM:
            length = _syncsafe(len(content))
        else:
            length = struct.pack(">I", len(content))
        return name, name + length + b"\x00\x00" + content

    def data(self, frame: Frame) -> bytes:
        """What a frame holds, or nothing when its flags say it is
        compressed, encrypted or otherwise not as written."""
        raw = frame[1]
        return b"" if raw[_FORMAT_FLAGS] else raw[_HEADER_SIZE:]


def _frames(body: bytes, version: int) -> Tuple[List[Frame], bytes]:
    """Return (frames, padding) of a tag's content."""
    pos, frames = 0, []
    while pos < len(body) and body[pos]:
        if pos + _HEADER_SIZE > len(body):
            raise MetacrudError(DAMAGED)
        name, length = body[pos:pos + 4], body[pos + 4:pos + 8]
        if version >= _SYNCSAFE_FROM:
            size = _from_syncsafe(length)
        else:
            size = struct.unpack(">I", length)[0]
        after = pos + _HEADER_SIZE + size
        if after > len(body):
            raise MetacrudError(DAMAGED)
        frames.append((name, body[pos:after]))
        pos = after
    return frames, body[pos:]


def split_file(data: bytes) -> Tuple[Optional[Tag], bytes]:
    """Return (the tag the file begins with or None, everything after it)."""
    if not data.startswith(ID3):
        if not _is_sound(data):
            raise MetacrudError("not an MP3 file")
        return None, data
    if len(data) < _HEADER_SIZE:
        raise MetacrudError(DAMAGED)
    version, revision, flags = data[3], data[4], data[5]
    end = _HEADER_SIZE + _from_syncsafe(data[6:_HEADER_SIZE])
    if end > len(data):
        raise MetacrudError(DAMAGED)
    if version < _FRAMES_FROM:
        return Tag(version, revision, [], data[_HEADER_SIZE:end]), data[end:]
    if flags or version > _SYNCSAFE_FROM:
        raise MetacrudError("ID3 tag is of a kind not understood")
    frames, padding = _frames(data[_HEADER_SIZE:end], version)
    return Tag(version, revision, frames, padding), data[end:]


def _find(tag: Optional[Tag]) -> Tuple[Optional[int], Optional[bytes]]:
    """Where the XMP frame is among the tag's frames, and its packet."""
    for index, frame in enumerate(tag.frames if tag else []):
        if frame[0] == PRIVATE and tag.data(frame).startswith(XMP_OWNER):
            return index, tag.data(frame)[len(XMP_OWNER):]
    return None, None


@register
class Mp3Handler(Handler):
    name = "mp3"
    description = "MP3 sound"
    extensions = (".mp3",)
    storage = "XMP packet in a 'PRIV' frame of the ID3v2 tag, and the tag's own frames"
    # Other sound files may begin with an ID3 tag too, so this is used only
    # for .mp3; and an MP3 file may have no tag, so the content is checked
    # here instead of by sniff().
    shared_signature = True
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(ID3)

    def read_bytes(self, data: bytes) -> Metadata:
        tag = split_file(data)[0]
        return filled(xmp.read_packet(_find(tag)[1]), id3text.read(tag))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        tag, sound = split_file(data)
        index, existing = _find(tag)
        held = xmp.read_packet(existing)
        packet = xmp.update_packet(existing, for_packet(md, held, id3text.read(tag)))
        if tag is None:
            tag = Tag(_NEW_VERSION, 0, [], b"")
        if tag.version < _FRAMES_FROM:
            if packet is None:
                return data
            raise MetacrudError("ID3v2.2 tag cannot hold metadata")
        before = tag.frames
        last = index is None or index == len(before) - 1
        tag.frames = [frame for at, frame in enumerate(before) if at != index]
        tag.frames = id3text.updated(tag, md)
        new = [tag.frame(PRIVATE, XMP_OWNER + packet)] if packet is not None else []
        at = len(tag.frames) if last else index
        tag.frames = tag.frames[:at] + new + tag.frames[at:]
        if tag.frames == before:
            return data
        if not tag.frames and not tag.padding:
            return sound
        return tag.to_bytes() + sound
