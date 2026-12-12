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
    scoped keys (column[x].key = v)            imprint:scoped, an rdf:Bag of "key = value" lines
    prefix declarations                        xmlns declarations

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
from typing import Dict, List, Optional, Tuple

from .model import (
    Metadata, Entry, ImprintError, FM_NS, FM_PREFIX, LEGACY_NS, KNOWN_PREFIXES,
    format_line, parse_line, parse_key,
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
SCOPED_KEY = "%s:scoped" % FM_PREFIX
# In a standard packet: the digest of the extended part that belongs to it.
EXTENDED_TAG = "{%s}HasExtendedXMP" % NOTE_NS
_DIGEST_PLACEHOLDER = "0" * 32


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
        """Parse packet bytes.  Raises ImprintError if the XML is not well formed."""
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
            raise ImprintError("existing XMP packet is not well-formed XML (%s)" % exc)
        if root is None:
            raise ImprintError("existing XMP packet is empty")
        if root.tag == _q(RDF_NS, "RDF"):
            wrapper = ET.Element(_q(X_NS, "xmpmeta"))
            wrapper.append(root)
            root = wrapper
        elif root.find(_q(RDF_NS, "RDF")) is None:
            raise ImprintError("existing XMP packet has no rdf:RDF element")
        return cls(root, _usual_prefixes(nsmap))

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
        res = el.get(_q(RDF_NS, "resource"))
        if res is not None and len(el) == 0:
            return [res]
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
                return [li.text or "" for li in items]
        return None

    def to_metadata(self) -> Metadata:
        md = Metadata()
        for d in self.descriptions():
            for attr, value in d.attrib.items():
                key = self._key_for(attr)
                if key:
                    md.entries.append(Entry(None, key, value))
            for el in d:
                key = self._key_for(el.tag)
                if key is None:
                    continue
                values = self._values_of(el)
                if values is None:
                    md.opaque.append(key)
                    continue
                if el.tag in (_q(FM_NS, "scoped"), _q(LEGACY_NS, "scoped")):
                    for line in values:
                        try:
                            k, v = parse_line(line)
                            scope, kk = parse_key(k)
                        except ImprintError:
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

    def apply(self, md: Metadata) -> None:
        """Make the packet's editable properties equal to md, leaving structures alone."""
        prefixes = md.used_prefixes()
        scoped = [e for e in md.entries if e.scope is not None]
        if scoped:
            prefixes.setdefault(FM_PREFIX, FM_NS)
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
        for key, values in grouped.items():
            prefix, local = key.split(":", 1)
            el = ET.SubElement(target, _q(self.nsmap[prefix], local))
            if key in LANG_ALT:
                alt = ET.SubElement(el, _q(RDF_NS, "Alt"))
                li = ET.SubElement(alt, _q(RDF_NS, "li"))
                li.set(_q(XML_NS, "lang"), "x-default")
                li.text = values[0]
            elif key in SEQ or key in BAG or key == SCOPED_KEY or len(values) > 1:
                arr = ET.SubElement(el, _q(RDF_NS, "Seq" if key in SEQ else "Bag"))
                for v in values:
                    ET.SubElement(arr, _q(RDF_NS, "li")).text = v
            else:
                el.text = values[0]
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
        raise ImprintError("XMP packet cannot be divided to fit %d bytes" % limit)
    rest = extended.serialize(wrapper=False)
    packet._set_extended_digest(digest_of(rest))
    return packet.serialize(), rest


def _usual_prefixes(nsmap: Dict[str, str]) -> Dict[str, str]:
    """A packet's prefixes, with each namespace imprint knows under the prefix
    imprint uses for it.

    Other software that rewrites a packet may call a namespace what it likes
    (`ns0` for imprint's own is common); the keys must read the same whatever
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


_INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _strip_invalid(s: str) -> str:
    return _INVALID_XML.sub("", s)


def read_packet(data: Optional[bytes]) -> Metadata:
    if not data:
        return Metadata()
    return Packet.parse(data).to_metadata()


def update_packet(existing: Optional[bytes], md: Metadata) -> Optional[bytes]:
    """Return new packet bytes for md, or None if the result holds no properties."""
    packet = Packet.parse(existing) if existing else Packet()
    return packet.serialize() if packet.update(md) else None
