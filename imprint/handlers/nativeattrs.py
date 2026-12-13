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
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from ..model import (FM_PREFIX, KNOWN_PREFIXES, Entry, ImprintError, Scope, escape_value,
                     format_key, parse_key, unescape_value)

PREFIXES_NAME = "%s:prefixes" % FM_PREFIX
_PREFIX_LINE = "%s = %s"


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
