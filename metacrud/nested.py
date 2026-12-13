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

"""Scoped entries as descriptions of the parts of a file.

An entry about one named part of a file (`column[depth].qudt:hasUnit =
unit:M`) says something about that part, not about the file.  Written as RDF
the part is a description of its own, reached from the file's:

    a column      csvw:tableSchema -> csvw:column -> one description for each
                  column, named by csvw:name (CSV on the Web)
    a sheet       csvw:table -> one description for each sheet, named by
                  rdfs:label, its columns under its own csvw:tableSchema
    another part  metacrud:part -> one description for each part, with
                  metacrud:partType and metacrud:partName

CSV on the Web has no word for a workbook or a sheet.  Its group of tables,
each with its own columns, is the nearest thing a standard has, so a sheet
is one of those tables.  It gives a table no property for a name (csvw:name
is a column's, csvw:url wants an address), which is why the sheet's name is
an rdfs:label.

A part of a part (`sheet[Summary].column[depth]`) is described inside the
description of the part it is in.  The Turtle export nests to any depth; the
forms stored in a file nest a sheet's columns and keep anything deeper or
stranger as a line (see nests).

This module is that mapping, both ways, for every form that can nest:
Turtle, XMP, JSON-LD.  It also says which values are links to terms and not
text.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from .model import Entry, FM_NS, FM_PREFIX, KNOWN_PREFIXES, Scope, scope_in, scope_within

COLUMN = "column"
SHEET = "sheet"

CSVW_PREFIX = "csvw"
CSVW_NS = KNOWN_PREFIXES[CSVW_PREFIX]
TABLE_SCHEMA = "%s:tableSchema" % CSVW_PREFIX
COLUMNS = "%s:column" % CSVW_PREFIX
COLUMN_NAME = "%s:name" % CSVW_PREFIX
TABLES = "%s:table" % CSVW_PREFIX

RDFS_PREFIX = "rdfs"
RDFS_NS = KNOWN_PREFIXES[RDFS_PREFIX]
TABLE_NAME = "%s:label" % RDFS_PREFIX

PART_NS = FM_NS
PARTS = "%s:part" % FM_PREFIX
PART_TYPE = "%s:partType" % FM_PREFIX
PART_NAME = "%s:partName" % FM_PREFIX

_LOCAL = r"[A-Za-z0-9_][A-Za-z0-9_.\-]*"
_CURIE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.\-]*):(%s)$" % _LOCAL)
_LOCAL_NAME = re.compile(r"^%s$" % _LOCAL)
_IRI = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"{}|\\^`]+$")


class Part:
    """One named part of a file and what is said about it: each key with
    its values, in the order they were given."""

    def __init__(self, scope: tuple) -> None:
        self.scope = scope
        self.fields: Dict[str, List[str]] = {}
        # The parts described inside this one, in the order first met.
        self.inner: List["Part"] = []

    @property
    def is_column(self) -> bool:
        return self.scope[0] == COLUMN

    @property
    def is_table(self) -> bool:
        """Whether this is a sheet, which is described as a table."""
        return self.scope[0] == SHEET

    @property
    def columns(self) -> List["Part"]:
        """The columns described inside this part."""
        return [part for part in self.inner if part.is_column]

    def labels(self) -> List[Tuple[str, str]]:
        """The keys and values that say which part this is."""
        if self.is_column:
            return [(COLUMN_NAME, self.scope[1])]
        if self.is_table:
            return [(TABLE_NAME, self.scope[1])]
        return [(PART_TYPE, self.scope[0]), (PART_NAME, self.scope[1])]

    def add(self, key: str, value: str) -> None:
        self.fields.setdefault(key, []).append(value)

    def entries(self) -> List[Entry]:
        return [Entry(self.scope, key, value)
                for key, values in self.fields.items() for value in values]

    def described(self) -> List[Entry]:
        """The entries about this part, then those about the parts inside it."""
        return self.entries() + [entry for part in self.inner for entry in part.described()]


def label_keys(scope: Scope) -> Tuple[str, ...]:
    """The keys that name a part of this kind in its description."""
    if scope is not None and scope[0] == COLUMN:
        return (COLUMN_NAME,)
    if scope is not None and scope[0] == SHEET:
        return (TABLE_NAME,)
    return (PART_TYPE, PART_NAME)


def nests(entry: Entry) -> bool:
    """Whether an entry can be a statement in its part's description, in a
    form stored in a file.  One whose key has a meaning of its own in that
    description cannot: it would be taken for the part's name, or for a
    sheet's columns.  Nor can one about a part of a part, a sheet's column
    apart: the stored forms go no deeper."""
    scope = entry.scope
    if scope is None or entry.key in label_keys(scope):
        return False
    if scope[0] == SHEET and entry.key == TABLE_SCHEMA:
        return False
    outer = scope_within(scope)
    if outer is None:
        return True
    return scope[0] == COLUMN and outer[0] == SHEET and scope_within(outer) is None


def about_a_sheet(entry: Entry) -> bool:
    """Whether an entry is about a sheet or about a column of one."""
    scope = entry.scope
    return scope is not None and SHEET in (scope[0], (scope_within(scope) or ("",))[0])


def part_tree(entries: Iterable[Entry]) -> List[Part]:
    """The parts of the file itself that the scoped entries are about, in
    the order first met, each holding the parts inside it."""
    parts: Dict[tuple, Part] = {}
    top: List[Part] = []
    for entry in entries:
        if entry.scope is not None:
            _placed(entry.scope, parts, top).add(entry.key, entry.value)
    return top


def _placed(scope: tuple, parts: Dict[tuple, Part], top: List[Part]) -> Part:
    """The part of a scope, made and put inside the part it is in when new."""
    if scope not in parts:
        parts[scope] = Part(scope)
        outer = scope_within(scope)
        siblings = top if outer is None else _placed(outer, parts, top).inner
        siblings.append(parts[scope])
    return parts[scope]


def part_from(fields: Mapping[str, List[str]], kind: Optional[str],
              outer: Scope = None) -> Optional[Part]:
    """The part a description is about, given its keys and their values, or
    None when it does not name exactly one part.  `kind` is COLUMN or SHEET
    for a description found where columns or sheets are described, None for
    one that says itself what kind of part it is about; `outer` is the part
    the description was found inside."""
    labels = label_keys((kind, "")) if kind else (PART_TYPE, PART_NAME)
    if any(len(fields.get(label, [])) != 1 for label in labels):
        return None
    scope = scope_in(outer, kind or fields[PART_TYPE][0], fields[labels[-1]][0])
    part = Part(scope)
    for key, values in fields.items():
        if key not in labels:
            part.fields[key] = list(values)
    return part


def is_address(value: str) -> bool:
    """Whether a value is an absolute address (https://example.org/x)."""
    return _IRI.match(value) is not None


def names_term(value: str, prefixes: Mapping[str, str]) -> bool:
    """Whether a value is a name under a declared prefix (unit:M)."""
    match = _CURIE.match(value)
    return match is not None and match.group(1) in prefixes


def address_of(value: str, prefixes: Mapping[str, str]) -> Optional[str]:
    """The address a value links to, or None for a value that is text."""
    if is_address(value):
        return value
    if names_term(value, prefixes):
        prefix, name = value.split(":", 1)
        return prefixes[prefix] + name
    return None


def value_of(address: str, prefixes: Mapping[str, str]) -> str:
    """The value that links to an address: a name under the prefix with the
    longest namespace that fits, else the address itself."""
    best = ""
    value = address
    for prefix, namespace in prefixes.items():
        if len(namespace) <= len(best) or not address.startswith(namespace):
            continue
        if _LOCAL_NAME.match(address[len(namespace):]):
            best = namespace
            value = "%s:%s" % (prefix, address[len(namespace):])
    return value
