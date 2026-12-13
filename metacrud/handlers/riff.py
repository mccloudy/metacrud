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
replaces it where it is, and corrects the length in the header.

They also have tags of their own that players show, in a 'LIST' chunk of
type 'INFO': one small chunk for each, its text ended by a zero byte.

    dc:title        INAM
    dc:creator      IART
    dc:description  ICMT
    dc:rights       ICOP
    dc:date         ICRD

Each holds one value, and is kept in step with the packet on every write; a
key with several values has no tag.  When other software has set a tag and
the packet has nothing for its key, the tag's value is shown; the packet
wins when both speak.  Tags of other names stay as they are.  RIFF names
no encoding for the text, and programs disagree about it, so a tag is
written only for a value in ASCII, which they all read alike; another's
tag is read as UTF-8 when it is that, else as Latin-1.

No chunk the file's own tables may point at is moved.  A list that has
chunks after it (the sound, the frames) is never resized: a tag it lacks
goes in a second list at the end of the file, and when one of its own tags
has to change, the list is blanked into a 'JUNK' chunk of the same size and
what it held goes in the list at the end.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Optional, Tuple

from ..model import Metadata, MetacrudError
from ..registry import Handler
from .. import xmp
from .nativetags import Tags, clean, filled, for_packet, one_value

RIFF = b"RIFF"
HEADER_SIZE = 12          # 'RIFF', the length, the form type
CHUNK_HEADER = 8          # the code and the length
XMP_CHUNK = b"_PMX"
LIST = b"LIST"
INFO = b"INFO"
JUNK = b"JUNK"
INFO_NAMES = {
    "dc:title": b"INAM", "dc:creator": b"IART", "dc:description": b"ICMT",
    "dc:rights": b"ICOP", "dc:date": b"ICRD",
}
_INFO_KEYS = {name: key for key, name in INFO_NAMES.items()}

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
    damaged = MetacrudError("%s is truncated or damaged" % name)
    if not is_form(data, form):
        raise MetacrudError("not a %s file" % name)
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


def _is_info(chunk: Chunk) -> bool:
    """Whether a chunk is a list of the file's own tags."""
    return chunk[0] == LIST and payload(chunk)[:4] == INFO


def _tags(chunk: Chunk) -> Optional[List[Chunk]]:
    """The small chunks in a list of tags, or None when it is damaged."""
    body, pos, tags = payload(chunk)[4:], 0, []
    while pos < len(body):
        if pos + CHUNK_HEADER > len(body):
            return None
        code, length = struct.unpack("<4sI", body[pos:pos + CHUNK_HEADER])
        after = pos + CHUNK_HEADER + length + (length & 1)
        if after > len(body) + 1:
            return None
        tags.append((code, body[pos:after]))
        pos = after
    return tags


def _text(tag: Chunk) -> Optional[str]:
    """The text of a tag, or None when it is not something an entry can hold."""
    raw = payload(tag).rstrip(b"\x00")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return text if clean([text]) else None


def _texts(tags: List[Chunk]) -> Dict[bytes, Optional[str]]:
    """The text of each tag that holds a key, by name, the first of a name."""
    texts: Dict[bytes, Optional[str]] = {}
    for tag in tags:
        if tag[0] in _INFO_KEYS and tag[0] not in texts:
            texts[tag[0]] = _text(tag)
    return texts


def read_info(chunks: List[Chunk]) -> Tags:
    """The values the file's own tags hold, by key."""
    texts: Dict[bytes, Optional[str]] = {}
    for chunk in chunks:
        if _is_info(chunk):
            texts = {**_texts(_tags(chunk) or []), **texts}
    return {key: [texts[name]] for key, name in INFO_NAMES.items() if texts.get(name) is not None}


def _for_tag(value: Optional[str]) -> Optional[str]:
    """The value as a tag can hold it: None unless it is ASCII."""
    return value if value is not None and value.isascii() else None


def _with_tag(tags: List[Chunk], name: bytes, wanted: Optional[str]) -> List[Chunk]:
    """tags with the one of this name holding the text wanted, or gone
    when none is."""
    held = [index for index, tag in enumerate(tags) if tag[0] == name]
    current = _text(tags[held[0]]) if held else None
    if current == wanted:
        return tags
    new = [build_chunk(name, wanted.encode("ascii") + b"\x00")] if wanted is not None else []
    at = held[0] if held else len(tags)
    kept = [tag for index, tag in enumerate(tags) if index not in held]
    return kept[:at] + new + kept[at:]


def _appended(chunks: List[Chunk], new: List[Chunk]) -> List[Chunk]:
    """chunks with new ones after them, the last of them padded if its
    padding byte was left out."""
    if not new:
        return chunks
    return chunks[:-1] + [_padded(chunks[-1])] + new


def _blank(chunk: Chunk) -> Chunk:
    """A 'JUNK' chunk of zero bytes, the size of this one."""
    raw = chunk[1]
    return JUNK, JUNK + raw[4:CHUNK_HEADER] + bytes(len(raw) - CHUNK_HEADER)


def with_info(chunks: List[Chunk], md: Metadata) -> List[Chunk]:
    """chunks with the file's own tags carrying md.

    A list that has chunks after it is never resized.  It stays while
    its tags say what md does; a tag it lacks goes in a list at the end.
    When one of its tags is to change, the list is blanked and what it
    held goes in the list at the end.
    """
    wanted = {name: _for_tag(one_value(md, key)) for key, name in INFO_NAMES.items()}
    at_end = _is_info(chunks[-1])
    end = _tags(chunks[-1]) if at_end else []
    if end is None:
        return chunks
    out, moved, settled = [], [], set()
    for chunk in chunks[:-1] if at_end else chunks:
        tags = _tags(chunk) if _is_info(chunk) else None
        texts = _texts(tags or [])
        if tags is not None and any(texts[name] != wanted[name] for name in texts):
            out.append(_blank(chunk))
            moved.extend(tags)
        else:
            out.append(chunk)
            settled.update(texts)
    new = moved + end
    for name in INFO_NAMES.values():
        if name not in settled:
            new = _with_tag(new, name, wanted[name])
    if new == end and not moved:
        return chunks
    listed = [build_chunk(LIST, INFO + b"".join(raw for _, raw in new))] if new else []
    return _appended(out, listed)


class XmpChunkHandler(Handler):
    """A RIFF format that keeps its XMP packet in a top-level '_PMX' chunk.

    A subclass names its form type, says what messages call the format, and
    may refuse what follows the container.
    """

    form = b""
    label = ""
    binary = True
    storage = "XMP packet in a '_PMX' chunk, and the file's own 'INFO' tags"
    form_kind = "xmp"

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return is_form(head, cls.form)

    def check_rest(self, rest: bytes) -> None:
        """Raise MetacrudError when what follows the container cannot stay
        where it is while the container grows."""

    def _chunks(self, data: bytes) -> Tuple[List[Chunk], bytes]:
        return parse_chunks(data, self.form, self.label, unpadded_end=True)

    def read_bytes(self, data: bytes) -> Metadata:
        chunks, _ = self._chunks(data)
        return filled(xmp.read_packet(find(chunks, XMP_CHUNK)[1]), read_info(chunks))

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        chunks, rest = self._chunks(data)
        index, existing = find(chunks, XMP_CHUNK)
        held = xmp.read_packet(existing)
        packet = xmp.update_packet(existing, for_packet(md, held, read_info(chunks)))
        last = index is None or index == len(chunks) - 1
        others = with_info([chunk for at, chunk in enumerate(chunks) if at != index], md)
        new = [build_chunk(XMP_CHUNK, packet)] if packet is not None else []
        if last:
            after = _appended(others, new)
        else:
            after = others[:index] + new + others[index:]
        if after == chunks:
            return data
        self.check_rest(rest)
        return assemble(self.form, after, rest)
