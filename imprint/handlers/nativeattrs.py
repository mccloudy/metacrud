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

"""Entries as the named text values of a format's own store.

A data format that has attributes of its own (NetCDF, Parquet, HDF5) keeps
each key as one attribute named by the key in full, `dc:title` or
`column[depth].qudt:hasUnit`, and the prefixes in use in one more, named
`imprint:prefixes`, a `prefix = address` line for each.  This module is that
spelling, shared by those handlers:

    a key with one value     the value as it is
    a key with several       one value to a line

A line break or a backslash inside a value is written as in the text form
(`\\n`, `\\\\`), so the lines can be told apart.

A format whose conventions already name an attribute for something (a
NetCDF file's `title`) keeps that key there, when it has one value.  And a
key about a column that the format has as a thing of its own (a variable, a
dataset) is an attribute of that thing, named by the key alone.
"""
from __future__ import annotations

from typing import Container, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..model import (FM_PREFIX, KNOWN_PREFIXES, Entry, ImprintError, Metadata, Scope,
                     escape_value, format_key, parse_key, prefixes_beside_native,
                     unescape_value)

PREFIXES_NAME = "%s:prefixes" % FM_PREFIX
_PREFIX_LINE = "%s = %s"
COLUMN = "column"

# What a store holds: each name with its text, None for a value that is not
# text imprint can keep exactly.
Named = Sequence[Tuple[str, Optional[str]]]
# The keys a format's conventions name attributes for, each with those
# names: the first is written, any is read.
NativeNames = Sequence[Tuple[str, Tuple[str, ...]]]


def text_of(values: Iterable[str]) -> str:
    """The text one attribute holds for the values of a key."""
    return "\n".join(escape_value(value) for value in values)


def values_of(text: str) -> List[str]:
    """The values of a key held in one attribute's text."""
    return [unescape_value(line) for line in text.split("\n")]


def key_named(name: str, declared: Mapping[str, str]) -> Optional[Tuple[Scope, str]]:
    """The scope and key an attribute's name spells, or None for a name that
    is not a key written in full, exactly as imprint writes it, under a
    prefix that is well known or among those the file declares."""
    if ":" not in name or name == PREFIXES_NAME:
        return None
    try:
        scope, key = parse_key(name)
    except ImprintError:
        return None
    prefix = key.split(":", 1)[0]
    if prefix not in declared and prefix not in KNOWN_PREFIXES:
        return None
    return (scope, key) if format_key(scope, key) == name else None


def grouped(entries: Iterable[Entry]) -> List[Tuple[Scope, str, List[str]]]:
    """Entries as (scope, key, its values), in the order each key is first met."""
    found: Dict[Tuple[Scope, str], List[str]] = {}
    for entry in entries:
        found.setdefault((entry.scope, entry.key), []).append(entry.value)
    return [(scope, key, values) for (scope, key), values in found.items()]


def prefixes_text(prefixes: Dict[str, str]) -> str:
    """The text of the attribute that lists the prefixes in use."""
    return "\n".join(_PREFIX_LINE % pair for pair in prefixes.items())


def prefixes_in(text: str) -> Dict[str, str]:
    """The prefixes listed in that attribute's text; a line that is not
    `prefix = address` is passed over."""
    found: Dict[str, str] = {}
    for line in text.split("\n"):
        prefix, equals, address = line.partition(" = ")
        if equals and prefix.strip() and address.strip():
            found[prefix.strip()] = address.strip()
    return found


def placed(present: Sequence[Tuple[str, Optional[str]]], ours: Container[str],
           wanted: Mapping[str, str]) -> List[Tuple[Optional[int], str, Optional[str]]]:
    """What a store is to hold, in order, given what it holds now (each name
    with its text, None for a value that is not text), which of those names
    are imprint's, and the text wanted under each name.

    Each item is (where it is now, a name, the text to write).  One that
    stays as it is has its place and no text; one to write has no place.
    What is not imprint's stays; what is imprint's stays where it is while
    it is wanted; anything new goes last.
    """
    left = dict(wanted)
    out: List[Tuple[Optional[int], str, Optional[str]]] = []
    for index, (name, text) in enumerate(present):
        if name not in ours:
            out.append((index, name, None))
        elif name in left:
            new = left.pop(name)
            out.append((index, name, None) if new == text else (None, name, new))
    out.extend((None, name, text) for name, text in left.items())
    return out


def newly_read(present: Sequence[Tuple[str, Optional[str]]], was: Mapping[str, str],
               now: Mapping[str, str]) -> Optional[str]:
    """The first name someone else wrote that would be read as an entry
    once the file declares the prefixes `now` in place of `was`; None when
    there is none."""
    for name, text in present:
        if text is not None and key_named(name, was) is None \
                and key_named(name, now) is not None:
            return name
    return None


def not_ours(present: Named, ours: Container[str], wanted: Container[str]) -> Optional[str]:
    """The first name wanted that the store already holds for someone else;
    None when there is none."""
    for name, _ in present:
        if name in wanted and name not in ours:
            return name
    return None


def declared_among(present: Named) -> Dict[str, str]:
    """The prefixes a file declares, in the value that lists them."""
    for name, text in present:
        if name == PREFIXES_NAME and text is not None:
            return prefixes_in(text)
    return {}


def entries_among(present: Named, native: NativeNames = ()) -> Tuple[List[Entry], List[str]]:
    """The entries about the file that its own named values hold, and the
    names of the values that are not imprint's to edit.

    A value named by a key in full is that key's.  A value a convention
    names is its key's too, unless the key is also there under its own
    name; of several names for one key the first that is there is read.
    """
    texts = dict(present)
    declared = declared_among(present)
    by_key = {name: key_named(name, declared) for name, text in present if text is not None}
    held = {found for found in by_key.values() if found is not None}
    entries: List[Entry] = []
    foreign: List[str] = []
    for name, text in present:
        found = by_key.get(name)
        key = _native_key(name, native)
        if name == PREFIXES_NAME and text is not None:
            continue
        if found is not None and text is not None:
            entries.extend(Entry(found[0], found[1], value) for value in values_of(text))
        elif text is not None and key and (None, key) not in held \
                and _first_there(key, texts, native) == name:
            entries.append(Entry(None, key, text))
        else:
            foreign.append(name)
    return entries, foreign


def _native_key(name: str, native: NativeNames) -> Optional[str]:
    """The key a convention's name stands for, or None."""
    for key, names in native:
        if name in names:
            return key
    return None


def _first_there(key: str, texts: Mapping[str, Optional[str]], native: NativeNames) -> str:
    """The name read for a key several names stand for: the first of them
    that the file has as text; '' when it has none."""
    there = [name for name in dict(native)[key] if texts.get(name) is not None]
    return there[0] if there else ""


def part_keys(present: Named, declared: Mapping[str, str]) -> Dict[str, str]:
    """The values of a part of the file (a variable, a dataset) that are
    read as entries about it: the key each is named by, by its name."""
    keys = {}
    for name, text in present:
        found = key_named(name, declared)
        if found is not None and found[0] is None and text is not None:
            keys[name] = found[1]
    return keys


def part_entries(present: Named, declared: Mapping[str, str], scope: tuple) -> List[Entry]:
    """The entries the values of a part of the file hold about it."""
    keys = part_keys(present, declared)
    return [Entry(scope, keys[name], value)
            for name, text in present if name in keys
            for value in values_of(text or "")]


class Wanted:
    """The named values a file is to have for some metadata: the file's own
    by name, those of each column that is a thing of its own by the column's
    name, and the prefixes to declare."""

    def __init__(self, md: Metadata, columns: Container[str], present: Named,
                 native: NativeNames = (), native_prefixes: Sequence[str] = ()) -> None:
        self.globals: Dict[str, str] = {}
        self.of_column: Dict[str, Dict[str, str]] = {}
        there = [name for name, text in present if text is not None]
        beside: List[Entry] = []
        for scope, key, values in grouped(md.entries):
            name = _native_name(key, values, there, native) if scope is None else None
            if name is not None:
                self.globals[name] = values[0]
                continue
            beside.extend(Entry(scope, key, value) for value in values)
            if scope is not None and len(scope) == 2 and scope[0] == COLUMN \
                    and scope[1] in columns:
                self.of_column.setdefault(scope[1], {})[key] = text_of(values)
            else:
                self.globals[format_key(scope, key)] = text_of(values)
        self.prefixes = prefixes_beside_native(md, beside, native_prefixes)
        if self.prefixes:
            self.globals[PREFIXES_NAME] = prefixes_text(self.prefixes)

    def names(self) -> List[str]:
        """Every name wanted, the file's and the columns'."""
        return list(self.globals) + [name for wanted in self.of_column.values()
                                     for name in wanted]


def _native_name(key: str, values: List[str], there: List[str],
                 native: NativeNames) -> Optional[str]:
    """The convention's name a key about the file is kept under, or None
    when it is kept under its own: a key no convention names, or one with
    several values."""
    names = dict(native).get(key)
    if names is None or len(values) != 1:
        return None
    found = [name for name in names if name in there]
    return found[0] if found else names[0]
