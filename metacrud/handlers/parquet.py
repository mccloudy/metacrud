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

"""Parquet files: the entries are key-value pairs of the footer.

A Parquet file ends with its footer: a description of the file (the columns,
the row groups and where each is), then the footer's length and `PAR1`.  The
footer has a list of key-value pairs for whoever wrote the file to use;
pandas and Arrow keep theirs there (`pandas`, `ARROW:schema`), and show the
others as the file's metadata.

    any key                 a pair named by the key in full: dc:title,
                            column[depth].qudt:hasUnit
    the prefixes in use     the pair metacrud:prefixes

A key with several values has them one to a line.  Pairs metacrud did not
write stay as they are.

Only the footer is written again, with that one list changed; every other
field of it is passed through as it is, and everything before the footer is
copied byte for byte.  The footer is the last thing in the file and nothing
points into it, so no offset changes.  A file whose footer is encrypted
(`PARE`) is refused.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Optional, Tuple

from ..model import Entry, MetacrudError, Metadata, format_key
from ..registry import Handler, register
from .nativeattrs import (PREFIXES_NAME, PREFIXES_NAMES, change_notes, grouped, key_named,
                          placed, prefixes_in, prefixes_text, taken_in, text_of, values_of)
from .thriftcompact import (BINARY, LIST, STOP, STRUCT, Field, Reader, binary, field_header,
                            list_header, structure)

MAGIC = b"PAR1"
ENCRYPTED_MAGIC = b"PARE"
_TAIL = 8                   # the footer's length and the closing magic
_KEY_VALUES = 5             # the footer's field that is the list of pairs
_KEY, _VALUE = 1, 2         # the fields of a pair

NOT_PARQUET = "not a Parquet file"
DAMAGED = "Parquet file is truncated or damaged"
ENCRYPTED = "Parquet footer is encrypted"


class _Pair:
    """One key-value pair of the footer: its key and value as text, None for
    one that is not text or is not there, and the bytes that are all of it."""

    def __init__(self, key: Optional[str], value: Optional[str], raw: bytes) -> None:
        self.key, self.value, self.raw = key, value, raw

    def text(self) -> Optional[str]:
        """The value, or None for a pair metacrud cannot keep exactly."""
        return self.value if self.key is not None else None


def _text(content: Optional[bytes]) -> Optional[str]:
    if content is None:
        return None
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _pair(key: str, value: str) -> _Pair:
    """A pair as it is written."""
    raw = field_header(_KEY, BINARY, 0) + binary(key.encode("utf-8")) \
        + field_header(_VALUE, BINARY, _KEY) + binary(value.encode("utf-8")) + bytes([STOP])
    return _Pair(key, value, raw)


class _Footer:
    """The footer of a Parquet file: where it begins, its fields, and its
    key-value pairs."""

    def __init__(self, data: bytes) -> None:
        if len(data) < len(MAGIC) + _TAIL or not data.startswith(MAGIC):
            raise MetacrudError(NOT_PARQUET)
        if data.endswith(ENCRYPTED_MAGIC):
            raise MetacrudError(ENCRYPTED)
        length = struct.unpack("<I", data[-_TAIL:-len(MAGIC)])[0]
        self.start = len(data) - _TAIL - length
        if not data.endswith(MAGIC) or self.start < len(MAGIC):
            raise MetacrudError(DAMAGED)
        try:
            reader = Reader(data[self.start:len(data) - _TAIL])
            self.fields = reader.fields()
            if reader.pos != length:
                raise MetacrudError(DAMAGED)
            self.pairs = self._pairs()
        except MetacrudError:
            raise MetacrudError(DAMAGED)

    def _pairs(self) -> List[_Pair]:
        held = [field for field in self.fields if field.number == _KEY_VALUES]
        if not held:
            return []
        if len(held) > 1 or held[0].kind != LIST:
            raise MetacrudError(DAMAGED)
        reader = Reader(held[0].value)
        length, kind = reader.list_header()
        if length and kind != STRUCT:
            raise MetacrudError(DAMAGED)
        return [self._read_pair(reader) for _ in range(length)]

    def _read_pair(self, reader: Reader) -> _Pair:
        start = reader.pos
        contents: Dict[int, bytes] = {}
        for field in reader.fields():
            if field.kind == BINARY:
                contents[field.number] = Reader(field.value).binary()
        return _Pair(_text(contents.get(_KEY)), _text(contents.get(_VALUE)),
                     reader.data[start:reader.pos])

    def with_pairs(self, pairs: List[_Pair]) -> bytes:
        """The footer's bytes with these pairs for its list, which is left
        out when there are none."""
        fields = [field for field in self.fields if field.number != _KEY_VALUES]
        if pairs:
            value = list_header(len(pairs), STRUCT) + b"".join(pair.raw for pair in pairs)
            held = [field for field in self.fields if field.number == _KEY_VALUES]
            header = held[0].header if held else b""
            after = held[0].after if held else 0
            later = [index for index, field in enumerate(fields) if field.number > _KEY_VALUES]
            at = later[0] if later else len(fields)
            fields.insert(at, Field(_KEY_VALUES, LIST, header, value, after))
        return structure(fields)


def _declared(pairs: List[_Pair]) -> Dict[str, str]:
    """The prefixes the file declares, in the pair that lists them."""
    for pair in pairs:
        if pair.key in PREFIXES_NAMES and pair.text() is not None:
            return prefixes_in(pair.text() or "")
    return {}


def _ours(pairs: List[_Pair]) -> List[str]:
    """The keys of the pairs metacrud reads entries or prefixes from."""
    declared = _declared(pairs)
    return [pair.key for pair in pairs if pair.key is not None and pair.text() is not None
            and (pair.key in PREFIXES_NAMES or key_named(pair.key, declared) is not None)]


def _wanted(md: Metadata) -> Dict[str, str]:
    """The pairs a file is to have for some metadata, by key."""
    wanted = {}
    for scope, key, values in grouped(md.entries):
        wanted[format_key(scope, key)] = text_of(values)
    prefixes = md.used_prefixes()
    if prefixes:
        wanted[PREFIXES_NAME] = prefixes_text(prefixes)
    return wanted


def _named(footer: _Footer) -> List[Tuple[str, Optional[str]]]:
    """The pairs of a footer, each as its key and its text."""
    return [(pair.key or "", pair.text()) for pair in footer.pairs]


@register
class ParquetHandler(Handler):
    name = "parquet"
    description = "Parquet"
    extensions = (".parquet",)
    storage = "key-value metadata of the footer"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(MAGIC)

    def read_bytes(self, data: bytes) -> Metadata:
        footer = _Footer(data)
        md = Metadata()
        declared = _declared(footer.pairs)
        ours = _ours(footer.pairs)
        for pair in footer.pairs:
            found = key_named(pair.key, declared) if pair.key in ours else None
            if found is not None:
                md.entries.extend(Entry(found[0], found[1], value)
                                  for value in values_of(pair.text() or ""))
            elif pair.key not in ours:
                md.opaque.append(pair.key if pair.key is not None else "(a key that is not text)")
        md.prefixes.update(declared)
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        footer = _Footer(data)
        wanted = _wanted(md)
        names = _named(footer)
        pairs: List[_Pair] = []
        for index, name, text in placed(names, _ours(footer.pairs), wanted):
            pairs.append(footer.pairs[index] if text is None and index is not None
                         else _pair(name, text or ""))
        if [pair.raw for pair in pairs] == [pair.raw for pair in footer.pairs]:
            return data
        new = footer.with_pairs(pairs)
        return data[:footer.start] + new + struct.pack("<I", len(new)) + MAGIC

    def taken_in(self, data: bytes, md: Metadata) -> List[Entry]:
        return taken_in(_named(_Footer(data)), md)

    def write_notes(self, old: bytes, new: bytes) -> List[str]:
        return change_notes(_named(_Footer(old)), _named(_Footer(new)))
