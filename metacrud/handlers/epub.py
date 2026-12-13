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

"""EPUB books: the entries are in the package file's <metadata> element.

An EPUB is a ZIP package.  META-INF/container.xml names the package file
(usually content.opf), whose <metadata> element is already Dublin Core:

    <dc:title>, <dc:creator>, ...    one element for each value
    <meta property="KEY">VALUE</meta>    any other property (EPUB 3)

Every dc: key is one of those elements.  In an EPUB 3 book any other key is
a <meta property> element, its prefix declared in the package's own 'prefix'
attribute when it is not one EPUB reserves; a scoped key is a `key = value`
line in a <meta property="metacrud:scoped">.  An EPUB 2 book has no such
properties, so there the other keys are <meta name="KEY" content="VALUE"/>
and prefix declarations <meta name="@prefix NAME" content="IRI"/>.

Only the text of those elements changes.  An element keeps its attributes
(the id the package refers to, a language, a role), and everything else in
the package file and every other part of the book is as it was.

A book must have an identifier, a title and a language, and in EPUB 3 a
modified date; taking one away is objected to (see Handler.objections).
A signed book is not changed and one under rights management is not read.
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Dict, List, Match, Optional, Tuple

from ..model import (Metadata, Entry, MetacrudError, FM_NS, FM_PREFIX, FORMER_NAME,
                     KNOWN_PREFIXES,
                     format_key, format_line, parse_key, parse_line)
from ..registry import Handler, register
from .zippackage import rewritten

OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
MIMETYPE_PATH, MIMETYPE = "mimetype", b"application/epub+zip"
CONTAINER_PATH = "META-INF/container.xml"
SIGNATURES_PATH = "META-INF/signatures.xml"
RIGHTS_PATH = "META-INF/rights.xml"
ENCRYPTION_PATH = "META-INF/encryption.xml"

# The prefixes an EPUB 3 package file may use without declaring them.
RESERVED = {
    "a11y": "http://www.idpf.org/epub/vocab/package/a11y/#",
    "dcterms": "http://purl.org/dc/terms/",
    "marc": "http://id.loc.gov/vocabulary/",
    "media": "http://www.idpf.org/epub/vocab/overlays/#",
    "onix": "http://www.editeur.org/ONIX/book/codelists/current.html#",
    "rendition": "http://www.idpf.org/vocab/rendition/#",
    "schema": "http://schema.org/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}
_NATIVE_PREFIX = "dc"
REQUIRED = ("dc:identifier", "dc:title", "dc:language")
REQUIRED_FROM_3 = ("dcterms:modified",)
# EPUB 3 allows no Dublin Core or <meta> element whose text is empty, or
# nothing but XML's white space.
XML_SPACE = " \t\r\n"
BLANK = "EPUB 3 does not allow %s to be empty"
SCOPED = "%s:scoped" % FM_PREFIX
# The property under the tool's former name: read, and written anew under
# the current one.
FORMER_SCOPED = "%s:scoped" % FORMER_NAME
# The prefix that property is under, which the package file has to declare.
SCOPED_PREFIX = (FM_PREFIX, FM_NS)
PREFIX_NAME = "@prefix "

# The kinds of element that hold an entry.
ELEMENT, PROPERTY, SCOPED_LINE, NAMED = "element", "property", "scoped", "named"
# A scoped line under the former property: never what is wanted, so that
# its element is replaced.
FORMER_LINE = "former scoped"

_METADATA = re.compile(r"<((?:[\w.\-]+:)?)metadata\b[^>]*>")
_PACKAGE = re.compile(r"<(?:[\w.\-]+:)?package\b[^>]*>")
_PREFIX_ATTRIBUTE = re.compile(r"""\s+prefix\s*=\s*(?:"[^"]*"|'[^']*')""")
_DC_BOUND = re.compile(r"""xmlns:([\w.\-]+)\s*=\s*["']%s["']""" % re.escape(DC))
_CHILD = re.compile(
    r"""<!--.*?-->|<\?.*?\?>"""
    r"""|(?P<start><(?P<name>[\w.\-]+(?::[\w.\-]+)?)(?:\s+[\w.:\-]+\s*=\s*(?:"[^"]*"|'[^']*'))*\s*)"""
    r"""(?:/>|>[^<]*</(?P=name)\s*>)""", re.S)
NOT_UNDERSTOOD = "EPUB package file is not laid out as expected"


def _text(value: str) -> str:
    """A value as the text of an element."""
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\r", "&#13;"))


def _attribute(value: str) -> str:
    """A value as an attribute, line breaks and tabs kept."""
    return (_text(value).replace('"', "&quot;").replace("\n", "&#10;")
            .replace("\t", "&#9;"))


class _Book:
    """The parts of an EPUB that say what it is, and its package file."""

    def __init__(self, data: bytes) -> None:
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise MetacrudError("EPUB is truncated or damaged")
        names = self.zip.namelist()
        if MIMETYPE_PATH not in names or CONTAINER_PATH not in names:
            raise MetacrudError("not an EPUB (no mimetype or container)")
        if self.zip.read(MIMETYPE_PATH).strip() != MIMETYPE:
            raise MetacrudError("not an EPUB (unexpected mimetype)")
        self.path = self._package_path()
        if RIGHTS_PATH in names or self._encrypted(names):
            raise MetacrudError("EPUB is under rights management")
        self.signed = SIGNATURES_PATH in names
        try:
            self.text = self.zip.read(self.path).decode("utf-8")
        except (KeyError, UnicodeDecodeError):
            raise MetacrudError(NOT_UNDERSTOOD)

    def _package_path(self) -> str:
        """The package file's path, from the container."""
        container = _parsed(self.zip.read(CONTAINER_PATH))
        rootfile = container.find(".//{%s}rootfile" % CONTAINER)
        if rootfile is None or not rootfile.get("full-path"):
            raise MetacrudError("EPUB container names no package file")
        return rootfile.get("full-path")

    def _encrypted(self, names: List[str]) -> bool:
        """Whether the package file itself is encrypted.  (Fonts often are,
        to tie them to the book; that does not concern us.)"""
        if ENCRYPTION_PATH not in names:
            return False
        listed = _parsed(self.zip.read(ENCRYPTION_PATH)).iter()
        return any(element.tag.endswith("}CipherReference") and element.get("URI") == self.path
                   for element in listed)


def _parsed(xml: bytes) -> ET.Element:
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        raise MetacrudError("EPUB has a damaged package file or container")


class _Child:
    """One element in <metadata>: where its text is, and what it holds for us."""

    def __init__(self, found: Match, element: ET.Element):
        self.begin, self.end = found.start(), found.end()
        self.start_tag = found.group("start")
        self.name = found.group("name")
        self.identifier = element.get("id")
        self.refines = (element.get("refines") or "").lstrip("#")
        self.kind: Optional[str] = None
        self.group, self.value = "", ""

    def holds(self, kind: str, group: str, value: str) -> None:
        """Say that this element is ours and what it holds."""
        self.kind, self.group, self.value = kind, group, value


class _Package:
    """A package file taken apart: its <metadata> element and the children in it."""

    def __init__(self, text: str):
        self.text = text
        root = _parsed(text.encode("utf-8"))
        self.version3 = root.get("version", "2.0").strip().startswith("3")
        self.declared = _declared(root.get("prefix", ""))
        opened = _METADATA.search(text)
        closed = re.search(r"</%smetadata\s*>" % re.escape(opened.group(1)), text) if opened else None
        metadata = root.find("{%s}metadata" % OPF)
        if metadata is None or closed is None:
            raise MetacrudError(NOT_UNDERSTOOD)
        self.meta_name = opened.group(1) + "meta"
        self.inner_from, self.inner_to = opened.end(), closed.start()
        self.children = self._children(list(metadata))
        self._classify(list(metadata))

    def _children(self, elements: List[ET.Element]) -> List[_Child]:
        """The elements in <metadata> with where each is in the text."""
        inner = self.text[self.inner_from:self.inner_to]
        found = [match for match in _CHILD.finditer(inner)]
        between = _CHILD.sub("", inner)
        spans = [match for match in found if match.group("name")]
        if between.strip() or len(spans) != len(elements):
            raise MetacrudError(NOT_UNDERSTOOD)
        return [_Child(match, element) for match, element in zip(spans, elements)]

    def _classify(self, elements: List[ET.Element]) -> None:
        """Mark the children that hold an entry or a prefix declaration."""
        known = set(self.declared) | set(RESERVED) | set(KNOWN_PREFIXES)
        named = [element.get("name", "") for element in elements]
        known |= {name[len(PREFIX_NAME):].strip() for name in named if name.startswith(PREFIX_NAME)}
        for child, element in zip(self.children, elements):
            text = element.text or ""
            if element.tag.startswith("{%s}" % DC):
                child.holds(ELEMENT, "dc:" + element.tag.split("}")[1], text)
            elif element.tag != "{%s}meta" % OPF or element.get("refines"):
                continue
            elif self.version3:
                self._classify_property(child, element.get("property", "").strip(), text, known)
            else:
                self._classify_named(child, element.get("name", ""), element.get("content", ""),
                                     known)

    def _classify_property(self, child: _Child, name: str, text: str, known: set) -> None:
        if name in (SCOPED, FORMER_SCOPED):
            key, value = parse_line(text)
            if _usable(key, known, scoped=True):
                child.holds(SCOPED_LINE if name == SCOPED else FORMER_LINE, key, value)
        elif _usable(name, known, scoped=False):
            child.holds(PROPERTY, name, text)

    def _classify_named(self, child: _Child, name: str, content: str, known: set) -> None:
        if name.startswith(PREFIX_NAME) or _usable(name, known, scoped=None):
            child.holds(NAMED, name, content)

    def metadata(self) -> Metadata:
        """The entries and prefixes the package file holds."""
        md = Metadata()
        md.prefixes.update(self.declared)
        for child in self.children:
            if child.kind is None:
                continue
            if child.group.startswith(PREFIX_NAME):
                md.prefixes[child.group[len(PREFIX_NAME):].strip()] = child.value
                continue
            scope, key = parse_key(child.group)
            md.entries.append(Entry(scope, key, child.value))
            prefix = key.split(":", 1)[0]
            if prefix in RESERVED and prefix not in md.prefixes:
                md.prefixes[prefix] = RESERVED[prefix]
        return md

    def with_metadata(self, md: Metadata) -> str:
        """The package file holding md."""
        wanted = self._wanted(md)
        kept, removed = _matched(self.children, wanted)
        gone = {child.identifier for child in removed if child.identifier}
        removed += [child for child in self.children
                    if child.kind is None and child.refines in gone]
        inner = self.text[self.inner_from:self.inner_to]
        indent = self._indent(inner)
        out, pos = [], 0
        for child in self.children:
            before = inner[pos:child.begin]
            pos = child.end
            if child in removed:
                out.append(before.rstrip() if before.strip() == "" else before)
                continue
            out.append(before)
            new = kept.get(child)
            out.append(inner[child.begin:child.end] if new is None else self._render(child, *new))
        tail = inner[pos:]
        for kind, group, value in wanted:
            out.append(indent + self._render(None, kind, group, value))
        text = self.text[:self.inner_from] + "".join(out) + tail + self.text[self.inner_to:]
        return self._with_prefixes(text, md) if self.version3 else text

    def _indent(self, inner: str) -> str:
        """The white space that sets a child apart from the one before it."""
        if not self.children:
            return ""
        last = self.children[-1]
        earlier = self.children[-2].end if len(self.children) > 1 else 0
        return inner[earlier:last.begin] if inner[earlier:last.begin].strip() == "" else ""

    def _wanted(self, md: Metadata) -> List[Tuple[str, str, str]]:
        """For each thing md needs stored: (kind, name, value)."""
        wanted = []
        others = [entry for entry in md.entries if not _is_element(entry)]
        if not self.version3:
            for prefix, iri in _stored_prefixes(md, others).items():
                wanted.append((NAMED, PREFIX_NAME + prefix, iri))
        for entry in md.entries:
            if _is_element(entry):
                wanted.append((ELEMENT, entry.key, entry.value))
            elif not self.version3:
                wanted.append((NAMED, format_key(entry.scope, entry.key), entry.value))
            elif entry.scope is None:
                wanted.append((PROPERTY, entry.key, entry.value))
            else:
                wanted.append((SCOPED_LINE, format_key(entry.scope, entry.key), entry.value))
        return wanted

    def blank(self, md: Metadata) -> List[str]:
        """The keys md would store in an element left with no text, which
        EPUB 3 does not allow; none in EPUB 2, which does."""
        if not self.version3:
            return []
        keys = []
        for kind, name, value in self._wanted(md):
            if kind in (ELEMENT, PROPERTY) and not value.strip(XML_SPACE) and name not in keys:
                keys.append(name)
        return keys

    def _render(self, child: Optional[_Child], kind: str, group: str, value: str) -> str:
        """The element holding this, with the attributes child had if it is given."""
        if kind == NAMED:
            return '<%s name="%s" content="%s"/>' % (self.meta_name, _attribute(group),
                                                     _attribute(value))
        if kind == SCOPED_LINE:
            scope, key = parse_key(group)
            value = format_line(Entry(scope, key, value))
        if child is not None:
            return "%s>%s</%s>" % (child.start_tag.rstrip(), _text(value), child.name)
        if kind == ELEMENT:
            return self._dc_element(group.split(":", 1)[1], value)
        name = SCOPED if kind == SCOPED_LINE else group
        return '<%s property="%s">%s</%s>' % (self.meta_name, name, _text(value), self.meta_name)

    def _dc_element(self, local: str, value: str) -> str:
        """A new Dublin Core element, under the prefix the file binds to it."""
        bound = _DC_BOUND.search(self.text[:self.inner_from])
        if bound:
            name = "%s:%s" % (bound.group(1), local)
            return "<%s>%s</%s>" % (name, _text(value), name)
        return '<dc:%s xmlns:dc="%s">%s</dc:%s>' % (local, DC, _text(value), local)

    def _with_prefixes(self, text: str, md: Metadata) -> str:
        """The package file with the prefixes md's properties need declared
        in the package element's 'prefix' attribute.  A prefix the file
        declared stays for as long as anything in the file uses it."""
        tag = _PACKAGE.search(text)
        if tag is None:
            raise MetacrudError(NOT_UNDERSTOOD)
        bare = _PREFIX_ATTRIBUTE.sub("", tag.group(0))
        rest = text[:tag.start()] + text[tag.end():]
        needed = _stored_prefixes(md, [entry for entry in md.entries if not _is_element(entry)])
        if any(entry.scope for entry in md.entries):
            needed.setdefault(*SCOPED_PREFIX)
        declare = {prefix: iri for prefix, iri in self.declared.items()
                   if prefix not in needed and _used(prefix, rest)}
        declare.update((prefix, iri) for prefix, iri in needed.items()
                       if RESERVED.get(prefix) != iri)
        if declare:
            listed = " ".join("%s: %s" % item for item in declare.items())
            bare = '%s prefix="%s">' % (bare[:-1].rstrip(), _attribute(listed))
        return text[:tag.start()] + bare + text[tag.end():]


def _declared(attribute: str) -> Dict[str, str]:
    """The prefixes a package element's 'prefix' attribute declares."""
    words = attribute.split()
    return {name[:-1]: iri for name, iri in zip(words[::2], words[1::2]) if name.endswith(":")}


def _stored_prefixes(md: Metadata, others: List[Entry]) -> Dict[str, str]:
    """The prefixes to declare for others, the entries that are not Dublin
    Core elements.  Dublin Core's own needs none: the file binds it."""
    if not others:
        return {}
    return {prefix: iri for prefix, iri in md.used_prefixes().items()
            if (prefix, iri) != (_NATIVE_PREFIX, DC)}


def _used(prefix: str, text: str) -> bool:
    """Whether some attribute in text has a name under this prefix in it."""
    return re.search(r"""=\s*["'][^"']*(?<![\w.\-])%s:""" % re.escape(prefix), text) is not None


def _usable(name: str, known: set, scoped: Optional[bool]) -> bool:
    """Whether a name is a key of ours: one that parses, under a prefix that
    is declared or well known, and scoped or not as asked (None: either)."""
    if ":" not in name:
        return False
    try:
        scope, key = parse_key(name)
    except MetacrudError:
        return False
    if scoped is not None and (scope is not None) != scoped:
        return False
    return key.split(":", 1)[0] in known


def _is_element(entry: Entry) -> bool:
    """Whether an entry is a Dublin Core element of the package file."""
    return entry.scope is None and entry.key.startswith("dc:")


def _matched(children: List[_Child], wanted: List[Tuple[str, str, str]]
             ) -> Tuple[Dict[_Child, Tuple[str, str, str]], List[_Child]]:
    """Pair the children that are ours with what is wanted.

    Returns (for each child whose value changes, what it is to hold; the
    children no longer wanted).  What is paired is taken out of wanted,
    leaving what needs a new element.  A child whose value is still wanted
    keeps it, so that it keeps its attributes; the others of its name take
    the values left over, in order.
    """
    ours = [child for child in children if child.kind is not None]
    spare = []
    for child in ours:
        same = (child.kind, child.group, child.value)
        if same in wanted:
            wanted.remove(same)
        else:
            spare.append(child)
    changed: Dict[_Child, Tuple[str, str, str]] = {}
    removed = []
    for child in spare:
        new = next((item for item in wanted if item[:2] == (child.kind, child.group)), None)
        if new is None:
            removed.append(child)
        else:
            wanted.remove(new)
            changed[child] = new
    return changed, removed


@register
class EpubHandler(Handler):
    name = "epub"
    description = "EPUB book"
    extensions = (".epub",)
    storage = "the package file's <metadata> element"
    binary = True

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        return head.startswith(b"PK\x03\x04")

    def read_bytes(self, data: bytes) -> Metadata:
        return _Package(_Book(data).text).metadata()

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        book = _Book(data)
        if book.signed:
            raise MetacrudError("EPUB is signed")
        new = _Package(book.text).with_metadata(md)
        if new == book.text:
            return data
        return rewritten(book.zip, {book.path: new.encode("utf-8")}, [])

    def objections(self, data: bytes, md: Metadata) -> List[str]:
        package = _Package(_Book(data).text)
        required = REQUIRED + (REQUIRED_FROM_3 if package.version3 else ())
        held = package.metadata()
        removed = ["an EPUB must keep %s" % key for key in required
                   if held.get(key) and not md.get(key)]
        already = package.blank(held)
        return removed + [BLANK % key for key in package.blank(md) if key not in already]
