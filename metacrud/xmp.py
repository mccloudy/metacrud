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

"""Read and write XMP packets (ISO 16684-1) using only the standard library.

An existing packet is edited in place as an XML tree, so properties written by
other software (camera data, Adobe structures) are preserved untouched.

Mapping between the key-value model and XMP:

    dc:title, dc:description, dc:rights       rdf:Alt with one x-default item
    dc:creator, dc:date                        rdf:Seq
    dc:subject and other known list keys       rdf:Bag
    any other key, one value                   simple text property
    any other key, several values              rdf:Bag
    scoped keys (column[x].key = v)            in one of two forms (see below)
    prefix declarations                        xmlns declarations

A packet keeps what differs between people and machines in one of two
forms, and both are always read:

    plain   For people and simple parsers.  A scoped key is a line,
            "column[x].key = value", in the rdf:Bag metacrud:scoped, and a
            value that names a term (unit:M) is that text.
    rdf     For RDF readers.  A scoped key is a statement about one part of
            the file, stored as `nested` lays down: a column is a structure
            in the rdf:Seq of csvw:column inside csvw:tableSchema, a sheet
            a structure in the rdf:Bag of csvw:table with a table schema
            of its own, any other part a structure in the rdf:Bag of
            metacrud:part.  A value that
            names a term is a link to it (rdf:resource), on a part and on the
            file itself.

The plain form can always be turned into the other, because the packet
carries what that takes: a prefix that no element's name carries (one used
only in values or in the lines) is listed, "prefix = address", in the
rdf:Bag metacrud:prefixes.  Other software that rewrites a packet drops the
xmlns declaration of such a prefix and keeps that list.

XMP is narrower than RDF in three ways, which is why the rdf form differs
from what `metacrud export` writes: it has no RDF lists, so the columns are an
rdf:Seq; a structure holds a property once, so several values of one key are
an rdf:Bag; and a link is written by its full address, a prefixed name being
text to XMP.  A value is written as a link only when reading the link gives
the same value back.  In the rdf form an entry whose key is the one that
names its part (column[x].csvw:name) is still a line in metacrud:scoped.

A packet too large for its place in a file (one JPEG segment) is divided by
`partition` into a standard packet and an extended part, as the XMP
specification lays down for JPEG (Part 3, "Extended XMP in JPEG"); `absorb`
puts the two together again.
"""
from __future__ import annotations

import hashlib
import io
import operator
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, NamedTuple, Optional, Tuple

from .model import (
    Metadata, Entry, MetacrudError, FM_NS, FM_PREFIX, FORMER_LOCAL_NS, FORMER_NS, LEGACY_NS,
    LOCAL_NS, KNOWN_PREFIXES, STORED_FORMS,
    Scope,
    format_line, parse_line, parse_key,
)
from .nested import (
    COLUMN, CSVW_NS, CSVW_PREFIX, COLUMNS, PARTS, PART_NS, RDFS_NS, RDFS_PREFIX, SHEET,
    TABLE_SCHEMA, TABLES, Part, about_a_sheet, address_of, nests, part_from, part_tree,
    value_of,
)

RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
X_NS = "adobe:ns:meta/"
XML_NS = "http://www.w3.org/XML/1998/namespace"
NOTE_NS = "http://ns.adobe.com/xmp/note/"
NOTE_PREFIX = "xmpNote"

PACKET_BEGIN = '<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>'
PACKET_END = '<?xpacket end="w"?>'

LANG_ALT = {"dc:title", "dc:description", "dc:rights", "xmpRights:UsageTerms"}
SEQ = {"dc:creator", "dc:date"}
BAG = {
    "dc:subject", "dc:contributor", "dc:publisher", "dc:language", "dc:relation",
    "dc:type", "xmpRights:Owner",
}
# What the XMP specification says these properties hold: a date in one
# of its forms (a year, a month, a day, or a day and time), and one value.
DATES = {"dc:date", "xmp:CreateDate", "xmp:ModifyDate", "xmp:MetadataDate"}
ONE_VALUE = {
    "dc:identifier", "dc:format", "dc:source", "dc:coverage",
    "xmp:CreateDate", "xmp:ModifyDate", "xmp:MetadataDate",
}
_DATE = re.compile(
    r"\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?)?)?$")
NOT_A_DATE = "%r is not an XMP date"
SEVERAL = "XMP holds one value here"
SCOPED_KEY = "%s:scoped" % FM_PREFIX
PREFIXES_KEY = "%s:prefixes" % FM_PREFIX
# The properties of metacrud's own that are lists of text lines.
_LINE_LISTS = (SCOPED_KEY, PREFIXES_KEY)
# The forms a packet keeps scoped keys and term values in, the usual first.
PLAIN, RDF = FORMS = STORED_FORMS["xmp"]
# The properties that hold the descriptions of a file's parts.
_SCHEMA_TAG = "{%s}%s" % (CSVW_NS, TABLE_SCHEMA.split(":")[1])
_COLUMNS_TAG = "{%s}%s" % (CSVW_NS, COLUMNS.split(":")[1])
_PARTS_TAG = "{%s}%s" % (PART_NS, PARTS.split(":")[1])
_TABLES_TAG = "{%s}%s" % (CSVW_NS, TABLES.split(":")[1])
_SCOPED_TAGS = ("{%s}scoped" % FM_NS, "{%s}scoped" % LEGACY_NS)
_PREFIXES_TAG = "{%s}prefixes" % FM_NS
_PREFIX_LINE = "%s = %s"
_RESOURCE = "{%s}resource" % RDF_NS
_PARSE_TYPE = "{%s}parseType" % RDF_NS
_DESCRIPTION = "{%s}Description" % RDF_NS
_ITEM = "{%s}li" % RDF_NS
_ARRAYS = ("{%s}Bag" % RDF_NS, "{%s}Seq" % RDF_NS, "{%s}Alt" % RDF_NS)
NOT_OUR_PARTS = "XMP describes parts of the file in a way that is not understood"
UNKNOWN_FORM = "unknown XMP form %r"
# In a standard packet: the digest of the extended part that belongs to it.
EXTENDED_TAG = "{%s}HasExtendedXMP" % NOTE_NS
_DIGEST_PLACEHOLDER = "0" * 32


class Misfit(NamedTuple):
    """A value XMP's definition of its property does not allow.  `value`
    is empty when it is the number of values that is wrong."""
    key: str
    value: str
    message: str

    def sentence(self) -> str:
        """The misfit as a refusal or a note words it."""
        return "%s: %s" % (self.key, self.message)


def misfits(md: Metadata) -> List[Misfit]:
    """The whole-file values of md that a packet could hold only against
    the XMP specification: a date in no form it allows, several values of
    a property it gives one."""
    found = []
    counted: Dict[str, int] = {}
    for entry in md.entries:
        if entry.scope is not None:
            continue
        counted[entry.key] = counted.get(entry.key, 0) + 1
        if entry.key in DATES and not _DATE.match(entry.value):
            found.append(Misfit(entry.key, entry.value, NOT_A_DATE % entry.value))
    for key, count in counted.items():
        if key in ONE_VALUE and count > 1:
            found.append(Misfit(key, "", SEVERAL))
    return found


def _q(ns: str, local: str) -> str:
    return "{%s}%s" % (ns, local)


def _split(tag: str) -> Tuple[str, str]:
    if tag.startswith("{"):
        ns, local = tag[1:].split("}", 1)
        return ns, local
    return "", tag


def _escape_text(s: str) -> str:
    """Element text as it is written in a packet."""
    return (_strip_invalid(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("\r", "&#13;"))


def _escape_attr(s: str) -> str:
    """An attribute value as it is written in a packet."""
    return (_escape_text(s).replace('"', "&quot;").replace("\n", "&#10;")
            .replace("\r", "&#13;").replace("\t", "&#9;"))


class _PacketWriter:
    """Writes a packet's elements as lines, keeping the prefix chosen for each namespace.

    `extra` ends up holding every namespace to declare on the description
    element, including those met only while writing.
    """

    def __init__(self, nsmap: Dict[str, str]) -> None:
        self.uri_to_prefix: Dict[str, str] = {RDF_NS: "rdf", X_NS: "x", XML_NS: "xml"}
        for p, u in nsmap.items():
            if u not in self.uri_to_prefix:
                self.uri_to_prefix[u] = p
        self.extra: Dict[str, str] = {p: u for p, u in nsmap.items()
                                      if u not in (RDF_NS, X_NS, XML_NS)}

    def name(self, tag: str) -> str:
        """The prefixed name of a tag, inventing a prefix for a namespace that has none."""
        ns, local = _split(tag)
        if not ns:
            return local
        if ns not in self.uri_to_prefix:
            n = 1
            while "ns%d" % n in self.extra:
                n += 1
            self.uri_to_prefix[ns] = "ns%d" % n
            self.extra["ns%d" % n] = ns
        return "%s:%s" % (self.uri_to_prefix[ns], local)

    def emit(self, el: ET.Element, depth: int, out: List[str]) -> None:
        """Append the lines of an element and everything inside it."""
        pad = " " * depth
        ns, local = _split(el.tag)
        attrs = ['%s="%s"' % (self.name(k), _escape_attr(v)) for k, v in el.attrib.items()]
        tag = self.name(el.tag)
        decl: List[str] = []
        if ns == X_NS and local == "xmpmeta":
            decl.append('xmlns:x="%s"' % X_NS)
        elif ns == RDF_NS and local == "RDF":
            decl.append('xmlns:rdf="%s"' % RDF_NS)
        elif ns == RDF_NS and local == "Description" and depth == 2:
            decl.append("@NS@")  # filled in once every namespace is known
        head = " ".join([tag] + attrs + decl)
        children = list(el)
        if children:
            out.append("%s<%s>" % (pad, head))
            for c in children:
                self.emit(c, depth + 1, out)
            out.append("%s</%s>" % (pad, tag))
        elif el.text:
            out.append("%s<%s>%s</%s>" % (pad, head, _escape_text(el.text), tag))
        else:
            out.append("%s<%s/>" % (pad, head))


class Packet:
    """A parsed XMP packet: an element tree plus its namespace table."""

    def __init__(self, root: Optional[ET.Element] = None, nsmap: Optional[Dict[str, str]] = None):
        self.nsmap: Dict[str, str] = dict(nsmap or {})  # prefix -> uri
        if root is None:
            root = ET.Element(_q(X_NS, "xmpmeta"))
            ET.SubElement(root, _q(RDF_NS, "RDF"))
        self.root = root

    # -- parsing ------------------------------------------------------------
    @classmethod
    def parse(cls, data: bytes) -> "Packet":
        """Parse packet bytes.  Raises MetacrudError if the XML is not well formed."""
        text = data
        # Trim anything outside the XML (padding, NULs).
        start = text.find(b"<")
        if start > 0:
            text = text[start:]
        text = text.rstrip(b"\x00 \t\r\n")
        nsmap: Dict[str, str] = {}
        try:
            root = None
            for event, obj in ET.iterparse(io.BytesIO(text), events=("start-ns", "start")):
                if event == "start-ns":
                    prefix, uri = obj
                    if prefix and prefix not in nsmap:
                        nsmap[prefix] = uri
                elif root is None:
                    root = obj
        except ET.ParseError as exc:
            raise MetacrudError("existing XMP packet is not well-formed XML (%s)" % exc)
        if root is None:
            raise MetacrudError("existing XMP packet is empty")
        if root.tag == _q(RDF_NS, "RDF"):
            wrapper = ET.Element(_q(X_NS, "xmpmeta"))
            wrapper.append(root)
            root = wrapper
        elif root.find(_q(RDF_NS, "RDF")) is None:
            raise MetacrudError("existing XMP packet has no rdf:RDF element")
        return cls(root, _usual_prefixes(_under_current_names(root, nsmap)))

    # -- tree access --------------------------------------------------------
    @property
    def rdf(self) -> ET.Element:
        return self.root.find(_q(RDF_NS, "RDF"))

    def descriptions(self) -> List[ET.Element]:
        return self.rdf.findall(_q(RDF_NS, "Description"))

    def _main_description(self) -> ET.Element:
        descs = self.descriptions()
        if descs:
            return descs[0]
        d = ET.SubElement(self.rdf, _q(RDF_NS, "Description"))
        d.set(_q(RDF_NS, "about"), "")
        return d

    def _prefix_for(self, uri: str) -> Optional[str]:
        for p, u in self.nsmap.items():
            if u == uri:
                return p
        return None

    def _key_for(self, tag: str) -> Optional[str]:
        ns, local = _split(tag)
        if not ns or ns in (RDF_NS, XML_NS):
            return None
        prefix = self._prefix_for(ns)
        if prefix is None:
            for p, u in KNOWN_PREFIXES.items():
                if u == ns:
                    prefix = p
                    break
            else:
                n = 1
                while "ns%d" % n in self.nsmap:
                    n += 1
                prefix = "ns%d" % n
            self.nsmap[prefix] = ns
        return "%s:%s" % (prefix, local)

    # -- standard and extended parts ----------------------------------------
    def take_extended_digest(self) -> Optional[str]:
        """Remove the note naming this packet's extended part and return the
        digest it gave, None when the packet has no extended part."""
        digest = None
        for d in self.descriptions():
            digest = d.attrib.pop(EXTENDED_TAG, digest)
            for el in d.findall(EXTENDED_TAG):
                digest = el.text or ""
                d.remove(el)
        if digest is not None and self.nsmap.get(NOTE_PREFIX) == NOTE_NS:
            del self.nsmap[NOTE_PREFIX]
        return digest

    def _set_extended_digest(self, digest: str) -> None:
        self.take_extended_digest()
        self.nsmap[NOTE_PREFIX] = NOTE_NS
        ET.SubElement(self._main_description(), EXTENDED_TAG).text = digest

    def absorb(self, extended: "Packet") -> None:
        """Take in the properties of this packet's extended part.  A property
        the packet has already is left as the packet has it."""
        target = self._main_description()
        present = {el.tag for d in self.descriptions() for el in d}
        present.update(a for d in self.descriptions() for a in d.attrib)
        for d in extended.descriptions():
            for attr, value in d.attrib.items():
                if _split(attr)[0] not in (RDF_NS, XML_NS) and attr not in present:
                    target.set(attr, value)
            for el in d:
                if el.tag not in present:
                    target.append(el)
        for prefix, uri in extended.nsmap.items():
            self.nsmap.setdefault(prefix, uri)

    def _properties_by_size(self) -> List[Tuple[int, ET.Element, ET.Element]]:
        """(bytes as written, description, element) of every property written
        as an element, largest first."""
        writer = _PacketWriter(self.nsmap)
        out = []
        for d in self.descriptions():
            for el in d:
                lines: List[str] = []
                writer.emit(el, 3, lines)
                out.append((len("\n".join(lines).encode("utf-8")) + 1, d, el))
        out.sort(key=operator.itemgetter(0), reverse=True)
        return out

    # -- model <- packet ----------------------------------------------------
    def _values_of(self, el: ET.Element) -> Optional[List[str]]:
        """Values of a property element, or None if it is a structure we do not edit."""
        res = el.get(_RESOURCE)
        if res is not None and len(el) == 0:
            return [self._value_of_link(res)]
        if len(el) == 0:
            return [el.text or ""]
        if len(el) == 1:
            child = el[0]
            ns, local = _split(child.tag)
            if ns == RDF_NS and local in ("Bag", "Seq", "Alt"):
                items = child.findall(_q(RDF_NS, "li"))
                if any(len(li) for li in items):
                    return None
                if local == "Alt":
                    for li in items:
                        if li.get(_q(XML_NS, "lang")) == "x-default":
                            return [li.text or ""]
                    return [items[0].text or ""] if items else []
                return [self._item_value(li) for li in items]
        return None

    def _item_value(self, item: ET.Element) -> str:
        """The value of an element that holds text or a link."""
        link = item.get(_RESOURCE)
        return (item.text or "") if link is None else self._value_of_link(link)

    def _links_in(self, el: ET.Element) -> List[str]:
        """The addresses a property links to: its own, or those of the
        items of its array."""
        if len(el) == 0:
            holders = [el]
        else:
            holders = _array_items(el) or []
        return [holder.get(_RESOURCE) for holder in holders
                if holder.get(_RESOURCE) is not None]

    def _names_a_term(self, el: ET.Element) -> bool:
        """Whether a property links to something that has a prefixed name."""
        return any(self._compacted(link)[0] != link for link in self._links_in(el))

    def form(self) -> Optional[str]:
        """The form the packet is in, None when nothing in it shows one
        (a packet with neither scoped keys nor term values is the same in
        both)."""
        properties = [el for d in self.descriptions() for el in d]
        if any(self._parts_in(el) is not None or self._names_a_term(el)
               for el in properties):
            return RDF
        if any(el.tag in _SCOPED_TAGS or el.tag == _PREFIXES_TAG for el in properties):
            return PLAIN
        return None

    def _take_listed_prefixes(self) -> None:
        """Learn the prefixes the packet lists as lines, which it may no
        longer declare.  A prefix it does declare keeps that address."""
        for d in self.descriptions():
            for el in d.findall(_PREFIXES_TAG):
                for line in self._values_of(el) or []:
                    prefix, equals, address = line.partition(" = ")
                    if equals and prefix.strip() and address.strip():
                        self.nsmap.setdefault(prefix.strip(), address.strip())

    def _parts_in(self, el: ET.Element) -> Optional[List[Part]]:
        """The parts a property describes, when it is the table schema,
        the tables or the list of parts in the shape metacrud writes; None
        for any other property, and for those three in another shape."""
        if el.tag == _SCHEMA_TAG:
            return self._columns_in(el, None)
        if el.tag == _TABLES_TAG:
            return self._described(el, SHEET, None)
        if el.tag == _PARTS_TAG:
            return self._described(el, None, None)
        return None

    def _columns_in(self, schema: object, outer: Scope) -> Optional[List[Part]]:
        """The columns a table schema describes, None when it is not one in
        the shape metacrud writes."""
        fields = None if isinstance(schema, str) else _structure(schema)
        if fields is None or [tag for tag, _ in fields] != [_COLUMNS_TAG]:
            return None
        return self._described(fields[0][1], COLUMN, outer)

    def _described(self, holder: object, kind: Optional[str],
                   outer: Scope) -> Optional[List[Part]]:
        """The parts described by the structures in a property's array."""
        items = _array_items(holder)
        if items is None:
            return None
        parts = []
        for item in items:
            part = self._part(item, kind, outer)
            if part is None:
                return None
            parts.append(part)
        return parts

    def _part(self, item: ET.Element, kind: Optional[str], outer: Scope) -> Optional[Part]:
        """The part one structure describes, a sheet with its columns."""
        fields = _structure(item)
        if fields is None:
            return None
        schemas = [field for tag, field in fields if kind == SHEET and tag == _SCHEMA_TAG]
        found: Dict[str, List[str]] = {}
        for tag, field in fields:
            if kind == SHEET and tag == _SCHEMA_TAG:
                continue
            key = self._key_for(tag)
            values = self._field_values(field)
            if key is None or values is None:
                return None
            found.setdefault(key, []).extend(values)
        part = part_from(found, kind, outer)
        if part is None or len(schemas) > 1:
            return None
        for schema in schemas:
            columns = self._columns_in(schema, part.scope)
            if columns is None:
                return None
            part.inner.extend(columns)
        return part

    def _field_values(self, field: object) -> Optional[List[str]]:
        """The values of one field of a structure: text, a link, or an
        array of those.  None for anything deeper."""
        if isinstance(field, str):
            return [field]
        items = _array_items(field)
        if items is None:
            items = [field]
        values = []
        for item in items:
            if len(item) or item.get(_PARSE_TYPE) is not None:
                return None
            values.append(self._item_value(item))
        return values

    def _value_of_link(self, address: str) -> str:
        """The value a link stands for, its prefix declared when it is one
        metacrud knows and the packet did not declare."""
        value, prefix = self._compacted(address)
        if prefix:
            self.nsmap[prefix] = KNOWN_PREFIXES[prefix]
        return value

    def _compacted(self, address: str) -> Tuple[str, str]:
        """(the value a link stands for, the well-known prefix it needs
        that the packet does not declare, '' when it needs none)."""
        declared = _usual_prefixes(self.nsmap)
        value = value_of(address, declared)
        if value != address:
            return value, ""
        known = {prefix: uri for prefix, uri in KNOWN_PREFIXES.items() if prefix not in declared}
        value = value_of(address, known)
        return value, ("" if value == address else value.split(":", 1)[0])

    def _link_for(self, value: str) -> Optional[str]:
        """The address to write a value as a link to, None when it is to be
        text: a value that names no term, or one a reader of the link would
        give back differently."""
        address = address_of(value, self.nsmap)
        if address is None or self._compacted(address) != (value, ""):
            return None
        return address

    def to_metadata(self) -> Metadata:
        md = Metadata()
        self._take_listed_prefixes()
        md.form = self.form()
        for d in self.descriptions():
            for attr, value in d.attrib.items():
                key = self._key_for(attr)
                if key:
                    md.entries.append(Entry(None, key, value))
            for el in d:
                key = self._key_for(el.tag)
                if key is None:
                    continue
                parts = self._parts_in(el)
                if parts is not None:
                    md.entries.extend(entry for part in parts for entry in part.described())
                    continue
                values = self._values_of(el)
                if values is None:
                    md.opaque.append(key)
                    continue
                if el.tag == _PREFIXES_TAG:
                    continue
                if el.tag in _SCOPED_TAGS:
                    for line in values:
                        try:
                            k, v = parse_line(line)
                            scope, kk = parse_key(k)
                        except MetacrudError:
                            continue
                        md.entries.append(Entry(scope, kk, v))
                    continue
                for v in values:
                    md.entries.append(Entry(None, key, v))
        for prefix, uri in self.nsmap.items():
            if uri in (RDF_NS, X_NS, XML_NS):
                continue
            md.prefixes[prefix] = uri
        return md

    # -- model -> packet ----------------------------------------------------
    def _remove_key(self, uri: str, local: str) -> None:
        tag = _q(uri, local)
        for d in self.descriptions():
            if tag in d.attrib:
                del d.attrib[tag]
            for el in list(d):
                if el.tag == tag:
                    d.remove(el)

    def _editable_keys(self) -> List[Tuple[str, str]]:
        """(uri, local) of every property currently in the packet that we can edit."""
        out = []
        for d in self.descriptions():
            for attr in d.attrib:
                ns, local = _split(attr)
                if ns and ns not in (RDF_NS, XML_NS):
                    out.append((ns, local))
            for el in d:
                ns, local = _split(el.tag)
                if ns and ns not in (RDF_NS, XML_NS) and self._values_of(el) is not None:
                    out.append((ns, local))
        return out

    def _remove_parts(self) -> None:
        """Take out the descriptions of parts that are in metacrud's shape."""
        for d in self.descriptions():
            for el in list(d):
                if self._parts_in(el) is not None:
                    d.remove(el)

    def _has_other_parts(self, tag: str) -> bool:
        """Whether a property that describes parts is left, in another shape."""
        return any(el.tag == tag for d in self.descriptions() for el in d)

    def _add_parts(self, target: ET.Element, parts: List[Part]) -> None:
        """Describe the parts: columns in the table schema, sheets as
        tables, the others in the list of parts."""
        columns = [part for part in parts if part.is_column]
        tables = [part for part in parts if part.is_table]
        others = [part for part in parts if not (part.is_column or part.is_table)]
        for chosen, tag in ((columns, _SCHEMA_TAG), (tables, _TABLES_TAG), (others, _PARTS_TAG)):
            if chosen and self._has_other_parts(tag):
                raise MetacrudError(NOT_OUR_PARTS)
        self._add_schema(target, columns)
        for chosen, tag in ((tables, _TABLES_TAG), (others, _PARTS_TAG)):
            if chosen:
                array = ET.SubElement(ET.SubElement(target, tag), _q(RDF_NS, "Bag"))
                for part in chosen:
                    self._add_schema(self._add_part(array, part), part.columns)

    def _add_schema(self, target: ET.Element, columns: List[Part]) -> None:
        """Describe the columns of the file, or of a sheet, in a table schema."""
        if not columns:
            return
        schema = ET.SubElement(target, _SCHEMA_TAG)
        schema.set(_PARSE_TYPE, "Resource")
        array = ET.SubElement(ET.SubElement(schema, _COLUMNS_TAG), _q(RDF_NS, "Seq"))
        for part in columns:
            self._add_part(array, part)

    def _add_part(self, array: ET.Element, part: Part) -> ET.Element:
        """One part as a structure: what names it, then what is said of it."""
        item = ET.SubElement(array, _ITEM)
        item.set(_PARSE_TYPE, "Resource")
        for key, value in part.labels():
            self._field(item, key).text = value
        for key, values in part.fields.items():
            field = self._field(item, key)
            if len(values) == 1:
                self._set_value(field, values[0], True)
                continue
            bag = ET.SubElement(field, _q(RDF_NS, "Bag"))
            for value in values:
                self._set_value(ET.SubElement(bag, _ITEM), value, True)
        return item

    def _field(self, item: ET.Element, key: str) -> ET.Element:
        prefix, local = key.split(":", 1)
        return ET.SubElement(item, _q(self.nsmap[prefix], local))

    def _set_value(self, el: ET.Element, value: str, linking: bool) -> None:
        """Give an element a value: when linking, a link if the value names
        a term."""
        link = self._link_for(value) if linking else None
        if link is None:
            el.text = value
        else:
            el.set(_RESOURCE, link)

    def apply(self, md: Metadata) -> None:
        """Make the packet's editable properties equal to md, leaving
        structures alone, in the form md names, else the one the packet is
        in, else plain."""
        form = md.form or self.form() or PLAIN
        if form not in FORMS:
            raise MetacrudError(UNKNOWN_FORM % form)
        prefixes = md.used_prefixes()
        nesting = [e for e in md.entries if form == RDF and nests(e)]
        parts = part_tree(nesting)
        scoped = [e for e in md.entries if e.scope is not None and e not in nesting]
        if any(part.is_column or part.is_table for part in parts):
            prefixes.setdefault(CSVW_PREFIX, CSVW_NS)
        if any(part.is_table for part in parts):
            prefixes.setdefault(RDFS_PREFIX, RDFS_NS)
        listed = _carried_by_no_name(prefixes, md.entries, nesting)
        # Declared last: a reader drops this prefix again when no key uses it,
        # and a file written twice must come out the same.
        if scoped or listed or any(not (part.is_column or part.is_table) for part in parts):
            prefixes.pop(FM_PREFIX, None)
            prefixes[FM_PREFIX] = FM_NS
        self._remove_parts()
        # Namespace table: structural ones, any still needed by opaque content, then md's.
        keep = {p: u for p, u in self.nsmap.items() if u in (RDF_NS, X_NS)}
        opaque_ns = set()
        for d in self.descriptions():
            for el in d:
                if self._values_of(el) is None:
                    for sub in el.iter():
                        opaque_ns.add(_split(sub.tag)[0])
                        for a in sub.attrib:
                            opaque_ns.add(_split(a)[0])
        for p, u in self.nsmap.items():
            if u in opaque_ns and p not in prefixes:
                keep[p] = u
        for uri, local in self._editable_keys():
            self._remove_key(uri, local)
        self.nsmap = keep
        self.nsmap.update(prefixes)

        target = self._main_description()
        grouped: Dict[str, List[str]] = {}
        for e in md.entries:
            if e.scope is None:
                grouped.setdefault(e.key, []).append(e.value)
        if scoped:
            grouped[SCOPED_KEY] = [format_line(e) for e in scoped]
        if listed:
            grouped[PREFIXES_KEY] = [_PREFIX_LINE % pair for pair in listed.items()]
        for key, values in grouped.items():
            linking = form == RDF and key not in _LINE_LISTS
            prefix, local = key.split(":", 1)
            el = ET.SubElement(target, _q(self.nsmap[prefix], local))
            if key in LANG_ALT:
                alt = ET.SubElement(el, _q(RDF_NS, "Alt"))
                li = ET.SubElement(alt, _q(RDF_NS, "li"))
                li.set(_q(XML_NS, "lang"), "x-default")
                li.text = values[0]
            elif key in SEQ or key in BAG or key in _LINE_LISTS or len(values) > 1:
                arr = ET.SubElement(el, _q(RDF_NS, "Seq" if key in SEQ else "Bag"))
                for v in values:
                    self._set_value(ET.SubElement(arr, _ITEM), v, linking)
            else:
                self._set_value(el, values[0], linking)
        self._add_parts(target, parts)
        # Drop descriptions left empty.
        for d in self.descriptions():
            if d is not target and len(d) == 0 and not any(
                _split(a)[0] not in (RDF_NS, XML_NS) for a in d.attrib
            ):
                self.rdf.remove(d)

    def update(self, md: Metadata) -> bool:
        """apply md; whether anything is left to store."""
        self.apply(md)
        return bool(md.prefixes) or not self.is_empty()

    def is_empty(self) -> bool:
        return all(
            len(d) == 0 and all(_split(a)[0] in (RDF_NS, XML_NS) for a in d.attrib)
            for d in self.descriptions()
        )

    # -- serialization ------------------------------------------------------
    def serialize(self, wrapper: bool = True) -> bytes:
        """The packet as bytes; without its wrapper for an extended part."""
        writer = _PacketWriter(self.nsmap)
        lines: List[str] = []
        writer.emit(self.root, 0, lines)
        ns_decl = " ".join('xmlns:%s="%s"' % (p, _escape_attr(u))
                           for p, u in writer.extra.items())
        body = "\n".join(lines).replace(" @NS@", (" " + ns_decl) if ns_decl else "")
        if not wrapper:
            return body.encode("utf-8")
        return ("%s\n%s\n%s" % (PACKET_BEGIN, body, PACKET_END)).encode("utf-8")


def _structure(el: ET.Element) -> Optional[List[Tuple[str, object]]]:
    """The fields of a structure as (tag, element or attribute text), None
    for an element that is not one.  A structure is written with
    rdf:parseType="Resource" or as an rdf:Description inside the element."""
    if el.get(_PARSE_TYPE) == "Resource":
        return [(child.tag, child) for child in el]
    if len(el) != 1 or el[0].tag != _DESCRIPTION:
        return None
    inner = el[0]
    fields: List[Tuple[str, object]] = [
        (name, text) for name, text in inner.attrib.items()
        if _split(name)[0] not in (RDF_NS, XML_NS)]
    return fields + [(child.tag, child) for child in inner]


def _carried_by_no_name(prefixes: Dict[str, str], entries: List[Entry],
                        nesting: List[Entry]) -> Dict[str, str]:
    """The prefixes in use that no element of the packet will be named
    with: those of values, and of the keys of entries stored as lines.
    Metacrud's own is never one: it names the list of them."""
    named = {e.key.split(":", 1)[0] for e in entries if e.scope is None or e in nesting}
    if nesting:
        named.add(CSVW_PREFIX)
    if any(about_a_sheet(e) for e in nesting):
        named.add(RDFS_PREFIX)
    used = {e.value.split(":", 1)[0] for e in entries}
    used.update(e.key.split(":", 1)[0] for e in entries
                if e.scope is not None and e not in nesting)
    return {prefix: address for prefix, address in prefixes.items()
            if prefix in used and prefix not in named and prefix != FM_PREFIX}


def _array_items(holder: object) -> Optional[List[ET.Element]]:
    """The items of the one array a property holds, None when it holds
    anything else."""
    if isinstance(holder, str) or len(holder) != 1 or holder[0].tag not in _ARRAYS:
        return None
    return holder[0].findall(_ITEM)


def digest_of(extended: bytes) -> str:
    """The digest by which a standard packet and the segments of an extended
    part name that part: its MD5 as 32 capital hexadecimal digits."""
    try:
        md5 = hashlib.md5(extended, usedforsecurity=False)
    except TypeError:  # Python 3.8 has no such argument
        md5 = hashlib.md5(extended)
    return md5.hexdigest().upper()


def partition(packet: Packet, limit: int) -> Tuple[bytes, Optional[bytes]]:
    """The packet as (standard packet, extended part), the standard packet no
    larger than limit.  The extended part is None when the whole fits.

    The largest properties go to the extended part first, so that as many as
    possible stay where every reader finds them.  The packet is changed.
    """
    whole = packet.serialize()
    if len(whole) <= limit:
        return whole, None
    movable = packet._properties_by_size()
    extended = Packet(nsmap=packet.nsmap)
    packet._set_extended_digest(_DIGEST_PLACEHOLDER)
    size = len(packet.serialize())
    while size > limit and movable:
        moved, description, element = movable.pop(0)
        description.remove(element)
        extended._main_description().append(element)
        # The sizes are a close guide; the packet itself has the last word.
        size = size - moved if size - moved > limit else len(packet.serialize())
    if size > limit:
        raise MetacrudError("XMP packet cannot be divided to fit %d bytes" % limit)
    rest = extended.serialize(wrapper=False)
    packet._set_extended_digest(digest_of(rest))
    return packet.serialize(), rest


# The namespaces the tool had under its former name, and what each is now.
_RENAMED_SPACES = {FORMER_NS: FM_NS, FORMER_LOCAL_NS: LOCAL_NS}


def _current_name(name: str) -> str:
    """An element's or attribute's name, in the namespace as it is now."""
    if not name.startswith("{"):
        return name
    uri, _, local = name[1:].partition("}")
    return _q(_RENAMED_SPACES[uri], local) if uri in _RENAMED_SPACES else name


def _under_current_names(root: ET.Element, nsmap: Dict[str, str]) -> Dict[str, str]:
    """Rename what a packet has in the tool's former namespaces to the
    current ones, and return its prefixes naming those."""
    for element in root.iter():
        element.tag = _current_name(element.tag)
        if any(name != _current_name(name) for name in element.attrib):
            renamed = {_current_name(name): value for name, value in element.attrib.items()}
            element.attrib.clear()
            element.attrib.update(renamed)
    return {prefix: _RENAMED_SPACES.get(uri, uri) for prefix, uri in nsmap.items()}


def _usual_prefixes(nsmap: Dict[str, str]) -> Dict[str, str]:
    """A packet's prefixes, with each namespace metacrud knows under the prefix
    metacrud uses for it.

    Other software that rewrites a packet may call a namespace what it likes
    (`ns0` for metacrud's own is common); the keys must read the same whatever
    it chose.  A usual prefix the packet has given to another namespace is
    left with that one.
    """
    usual = {uri: prefix for prefix, uri in KNOWN_PREFIXES.items()}
    out: Dict[str, str] = {}
    for prefix, uri in nsmap.items():
        wanted = usual.get(uri, prefix)
        if nsmap.get(wanted, uri) != uri:
            wanted = prefix
        out.setdefault(wanted, uri)
    return out


INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _strip_invalid(s: str) -> str:
    return INVALID_XML.sub("", s)


def read_packet(data: Optional[bytes]) -> Metadata:
    if not data:
        return Metadata()
    return Packet.parse(data).to_metadata()


def update_packet(existing: Optional[bytes], md: Metadata) -> Optional[bytes]:
    """Return new packet bytes for md, or None if the result holds no properties."""
    packet = Packet.parse(existing) if existing else Packet()
    return packet.serialize() if packet.update(md) else None
