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

"""Jupyter notebooks: the notebook's own 'metadata' object holds the entries.

A notebook is a JSON document with a top-level 'metadata' object.  The
notebook format gives it a 'title' and a list of 'authors', so dc:title and
dc:creator are stored there, where other software looks for them.  Every
other entry, with the prefix declarations, is in one 'imprint' member:

    "imprint": {
     "entries": {"dc:subject": ["sales", "finance"],
                 "column[air_temp].qudt:hasUnit": ["unit:DEG_C"]},
     "prefixes": {"dc": "http://purl.org/dc/elements/1.1/", ...}
    }

Only the text of the 'metadata' object is replaced, written in the file's
own indentation; the cells and everything else stay byte for byte.
"""
from __future__ import annotations

import codecs
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from ..model import Entry, Metadata, ImprintError, KNOWN_PREFIXES, format_key, parse_key
from ..registry import Handler, register

TITLE, AUTHORS, OURS = "title", "authors", "imprint"
NAME, ENTRIES, PREFIXES = "name", "entries", "prefixes"
TITLE_KEY, CREATOR_KEY = "dc:title", "dc:creator"
_NATIVE_PREFIX = "dc"
_OLDEST_FORMAT = 4
_SPACE = re.compile(r"[ \t\r\n]*")
# A notebook as Jupyter writes it: a line break after the opening brace,
# then the first member, indented.
_LAYOUT = re.compile(r"\s*\{(\r?\n)([ \t]+)\"")
NOT_JSON = "notebook is not valid JSON"
UNREADABLE = "notebook's imprint metadata cannot be read"

Span = Tuple[int, int]


def _text(data: bytes) -> Tuple[bytes, str]:
    """A notebook file as (byte-order mark, text)."""
    bom = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    try:
        return bom, data[len(bom):].decode("utf-8")
    except UnicodeDecodeError:
        raise ImprintError(NOT_JSON)


def _metadata_of(text: str) -> Dict[str, Any]:
    """The 'metadata' object of a notebook.  Raises for anything but a
    notebook of format 4 or later."""
    try:
        notebook = json.loads(text)
    except ValueError:
        raise ImprintError(NOT_JSON)
    if not isinstance(notebook, dict) or not isinstance(notebook.get("metadata"), dict):
        raise ImprintError("notebook has no metadata object")
    version = notebook.get("nbformat")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ImprintError("not a Jupyter notebook")
    if version < _OLDEST_FORMAT:
        raise ImprintError("notebooks before format 4 are not supported")
    return notebook["metadata"]


def _skip(text: str, pos: int) -> int:
    """The position of the next character that is not white space."""
    return _SPACE.match(text, pos).end()


def metadata_span(text: str) -> Span:
    """Where the value of the top-level 'metadata' member is in a notebook's text."""
    decoder = json.JSONDecoder()
    spans: List[Span] = []
    pos = _skip(text, text.index("{") + 1)
    while text[pos] != "}":
        key, pos = decoder.raw_decode(text, pos)
        start = _skip(text, _skip(text, pos) + 1)
        _, pos = decoder.raw_decode(text, start)
        if key == "metadata":
            spans.append((start, pos))
        pos = _skip(text, pos)
        if text[pos] == ",":
            pos = _skip(text, pos + 1)
    if len(spans) != 1:
        raise ImprintError("notebook has more than one metadata object")
    return spans[0]


def _author_names(metadata: Dict[str, Any]) -> List[str]:
    """The names in the notebook's 'authors'.  Raises when that is not a
    list of objects that each have a name."""
    authors = metadata.get(AUTHORS, [])
    if not isinstance(authors, list):
        raise ImprintError("notebook's authors are not understood")
    for author in authors:
        if not isinstance(author, dict) or not isinstance(author.get(NAME), str):
            raise ImprintError("notebook's authors are not understood")
    return [author[NAME] for author in authors]


def _title(metadata: Dict[str, Any]) -> List[str]:
    """The notebook's 'title' as a list of none or one."""
    if TITLE not in metadata:
        return []
    if not isinstance(metadata[TITLE], str):
        raise ImprintError("notebook's title is not understood")
    return [metadata[TITLE]]


def _is_text_map(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(item, str) for item in value.values())


def _is_entries(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(values, list) and all(isinstance(item, str) for item in values)
        for values in value.values())


def _our_entries(metadata: Dict[str, Any]) -> Tuple[List[Entry], Dict[str, str]]:
    """The entries and prefixes in the 'imprint' member."""
    if OURS not in metadata:
        return [], {}
    ours = metadata[OURS]
    if (not isinstance(ours, dict) or not _is_entries(ours.get(ENTRIES))
            or not _is_text_map(ours.get(PREFIXES))):
        raise ImprintError(UNREADABLE)
    entries: List[Entry] = []
    for full_key, values in ours[ENTRIES].items():
        try:
            scope, key = parse_key(full_key)
        except ImprintError:
            raise ImprintError(UNREADABLE)
        entries.extend(Entry(scope, key, value) for value in values)
    return entries, ours[PREFIXES]


def _is_native(entry: Entry) -> bool:
    """Whether an entry is the notebook's own title or one of its authors."""
    return entry.scope is None and entry.key in (TITLE_KEY, CREATOR_KEY)


def _authors(existing: List[Dict[str, Any]], names: List[str]) -> List[Dict[str, Any]]:
    """An author object for each name: the one the notebook has for that
    name, with whatever else it holds, or a new one."""
    left = list(existing)
    authors = []
    for name in names:
        found = [author for author in left if author[NAME] == name]
        if found:
            left.remove(found[0])
        authors.append(found[0] if found else {NAME: name})
    return authors


def _uses(entry: Entry, prefix: str) -> bool:
    return entry.key.startswith(prefix + ":") or entry.value.startswith(prefix + ":")


def _stored_prefixes(md: Metadata, others: List[Entry]) -> Dict[str, str]:
    """The prefixes to keep in the notebook.  Dublin Core's is not kept for
    the sake of the title and authors alone, which are the notebook's own."""
    prefixes = md.used_prefixes()
    unused = not any(_uses(entry, _NATIVE_PREFIX) for entry in others)
    if unused and prefixes.get(_NATIVE_PREFIX) == KNOWN_PREFIXES[_NATIVE_PREFIX]:
        del prefixes[_NATIVE_PREFIX]
    return prefixes


def _our_member(md: Metadata) -> Optional[Dict[str, Any]]:
    """The 'imprint' member for md, or None when there is nothing to put in it."""
    others = [entry for entry in md.entries if not _is_native(entry)]
    prefixes = _stored_prefixes(md, others)
    if not others and not prefixes:
        return None
    entries: Dict[str, List[str]] = {}
    for entry in others:
        entries.setdefault(format_key(entry.scope, entry.key), []).append(entry.value)
    return {PREFIXES: prefixes, ENTRIES: entries}


def _updated(metadata: Dict[str, Any], md: Metadata) -> Dict[str, Any]:
    """The 'metadata' object holding md, its other members as they are."""
    existing = metadata.get(AUTHORS, [])
    _author_names(metadata)
    new = {key: value for key, value in metadata.items() if key not in (TITLE, AUTHORS, OURS)}
    if md.get(TITLE_KEY):
        new[TITLE] = md.get(TITLE_KEY)[0]
    if md.get(CREATOR_KEY):
        new[AUTHORS] = _authors(existing, md.get(CREATOR_KEY))
    ours = _our_member(md)
    if ours is not None:
        new[OURS] = ours
    return new


def _serialized(metadata: Dict[str, Any], text: str, sort: bool) -> str:
    """The 'metadata' object as JSON text, laid out as the notebook is."""
    layout = _LAYOUT.match(text)
    if layout is None:
        return json.dumps(metadata, ensure_ascii=False, sort_keys=sort)
    newline, indent = layout.groups()
    lines = json.dumps(metadata, ensure_ascii=False, sort_keys=sort, indent=indent)
    return lines.replace("\n", newline + indent)


@register
class NotebookHandler(Handler):
    name = "notebook"
    description = "Jupyter notebook"
    extensions = (".ipynb",)
    storage = "the notebook's metadata object"
    binary = False

    def read_bytes(self, data: bytes) -> Metadata:
        metadata = _metadata_of(_text(data)[1])
        md = Metadata()
        md.entries.extend(Entry(None, TITLE_KEY, title) for title in _title(metadata))
        md.entries.extend(Entry(None, CREATOR_KEY, name) for name in _author_names(metadata))
        entries, prefixes = _our_entries(metadata)
        md.entries.extend(entries)
        md.prefixes.update(prefixes)
        return md

    def write_bytes(self, data: bytes, md: Metadata) -> bytes:
        bom, text = _text(data)
        metadata = _metadata_of(text)
        new = _updated(metadata, md)
        if new == metadata:
            return data
        start, end = metadata_span(text)
        # Jupyter writes the members of every object in the order of their names.
        sort = list(metadata) == sorted(metadata)
        try:
            return bom + (text[:start] + _serialized(new, text, sort) + text[end:]).encode("utf-8")
        except UnicodeEncodeError:
            raise ImprintError("notebook metadata cannot be written as UTF-8")
