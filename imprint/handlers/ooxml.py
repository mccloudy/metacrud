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

"""Office Open XML (Word, PowerPoint, Excel): a ZIP package of XML parts.

Office has no XMP slot.  Its own convention is two property parts:

    docProps/core.xml     standard properties, already Dublin Core
    docProps/custom.xml   custom name/value properties

Standard keys go to core.xml so Word, PowerPoint and Explorer show them.
Everything else becomes a custom property whose name is the full key, e.g.
"qudt:hasUnit" or "column[air_temp].qudt:hasUnit".  Prefix declarations are
custom properties named "@prefix <name>".

Only those two parts (and the two index files that reference them) are
rewritten; every other part is copied byte for byte.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Set, Tuple

from ..model import Metadata, Entry, ImprintError, format_key, parse_key
from ..registry import Handler, register

CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC = "http://purl.org/dc/elements/1.1/"
DCTERMS = "http://purl.org/dc/terms/"
DCMITYPE = "http://purl.org/dc/dcmitype/"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"

CORE_REL = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
CUSTOM_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
CORE_CT = "application/vnd.openxmlformats-package.core-properties+xml"
CUSTOM_CT = "application/vnd.openxmlformats-officedocument.custom-properties+xml"
FMTID = "{D5CDD505-2E9C-101B-9397-08002B2CF9AE}"

for _p, _u in (("cp", CP), ("dc", DC), ("dcterms", DCTERMS), ("dcmitype", DCMITYPE),
               ("xsi", XSI), ("vt", VT)):
    ET.register_namespace(_p, _u)

# model key -> (namespace, element name, multi-valued joined with "; ")
CORE_MAP: Dict[str, Tuple[str, str, bool]] = {
    "dc:title": (DC, "title", False),
    "dc:creator": (DC, "creator", True),
    "dc:description": (DC, "description", False),
    "dc:subject": (CP, "keywords", True),       # Office "Tags"
    "dc:language": (DC, "language", False),
    "dc:identifier": (DC, "identifier", False),
    "cp:category": (CP, "category", False),
    "cp:contentStatus": (CP, "contentStatus", False),
    "cp:lastModifiedBy": (CP, "lastModifiedBy", False),
    "cp:revision": (CP, "revision", False),
    "cp:version": (CP, "version", False),
    "dcterms:created": (DCTERMS, "created", False),
    "dcterms:modified": (DCTERMS, "modified", False),
}
_W3CDTF = re.compile(r"^\d{4}(-\d\d(-\d\d(T\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d))?)?)?$")
_PREFIX_NAME = "@prefix "


def _core_ok(key: str, values: List[str]) -> bool:
    """True if these values survive a round trip through core.xml exactly."""
    _, _, multi = CORE_MAP[key]
    if not values or (len(values) > 1 and not multi):
        return False
    for v in values:
        if v == "" or v != v.strip() or "\r" in v:
            return False
        if multi and (";" in v or "\n" in v):
            return False
        if key.startswith("dcterms:") and not _W3CDTF.match(v):
            return False
    return True


def _xml_text(s: str) -> str:
    s = re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", s)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace("\r", "&#13;"))


def _xml_attr(s: str) -> str:
    return (_xml_text(s).replace('"', "&quot;").replace("\n", "&#10;").replace("\t", "&#9;"))


class _Package:
    def __init__(self, data: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ImprintError("not a valid Office file (damaged ZIP package)")
        self.names = self.zip.namelist()
        if "[Content_Types].xml" not in self.names or "_rels/.rels" not in self.names:
            raise ImprintError("not an Office Open XML file (missing package index)")
        self.rels = self.zip.read("_rels/.rels")
        self.core_path = self._target("core-properties")
        self.custom_path = self._target("custom-properties")

    def _target(self, suffix: str) -> Optional[str]:
        try:
            root = ET.fromstring(self.rels)
        except ET.ParseError:
            raise ImprintError("Office file has a damaged relationships part")
        for rel in root:
            if rel.get("Type", "").endswith("/" + suffix):
                target = rel.get("Target", "").lstrip("/")
                if target in self.names:
                    return target
        return None

    def read(self, name: Optional[str]) -> Optional[bytes]:
        return self.zip.read(name) if name else None


def _read_core(xml: Optional[bytes]) -> List[Entry]:
    if not xml:
        return []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        raise ImprintError("Office file has a damaged core properties part")
    out: List[Entry] = []
    for key, (ns, local, multi) in CORE_MAP.items():
        el = root.find("{%s}%s" % (ns, local))
        if el is None or not (el.text or "").strip():
            continue
        text = el.text
        if multi:
            for part in text.split(";"):
                if part.strip():
                    out.append(Entry(None, key, part.strip()))
        else:
            out.append(Entry(None, key, text))
    return out


def _read_custom(xml: Optional[bytes]) -> Tuple[List[Entry], Dict[str, str], List[ET.Element]]:
    """Return (entries, prefixes, foreign property elements to preserve)."""
    if not xml:
        return [], {}, []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        raise ImprintError("Office file has a damaged custom properties part")
    entries: List[Entry] = []
    prefixes: Dict[str, str] = {}
    foreign: List[ET.Element] = []
    for prop in root.findall("{%s}property" % CUSTOM):
        name = prop.get("name", "")
        value_el = prop.find("{%s}lpwstr" % VT)
        value = (value_el.text or "") if value_el is not None else None
        if value is not None and name.startswith(_PREFIX_NAME):
            prefixes[name[len(_PREFIX_NAME):].strip()] = value
            continue
        base = re.sub(r"#\d+$", "", name)
        if value is not None and ":" in base:
            try:
                scope, key = parse_key(base)
                entries.append(Entry(scope, key, value))
                continue
            except ImprintError:
                pass
        foreign.append(prop)
    return entries, prefixes, foreign


def _build_core(existing: Optional[bytes], core_values: Dict[str, List[str]]) -> Optional[bytes]:
    if existing:
        root = ET.fromstring(existing)
    elif core_values:
        root = ET.Element("{%s}coreProperties" % CP)
    else:
        return None
    for key, (ns, local, multi) in CORE_MAP.items():
        tag = "{%s}%s" % (ns, local)
        el = root.find(tag)
        values = core_values.get(key)
        if not values:
            if el is not None:
                root.remove(el)
            continue
        if el is None:
            el = ET.SubElement(root, tag)
        el.text = "; ".join(values) if multi else values[0]
        if ns == DCTERMS:
            el.set("{%s}type" % XSI, "dcterms:W3CDTF")
    body = ET.tostring(root, encoding="unicode")
    # xsi:type="dcterms:W3CDTF" needs the dcterms prefix declared even if no element uses it.
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + body).encode("utf-8")


class _CustomProperties:
    """Appends custom properties to `parts`, giving each a property id not yet in `used`."""

    def __init__(self, parts: List[str], used: Set[int]) -> None:
        self.parts = parts
        self.used = used
        self.next_pid = 2

    def add(self, name: str, value: str) -> None:
        """Append one text property under the next free id."""
        while self.next_pid in self.used:
            self.next_pid += 1
        self.used.add(self.next_pid)
        self.parts.append(
            '<property fmtid="%s" pid="%d" name="%s"><vt:lpwstr>%s</vt:lpwstr></property>'
            % (FMTID, self.next_pid, _xml_attr(name), _xml_text(value)))


def _build_custom(md_entries: List[Entry], prefixes: Dict[str, str],
                  foreign: List[ET.Element]) -> Optional[bytes]:
    if not md_entries and not prefixes and not foreign:
        return None
    used: Set[int] = set()
    for prop in foreign:
        try:
            used.add(int(prop.get("pid", "0")))
        except ValueError:
            pass
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n',
             '<Properties xmlns="%s" xmlns:vt="%s">' % (CUSTOM, VT)]
    ET.register_namespace("", CUSTOM)
    for prop in foreign:
        prop.tail = None
        parts.append(ET.tostring(prop, encoding="unicode"))
    properties = _CustomProperties(parts, used)
    for prefix, iri in prefixes.items():
        properties.add(_PREFIX_NAME + prefix, iri)
    counts: Dict[str, int] = {}
    for e in md_entries:
        name = format_key(e.scope, e.key)
        counts[name] = counts.get(name, 0) + 1
        properties.add(name if counts[name] == 1 else "%s#%d" % (name, counts[name]), e.value)
    parts.append("</Properties>")
    return "".join(parts).encode("utf-8")


def _insert_before_close(xml: bytes, root_local: str, fragment: str) -> bytes:
    text = xml.decode("utf-8")
    m = None
    for m in re.finditer(r"</((?:[\w.\-]+:)?)%s\s*>" % re.escape(root_local), text):
        pass
    if m is None:
        # Self-closed empty root, e.g. <Relationships xmlns="..."/>
        m2 = re.search(r"<((?:[\w.\-]+:)?)%s\b([^>]*)/>" % re.escape(root_local), text)
        if not m2:
            raise ImprintError("Office file has an unexpected package index layout")
        p = m2.group(1)
        frag = fragment.replace("<@", "<" + p)
        return (text[:m2.start()] + "<%s%s%s>%s</%s%s>" % (p, root_local, m2.group(2), frag, p, root_local)
                + text[m2.end():]).encode("utf-8")
    frag = fragment.replace("<@", "<" + m.group(1))
    return (text[:m.start()] + frag + text[m.start():]).encode("utf-8")


class _PackageLinks:
    """The content types and relationships of a package, as parts are linked into it."""

    def __init__(self, content_types: bytes, rels: bytes) -> None:
        self.content_types = content_types
        self.rels = rels
        self.used_ids = set(re.findall(r'\bId="([^"]+)"', rels.decode("utf-8", "replace")))

    def _new_id(self) -> str:
        n = 1
        while "rId%d" % n in self.used_ids:
            n += 1
        self.used_ids.add("rId%d" % n)
        return "rId%d" % n

    def link(self, path: str, content_type: str, rel_type: str) -> None:
        """Declare a new part's content type and relate it to the package."""
        if ('PartName="/%s"' % path) not in self.content_types.decode("utf-8", "replace"):
            self.content_types = _insert_before_close(
                self.content_types, "Types",
                '<@Override PartName="/%s" ContentType="%s"/>' % (path, content_type))
        self.rels = _insert_before_close(
            self.rels, "Relationships",
            '<@Relationship Id="%s" Type="%s" Target="%s"/>' % (self._new_id(), rel_type, path))


@register
class OoxmlHandler(Handler):
    name = "ooxml"
    description = "Word, PowerPoint and Excel (Office Open XML)"
    extensions = (".docx", ".docm", ".dotx", ".pptx", ".pptm", ".potx", ".ppsx",
                  ".xlsx", ".xlsm", ".xltx")
    storage = "docProps/core.xml and docProps/custom.xml inside the package"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"PK\x03\x04")

    def read_bytes(self, data: bytes) -> Metadata:
        pkg = _Package(data)
        md = Metadata()
        md.entries.extend(_read_core(pkg.read(pkg.core_path)))
        entries, prefixes, foreign = _read_custom(pkg.read(pkg.custom_path))
        md.entries.extend(entries)
        md.prefixes.update(prefixes)
        md.opaque = [p.get("name", "") for p in foreign]
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        pkg = _Package(data)
        grouped: Dict[str, List[str]] = {}
        for e in md.entries:
            if e.scope is None and e.key in CORE_MAP:
                grouped.setdefault(e.key, []).append(e.value)
        core_values = {k: v for k, v in grouped.items() if _core_ok(k, v)}
        custom_entries = [e for e in md.entries
                          if not (e.scope is None and e.key in core_values)]
        _, _, foreign = _read_custom(pkg.read(pkg.custom_path))

        new_core = _build_core(pkg.read(pkg.core_path), core_values)
        prefixes = md.used_prefixes() if (md.entries or md.prefixes) else {}
        new_custom = _build_custom(custom_entries, prefixes, foreign)

        replace: Dict[str, bytes] = {}
        add: List[Tuple[str, bytes]] = []
        remove = set()
        links = _PackageLinks(pkg.zip.read("[Content_Types].xml"), pkg.rels)

        if new_core is not None:
            if pkg.core_path:
                replace[pkg.core_path] = new_core
            else:
                add.append(("docProps/core.xml", new_core))
                links.link("docProps/core.xml", CORE_CT, CORE_REL)
        if new_custom is not None:
            if pkg.custom_path:
                replace[pkg.custom_path] = new_custom
            else:
                add.append(("docProps/custom.xml", new_custom))
                links.link("docProps/custom.xml", CUSTOM_CT, CUSTOM_REL)
        elif pkg.custom_path:
            # No custom properties left: keep an empty, valid part rather than unlinking it.
            replace[pkg.custom_path] = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
                '<Properties xmlns="%s" xmlns:vt="%s"/>' % (CUSTOM, VT)).encode("utf-8")
        if links.content_types != pkg.zip.read("[Content_Types].xml"):
            replace["[Content_Types].xml"] = links.content_types
        if links.rels != pkg.rels:
            replace["_rels/.rels"] = links.rels

        unchanged = all(pkg.zip.read(n) == b for n, b in replace.items()) and not add
        if unchanged:
            return data

        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zout:
            for info in pkg.zip.infolist():
                if info.filename in remove:
                    continue
                payload = replace.get(info.filename)
                if payload is None:
                    payload = pkg.zip.read(info.filename)
                new_info = zipfile.ZipInfo(info.filename, info.date_time)
                new_info.compress_type = info.compress_type
                new_info.external_attr = info.external_attr
                new_info.create_system = info.create_system
                zout.writestr(new_info, payload)
            for name, payload in add:
                new_info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                new_info.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(new_info, payload)
        return out.getvalue()
