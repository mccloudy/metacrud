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

"""OpenDocument (text, spreadsheet, presentation, drawing): a ZIP package of XML parts.

The format keeps its metadata in one part, meta.xml:

    dc:title, dc:description, ...   standard fields, shown by LibreOffice
    meta:user-defined               custom name/value properties

Standard keys go to the standard fields.  Two of those are not what their
names suggest: the author is meta:initial-creator, and meta.xml's own
dc:creator is whoever saved the file last, so `dc:creator` is stored in the
first and the second is read as `cp:lastModifiedBy`.  `dc:subject` values are
the keywords, one meta:keyword each.  Everything else becomes a user-defined
property whose name is the full key, e.g. "qudt:hasUnit" or
"column[air_temp].qudt:hasUnit"; prefix declarations are properties named
"@prefix <name>".

Only meta.xml is rewritten (and the manifest, when the package had no
meta.xml to list); every other part is copied byte for byte.  A signed
document is not changed, since its signature covers meta.xml, and an
encrypted one is not read.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

from ..model import Metadata, Entry, MetacrudError
from ..registry import Handler, register
from .sheets import Sheet, ods_sheets
from .zippackage import (exact_in_xml, insert_before_close, named_properties, rewritten,
                         take_property)

OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
META = "urn:oasis:names:tc:opendocument:xmlns:meta:1.0"
DC = "http://purl.org/dc/elements/1.1/"

for _p, _u in (("office", OFFICE), ("meta", META), ("dc", DC),
               ("xlink", "http://www.w3.org/1999/xlink"),
               ("ooo", "http://openoffice.org/2004/office"),
               ("grddl", "http://www.w3.org/2003/g/data-view#")):
    ET.register_namespace(_p, _u)

MIMETYPE_PATH = "mimetype"
MIMETYPE_PREFIX = b"application/vnd.oasis.opendocument."
META_PATH = "meta.xml"
MANIFEST_PATH = "META-INF/manifest.xml"
SIGNATURES_PATH = "META-INF/documentsignatures.xml"
DEFAULT_VERSION = "1.2"

# How a standard field holds several values.
ONE, JOINED, REPEATED = "one", "joined", "repeated"

# model key -> (namespace, element name, how several values are held)
NATIVE_MAP: Dict[str, Tuple[str, str, str]] = {
    "dc:title": (DC, "title", ONE),
    "dc:creator": (META, "initial-creator", JOINED),
    "dc:description": (DC, "description", ONE),
    "dc:subject": (META, "keyword", REPEATED),
    "dc:language": (DC, "language", ONE),
    "dcterms:created": (META, "creation-date", ONE),
    "dcterms:modified": (DC, "date", ONE),
    "cp:lastModifiedBy": (DC, "creator", ONE),
}
_DATE_KEYS = ("dcterms:created", "dcterms:modified")
_DATE_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?$")
_USER_DEFINED = "{%s}user-defined" % META
_NAME = "{%s}name" % META
_VALUE_TYPE = "{%s}value-type" % META
_TEXT_TYPE = "string"
_VERSION = re.compile(r'\bversion="([\d.]+)"')
_MANIFEST_ROOT = re.compile(r"<([\w.\-]+):manifest\b")


def _native_ok(key: str, values: List[str]) -> bool:
    """True if these values come back from the key's standard field exactly."""
    held = NATIVE_MAP[key][2]
    if not values or (len(values) > 1 and held == ONE):
        return False
    for value in values:
        if not exact_in_xml(value):
            return False
        if held == JOINED and (";" in value or "\n" in value):
            return False
        if key in _DATE_KEYS and not _DATE_TIME.match(value):
            return False
    return True


def _parsed(xml: bytes, part: str) -> ET.Element:
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        raise MetacrudError("OpenDocument file has a damaged %s" % part)


def _encrypted(manifest: bytes) -> bool:
    """Whether the manifest says any part of the package is encrypted."""
    return any(element.tag.endswith("}encryption-data")
               for element in _parsed(manifest, MANIFEST_PATH).iter())


class _Document:
    """The parts of an OpenDocument package that say what it is and hold its metadata."""

    def __init__(self, data: bytes) -> None:
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise MetacrudError("not a valid OpenDocument file (damaged ZIP package)")
        names = self.zip.namelist()
        if MIMETYPE_PATH not in names or MANIFEST_PATH not in names:
            raise MetacrudError("not an OpenDocument file (missing mimetype or manifest)")
        mimetype = self.zip.read(MIMETYPE_PATH)
        if not mimetype.startswith(MIMETYPE_PREFIX):
            raise MetacrudError("not an OpenDocument file (unexpected mimetype)")
        # A spreadsheet or a spreadsheet template.
        self.is_spreadsheet = mimetype[len(MIMETYPE_PREFIX):].startswith(b"spreadsheet")
        self.manifest = self.zip.read(MANIFEST_PATH)
        if _encrypted(self.manifest):
            raise MetacrudError("OpenDocument file is encrypted")
        self.signed = SIGNATURES_PATH in names
        self.meta_xml = self.zip.read(META_PATH) if META_PATH in names else None

    def properties(self) -> Optional[ET.Element]:
        """The office:meta element, which holds every field, or None if there is none."""
        if self.meta_xml is None:
            return None
        return _parsed(self.meta_xml, META_PATH).find("{%s}meta" % OFFICE)

    def version(self) -> str:
        """The OpenDocument version the package says it follows."""
        stated = _VERSION.search(self.manifest.decode("utf-8", "replace"))
        return stated.group(1) if stated else DEFAULT_VERSION

    def manifest_listing_meta(self) -> bytes:
        """The manifest with meta.xml added to the parts it lists."""
        root = _MANIFEST_ROOT.search(self.manifest.decode("utf-8", "replace"))
        if root is None:
            raise MetacrudError("OpenDocument file has an unexpected manifest layout")
        prefix = root.group(1)
        return insert_before_close(
            self.manifest, "manifest",
            '<@file-entry %s:full-path="%s" %s:media-type="text/xml"/>'
            % (prefix, META_PATH, prefix))


def _read_native(properties: ET.Element) -> List[Entry]:
    """The entries held in the standard fields."""
    entries: List[Entry] = []
    for key, (namespace, local, held) in NATIVE_MAP.items():
        for element in properties.findall("{%s}%s" % (namespace, local)):
            text = element.text or ""
            if not text.strip():
                continue
            values = [part.strip() for part in text.split(";")] if held == JOINED else [text]
            entries.extend(Entry(None, key, value) for value in values if value)
    return entries


def _is_text(user_defined: ET.Element) -> bool:
    """Whether a user-defined property holds text, the only kind metacrud writes."""
    return user_defined.get(_VALUE_TYPE, _TEXT_TYPE) == _TEXT_TYPE


def _read_user_defined(properties: ET.Element
                       ) -> Tuple[List[Entry], Dict[str, str], List[ET.Element]]:
    """Return (entries, prefixes, the user-defined properties of other software)."""
    entries: List[Entry] = []
    prefixes: Dict[str, str] = {}
    foreign: List[ET.Element] = []
    for element in properties.findall(_USER_DEFINED):
        ours = _is_text(element) and take_property(
            element.get(_NAME, ""), element.text or "", entries, prefixes)
        if not ours:
            foreign.append(element)
    return entries, prefixes, foreign


def _set_native(properties: ET.Element, native: Dict[str, List[str]]) -> None:
    """Make the standard fields hold these values and no others."""
    for key, (namespace, local, held) in NATIVE_MAP.items():
        tag = "{%s}%s" % (namespace, local)
        values = native.get(key, [])
        texts = ["; ".join(values)] if held == JOINED and values else values
        elements = properties.findall(tag)
        for element in elements[len(texts):]:
            properties.remove(element)
        for number, text in enumerate(texts):
            element = elements[number] if number < len(elements) else ET.SubElement(properties, tag)
            element.text = text


def _set_user_defined(properties: ET.Element, wanted: List[Tuple[str, str]]) -> None:
    """Replace metacrud's user-defined properties, leaving those of other software."""
    _, _, foreign = _read_user_defined(properties)
    for element in properties.findall(_USER_DEFINED):
        if element not in foreign:
            properties.remove(element)
    for name, value in wanted:
        element = ET.SubElement(properties, _USER_DEFINED, {_NAME: name, _VALUE_TYPE: _TEXT_TYPE})
        element.text = value


def _serialized(root: ET.Element) -> bytes:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            + ET.tostring(root, encoding="unicode")).encode("utf-8")


@register
class OdfHandler(Handler):
    name = "odf"
    description = "OpenDocument (LibreOffice) documents"
    extensions = (".odt", ".ods", ".odp", ".odg", ".ott", ".ots", ".otp", ".otg")
    storage = "meta.xml inside the package"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"PK\x03\x04")

    def read_bytes(self, data: bytes) -> Metadata:
        properties = _Document(data).properties()
        md = Metadata()
        if properties is None:
            return md
        md.entries.extend(_read_native(properties))
        entries, prefixes, foreign = _read_user_defined(properties)
        md.entries.extend(entries)
        md.prefixes.update(prefixes)
        md.opaque = [element.get(_NAME, "") for element in foreign]
        return md

    def sheets(self, data: bytes) -> Optional[List[Sheet]]:
        document = _Document(data)
        return ods_sheets(document.zip) if document.is_spreadsheet else None

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        document = _Document(data)
        if document.signed:
            raise MetacrudError("OpenDocument file is signed")
        if document.meta_xml is None and not md.entries and not md.prefixes:
            return data
        new_meta = _serialized(self._with_metadata(document, md))
        if document.meta_xml is None:
            return rewritten(document.zip, {MANIFEST_PATH: document.manifest_listing_meta()},
                             [(META_PATH, new_meta)])
        if new_meta == document.meta_xml:
            return data
        return rewritten(document.zip, {META_PATH: new_meta}, [])

    def _with_metadata(self, document: _Document, md: Metadata) -> ET.Element:
        """The root of meta.xml, as it is or new, holding md."""
        if document.meta_xml is None:
            root = ET.Element("{%s}document-meta" % OFFICE,
                              {"{%s}version" % OFFICE: document.version()})
        else:
            root = _parsed(document.meta_xml, META_PATH)
        properties = root.find("{%s}meta" % OFFICE)
        if properties is None:
            properties = ET.SubElement(root, "{%s}meta" % OFFICE)
        grouped: Dict[str, List[str]] = {}
        for entry in md.entries:
            if entry.scope is None and entry.key in NATIVE_MAP:
                grouped.setdefault(entry.key, []).append(entry.value)
        native = {key: values for key, values in grouped.items() if _native_ok(key, values)}
        others = [entry for entry in md.entries
                  if not (entry.scope is None and entry.key in native)]
        prefixes = md.used_prefixes() if (md.entries or md.prefixes) else {}
        _set_native(properties, native)
        _set_user_defined(properties, named_properties(others, prefixes))
        return root
