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

"""Format-independent metadata model.

Metadata is a list of entries plus a table of prefix declarations.  An entry is
(scope, key, value):

    scope  None for "the file itself", or (type, name) such as ("column", "air_temp");
           a part of a part has the part it is in as a third member:
           ("column", "depth", ("sheet", "Summary"))
    key    a prefixed name such as "dc:title" or "qudt:hasUnit"
    value  a string

The same key may appear more than once (multi-valued).  The textual form of an
entry, used on the command line and in the text-file block, is

    dc:title = Station 12 weather observations
    column[air_temp].qudt:hasUnit = unit:DEG_C
    sheet[Summary].column[depth].qudt:hasUnit = unit:M
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Iterable, List, Mapping, Optional, Sequence, Tuple, Dict

# (type, name), or (type, name, the scope of the part it is in).
Scope = Optional[tuple]


class MetacrudError(Exception):
    """Any error metacrud reports to a user.

    Raised for a file that cannot be read or written (missing, damaged,
    encrypted, of an unsupported kind), for a key or prefix that is not valid,
    and for a value a format cannot hold.  The message is one line, written
    for the person who made the request; a message about a file names the
    file first.

    Example:
        >>> try:
        ...     metacrud.parse_key("not a key")
        ... except metacrud.MetacrudError as error:
        ...     print(str(error).split(":")[0])
        invalid key 'local
    """


# The namespace of the terms metacrud itself defines.
FM_PREFIX = "metacrud"
FM_NS = "urn:metacrud:1.0/"

# The names metacrud defines there.  A key typed without a prefix used to be
# stored in that namespace too, so any other name found in it is such a key.
OWN_TERMS = frozenset(["scoped", "prefixes", "part", "partType", "partName"])

# The forms a format that has more than one can keep its entries in, by the
# kind of format, the usual form first.  JSON: JSON-LD, or a plain member.
# XMP: plain lines, or RDF structures and links.
STORED_FORMS = {"json": ("json-ld", "plain"), "xmp": ("plain", "rdf")}

# The namespace of keys typed without a prefix ("project" -> "local:project"):
# a user's own words, kept apart from metacrud's terms.
LOCAL_PREFIX = "local"
LOCAL_NS = "urn:metacrud:local/"

# The tool has had other names, and files written under them are still read
# and are rewritten in the current form the next time they are saved.  Each
# name is assembled from pieces so that a bulk rename cannot rewrite it.
#
# The latest: its namespaces, its prefix (the name itself) and the marker
# "---NAME 1.0---" were as they are now, with that name in them.
FORMER_NAME = "im" + "print"
FORMER_NS = "urn:%s:1.0/" % FORMER_NAME
FORMER_LOCAL_NS = "urn:%s:local/" % FORMER_NAME

# The first ("filemeta"): this namespace, the prefix "fm" and the marker
# "---filemeta 1.0---".
LEGACY_NS = "urn:" + "file" + "meta:1.0/"
LEGACY_NAME = "file" + "meta"

FORMER_NAMES = (FORMER_NAME, LEGACY_NAME)
FORMER_OWN_NS = (FORMER_NS, LEGACY_NS)

# The first line of the block of key = value lines that text files, archive
# comments and the like hold, as a pattern: under the current name or a
# former one.  BLOCK_START is the line written now.
BLOCK_VERSION = "1.0"
BLOCK_START = "---%s %s---" % (FM_PREFIX, BLOCK_VERSION)
BLOCK_START_PATTERN = r"---(?:%s) [0-9][0-9.]*---" % "|".join((FM_PREFIX,) + FORMER_NAMES)

# Well-known prefixes.  Declared automatically the first time they are used.
KNOWN_PREFIXES: Dict[str, str] = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcmitype": "http://purl.org/dc/dcmitype/",
    "xmp": "http://ns.adobe.com/xap/1.0/",
    "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
    "photoshop": "http://ns.adobe.com/photoshop/1.0/",
    "pdf": "http://ns.adobe.com/pdf/1.3/",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "qudt": "http://qudt.org/schema/qudt/",
    "unit": "http://qudt.org/vocab/unit/",
    "quantitykind": "http://qudt.org/vocab/quantitykind/",
    "csvw": "http://www.w3.org/ns/csvw#",
    "schema": "https://schema.org/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "prov": "http://www.w3.org/ns/prov#",
    "dcat": "http://www.w3.org/ns/dcat#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    FM_PREFIX: FM_NS,
    LOCAL_PREFIX: LOCAL_NS,
}

# Friendly names accepted on input.  Output always shows the prefixed key.
ALIASES: Dict[str, str] = {
    "title": "dc:title",
    "author": "dc:creator",
    "creator": "dc:creator",
    "summary": "dc:description",
    "description": "dc:description",
    "keywords": "dc:subject",
    "keyword": "dc:subject",
    "tags": "dc:subject",
    "subject": "dc:subject",
    "rights": "dc:rights",
    "copyright": "dc:rights",
    "owner": "xmpRights:Owner",
    "publisher": "dc:publisher",
    "contributor": "dc:contributor",
    "language": "dc:language",
    "identifier": "dc:identifier",
    "source": "dc:source",
    "date": "dc:date",
}

# Keys that hold exactly one value (XMP language alternatives / single text).
SINGLE_VALUED = {"dc:title", "dc:description", "dc:rights"}


def split_values(key: str, value: str, separator: str) -> List[str]:
    """Split several values typed as one.

    The spaces around each piece are dropped, and so are empty pieces.  A
    key that holds one value, such as ``dc:title``, is never split.

    Args:
        key: The key the values are for, in full (``"dc:subject"``).
        value: The text that was typed.
        separator: The text to split at, such as ``","``.

    Returns:
        The values, in the order typed.

    Raises:
        MetacrudError: The separator is empty.

    Example:
        >>> metacrud.split_values("dc:subject", "sales, finance,", ",")
        ['sales', 'finance']
        >>> metacrud.split_values("dc:title", "Sales, by region", ",")
        ['Sales, by region']
    """
    if not separator:
        raise MetacrudError("the text to split values at is empty")
    if key in SINGLE_VALUED:
        return [value]
    pieces = [piece.strip() for piece in value.split(separator)]
    return [piece for piece in pieces if piece]


_NCNAME = r"[A-Za-z_][A-Za-z0-9_.\-]*"
_KEY_RE = re.compile(r"^(?:(%s):)?(%s)$" % (_NCNAME, _NCNAME))
_SCOPED_RE = re.compile(
    r"(?P<stype>[A-Za-z_][A-Za-z0-9_\-]*)\[(?P<sname>(?:[^\]\\]|\\.)*)\]\.(?P<rest>.*)$",
    re.S,
)


@dataclass(frozen=True)
class Entry:
    """One key and one value, about a file or about one part of it.

    A key with several values is several entries.  An entry cannot be
    changed; make another.

    Attributes:
        scope: The part of the file the entry is about, None for the file as
            a whole.  A part is a tuple of its kind and its name, such as
            ``("column", "depth")``; a part of a part has the outer part as
            a third item, ``("column", "depth", ("sheet", "Summary"))``.
        key: The key in full, a prefix and a name: ``"dc:title"``.
        value: The value, as text.

    Example:
        >>> entry = metacrud.Entry(("column", "depth"), "qudt:hasUnit", "unit:M")
        >>> entry.key, entry.value
        ('qudt:hasUnit', 'unit:M')
        >>> metacrud.format_key(entry.scope, entry.key)
        'column[depth].qudt:hasUnit'
    """
    scope: Scope
    key: str
    value: str


def _esc_scope(name: str) -> str:
    return name.replace("\\", "\\\\").replace("]", "\\]").replace("\n", "\\n")


def _unesc_scope(name: str) -> str:
    out, i = [], 0
    while i < len(name):
        c = name[i]
        if c == "\\" and i + 1 < len(name):
            nxt = name[i + 1]
            out.append("\n" if nxt == "n" else nxt)
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def current_key(key: str) -> str:
    """The key as it is stored now: 'metacrud:project', which is how a key
    typed without a prefix used to be stored, is 'local:project'.  Any other
    key, and a term of metacrud's own, is returned as it is."""
    prefix, colon, name = key.partition(":")
    if colon and prefix == FM_PREFIX and name not in OWN_TERMS:
        return "%s:%s" % (LOCAL_PREFIX, name)
    return key


def normalize_key(key: str) -> str:
    """Resolve aliases and bare names: 'title' -> 'dc:title', 'project' -> 'local:project'."""
    key = key.strip()
    if ":" not in key:
        if key.lower() in ALIASES:
            return ALIASES[key.lower()]
        key = "%s:%s" % (LOCAL_PREFIX, key)
    if not _KEY_RE.match(key):
        raise MetacrudError(
            "invalid key %r: use prefix:name with letters, digits, '_', '-' or '.' "
            "(the name must not start with a digit)" % key
        )
    return key


def scope_in(outer: Scope, kind: str, name: str) -> tuple:
    """The scope of a part: ('column', 'depth'), or with the part it is in,
    ('column', 'depth', ('sheet', 'Summary'))."""
    return (kind, name) if outer is None else (kind, name, outer)


def scope_within(scope: Scope) -> Scope:
    """The scope of the part that a part is in: ('sheet', 'Summary') for a
    column of that sheet, None for a part of the file itself."""
    return scope[2] if scope is not None and len(scope) > 2 else None


def _scope_and_rest(text: str) -> Tuple[Scope, int]:
    """The scope a key as typed begins with, outermost part first, and where
    the rest of the key starts."""
    scope: Scope = None
    start = 0
    while True:
        m = _SCOPED_RE.match(text, start)
        if not m:
            return scope, start
        scope = scope_in(scope, m.group("stype"), _unesc_scope(m.group("sname")))
        start = m.start("rest")


def parse_key(text: str) -> Tuple[Scope, str]:
    """Take a key as typed apart into the part it is about and the key itself.

    A short name is replaced by the key it stands for (``title`` is
    ``dc:title``), and a name with no prefix is put under ``local``.  A part
    of a part is written outermost first.

    Args:
        text: The key as typed, such as ``"column[depth].qudt:hasUnit"``.

    Returns:
        The scope (None for the whole file, else a tuple as in
        :class:`Entry`) and the key in full.

    Raises:
        MetacrudError: The text is not a key.

    Example:
        >>> metacrud.parse_key("title")
        (None, 'dc:title')
        >>> metacrud.parse_key("column[depth].qudt:hasUnit")
        (('column', 'depth'), 'qudt:hasUnit')
        >>> metacrud.parse_key("sheet[Summary].column[depth].project")
        (('column', 'depth', ('sheet', 'Summary')), 'local:project')
    """
    text = text.strip()
    scope, start = _scope_and_rest(text)
    return scope, normalize_key(text[start:])


def split_scope(text: str) -> Tuple[str, str]:
    """Split a key as typed into its scope text and the rest.

    'column[air_temp].dc:de' gives ('column[air_temp].', 'dc:de'); a key with
    no scope gives ('', text).  Nothing is checked or normalized.
    """
    _, start = _scope_and_rest(text)
    return text[:start], text[start:]


def format_scope(scope: tuple) -> str:
    """Write a part of a file the way a key names it.

    Args:
        scope: The part, a tuple as in :class:`Entry`.  Not None.

    Returns:
        The part as text, a part of a part outermost first.

    Example:
        >>> metacrud.format_scope(("column", "depth"))
        'column[depth]'
        >>> metacrud.format_scope(("column", "depth", ("sheet", "Summary")))
        'sheet[Summary].column[depth]'
    """
    own = "%s[%s]" % (scope[0], _esc_scope(scope[1]))
    outer = scope_within(scope)
    return own if outer is None else "%s.%s" % (format_scope(outer), own)


def format_key(scope: Scope, key: str) -> str:
    """Write a key with the part it is about, the reverse of :func:`parse_key`.

    Args:
        scope: The part the key is about, None for the whole file.
        key: The key in full, such as ``"dc:title"``.

    Returns:
        The key as it is typed and shown.

    Example:
        >>> metacrud.format_key(None, "dc:title")
        'dc:title'
        >>> metacrud.format_key(("column", "depth"), "qudt:hasUnit")
        'column[depth].qudt:hasUnit'
    """
    if scope is None:
        return key
    return "%s.%s" % (format_scope(scope), key)


def escape_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def unescape_value(value: str) -> str:
    out, i = [], 0
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append({"n": "\n", "r": "\r", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def format_line(entry: Entry) -> str:
    """One 'key = value' line (no comment marker)."""
    return "%s = %s" % (format_key(entry.scope, entry.key), escape_value(entry.value))


def parse_line(line: str) -> Tuple[str, str]:
    """Split a 'key = value' line on the first '=' outside a [scope].  Returns raw (key, value)."""
    _, offset = _scope_and_rest(line)
    eq = line.find("=", offset)
    if eq < 0:
        raise MetacrudError("not a key = value line: %r" % line)
    key = line[:eq].strip()
    value = line[eq + 1:]
    if value.startswith(" "):
        value = value[1:]
    return key, unescape_value(value.rstrip("\r\n"))


class Metadata:
    """The metadata of one file: its entries in order, and its prefixes.

    :func:`read` returns one, :func:`write` stores one.  An empty one is made
    with ``Metadata()`` and filled with :meth:`set` and :meth:`add`.  Two are
    equal when they hold the same entries, in any order.

    Attributes:
        entries: The entries (:class:`Entry`), in the order stored.
        prefixes: The prefixes the file declares, each with its address.
        offered: Further prefixes that may be used without being declared,
            such as those of local vocabularies.  Not stored; one is
            declared when a key or value uses it.
        opaque: Keys the file holds that metacrud shows but cannot edit.
        notes: What the reader has to say about the file, such as a part
            of the metadata it could not read.  Never stored.
        form: For a format with two forms (JSON, XMP), the one the file is
            in, or the one to write; None when the file shows neither.

    Example:
        >>> md = metacrud.Metadata()
        >>> md.set("dc:title", ["Harbor survey"])
        >>> md.add("dc:subject", "tides")
        >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
        >>> for line in md.lines():
        ...     print(line)
        @prefix dc = http://purl.org/dc/elements/1.1/
        @prefix qudt = http://qudt.org/schema/qudt/
        @prefix unit = http://qudt.org/vocab/unit/
        dc:title = Harbor survey
        dc:subject = tides
        column[depth].qudt:hasUnit = unit:M
    """

    def __init__(self) -> None:
        self.entries: List[Entry] = []
        self.prefixes: Dict[str, str] = {}
        # Further prefixes that may be used without being declared first, such
        # as those of local vocabularies.  They are not part of the file's
        # metadata: one is declared, like a well-known prefix, when it is used.
        self.offered: Mapping[str, str] = {}
        # Keys present in the file that metacrud cannot edit (structured XMP values).
        self.opaque: List[str] = []
        # What the reader has to say about the file, for the user and never
        # stored: part of the metadata could not be read, for instance.
        self.notes: List[str] = []
        # The form the entries are kept in, for a format that has more than
        # one (JSON, XMP).  A reader says which the file has, None when the
        # file shows neither; a write is in the form named here.
        self.form: Optional[str] = None

    # -- prefixes -----------------------------------------------------------
    def declare_prefix(self, prefix: str, iri: str) -> None:
        """Declare a prefix, or give a declared one another address.

        Prefixes of the well-known vocabularies (``dc``, ``dcterms``, ``qudt``,
        ``csvw`` and others) need no declaring.

        Args:
            prefix: The prefix, without the colon.
            iri: The address of its namespace.  Angle brackets around it are
                dropped.

        Raises:
            MetacrudError: The prefix is not a name, is reserved (``xml``,
                ``xmlns``, ``rdf``, ``x``), or the address is empty or has
                white space in it.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.declare_prefix("lab", "http://lab.example/ns#")
            >>> md.set("lab:probe", ["P-7"])
            >>> md.prefixes
            {'lab': 'http://lab.example/ns#'}
        """
        if not re.match("^%s$" % _NCNAME, prefix):
            raise MetacrudError("invalid prefix %r" % prefix)
        if prefix in ("xml", "xmlns", "rdf", "x"):
            raise MetacrudError("prefix %r is reserved" % prefix)
        iri = iri.strip()
        if iri.startswith("<") and iri.endswith(">"):
            iri = iri[1:-1]
        if not iri or any(c.isspace() for c in iri):
            raise MetacrudError("invalid namespace IRI %r" % iri)
        self.prefixes[prefix] = iri

    def ensure_prefix(self, key: str) -> None:
        """Make sure the prefix of a key is declared, declaring a known one.

        :meth:`set` and :meth:`add` call this; it is seldom needed otherwise.

        Args:
            key: The key in full, such as ``"dc:title"``.

        Raises:
            MetacrudError: The prefix is neither declared, well known nor
                offered.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.ensure_prefix("dcterms:license")
            >>> md.prefixes
            {'dcterms': 'http://purl.org/dc/terms/'}
            >>> md.ensure_prefix("lab:probe")
            Traceback (most recent call last):
                ...
            metacrud.model.MetacrudError: unknown prefix 'lab': declare it first, e.g. ...
        """
        prefix = key.split(":", 1)[0]
        if prefix in self.prefixes:
            return
        address = self._offered_address(prefix)
        if address:
            self.prefixes[prefix] = address
            return
        raise MetacrudError(
            "unknown prefix %r: %sdeclare it first, e.g. "
            "metacrud prefix FILE %s=http://example.org/ns/"
            % (prefix, self._prefix_hint(key), prefix)
        )

    def _offered_address(self, prefix: str) -> str:
        """The address of a prefix that needs no declaring, '' for any other."""
        if prefix in self.offered:
            return self.offered[prefix]
        return KNOWN_PREFIXES.get(prefix, "")

    def _prefix_hint(self, key: str) -> str:
        """'did you mean ...? Otherwise ' when the key's prefix is close to a usable one."""
        prefix, _, name = key.partition(":")
        usable = sorted(set(self.prefixes) | set(KNOWN_PREFIXES) | set(self.offered))
        close = difflib.get_close_matches(prefix, usable, n=1, cutoff=0.75)
        if not close:
            return ""
        return "did you mean %s:%s? Otherwise " % (close[0], name)

    def _ensure_value_prefix(self, value: str) -> None:
        """Auto-declare a well-known prefix used in a value such as 'unit:DEG_C'."""
        m = re.match(r"^(%s):[^\s/][^\s]*$" % _NCNAME, value)
        if m and m.group(1) not in self.prefixes and self._offered_address(m.group(1)):
            self.prefixes[m.group(1)] = self._offered_address(m.group(1))

    def _holds_former_bare_keys(self) -> bool:
        """Whether a key under metacrud's prefix that is not a term of
        metacrud's is one typed without a prefix: so it is unless the file
        gives either prefix to a namespace of its own."""
        return (self.prefixes.get(FM_PREFIX, FM_NS) == FM_NS
                and self.prefixes.get(LOCAL_PREFIX, LOCAL_NS) == LOCAL_NS)

    def _current(self, key: str) -> str:
        """The key as it is stored now, for one given in the former way."""
        return current_key(key) if self._holds_former_bare_keys() else key

    # -- CRUD ---------------------------------------------------------------
    def get(self, key: str, scope: Scope = None) -> List[str]:
        """The values of a key.

        Args:
            key: The key in full.  Short names are not resolved here; use
                :func:`parse_key` for a key as typed.
            scope: The part of the file the key is about, None for the whole
                file.

        Returns:
            The values in the order stored; an empty list when there are none.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:creator", ["Ann Lee", "Bo Chen"])
            >>> md.get("dc:creator")
            ['Ann Lee', 'Bo Chen']
            >>> md.get("dc:creator", ("column", "depth"))
            []
        """
        key = self._current(key)
        return [e.value for e in self.entries if e.key == key and e.scope == scope]

    def set(self, key: str, values: Iterable[str], scope: Scope = None) -> None:
        """Replace every value of a key with the values given.

        The values take the place of the first old one, so the key stays where
        it was among the entries.  An empty list removes the key.  A well-known
        prefix used by the key, or by a value such as ``unit:M``, is declared.

        Args:
            key: The key in full.
            values: The values; each is stored as text.
            scope: The part of the file the key is about, None for the whole
                file.

        Raises:
            MetacrudError: The key's prefix is unknown, a value has control
                characters in it, or several values are given for a key that
                holds one (``dc:title``, ``dc:description``, ``dc:rights``).

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:title", ["Draft"])
            >>> md.set("dc:title", ["Harbor survey"])
            >>> md.get("dc:title")
            ['Harbor survey']
            >>> md.set("dc:title", [])
            >>> md.entries
            []
        """
        values = [str(v) for v in values]
        key = self._current(key)
        if key in SINGLE_VALUED and len(values) > 1:
            raise MetacrudError("%s holds a single value" % key)
        self.ensure_prefix(key)
        for v in values:
            if re.search("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", v):
                raise MetacrudError("value for %s contains control characters" % key)
            self._ensure_value_prefix(v)
        new = [Entry(scope, key, v) for v in values]
        out, placed = [], False
        for e in self.entries:
            if e.key == key and e.scope == scope:
                if not placed:
                    out.extend(new)
                    placed = True
            else:
                out.append(e)
        if not placed:
            out.extend(new)
        self.entries = out

    def add(self, key: str, value: str, scope: Scope = None) -> None:
        """Give a key one more value, unless it has that value already.

        Args:
            key: The key in full.
            value: The value to add.
            scope: The part of the file the key is about, None for the whole
                file.

        Raises:
            MetacrudError: As for :meth:`set`.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.add("dc:subject", "tides")
            >>> md.add("dc:subject", "harbor")
            >>> md.add("dc:subject", "tides")
            >>> md.get("dc:subject")
            ['tides', 'harbor']
        """
        existing = self.get(key, scope)
        if value in existing:
            return
        self.set(key, existing + [value], scope)

    def delete(self, key: str, scope: Scope = None, value: Optional[str] = None) -> int:
        """Remove a key, or one of its values.

        Args:
            key: The key in full.
            scope: The part of the file the key is about, None for the whole
                file.
            value: The one value to remove; None removes them all.

        Returns:
            How many entries were removed.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:subject", ["tides", "harbor"])
            >>> md.delete("dc:subject", value="tides")
            1
            >>> md.delete("dc:subject")
            1
            >>> md.delete("dc:subject")
            0
        """
        key = self._current(key)
        before = len(self.entries)
        self.entries = [
            e for e in self.entries
            if not (e.key == key and e.scope == scope and (value is None or e.value == value))
        ]
        return before - len(self.entries)

    def by_scope(self) -> List[Tuple[Scope, List[Entry]]]:
        """The entries grouped by the part of the file they describe.

        Returns:
            Pairs of a scope and its entries, the whole file first (scope
            None) and then each part in the order it first appears.  A group
            is never empty.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("qudt:hasUnit", ["unit:M"], ("column", "depth"))
            >>> md.set("dc:title", ["Harbor survey"])
            >>> [(scope, [entry.key for entry in entries]) for scope, entries in md.by_scope()]
            [(None, ['dc:title']), (('column', 'depth'), ['qudt:hasUnit'])]
        """
        groups: Dict[Scope, List[Entry]] = {}
        for entry in self.entries:
            groups.setdefault(entry.scope, []).append(entry)
        whole = [(None, groups.pop(None))] if None in groups else []
        return whole + list(groups.items())

    def clear(self) -> None:
        """Remove every entry and every prefix declaration.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:title", ["Harbor survey"])
            >>> md.clear()
            >>> md.is_empty()
            True
        """
        self.entries = []
        self.prefixes = {}

    def is_empty(self) -> bool:
        """Whether there is nothing to store: no entry and no prefix.

        Returns:
            True when there are no entries and no declared prefixes.

        Example:
            >>> metacrud.Metadata().is_empty()
            True
        """
        return not self.entries and not self.prefixes

    # -- helpers ------------------------------------------------------------
    def used_prefixes(self) -> Dict[str, str]:
        """The prefixes to store with the entries.

        Returns:
            The declared prefixes with their addresses, and with them every
            well-known prefix that a key uses.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.entries.append(metacrud.Entry(None, "dc:title", "Harbor survey"))
            >>> md.prefixes
            {}
            >>> md.used_prefixes()
            {'dc': 'http://purl.org/dc/elements/1.1/'}
        """
        out = dict(self.prefixes)
        for e in self.entries:
            p = e.key.split(":", 1)[0]
            if p not in out and p in KNOWN_PREFIXES:
                out[p] = KNOWN_PREFIXES[p]
        return out

    def lines(self) -> List[str]:
        r"""The text form: a line for each prefix, then one for each entry.

        This is what a text file's block holds and what ``metacrud export
        --format lines`` prints.  A line break in a value is written ``\n``.

        Returns:
            The lines, without line endings.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:title", ["Harbor survey"])
            >>> md.lines()
            ['@prefix dc = http://purl.org/dc/elements/1.1/', 'dc:title = Harbor survey']
        """
        out = ["@prefix %s = %s" % (p, iri) for p, iri in self.used_prefixes().items()]
        out.extend(format_line(e) for e in self.entries)
        return out

    @classmethod
    def from_lines(cls, lines: Iterable[str]) -> "Metadata":
        """Read the text form, the reverse of :meth:`lines`.

        Empty lines are passed over, and so is a line whose key is not a key.

        Args:
            lines: The lines, with or without their line endings.

        Returns:
            The metadata the lines hold.

        Raises:
            MetacrudError: A line that is not a prefix line has no ``=``.

        Example:
            >>> md = metacrud.Metadata.from_lines([
            ...     "@prefix dc = http://purl.org/dc/elements/1.1/",
            ...     "dc:title = Harbor survey",
            ...     "column[depth].dc:description = Depth below the surface"])
            >>> md.get("dc:title")
            ['Harbor survey']
            >>> md.get("dc:description", ("column", "depth"))
            ['Depth below the surface']
        """
        md = cls()
        for raw in lines:
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            if line.startswith("@prefix"):
                body = line[len("@prefix"):].strip()
                name, _, iri = body.partition("=")
                iri = iri.strip()
                if iri.startswith("<") and iri.endswith(">"):
                    iri = iri[1:-1]
                if name.strip() and iri:
                    md.prefixes[name.strip().rstrip(":")] = iri
                continue
            key, value = parse_line(line)
            try:
                scope, k = parse_key(key)
            except MetacrudError:
                continue  # tolerate lines we do not understand
            md.entries.append(Entry(scope, k, value))
        return md

    def migrate_legacy(self) -> "Metadata":
        """Put what was stored in a former way into the current one.

        Keys under a former name of the tool move to its prefix, and keys that
        were typed without a prefix, which used to be kept under the tool's
        own prefix, move to ``local``.  :func:`read` and :func:`write` do this
        themselves; it matters only for metadata built some other way.

        Returns:
            This object, changed in place.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.entries.append(metacrud.Entry(None, "metacrud:project", "Apollo"))
            >>> [entry.key for entry in md.migrate_legacy().entries]
            ['local:project']
        """
        former = [prefix for prefix, iri in self.prefixes.items() if iri in FORMER_OWN_NS]
        # A line may name the former prefix in a file that declares it
        # somewhere this object does not show, as an XMP packet does.
        if FORMER_NAME not in self.prefixes:
            former.append(FORMER_NAME)
        for prefix in former:
            self._move_to_own_prefix(prefix)
        for prefix, iri in self.prefixes.items():
            if iri == FORMER_LOCAL_NS:
                self.prefixes[prefix] = LOCAL_NS
        return self._migrate_bare_keys()

    def _move_to_own_prefix(self, prefix: str) -> None:
        """Put the keys under prefix, which names a former namespace of the
        tool, under the tool's own prefix."""
        old = prefix + ":"
        moved = [
            Entry(e.scope, FM_PREFIX + ":" + e.key[len(old):], e.value)
            if e.key.startswith(old) else e
            for e in self.entries
        ]
        if moved == self.entries and prefix not in self.prefixes:
            return
        self.entries = moved
        self.prefixes.pop(prefix, None)
        self.prefixes[FM_PREFIX] = FM_NS

    def _migrate_bare_keys(self) -> "Metadata":
        """Move keys typed without a prefix out of metacrud's namespace."""
        if not self._holds_former_bare_keys():
            return self
        moved = [Entry(e.scope, current_key(e.key), e.value) for e in self.entries]
        if moved != self.entries:
            self.entries = moved
            self.prefixes[LOCAL_PREFIX] = LOCAL_NS
        if not any(e.key.startswith(FM_PREFIX + ":") for e in self.entries):
            self.prefixes.pop(FM_PREFIX, None)
        return self

    def copy(self) -> "Metadata":
        """A separate copy: changing one leaves the other as it was.

        Returns:
            New metadata with the same entries, prefixes, notes and form.

        Example:
            >>> md = metacrud.Metadata()
            >>> md.set("dc:title", ["Harbor survey"])
            >>> other = md.copy()
            >>> other.set("dc:title", ["Reef survey"])
            >>> md.get("dc:title")
            ['Harbor survey']
        """
        md = Metadata()
        md.entries = list(self.entries)
        md.prefixes = dict(self.prefixes)
        md.opaque = list(self.opaque)
        md.notes = list(self.notes)
        md.form = self.form
        return md

    def __eq__(self, other) -> bool:
        return (
            isinstance(other, Metadata)
            and sorted(map(format_line, self.entries)) == sorted(map(format_line, other.entries))
        )


def _uses(entry: Entry, prefix: str) -> bool:
    return entry.key.startswith(prefix + ":") or entry.value.startswith(prefix + ":")


def prefixes_beside_native(md: "Metadata", others: List[Entry],
                           native: Sequence[str]) -> Dict[str, str]:
    """The prefixes to store with others, the entries of md that a format
    does not keep in fields of its own.  A well-known prefix of the keys
    it does keep there (native) is left out when none of the others uses
    it."""
    prefixes = md.used_prefixes()
    for prefix in native:
        unused = not any(_uses(entry, prefix) for entry in others)
        if unused and prefixes.get(prefix) == KNOWN_PREFIXES[prefix]:
            del prefixes[prefix]
    return prefixes
