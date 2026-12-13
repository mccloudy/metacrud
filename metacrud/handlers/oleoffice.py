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

"""Word, Excel and PowerPoint files of the older kind (.doc, .xls, .ppt).

These are compound files (`cfb`) that keep document properties in two
property streams (`oleprops`), the forerunners of the two property parts of
the newer formats, and the keys go to the same places:

    SummaryInformation           title, author, keywords, comments, last
                                 author, revision, created, modified
    DocumentSummaryInformation   category, and in its section of named
                                 (custom) properties every other key, named
                                 by the full key, with the prefixes as
                                 "@prefix <name>"

A standard field is used only when the value comes back from it exactly;
otherwise the key is a custom property.  Properties other software keeps in
either stream stay as they are.

A stream that is changed is written in sectors of its own, filled out to a
multiple of 4096 bytes as Word writes it; the rest of the file is not
touched.  Clearing does not give back the original bytes: the properties do
go, the stream stays where it was moved to.
"""
from __future__ import annotations

import datetime
import re
import struct
from typing import Dict, List, Optional, Tuple

from ..model import Metadata, Entry, MetacrudError
from ..registry import Handler, register
from .cfb import MINI_CUTOFF, SIGNATURE, CompoundFile
from .oleprops import (CODE_PAGE, DICTIONARY, UTF8, PropertyStream, Section, code_page_value,
                       fits, free_ids, text_of, text_value, time_of, time_value)
from .zippackage import exact_in_xml, named_properties, take_property

SUMMARY = "\x05SummaryInformation"
DOCUMENT = "\x05DocumentSummaryInformation"
SUMMARY_ID = bytes.fromhex("E0859FF2F94F6810AB9108002B27B3D9")
DOCUMENT_ID = bytes.fromhex("02D5CDD59C2E1B10939708002B2CF9AE")
CUSTOM_ID = bytes.fromhex("05D5CDD59C2E1B10939708002B2CF9AE")
# What says which program a compound file belongs to.
_MAIN_STREAMS = ("WordDocument", "Workbook", "Book", "PowerPoint Document")
_SIGNATURES = ("_signatures", "_xmlsignatures")
_ENCRYPTED_PACKAGE = "EncryptedPackage"
_PROTECTED_SLIDES = bytes.fromhex("DFC4D1F3")
_STEP = 4096

TEXT, TIME = "text", "time"
# model key -> (stream, section, property id, kind, several values joined with "; ")
FIELDS: Dict[str, Tuple[str, bytes, int, str, bool]] = {
    "dc:title": (SUMMARY, SUMMARY_ID, 2, TEXT, False),
    "dc:creator": (SUMMARY, SUMMARY_ID, 4, TEXT, True),
    "dc:subject": (SUMMARY, SUMMARY_ID, 5, TEXT, True),          # Office "Tags"
    "dc:description": (SUMMARY, SUMMARY_ID, 6, TEXT, False),
    "cp:lastModifiedBy": (SUMMARY, SUMMARY_ID, 8, TEXT, False),
    "cp:revision": (SUMMARY, SUMMARY_ID, 9, TEXT, False),
    "dcterms:created": (SUMMARY, SUMMARY_ID, 12, TIME, False),
    "dcterms:modified": (SUMMARY, SUMMARY_ID, 13, TIME, False),
    "cp:category": (DOCUMENT, DOCUMENT_ID, 2, TEXT, False),
}
_EPOCH = datetime.datetime(1601, 1, 1)
_TICKS = 10_000_000
_STAMP = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d{0,6}[1-9]))?Z$")
NOT_OFFICE = "not a Word, Excel or PowerPoint file"
PROTECTED = "password-protected Office files are not supported"
SIGNED = "signed Office files cannot be changed"
NO_PROPERTIES = "Office file has no document properties to change"


def _ticks(stamp: str) -> Optional[int]:
    """The time a stamp names, in 100-nanosecond steps since 1601; None for
    a stamp that would not come back exactly as it is written."""
    match = _STAMP.match(stamp)
    if match is None:
        return None
    try:
        moment = datetime.datetime(*[int(part) for part in match.groups()[:6]])
    except ValueError:
        return None
    if moment < _EPOCH:
        return None
    whole = (moment - _EPOCH) // datetime.timedelta(seconds=1)
    return whole * _TICKS + int((match.group(7) or "").ljust(7, "0"))


def _stamp(ticks: int) -> Optional[str]:
    """The stamp for a time in 100-nanosecond steps since 1601."""
    try:
        moment = _EPOCH + datetime.timedelta(seconds=ticks // _TICKS)
    except OverflowError:
        return None
    fraction = ("%07d" % (ticks % _TICKS)).rstrip("0")
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + ("." + fraction if fraction else "") + "Z"


def _fits_field(key: str, values: List[str], code_page: int) -> bool:
    """Whether these values come back from the key's standard field exactly."""
    kind, several = FIELDS[key][3], FIELDS[key][4]
    if not values or (len(values) > 1 and not several):
        return False
    for value in values:
        if not exact_in_xml(value) or (several and (";" in value or "\n" in value)):
            return False
        if kind == TIME and _ticks(value) in (None, 0):
            return False
        if kind == TEXT and not fits(value, code_page):
            return False
    return True


class _Document:
    """An older Office file: its compound file and its two property streams."""

    def __init__(self, data: bytes) -> None:
        self.file = CompoundFile(data)
        names = self.file.names()
        if _ENCRYPTED_PACKAGE in names or self._protected():
            raise MetacrudError(PROTECTED)
        if not any(name in names for name in _MAIN_STREAMS):
            raise MetacrudError(NOT_OFFICE)
        self.signed = any(name in names for name in _SIGNATURES)
        self.streams: Dict[str, Optional[PropertyStream]] = {}
        for name in (SUMMARY, DOCUMENT):
            raw = self.file.stream(name)
            self.streams[name] = None if raw is None else PropertyStream(raw)

    def _protected(self) -> bool:
        """Whether the document's content is encrypted with a password."""
        word = self.file.stream("WordDocument")
        if word is not None and len(word) > 11 and struct.unpack("<H", word[10:12])[0] & 0x100:
            return True
        slides = self.file.stream("Current User")
        if slides is not None and slides[12:16] == _PROTECTED_SLIDES:
            return True
        book = self.file.stream("Workbook") or self.file.stream("Book")
        return book is not None and _has_password_record(book)

    def section(self, stream: str, format_id: bytes) -> Optional[Section]:
        held = self.streams[stream]
        return None if held is None else held.section(format_id)

    # -- reading ------------------------------------------------------------
    def metadata(self) -> Metadata:
        md = Metadata()
        for key in FIELDS:
            md.entries.extend(Entry(None, key, value) for value in self._field(key))
        custom = self.section(DOCUMENT, CUSTOM_ID)
        if custom is not None:
            names = custom.names()
            for number, name in names.items():
                value = custom.text(number)
                if value is None or not take_property(name, value, md.entries, md.prefixes):
                    md.opaque.append(name)
        return md

    def _field(self, key: str) -> List[str]:
        """The values in a key's standard field."""
        stream, format_id, number, kind, several = FIELDS[key]
        section = self.section(stream, format_id)
        raw = None if section is None else section.properties.get(number)
        if raw is None:
            return []
        if kind == TIME:
            ticks = time_of(raw)
            stamp = _stamp(ticks) if ticks else None
            return [stamp] if stamp else []
        text = text_of(raw, section.code_page)
        if text is None or not text.strip():
            return []
        if several:
            return [part.strip() for part in text.split(";") if part.strip()]
        return [text]

    # -- writing ------------------------------------------------------------
    def with_metadata(self, md: Metadata) -> bytes:
        """The file holding md."""
        if self.signed:
            raise MetacrudError(SIGNED)
        if None in self.streams.values():
            raise MetacrudError(NO_PROPERTIES)
        grouped: Dict[str, List[str]] = {}
        for entry in md.entries:
            if entry.scope is None and entry.key in FIELDS:
                grouped.setdefault(entry.key, []).append(entry.value)
        fields = {key: values for key, values in grouped.items()
                  if _fits_field(key, values, self._code_page(key))}
        others = [entry for entry in md.entries
                  if not (entry.scope is None and entry.key in fields)]
        self._set_fields(fields)
        prefixes = md.used_prefixes() if (md.entries or md.prefixes) else {}
        self._set_custom(named_properties(others, prefixes))
        data = self.file.data
        for name in (SUMMARY, DOCUMENT):
            content = self.streams[name].serialized()
            if content != self.file.stream(name)[:len(content)]:
                content = content.ljust(max(MINI_CUTOFF, -(-len(content) // _STEP) * _STEP),
                                        b"\x00")
                data = CompoundFile(data).with_stream(name, content)
        return data

    def _code_page(self, key: str) -> int:
        section = self.section(FIELDS[key][0], FIELDS[key][1])
        return UTF8 if section is None else section.code_page

    def _set_fields(self, fields: Dict[str, List[str]]) -> None:
        """Make the standard fields hold these values and no others."""
        for key, (stream, format_id, number, kind, _) in FIELDS.items():
            section = self.section(stream, format_id)
            values = fields.get(key)
            if section is None:
                if not values:
                    continue
                section = Section(format_id, {CODE_PAGE: code_page_value(UTF8)})
                self.streams[stream].replace(section)
            if not values:
                section.properties.pop(number, None)
            elif kind == TIME:
                section.properties[number] = time_value(_ticks(values[0]))
            elif values != self._field(key):
                section.properties[number] = text_value("; ".join(values), section.code_page)

    def _set_custom(self, wanted: List[Tuple[str, str]]) -> None:
        """Make the named properties that are metacrud's hold these, leaving
        those of other software."""
        section = self.section(DOCUMENT, CUSTOM_ID)
        if section is None:
            if not wanted:
                return
            section = Section(CUSTOM_ID, {DICTIONARY: b"\x00" * 4,
                                          CODE_PAGE: code_page_value(UTF8)})
        names = section.names()
        kept = {number: name for number, name in names.items() if not self._is_ours(
            name, section.text(number))}
        for number in set(names) - set(kept):
            del section.properties[number]
        texts = [text for pair in wanted for text in pair]
        if not all(fits(text, section.code_page) for text in texts):
            section = section.in_utf8()
        for number, (name, value) in zip(free_ids(list(section.properties)), wanted):
            kept[number] = name
            section.properties[number] = text_value(value, section.code_page)
        if kept != names or DICTIONARY not in section.properties:
            section.set_names(kept)
        self.streams[DOCUMENT].replace(section)

    def _is_ours(self, name: str, value: Optional[str]) -> bool:
        """Whether a named property is one metacrud keeps an entry or prefix in."""
        return value is not None and take_property(name, value, [], {})


def _has_password_record(book: bytes) -> bool:
    """Whether a workbook's first records include the one that says its
    content is encrypted (FILEPASS)."""
    pos = 0
    for _ in range(64):
        if pos + 4 > len(book):
            return False
        kind, length = struct.unpack("<HH", book[pos:pos + 4])
        if kind == 0x002F:
            return True
        if kind == 0x000A:
            return False
        pos += 4 + length
    return False


@register
class OleOfficeHandler(Handler):
    name = "ole-office"
    description = "Word, Excel and PowerPoint, older formats"
    extensions = (".doc", ".dot", ".xls", ".xlt", ".ppt", ".pps", ".pot")
    storage = "the SummaryInformation and DocumentSummaryInformation property streams"
    binary = True
    # Installers, mail messages and other files are compound files too.
    shared_signature = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(SIGNATURE)

    def read_bytes(self, data: bytes) -> Metadata:
        return _Document(data).metadata()

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        document = _Document(data)
        if document.metadata() == md and not _prefixes_differ(document, md):
            return data
        return document.with_metadata(md)


def _prefixes_differ(document: _Document, md: Metadata) -> bool:
    """Whether md declares other prefixes than the file holds."""
    wanted = md.used_prefixes() if (md.entries or md.prefixes) else {}
    return document.metadata().prefixes != wanted
