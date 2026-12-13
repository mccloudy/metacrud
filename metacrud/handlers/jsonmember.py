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

"""The 'metacrud' member of a JSON object, which holds the entries of a JSON
file or a notebook, in either of its two forms.

JSON-LD, the usual form: the member is a JSON-LD document about the file
(`"@id": ""`), so any RDF tool given the member reads statements.

    "metacrud": {
      "@context": {"@vocab": "urn:metacrud:local/",
                   "dc": "http://purl.org/dc/elements/1.1/", ...},
      "@id": "",
      "dc:title": "Survey",
      "dc:creator": ["Ada", "Ben"],
      "project": "Alpha",
      "csvw:tableSchema": {"csvw:column": {"@list": [
        {"csvw:name": "depth", "qudt:hasUnit": {"@id": "unit:M"}}]}}
    }

A key typed without a prefix is a bare name, which `@vocab` resolves.  One
value is written alone and several as an array; a value that names a term is
a link (`{"@id": ...}`), any other is text.  Scoped keys are descriptions of
their parts, as `nested` lays down, the columns a real list.

Plain, for whoever wants nothing to learn: every full key with its values,
and the prefixes.

    "metacrud": {
      "entries": {"dc:title": ["Survey"],
                  "column[depth].qudt:hasUnit": ["unit:M"]},
      "prefixes": {"dc": "http://purl.org/dc/elements/1.1/", ...}
    }

Both are always read.  A file keeps the form it has.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from ..model import (Entry, MetacrudError, FM_NS, FM_PREFIX, FORMER_LOCAL_NS, FORMER_NAME,
                     FORMER_NS, LOCAL_NS, LOCAL_PREFIX, Scope, STORED_FORMS, format_key,
                     format_line, parse_key, parse_line)
from ..nested import (COLUMN, CSVW_NS, CSVW_PREFIX, COLUMNS, PARTS, RDFS_NS, RDFS_PREFIX, SHEET,
                      TABLE_SCHEMA, TABLES, Part, address_of, nests, part_from, part_tree)

OURS = FM_PREFIX
# The member's name under the tool's former name: still read, and replaced
# by the current one on a write.
OUR_NAMES = (OURS, FORMER_NAME)
# The forms, the usual one first.
JSON_LD, PLAIN = STORED_FORMS["json"]

ENTRIES, PREFIXES = "entries", "prefixes"
CONTEXT, VOCAB, ID, LIST, PREFIX = "@context", "@vocab", "@id", "@list", "@prefix"
# Scoped entries that cannot be statements in a description, as lines.
SCOPED_LINES = "%s:scoped" % FM_PREFIX
# A JSON-LD term stands for a prefix by itself only when its address ends so.
_PREFIX_ENDINGS = ":/?#[]@"
UNREADABLE = "metacrud member is not understood"

Prefixes = Dict[str, str]


def held(document: Mapping[str, Any]) -> Optional[Any]:
    """The member an object holds, under its name or the former one; None
    when it has neither."""
    for name in OUR_NAMES:
        if name in document:
            return document[name]
    return None


def form_of(member: Any) -> str:
    """The form a 'metacrud' member is in.  Raises for a member in neither."""
    if isinstance(member, dict) and CONTEXT in member:
        return JSON_LD
    if isinstance(member, dict) and ENTRIES in member and PREFIXES in member:
        return PLAIN
    raise MetacrudError(UNREADABLE)


def chosen_form(existing: Any, named: Optional[str]) -> str:
    """The form to write: the one named, else the one the file has, else
    the usual one."""
    if named is not None:
        return named
    return JSON_LD if existing is None else form_of(existing)


def read_member(member: Any) -> Tuple[List[Entry], Prefixes]:
    """The entries and prefixes a 'metacrud' member holds, in either form."""
    if form_of(member) == PLAIN:
        return _read_plain(member)
    return _LinkedReader(member).read()


def build_member(entries: List[Entry], prefixes: Mapping[str, str],
                 form: str) -> Optional[Dict[str, Any]]:
    """The 'metacrud' member for these entries and prefixes, None when there
    is nothing to put in it."""
    if not entries and not prefixes:
        return None
    if form == PLAIN:
        return _plain(entries, prefixes)
    return _LinkedWriter(prefixes).member(entries)


# -- the plain form ---------------------------------------------------------

def _is_text_map(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(item, str) for item in value.values())


def _is_entries(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(values, list) and all(isinstance(item, str) for item in values)
        for values in value.values())


def _read_plain(member: Dict[str, Any]) -> Tuple[List[Entry], Prefixes]:
    if not _is_entries(member[ENTRIES]) or not _is_text_map(member[PREFIXES]):
        raise MetacrudError(UNREADABLE)
    entries: List[Entry] = []
    for full_key, values in member[ENTRIES].items():
        scope, key = _parsed(full_key)
        entries.extend(Entry(scope, key, value) for value in values)
    return entries, dict(member[PREFIXES])


def _plain(entries: List[Entry], prefixes: Mapping[str, str]) -> Dict[str, Any]:
    grouped: Dict[str, List[str]] = {}
    for entry in entries:
        grouped.setdefault(format_key(entry.scope, entry.key), []).append(entry.value)
    return {PREFIXES: dict(prefixes), ENTRIES: grouped}


def _parsed(full_key: str) -> Tuple[Any, str]:
    """A stored key as (scope, key).  Raises for one that is not a key."""
    try:
        return parse_key(full_key)
    except MetacrudError:
        raise MetacrudError(UNREADABLE)


# -- the JSON-LD form -------------------------------------------------------

def _is_local(prefixes: Mapping[str, str]) -> bool:
    """Whether the prefix for keys typed bare has its usual meaning here."""
    return prefixes.get(LOCAL_PREFIX, LOCAL_NS) == LOCAL_NS


class _LinkedWriter:
    """Builds the JSON-LD member for one set of prefixes."""

    def __init__(self, prefixes: Mapping[str, str]) -> None:
        self.prefixes = dict(prefixes)
        # A bare name stands for a key under the local prefix, unless it
        # would be taken for a prefix of the context.
        self.bare = _is_local(prefixes)
        self.keeps_local = False

    def member(self, entries: List[Entry]) -> Dict[str, Any]:
        parts = part_tree(entry for entry in entries if nests(entry))
        lines = [format_line(entry) for entry in entries
                 if entry.scope is not None and not nests(entry)]
        columns = [part for part in parts if part.is_column]
        tables = [self._description(part) for part in parts if part.is_table]
        others = [self._description(part) for part in parts
                  if not (part.is_column or part.is_table)]
        body = self._statements(entry for entry in entries if entry.scope is None)
        if columns:
            self._place(body, TABLE_SCHEMA, self._schema(columns))
        if tables:
            self._place(body, TABLES, tables)
        if others:
            self._place(body, PARTS, others)
        if lines:
            self._place(body, SCOPED_LINES, lines)
        member: Dict[str, Any] = {
            CONTEXT: self._context(bool(columns or tables), bool(tables), bool(others or lines)),
            ID: ""}
        member.update(body)
        return member

    def _schema(self, columns: List[Part]) -> Dict[str, Any]:
        """The table schema that describes some columns, in their order."""
        return {COLUMNS: {LIST: [self._description(part) for part in columns]}}

    def _place(self, body: Dict[str, Any], name: str, value: Any) -> None:
        """Put a structure in the member under its own name."""
        if name in body:
            raise MetacrudError("%s cannot be a key beside scoped keys in JSON-LD" % name)
        body[name] = value

    def _context(self, tabular: bool, tables: bool, ours: bool) -> Dict[str, Any]:
        prefixes = dict(self.prefixes)
        if self.bare and not self.keeps_local:
            prefixes.pop(LOCAL_PREFIX, None)
        if tabular:
            prefixes.setdefault(CSVW_PREFIX, CSVW_NS)
        if tables:
            prefixes.setdefault(RDFS_PREFIX, RDFS_NS)
        # Declared last: a reader drops this prefix again when no key uses
        # it, and a file written twice must come out the same.
        if ours and prefixes.get(FM_PREFIX, FM_NS) == FM_NS:
            prefixes.pop(FM_PREFIX, None)
            prefixes[FM_PREFIX] = FM_NS
        context: Dict[str, Any] = {VOCAB: LOCAL_NS}
        for prefix, address in prefixes.items():
            context[prefix] = _term(address)
        return context

    def _description(self, part: Part) -> Dict[str, Any]:
        """A part's description: what names it, then what is said about
        it, then a sheet's columns."""
        description: Dict[str, Any] = dict(part.labels())
        description.update(self._statements(part.entries()))
        if part.columns:
            description[TABLE_SCHEMA] = self._schema(part.columns)
        return description

    def _statements(self, entries: Iterable[Entry]) -> Dict[str, Any]:
        """Each key among the entries with its value, or its values in an array."""
        grouped: Dict[str, List[Any]] = {}
        for entry in entries:
            grouped.setdefault(self._name(entry.key), []).append(self._value(entry.value))
        return {name: values[0] if len(values) == 1 else values
                for name, values in grouped.items()}

    def _name(self, key: str) -> str:
        prefix, name = key.split(":", 1)
        if prefix != LOCAL_PREFIX or not self.bare:
            return key
        if name in self.prefixes:
            self.keeps_local = True
            return key
        return name

    def _value(self, value: str) -> Any:
        """A value: a link when it names a term or is an address, else text."""
        if address_of(value, self.prefixes) is None:
            return value
        if value.startswith(LOCAL_PREFIX + ":") and self.bare:
            self.keeps_local = True
        return {ID: value}


def _term(address: str) -> Any:
    """A prefix in a context: its address, said to be a prefix where JSON-LD
    would not take it for one."""
    if address[-1:] in _PREFIX_ENDINGS:
        return address
    return {ID: address, PREFIX: True}


class _LinkedReader:
    """Reads a member in the JSON-LD form, and only in the shape written here."""

    def __init__(self, member: Dict[str, Any]) -> None:
        self.member = member
        self.prefixes = self._prefixes(member[CONTEXT])
        # A member written under the tool's former name calls the tool's
        # own terms by that name.
        self.former = self.prefixes.get(FORMER_NAME) == FORMER_NS
        if self.former:
            del self.prefixes[FORMER_NAME]
            self.prefixes[FM_PREFIX] = FM_NS
        if member.get(ID, "") != "":
            raise MetacrudError(UNREADABLE)

    def _prefixes(self, context: Any) -> Prefixes:
        if not isinstance(context, dict) or context.get(VOCAB) not in (LOCAL_NS, FORMER_LOCAL_NS):
            raise MetacrudError(UNREADABLE)
        prefixes: Prefixes = {}
        for prefix, term in context.items():
            if prefix != VOCAB:
                prefixes[prefix] = _address(term)
        return prefixes

    def read(self) -> Tuple[List[Entry], Prefixes]:
        entries: List[Entry] = []
        for name, value in self.member.items():
            if name not in (CONTEXT, ID):
                entries.extend(self._entries(name, value))
        return entries, self.prefixes

    def _entries(self, name: str, value: Any) -> List[Entry]:
        """The entries one member of the document stands for."""
        name = self._current(name)
        values = _values(value)
        if name == SCOPED_LINES and values is not None:
            return [_line_entry(line) for line in values]
        if values is not None:
            return [Entry(None, self._key(name), text) for text in values]
        if name == TABLE_SCHEMA:
            return self._described(_columns(value), COLUMN, None)
        if name in (TABLES, PARTS):
            return self._described(value if isinstance(value, list) else [value],
                                   SHEET if name == TABLES else None, None)
        raise MetacrudError(UNREADABLE)

    def _described(self, descriptions: List[Any], kind: Optional[str],
                   outer: Scope) -> List[Entry]:
        entries: List[Entry] = []
        for description in descriptions:
            entries.extend(self._part(description, kind, outer))
        return entries

    def _part(self, description: Any, kind: Optional[str], outer: Scope) -> List[Entry]:
        """The entries one part's description stands for, a sheet's with
        those of its columns."""
        if not isinstance(description, dict):
            raise MetacrudError(UNREADABLE)
        found: Dict[str, List[str]] = {}
        for name, value in description.items():
            if kind == SHEET and name == TABLE_SCHEMA:
                continue
            values = _values(value)
            if values is None:
                raise MetacrudError(UNREADABLE)
            found[self._key(self._current(name))] = values
        part = part_from(found, kind, outer)
        if part is None:
            raise MetacrudError(UNREADABLE)
        if kind != SHEET or TABLE_SCHEMA not in description:
            return part.entries()
        return part.entries() + self._described(_columns(description[TABLE_SCHEMA]),
                                                COLUMN, part.scope)

    def _current(self, name: str) -> str:
        """A member's name as it is written now."""
        old = FORMER_NAME + ":"
        if self.former and name.startswith(old):
            return FM_PREFIX + ":" + name[len(old):]
        return name

    def _key(self, name: str) -> str:
        """The key a member's name stands for; a bare name is a local key."""
        if name.startswith("@"):
            raise MetacrudError(UNREADABLE)
        full = name if ":" in name else "%s:%s" % (LOCAL_PREFIX, name)
        scope, key = _parsed(full)
        if scope is not None or key != full or key.split(":", 1)[0] not in self._usable():
            raise MetacrudError(UNREADABLE)
        return key

    def _usable(self) -> Prefixes:
        usable = dict(self.prefixes)
        usable.setdefault(LOCAL_PREFIX, LOCAL_NS)
        return usable


def _address(term: Any) -> str:
    """The address a context gives a prefix."""
    if isinstance(term, str):
        return term
    if isinstance(term, dict) and set(term) == {ID, PREFIX} and isinstance(term[ID], str):
        return term[ID]
    raise MetacrudError(UNREADABLE)


def _values(value: Any) -> Optional[List[str]]:
    """The values a member holds: text, a link, or an array of those.  None
    for anything else."""
    items = value if isinstance(value, list) else [value]
    values = []
    for item in items:
        if isinstance(item, dict) and set(item) == {ID} and isinstance(item[ID], str):
            item = item[ID]
        if not isinstance(item, str):
            return None
        values.append(item)
    return values


def _columns(schema: Any) -> List[Any]:
    """The column descriptions in a table schema of the shape written here."""
    if not isinstance(schema, dict) or set(schema) != {COLUMNS}:
        raise MetacrudError(UNREADABLE)
    columns = schema[COLUMNS]
    if not isinstance(columns, dict) or set(columns) != {LIST} or not isinstance(
            columns[LIST], list):
        raise MetacrudError(UNREADABLE)
    return columns[LIST]


def _line_entry(line: str) -> Entry:
    """The scoped entry a "key = value" line stands for."""
    key, value = parse_line(line)
    scope, key = _parsed(key)
    if scope is None:
        raise MetacrudError(UNREADABLE)
    return Entry(scope, key, value)
