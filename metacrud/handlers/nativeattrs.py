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
`metacrud:prefixes`, a `prefix = address` line for each.  This module is that
spelling, shared by those handlers:

    a key with one value     the value as it is
    a key with several       one value to a line

A line break or a backslash inside a value is written as in the text form
(`\\n`, `\\\\`), so the lines can be told apart.

The attribute named by the key is the record, in every such format alike.
Where a format's conventions name an attribute for the same thing (a NetCDF
file's `title`), that one is kept as a copy of it, so that the format's own
tools show the value: written whenever the key has exactly one value, taken
away otherwise, and never read while the key's own attribute is there.  In
a file that has only the convention's attribute, it is read as the key, and
the key gets its own attribute when its value is first changed.

A value someone else stored under a name that reads as a key is theirs
until the key is set: then it is replaced, as the user asked, and the user
is told.  Text under a prefix the file did not declare becomes an entry
when the prefix is declared, and is kept (taken_in).

A key about a column is an attribute of the file like any other, named in
full.  Earlier versions kept it on the variable or dataset the column is,
named by the key alone; that is still read, and moved on the next write.
"""
from __future__ import annotations

from typing import Container, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..model import (FM_PREFIX, FORMER_NAME, KNOWN_PREFIXES, Entry, MetacrudError, Metadata, Scope,
                     escape_value, format_key, parse_key, prefixes_beside_native,
                     unescape_value)

PREFIXES_NAME = "%s:prefixes" % FM_PREFIX
# The names the prefix list is read under: its own, and the one it had under
# the tool's former name, which goes on the next write.
PREFIXES_NAMES = (PREFIXES_NAME, "%s:prefixes" % FORMER_NAME)
_PREFIX_LINE = "%s = %s"
COLUMN = "column"
DIFFERS = "attribute %s differs from %s"
REPLACED = "the file's own %s was replaced"
TAKEN_IN = "the file's own %s is now read as an entry"

# What a store holds: each name with its text, None for a value that is not
# text metacrud can keep exactly.
Named = Sequence[Tuple[str, Optional[str]]]
# The keys a format's conventions name attributes for, each with those
# names: the copy is kept under the first that is there, else the first.
NativeNames = Sequence[Tuple[str, Tuple[str, ...]]]


def text_of(values: Iterable[str]) -> str:
    """The text one attribute holds for the values of a key."""
    return "\n".join(escape_value(value) for value in values)


def values_of(text: str) -> List[str]:
    """The values of a key held in one attribute's text."""
    return [unescape_value(line) for line in text.split("\n")]


def key_named(name: str, declared: Mapping[str, str]) -> Optional[Tuple[Scope, str]]:
    """The scope and key an attribute's name spells, or None for a name that
    is not a key written in full, exactly as metacrud writes it, under a
    prefix that is well known or among those the file declares."""
    if ":" not in name or name in PREFIXES_NAMES:
        return None
    try:
        scope, key = parse_key(name)
    except MetacrudError:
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
    are metacrud's, and the text wanted under each name.

    Each item is (where it is now, a name, the text to write).  One that
    stays as it is has its place and no text; one to write has no place.
    What is not metacrud's stays, unless its name is wanted: then it is
    replaced where it is.  What is metacrud's stays where it is while it is
    wanted; anything new goes last.
    """
    left = dict(wanted)
    out: List[Tuple[Optional[int], str, Optional[str]]] = []
    for index, (name, text) in enumerate(present):
        if name not in ours and name not in left:
            out.append((index, name, None))
        elif name in left:
            new = left.pop(name)
            out.append((index, name, None) if new == text else (None, name, new))
    out.extend((None, name, text) for name, text in left.items())
    return out


def taken_in(present: Named, md: Metadata,
             parts: Sequence[Tuple[tuple, Named]] = ()) -> List[Entry]:
    """The entries that someone else's values become once a file declares
    the prefixes md uses: text named like a key under one of them, in the
    file's own values or in those of its parts (each with its scope).  A
    key md already has is md's to say, and its value there is replaced."""
    was = declared_among(present)
    now = md.used_prefixes()
    found = [Entry(key[0], key[1], value)
             for name, text in present if text is not None and name not in PREFIXES_NAMES
             for key in [key_named(name, now)] if key and key_named(name, was) is None
             for value in values_of(text)]
    for scope, named in parts:
        earlier = part_keys(named, was)
        found.extend(Entry(scope, key, value)
                     for name, key in part_keys(named, now).items() if name not in earlier
                     for value in values_of(dict(named)[name] or ""))
    return [entry for entry in found if not md.get(entry.key, entry.scope)]


def change_notes(before: Named, after: Named) -> List[str]:
    """What the user is to be told about someone else's values after a
    write: one sentence for each that was replaced, and for each that is
    now read as an entry."""
    was, now = declared_among(before), declared_among(after)
    texts = dict(after)
    notes = []
    for name, text in before:
        ours_now = texts.get(name) is not None and (
            name in PREFIXES_NAMES or key_named(name, now) is not None)
        ours_before = text is not None and (
            name in PREFIXES_NAMES or key_named(name, was) is not None)
        if ours_now and not ours_before:
            notes.append((TAKEN_IN if texts[name] == text else REPLACED) % name)
    return notes


def declared_among(present: Named) -> Dict[str, str]:
    """The prefixes a file declares, in the value that lists them."""
    for name, text in present:
        if name in PREFIXES_NAMES and text is not None:
            return prefixes_in(text)
    return {}


def entries_among(present: Named, native: NativeNames = ()) -> Tuple[List[Entry], List[str]]:
    """The entries that a file's own named values hold, and the names of
    the values that are not metacrud's to edit.

    A value named by a key in full is that key's.  A value a convention
    names is its key's when the key is not there under its own name, and a
    copy of it, not read, when it is; of several names for one key only the
    first that is there counts.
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
        if name in PREFIXES_NAMES and text is not None:
            continue
        if found is not None and text is not None:
            entries.extend(Entry(found[0], found[1], value) for value in values_of(text))
        elif text is None or not key or _first_there(key, texts, native) != name:
            foreign.append(name)
        elif (None, key) not in held:
            entries.append(Entry(None, key, text))
    return entries, foreign


def copy_notes(present: Named, native: NativeNames) -> List[str]:
    """What there is to say about the copies a convention names: one
    sentence for each that no longer says what its key says."""
    texts = dict(present)
    declared = declared_among(present)
    notes = []
    for key, _ in native:
        name = _first_there(key, texts, native)
        own = [each for each, text in present
               if text is not None and key_named(each, declared) == (None, key)]
        if name and own and values_of(texts[own[0]] or "") != [texts[name]]:
            notes.append(DIFFERS % (name, own[0]))
    return notes


def _native_key(name: str, native: NativeNames) -> Optional[str]:
    """The key a convention's name stands for, or None."""
    for key, names in native:
        if name in names:
            return key
    return None


def _first_there(key: str, texts: Mapping[str, Optional[str]], native: NativeNames) -> str:
    """The name that counts for a key several names stand for: the first of
    them that the file has as text; '' when it has none."""
    there = [name for name in dict(native)[key] if texts.get(name) is not None]
    return there[0] if there else ""


def part_keys(present: Named, declared: Mapping[str, str]) -> Dict[str, str]:
    """The values of a part of the file (a variable, a dataset) that an
    earlier version wrote there as entries about it: the key each is named
    by, by its name."""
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


def with_those_of_parts(entries: List[Entry], of_parts: Iterable[Entry]) -> List[Entry]:
    """The entries of a file with those found on its parts, but for a key
    the file itself already holds for that part."""
    held = {(entry.scope, entry.key) for entry in entries}
    return entries + [entry for entry in of_parts if (entry.scope, entry.key) not in held]


class Wanted:
    """The named values a file is to have for some metadata: each key in
    full with the prefixes to declare, and the copies its conventions name."""

    def __init__(self, md: Metadata, present: Named, native: NativeNames = ()) -> None:
        self.globals: Dict[str, str] = {}
        texts = dict(present)
        stored: List[Entry] = []
        for scope, key, values in grouped(md.entries):
            if scope is None and _only_in_its_copy(key, values, texts, native):
                continue
            self.globals[format_key(scope, key)] = text_of(values)
            stored.extend(Entry(scope, key, value) for value in values)
        self.prefixes = prefixes_beside_native(
            md, stored, sorted({key.split(":", 1)[0] for key, _ in native}))
        if self.prefixes:
            self.globals[PREFIXES_NAME] = prefixes_text(self.prefixes)
        for key, names in native:
            values = md.get(key)
            name = _first_there(key, texts, native) or names[0]
            # A copy is not put where someone keeps something that is not text.
            if len(values) == 1 and (name not in texts or texts[name] is not None):
                self.globals[name] = values[0]


def _only_in_its_copy(key: str, values: List[str], texts: Mapping[str, Optional[str]],
                      native: NativeNames) -> bool:
    """Whether a key is to stay where the file has it: in the attribute a
    convention names and nowhere else, saying what is wanted.  A file that
    someone else wrote is not given a second attribute for what it already
    says."""
    if key not in dict(native) or key in texts:
        return False
    name = _first_there(key, texts, native)
    return bool(name) and values == [texts[name]]
